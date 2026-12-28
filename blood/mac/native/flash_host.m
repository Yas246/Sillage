// La partie « app Mac » : file d'événements, raccourcis Carbon, icône près de
// l'horloge, démarrage avec le Mac, seconde copie, apparence, Dock.
#import <AppKit/AppKit.h>
#import <Carbon/Carbon.h>
#import <ServiceManagement/ServiceManagement.h>
#include <fcntl.h>
#include <objc/runtime.h>
#include <pthread.h>
#include <sys/file.h>
#include <unistd.h>
#import "flash_common.h"

// ---- File d'événements ----

enum { EVENT_HOTKEY = 1, EVENT_TRAY = 2, EVENT_MENU = 3, EVENT_SECOND = 4, EVENT_APPEARANCE = 5, EVENT_LAUNCHED = 6 };

#define EVENTS 256
#define EVENT_TEXT 256

typedef struct {
    uint32_t kind, a, b, len;
    char text[EVENT_TEXT];
} Event;

static Event g_events[EVENTS];
static uint32_t g_head, g_count;
static int g_wake[2] = { -1, -1 };
static pthread_mutex_t g_events_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_once_t g_events_once = PTHREAD_ONCE_INIT;

static void open_pipe(void) {
    if (pipe(g_wake) != 0) return;
    for (int i = 0; i < 2; i++) {
        fcntl(g_wake[i], F_SETFL, O_NONBLOCK);
        fcntl(g_wake[i], F_SETFD, FD_CLOEXEC);
    }
}

int32_t flash_events_fd(void) {
    pthread_once(&g_events_once, open_pipe);
    return g_wake[0];
}

void flash_push_event(uint32_t kind, uint32_t a, uint32_t b, const char *text, size_t len) {
    pthread_once(&g_events_once, open_pipe);
    pthread_mutex_lock(&g_events_lock);
    if (g_count < EVENTS) {
        Event *e = &g_events[(g_head + g_count) % EVENTS];
        e->kind = kind;
        e->a = a;
        e->b = b;
        e->len = (uint32_t)(len > EVENT_TEXT ? EVENT_TEXT : len);
        if (e->len > 0) memcpy(e->text, text, e->len);
        g_count++;
        uint8_t one = 1;
        (void)write(g_wake[1], &one, 1);
    }
    pthread_mutex_unlock(&g_events_lock);
}

void flash_event_post(uint32_t kind, uint32_t a, uint32_t b, const uint8_t *text, size_t len) {
    flash_push_event(kind, a, b, (const char *)text, len);
}

// Rend la longueur du texte, -1 s'il n'y a rien.
int64_t flash_event_next(uint32_t *head, size_t head_n, uint8_t *text, size_t cap) {
    pthread_once(&g_events_once, open_pipe);
    pthread_mutex_lock(&g_events_lock);
    int64_t len = -1;
    if (g_count > 0 && head_n >= 3) {
        Event *e = &g_events[g_head];
        head[0] = e->kind;
        head[1] = e->a;
        head[2] = e->b;
        size_t n = e->len > cap ? cap : e->len;
        if (n > 0) memcpy(text, e->text, n);
        len = (int64_t)n;
        g_head = (g_head + 1) % EVENTS;
        g_count--;
    }
    if (g_count == 0) {
        uint8_t sink[EVENTS];
        while (read(g_wake[0], sink, sizeof sink) > 0) {
        }
    }
    pthread_mutex_unlock(&g_events_lock);
    return len;
}

// ---- Fil principal ----

int flash_on_main(dispatch_block_t work) {
    if (pthread_main_np()) {
        work();
        return 1;
    }
    NSLock *lock = [[NSLock alloc] init];
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    __block BOOL ran = NO;
    __block BOOL given_up = NO;
    dispatch_async(dispatch_get_main_queue(), ^{
        [lock lock];
        if (!given_up) {
            work();
            ran = YES;
        }
        [lock unlock];
        dispatch_semaphore_signal(done);
    });
    if (dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC)) == 0) return ran ? 1 : 0;
    [lock lock];
    if (!ran) given_up = YES;
    [lock unlock];
    return ran ? 1 : 0;
}

static void later_on_main(dispatch_block_t work) {
    if (pthread_main_np()) work();
    else dispatch_async(dispatch_get_main_queue(), work);
}

// ---- Raccourcis (Carbon) ----

#define SIGNATURE 'FlSt'
#define HOTKEYS 32

static struct {
    uint32_t id;
    EventHotKeyRef ref;
} g_hotkeys[HOTKEYS];
static EventHandlerRef g_handler;

static OSStatus on_hotkey(EventHandlerCallRef next, EventRef event, void *user) {
    (void)next;
    (void)user;
    EventHotKeyID key;
    if (GetEventParameter(event, kEventParamDirectObject, typeEventHotKeyID, NULL, sizeof key, NULL, &key) != noErr || key.signature != SIGNATURE) return eventNotHandledErr;
    flash_push_event(EVENT_HOTKEY, key.id, GetEventKind(event) == kEventHotKeyPressed ? 1 : 0, NULL, 0);
    return noErr;
}

static uint32_t release_hotkey(uint32_t id) {
    for (int i = 0; i < HOTKEYS; i++) {
        if (g_hotkeys[i].ref != NULL && g_hotkeys[i].id == id) {
            UnregisterEventHotKey(g_hotkeys[i].ref);
            g_hotkeys[i].ref = NULL;
            return 1;
        }
    }
    return 0;
}

// Un raccourci du système que la personne a coupé reste pris pour Carbon :
// on le partage alors.
static bool disabled_by_system_only(uint32_t code, uint32_t mods) {
    CFArrayRef all = NULL;
    if (CopySymbolicHotKeys(&all) != noErr || all == NULL) return false;
    bool disabled = false, enabled = false;
    for (NSDictionary *one in (__bridge NSArray *)all) {
        NSNumber *its_code = one[(__bridge NSString *)kHISymbolicHotKeyCode];
        NSNumber *its_mods = one[(__bridge NSString *)kHISymbolicHotKeyModifiers];
        if (its_code == nil || its_mods == nil || its_code.unsignedIntValue != code || (its_mods.unsignedIntValue & 0x1B00u) != mods) continue;
        if ([one[(__bridge NSString *)kHISymbolicHotKeyEnabled] boolValue]) enabled = true;
        else disabled = true;
    }
    CFRelease(all);
    return disabled && !enabled;
}

int32_t flash_hotkey_register(uint32_t id, uint32_t code, uint32_t mods) {
    __block int32_t status = -1;
    flash_on_main(^{
        if (g_handler == NULL) {
            EventTypeSpec kinds[2] = { { kEventClassKeyboard, kEventHotKeyPressed }, { kEventClassKeyboard, kEventHotKeyReleased } };
            OSStatus r = InstallApplicationEventHandler(&on_hotkey, 2, kinds, NULL, &g_handler);
            if (r != noErr) {
                status = r;
                return;
            }
        }
        release_hotkey(id);
        int slot = 0;
        while (slot < HOTKEYS && g_hotkeys[slot].ref != NULL) slot++;
        if (slot == HOTKEYS) return;
        EventHotKeyID key = { SIGNATURE, id };
        EventHotKeyRef ref = NULL;
        OSStatus r = RegisterEventHotKey(code, mods, key, GetApplicationEventTarget(), kEventHotKeyExclusive, &ref);
        if (r == eventHotKeyExistsErr && disabled_by_system_only(code, mods)) {
            r = RegisterEventHotKey(code, mods, key, GetApplicationEventTarget(), 0, &ref);
        }
        status = r;
        if (r == noErr) {
            g_hotkeys[slot].id = id;
            g_hotkeys[slot].ref = ref;
        }
    });
    return status;
}

uint32_t flash_hotkey_unregister(uint32_t id) {
    __block uint32_t found = 0;
    flash_on_main(^{ found = release_hotkey(id); });
    return found;
}

// ---- Icône près de l'horloge ----

@interface FlashTray : NSObject
@property(strong) NSStatusItem *item;
@property(strong) NSMenu *menu;
@end

static FlashTray *g_tray;

@implementation FlashTray
- (void)clicked:(id)sender {
    (void)sender;
    NSEvent *e = NSApp.currentEvent;
    BOOL secondary = e != nil && (e.type == NSEventTypeRightMouseUp || e.type == NSEventTypeRightMouseDown || (e.modifierFlags & NSEventModifierFlagControl) != 0);
    if (!secondary) {
        flash_push_event(EVENT_TRAY, 0, 0, NULL, 0);
        return;
    }
    if (self.menu.numberOfItems == 0) return;
    self.item.menu = self.menu;
    [self.item.button performClick:nil];
    self.item.menu = nil;
}
- (void)chosen:(NSMenuItem *)sender {
    const char *id_text = [(NSString *)sender.representedObject UTF8String];
    if (id_text != NULL) flash_push_event(EVENT_MENU, 0, 0, id_text, strlen(id_text));
}
@end

// Une ligne par entrée : profondeur, sorte (A, S, C, M), activée, cochée,
// identifiant, libellé.
static NSMenu *menu_from(NSString *text, id target) {
    NSMenu *root = [[NSMenu alloc] initWithTitle:@""];
    root.autoenablesItems = NO;
    NSMutableArray<NSMenu *> *stack = [NSMutableArray arrayWithObject:root];
    for (NSString *line in [text componentsSeparatedByString:@"\n"]) {
        NSArray<NSString *> *f = [line componentsSeparatedByString:@"\t"];
        if (f.count < 6) continue;
        NSUInteger depth = (NSUInteger)f[0].integerValue;
        if (depth >= stack.count) continue;
        [stack removeObjectsInRange:NSMakeRange(depth + 1, stack.count - depth - 1)];
        NSMenu *into = stack[depth];
        if ([f[1] isEqualToString:@"S"]) {
            [into addItem:[NSMenuItem separatorItem]];
            continue;
        }
        NSMenuItem *item = [[NSMenuItem alloc] initWithTitle:f[5] action:NULL keyEquivalent:@""];
        item.enabled = [f[2] isEqualToString:@"1"];
        item.state = [f[3] isEqualToString:@"1"] ? NSControlStateValueOn : NSControlStateValueOff;
        if ([f[1] isEqualToString:@"M"]) {
            NSMenu *sub = [[NSMenu alloc] initWithTitle:f[5]];
            sub.autoenablesItems = NO;
            item.submenu = sub;
            [stack addObject:sub];
        } else {
            item.representedObject = f[4];
            item.target = target;
            item.action = @selector(chosen:);
        }
        [into addItem:item];
    }
    return root;
}

static void describe(NSMenu *menu, int depth, NSMutableString *out) {
    for (NSMenuItem *item in menu.itemArray) {
        if (item.isSeparatorItem) {
            [out appendFormat:@"%d -\n", depth];
            continue;
        }
        [out appendFormat:@"%d %@ %d %d %@\n", depth, item.title, item.enabled ? 1 : 0, item.state == NSControlStateValueOn ? 1 : 0, item.representedObject ?: @""];
        if (item.submenu != nil) describe(item.submenu, depth + 1, out);
    }
}

// Pour les essais : ce que le menu construit contient, sans rien afficher.
uint64_t flash_tray_describe(const uint8_t *menu, size_t len, uint8_t *out, size_t cap) {
    @autoreleasepool {
        NSMutableString *said = [NSMutableString string];
        describe(menu_from(flash_string(menu, len), nil), 0, said);
        return flash_put(said, out, cap);
    }
}

static NSImage *icon_from(NSData *png) {
    NSImage *image = [[NSImage alloc] initWithData:png];
    if (image == nil || image.size.width <= 0 || image.size.height <= 0) return nil;
    CGFloat high = NSStatusBar.systemStatusBar.thickness;
    image.size = NSMakeSize(high * image.size.width / image.size.height, high);
    return image;
}

uint32_t flash_tray_show(const uint8_t *png, size_t png_len, const uint8_t *tooltip, size_t tip_len, const uint8_t *menu, size_t menu_len) {
    @autoreleasepool {
        NSData *data = [NSData dataWithBytes:png length:png_len];
        if ([[NSImage alloc] initWithData:data] == nil) return 0;
        NSString *tip = flash_string(tooltip, tip_len);
        NSString *lines = flash_string(menu, menu_len);
        later_on_main(^{
            [NSApplication sharedApplication];
            if (g_tray == nil) {
                g_tray = [[FlashTray alloc] init];
                g_tray.item = [NSStatusBar.systemStatusBar statusItemWithLength:NSVariableStatusItemLength];
                g_tray.item.button.target = g_tray;
                g_tray.item.button.action = @selector(clicked:);
                [g_tray.item.button sendActionOn:NSEventMaskLeftMouseUp | NSEventMaskRightMouseUp];
            }
            g_tray.item.button.image = icon_from(data);
            g_tray.item.button.toolTip = tip;
            g_tray.item.button.accessibilityLabel = tip;
            g_tray.menu = menu_from(lines, g_tray);
        });
        return 1;
    }
}

void flash_tray_set_menu(const uint8_t *menu, size_t len) {
    NSString *lines = flash_string(menu, len);
    later_on_main(^{ if (g_tray != nil) g_tray.menu = menu_from(lines, g_tray); });
}

uint32_t flash_tray_set_icon(const uint8_t *png, size_t len) {
    @autoreleasepool {
        NSData *data = [NSData dataWithBytes:png length:len];
        if ([[NSImage alloc] initWithData:data] == nil) return 0;
        later_on_main(^{ g_tray.item.button.image = icon_from(data); });
        return 1;
    }
}

void flash_tray_set_tooltip(const uint8_t *text, size_t len) {
    NSString *tip = flash_string(text, len);
    later_on_main(^{
        g_tray.item.button.toolTip = tip;
        g_tray.item.button.accessibilityLabel = tip;
    });
}

void flash_tray_remove(void) {
    later_on_main(^{
        if (g_tray == nil) return;
        [NSStatusBar.systemStatusBar removeStatusItem:g_tray.item];
        g_tray = nil;
    });
}

// ---- Démarrage avec le Mac ----

// 0 pas inscrit, 1 activé, 2 à approuver, 3 introuvable.
uint32_t flash_login_status(void) {
    @autoreleasepool {
        return (uint32_t)SMAppService.mainAppService.status;
    }
}

// Rend la longueur de l'explication, 0 si le système a accepté.
uint64_t flash_login_register(uint32_t on, uint8_t *error, size_t cap) {
    @autoreleasepool {
        NSError *why = nil;
        SMAppService *service = SMAppService.mainAppService;
        BOOL ok = on != 0 ? [service registerAndReturnError:&why] : [service unregisterAndReturnError:&why];
        if (ok) return 0;
        uint64_t n = flash_put(why.localizedDescription, error, cap);
        return n > 0 ? n : flash_put(@"refusé par le système", error, cap);
    }
}

void flash_login_open_settings(void) {
    [SMAppService openSystemSettingsLoginItems];
}

// ---- Ouvert par le Mac, ou par la personne ? ----

// macOS ne le dit pas dans les arguments, seulement dans l'événement
// d'ouverture, lisible au moment où l'app a fini de démarrer.
void flash_watch_launch(void) {
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        [NSNotificationCenter.defaultCenter addObserverForName:NSApplicationDidFinishLaunchingNotification object:nil queue:nil usingBlock:^(NSNotification *note) {
            (void)note;
            NSAppleEventDescriptor *event = NSAppleEventManager.sharedAppleEventManager.currentAppleEvent;
            BOOL by_login = [event paramDescriptorForKeyword:'prdt'].enumCodeValue == 'lgit';
            flash_push_event(EVENT_LAUNCHED, by_login ? 1 : 0, 0, NULL, 0);
        }];
    });
}

// ---- Une seule instance ----

// L'app rouverte depuis le Finder : le délégué de `ui` la reçoit, on passe
// après lui.
static void hook_reopen(void) {
    static BOOL hooked = NO;
    id delegate = NSApp.delegate;
    if (hooked || delegate == nil) return;
    hooked = YES;
    SEL selector = @selector(applicationShouldHandleReopen:hasVisibleWindows:);
    Class cls = [delegate class];
    Method method = class_getInstanceMethod(cls, selector);
    BOOL (*original)(id, SEL, NSApplication *, BOOL) = method != NULL ? (BOOL (*)(id, SEL, NSApplication *, BOOL))method_getImplementation(method) : NULL;
    IMP replaced = imp_implementationWithBlock(^BOOL(id self, NSApplication *app, BOOL visible) {
        flash_push_event(EVENT_SECOND, 0, 0, NULL, 0);
        return original != NULL ? original(self, selector, app, visible) : YES;
    });
    if (method != NULL) method_setImplementation(method, replaced);
    else class_addMethod(cls, selector, replaced, "B@:@B");
}

void flash_watch_reopen(void) {
    later_on_main(^{
        [NSApplication sharedApplication];
        if (NSApp.delegate != nil) hook_reopen();
        else {
            [NSNotificationCenter.defaultCenter addObserverForName:NSApplicationDidFinishLaunchingNotification object:nil queue:nil usingBlock:^(NSNotification *note) {
                (void)note;
                hook_reopen();
            }];
        }
    });
}

@interface FlashSignals : NSObject
@end
@implementation FlashSignals
- (void)second:(NSNotification *)note {
    (void)note;
    flash_push_event(EVENT_SECOND, 0, 0, NULL, 0);
}
- (void)appearance:(NSNotification *)note {
    (void)note;
    NSString *style = [NSUserDefaults.standardUserDefaults stringForKey:@"AppleInterfaceStyle"];
    flash_push_event(EVENT_APPEARANCE, [style isEqualToString:@"Dark"] ? 1 : 0, 0, NULL, 0);
}
@end

static FlashSignals *signals(void) {
    static FlashSignals *one;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ one = [[FlashSignals alloc] init]; });
    return one;
}

static int g_lock_fd = -1;

// 1 si cette copie est la seule ; sinon prévient la première et rend 0.
uint32_t flash_instance_claim(const uint8_t *path, size_t path_len, const uint8_t *name, size_t name_len) {
    @autoreleasepool {
        NSString *file = flash_string(path, path_len);
        NSString *signal = flash_string(name, name_len);
        int fd = open(file.fileSystemRepresentation, O_CREAT | O_RDWR | O_CLOEXEC, 0600);
        // Verrou impossible à poser : mieux vaut démarrer que ne rien faire.
        if (fd < 0) return 1;
        if (flock(fd, LOCK_EX | LOCK_NB) != 0) {
            close(fd);
            [NSDistributedNotificationCenter.defaultCenter postNotificationName:signal object:nil userInfo:nil deliverImmediately:YES];
            return 0;
        }
        g_lock_fd = fd;
        [NSDistributedNotificationCenter.defaultCenter addObserver:signals() selector:@selector(second:) name:signal object:nil suspensionBehavior:NSNotificationSuspensionBehaviorDeliverImmediately];
        return 1;
    }
}

void flash_instance_release(void) {
    if (g_lock_fd >= 0) close(g_lock_fd);
    g_lock_fd = -1;
}

// ---- Apparence et Dock ----

uint32_t flash_system_dark(void) {
    @autoreleasepool {
        return [[NSUserDefaults.standardUserDefaults stringForKey:@"AppleInterfaceStyle"] isEqualToString:@"Dark"] ? 1u : 0u;
    }
}

// « Réduire les animations », dans Accessibilité.
uint32_t flash_reduced_motion(void) {
    @autoreleasepool {
        return NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion ? 1u : 0u;
    }
}

void flash_watch_appearance(void) {
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        [NSWorkspace.sharedWorkspace.notificationCenter addObserver:signals() selector:@selector(appearance:) name:NSWorkspaceAccessibilityDisplayOptionsDidChangeNotification object:nil];
        [NSDistributedNotificationCenter.defaultCenter addObserver:signals() selector:@selector(appearance:) name:@"AppleInterfaceThemeChangedNotification" object:nil];
    });
}

void flash_set_dock_visible(uint32_t visible) {
    later_on_main(^{
        [[NSApplication sharedApplication] setActivationPolicy:visible != 0 ? NSApplicationActivationPolicyRegular : NSApplicationActivationPolicyAccessory];
    });
}

void flash_hide_app(void) {
    later_on_main(^{ [[NSApplication sharedApplication] hide:nil]; });
}

void flash_activate_app(void) {
    later_on_main(^{ [[NSApplication sharedApplication] activateIgnoringOtherApps:YES]; });
}
