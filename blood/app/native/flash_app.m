// Ce que `ui` ne sait pas faire sur Mac, et rien d'autre : quitter pour de bon
// (Cmd+Q), le fondu des bandes, les trois boutons de la barre de titre, le
// fichier lâché sur la fenêtre, l'app tirée vers la liste Accessibilité, les
// deux boîtes de fichier et la géométrie de l'écran.
//
// Ce qui arrive de là est rangé dans une file, avec un tube pour réveiller la
// boucle : on ne rappelle jamais Blood depuis AppKit.

#import <AppKit/AppKit.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#import <objc/runtime.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

enum { kQuit = 1, kHoverOn = 2, kHoverOff = 3, kDrop = 4, kPicked = 5, kSaved = 6 };

static int g_pipe[2] = {-1, -1};
static NSMutableArray<NSArray *> *g_queue;
static NSLock *g_lock;

static void ensure(void) {
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        g_queue = [NSMutableArray new];
        g_lock = [NSLock new];
        if (pipe(g_pipe) == 0) {
            for (int i = 0; i < 2; i++) {
                fcntl(g_pipe[i], F_SETFL, fcntl(g_pipe[i], F_GETFL) | O_NONBLOCK);
                fcntl(g_pipe[i], F_SETFD, FD_CLOEXEC);
            }
        }
    });
}

int32_t flash_app_fd(void) {
    ensure();
    return g_pipe[0];
}

void flash_app_wake(void) {
    ensure();
    char one = 1;
    // Tube plein : la boucle a déjà de quoi se réveiller.
    ssize_t n = write(g_pipe[1], &one, 1);
    (void)n;
}

void flash_app_drain(void) {
    ensure();
    char buf[64];
    while (read(g_pipe[0], buf, sizeof buf) > 0) {}
}

// Pour Windows seulement (`flash_app_win.c`) : ici, le tube suffit, et c'est
// `/bin/sh` qui veille sur le modèle.
uint32_t flash_app_awake(void) { return 0; }
void flash_app_gone_within(uint32_t ms) { (void)ms; }
uint32_t flash_app_watch(void) { return 0; }

static void push(uint32_t kind, NSString *text) {
    ensure();
    [g_lock lock];
    [g_queue addObject:@[@(kind), text ?: @""]];
    [g_lock unlock];
    flash_app_wake();
}

uint32_t flash_app_next(uint8_t *text, size_t cap, uint32_t *len, size_t len_n) {
    ensure();
    [g_lock lock];
    NSArray *head = g_queue.firstObject;
    if (head) [g_queue removeObjectAtIndex:0];
    [g_lock unlock];
    if (!head || len_n < 1) return 0;
    NSData *d = [(NSString *)head[1] dataUsingEncoding:NSUTF8StringEncoding];
    size_t n = d.length < cap ? d.length : cap;
    memcpy(text, d.bytes, n);
    len[0] = (uint32_t)n;
    return [(NSNumber *)head[0] unsignedIntValue];
}

void flash_app_setenv(const char *name, const char *value) {
    setenv(name, value, 1);
}

static NSString *string(const uint8_t *p, size_t n) {
    return [[NSString alloc] initWithBytes:p length:n encoding:NSUTF8StringEncoding] ?: @"";
}

static NSWindow *window_titled(NSString *title) {
    if (!NSApp) return nil;
    // Une fenêtre fermée reste un moment dans la liste, sous le même titre que
    // sa remplaçante : celle à l'écran d'abord, sinon la plus récente.
    NSWindow *found = nil;
    for (NSWindow *w in NSApp.windows) {
        if (![w.title isEqualToString:title] || !w.contentView) continue;
        if (!found || w.isVisible || !found.isVisible) found = w;
    }
    return found;
}

// ---- Quitter ----

// `ui` traite Cmd+Q comme la fermeture de chaque fenêtre : la nôtre reste près
// de l'horloge quand on la ferme, il faut donc distinguer les deux.
static void quit_action(id self, SEL _cmd, id sender) { push(kQuit, @""); }
static void quit_event(id self, SEL _cmd, id event, id reply) { push(kQuit, @""); }
static NSApplicationTerminateReply should_terminate(id self, SEL _cmd, id sender) {
    push(kQuit, @"");
    return NSTerminateCancel;
}

void flash_app_hook_quit(void) {
    Class c = NSClassFromString(@"UiAppDelegate");
    if (!c) return;
    class_replaceMethod(c, sel_registerName("cmdQuit:"), (IMP)quit_action, "v@:@");
    class_replaceMethod(c, sel_registerName("handleQuitAppleEvent:withReplyEvent:"), (IMP)quit_event, "v@:@@");
    class_replaceMethod(c, sel_registerName("applicationShouldTerminate:"), (IMP)should_terminate, "Q@:@");
}

// ---- Fondu des bandes (140 ms, comme dans l'app Rust) ----

static IMP g_front;

static void fade_to(NSWindow *w, CGFloat alpha) {
    [NSAnimationContext runAnimationGroup:^(NSAnimationContext *c) {
        c.duration = 0.14;
        w.animator.alphaValue = alpha;
    } completionHandler:nil];
}

static void order_front(NSPanel *self, SEL _cmd) {
    BOOL appears = [self.title hasPrefix:@"flash-"] && !self.isVisible;
    if (appears) self.alphaValue = 0;
    ((void (*)(id, SEL))g_front)(self, _cmd);
    if (appears) fade_to(self, 1);
}

void flash_app_hook_fade(void) {
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        Class c = NSClassFromString(@"UiPanel");
        if (!c) return;
        SEL sel = @selector(orderFrontRegardless);
        Method m = class_getInstanceMethod(c, sel);
        g_front = method_getImplementation(m);
        class_replaceMethod(c, sel, (IMP)order_front, method_getTypeEncoding(m));
    });
}

void flash_app_fade(const uint8_t *title, size_t title_n, uint32_t visible) {
    NSWindow *w = window_titled(string(title, title_n));
    if (w) fade_to(w, visible ? 1 : 0);
}

// Une capture hors écran lit la fenêtre à pleine opacité.
void flash_app_alpha(const uint8_t *title, size_t title_n, uint32_t percent) {
    NSWindow *w = window_titled(string(title, title_n));
    if (w) w.alphaValue = (CGFloat)percent / 100.0;
}

// Une ligne par fenêtre visible ou non : titre, cadre, souris, niveau, clé.
uint32_t flash_app_describe(const uint8_t *title, size_t title_n, double *out, size_t out_n) {
    NSWindow *w = window_titled(string(title, title_n));
    if (!w || out_n < 9) return 0;
    NSRect f = w.frame;
    out[0] = f.origin.x;
    out[1] = f.origin.y;
    out[2] = f.size.width;
    out[3] = f.size.height;
    out[4] = w.isVisible;
    out[5] = w.ignoresMouseEvents;
    out[6] = w.isKeyWindow;
    out[7] = (double)w.level;
    out[8] = w.alphaValue;
    return 1;
}

// ---- Barre de titre ----

static CGFloat g_lights_x = 18, g_lights_y = 16;

static void place_lights(NSWindow *w) {
    NSButton *close = [w standardWindowButton:NSWindowCloseButton];
    NSButton *mini = [w standardWindowButton:NSWindowMiniaturizeButton];
    NSButton *zoom = [w standardWindowButton:NSWindowZoomButton];
    NSView *bar = close.superview;
    if (!close || !mini || !zoom || !bar || (w.styleMask & NSWindowStyleMaskFullScreen)) return;
    CGFloat step = mini.frame.origin.x - close.frame.origin.x;
    CGFloat h = close.frame.size.height;
    CGFloat y = bar.frame.size.height - g_lights_y - h;
    if (y < 0) y = 0;
    NSArray<NSButton *> *all = @[close, mini, zoom];
    for (NSUInteger i = 0; i < all.count; i++) {
        [all[i] setFrameOrigin:NSMakePoint(g_lights_x + (CGFloat)i * step, y)];
    }
}

void flash_app_lights(const uint8_t *title, size_t title_n) {
    NSWindow *w = window_titled(string(title, title_n));
    if (!w) return;
    place_lights(w);
    // AppKit les replace à sa façon à chaque changement de taille.
    NSArray *names = @[NSWindowDidResizeNotification, NSWindowDidBecomeKeyNotification,
                       NSWindowDidResignKeyNotification, NSWindowDidExitFullScreenNotification];
    for (NSNotificationName name in names) {
        __weak NSWindow *weak = w;
        [NSNotificationCenter.defaultCenter addObserverForName:name object:w queue:nil usingBlock:^(NSNotification *n) {
            NSWindow *it = weak;
            if (it) place_lights(it);
        }];
    }
}

void flash_app_appearance(const uint8_t *title, size_t title_n, uint32_t dark) {
    NSWindow *w = window_titled(string(title, title_n));
    if (w) w.appearance = [NSAppearance appearanceNamed:dark ? NSAppearanceNameDarkAqua : NSAppearanceNameAqua];
}

// ---- Fichier lâché sur la fenêtre ----

static NSSet<NSString *> *g_extensions;

static NSString *dropped_path(id<NSDraggingInfo> info) {
    NSArray<NSURL *> *urls = [info.draggingPasteboard readObjectsForClasses:@[NSURL.class]
        options:@{NSPasteboardURLReadingFileURLsOnlyKey: @YES}];
    for (NSURL *u in urls) {
        if ([g_extensions containsObject:u.pathExtension.lowercaseString]) return u.path;
    }
    return nil;
}

static NSDragOperation drag_entered(id self, SEL _cmd, id<NSDraggingInfo> info) {
    if (!dropped_path(info)) return NSDragOperationNone;
    push(kHoverOn, @"");
    return NSDragOperationCopy;
}
static NSDragOperation drag_updated(id self, SEL _cmd, id<NSDraggingInfo> info) {
    return dropped_path(info) ? NSDragOperationCopy : NSDragOperationNone;
}
static void drag_exited(id self, SEL _cmd, id<NSDraggingInfo> info) { push(kHoverOff, @""); }
static BOOL drag_prepare(id self, SEL _cmd, id<NSDraggingInfo> info) { return YES; }
static BOOL drag_perform(id self, SEL _cmd, id<NSDraggingInfo> info) {
    NSString *path = dropped_path(info);
    push(kHoverOff, @"");
    if (!path) return NO;
    push(kDrop, path);
    return YES;
}

void flash_app_drop(const uint8_t *title, size_t title_n, const uint8_t *exts, size_t exts_n) {
    g_extensions = [NSSet setWithArray:[string(exts, exts_n) componentsSeparatedByString:@","]];
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        // Une NSWindow passe ces messages à son délégué : celui de `ui`.
        Class c = NSClassFromString(@"UiWinDelegate");
        if (!c) return;
        class_addMethod(c, @selector(draggingEntered:), (IMP)drag_entered, "Q@:@");
        class_addMethod(c, @selector(draggingUpdated:), (IMP)drag_updated, "Q@:@");
        class_addMethod(c, @selector(draggingExited:), (IMP)drag_exited, "v@:@");
        class_addMethod(c, @selector(prepareForDragOperation:), (IMP)drag_prepare, "B@:@");
        class_addMethod(c, @selector(performDragOperation:), (IMP)drag_perform, "B@:@");
    });
    NSWindow *w = window_titled(string(title, title_n));
    if (!w) return;
    // Le délégué est reposé : AppKit ne lit ses méthodes qu'à ce moment.
    id delegate = w.delegate;
    w.delegate = nil;
    w.delegate = delegate;
    [w registerForDraggedTypes:@[NSPasteboardTypeFileURL]];
}

// ---- L'app tirée vers la liste Accessibilité ----

@interface FlashDragSource : NSObject <NSDraggingSource>
@end

@implementation FlashDragSource
- (NSDragOperation)draggingSession:(NSDraggingSession *)session
    sourceOperationMaskForDraggingContext:(NSDraggingContext)context {
    return NSDragOperationCopy | NSDragOperationLink | NSDragOperationGeneric;
}
- (BOOL)ignoreModifierKeysForDraggingSession:(NSDraggingSession *)session { return YES; }
@end

// 1 : le glisser est lancé. 0 : pas de fenêtre, ou le bouton n'est plus enfoncé.
uint32_t flash_app_drag(const uint8_t *title, size_t title_n, const uint8_t *path, size_t path_n) {
    static FlashDragSource *source;
    if (!source) source = [FlashDragSource new];
    NSWindow *w = window_titled(string(title, title_n));
    NSString *file = string(path, path_n);
    if (!w || file.length == 0) return 0;
    NSEvent *e = NSApp.currentEvent;
    if (!e || (e.type != NSEventTypeLeftMouseDown && e.type != NSEventTypeLeftMouseDragged)) {
        if ((NSEvent.pressedMouseButtons & 1) == 0) return 0;
        e = [NSEvent mouseEventWithType:NSEventTypeLeftMouseDragged
                               location:w.mouseLocationOutsideOfEventStream
                          modifierFlags:0
                              timestamp:NSProcessInfo.processInfo.systemUptime
                           windowNumber:w.windowNumber
                                context:nil
                            eventNumber:0
                             clickCount:1
                               pressure:1];
    }
    NSDraggingItem *item = [[NSDraggingItem alloc] initWithPasteboardWriter:[NSURL fileURLWithPath:file]];
    NSPoint at = [w.contentView convertPoint:e.locationInWindow fromView:nil];
    [item setDraggingFrame:NSMakeRect(at.x - 24, at.y - 24, 48, 48)
                  contents:[NSWorkspace.sharedWorkspace iconForFile:file]];
    [w.contentView beginDraggingSessionWithItems:@[item] event:e source:source];
    return 1;
}

// ---- Boîtes de fichier ----

static NSArray<UTType *> *types(NSString *exts) {
    NSMutableArray<UTType *> *out = [NSMutableArray new];
    for (NSString *ext in [exts componentsSeparatedByString:@","]) {
        UTType *t = [UTType typeWithFilenameExtension:ext];
        if (t) [out addObject:t];
    }
    return out;
}

static void present(NSSavePanel *panel, NSString *window, uint32_t kind) {
    void (^done)(NSModalResponse) = ^(NSModalResponse r) {
        if (r == NSModalResponseOK && panel.URL.path) push(kind, panel.URL.path);
    };
    NSWindow *w = window_titled(window);
    if (w) [panel beginSheetModalForWindow:w completionHandler:done];
    else [panel beginWithCompletionHandler:done];
}

void flash_app_pick(const uint8_t *window, size_t window_n, const uint8_t *exts, size_t exts_n) {
    NSOpenPanel *panel = [NSOpenPanel openPanel];
    panel.message = @"Transcrire un fichier";
    panel.allowedContentTypes = types(string(exts, exts_n));
    panel.allowsMultipleSelection = NO;
    panel.canChooseDirectories = NO;
    present(panel, string(window, window_n), kPicked);
}

void flash_app_save(const uint8_t *window, size_t window_n, const uint8_t *name, size_t name_n) {
    NSSavePanel *panel = [NSSavePanel savePanel];
    panel.message = @"Exporter les enregistrements";
    panel.allowedContentTypes = types(@"zip");
    panel.nameFieldStringValue = string(name, name_n);
    present(panel, string(window, window_n), kSaved);
}

// ---- Écran ----

// Hauteur de l'écran principal, puis le cadre de celui où est la souris
// (points, origine en bas à gauche).
void flash_app_screen(double *out, size_t out_n) {
    if (out_n < 5) return;
    NSArray<NSScreen *> *all = NSScreen.screens;
    for (size_t i = 0; i < out_n; i++) out[i] = 0;
    if (all.count == 0) return;
    NSScreen *here = all[0];
    NSPoint mouse = NSEvent.mouseLocation;
    for (NSScreen *s in all) {
        if (NSPointInRect(mouse, s.frame)) here = s;
    }
    out[0] = all[0].frame.size.height;
    out[1] = here.frame.origin.x;
    out[2] = here.frame.origin.y;
    out[3] = here.frame.size.width;
    out[4] = here.frame.size.height;
}

// Essais : déclenche l'article de menu qui porte Cmd+lettre, dans l'app seule.
static BOOL flash_app_press(NSMenu *menu, NSString *key) {
    for (NSInteger i = 0; i < menu.numberOfItems; i++) {
        NSMenuItem *item = [menu itemAtIndex:i];
        if (item.submenu && flash_app_press(item.submenu, key)) return YES;
        if (!item.submenu && [item.keyEquivalent isEqualToString:key] &&
            (item.keyEquivalentModifierMask & NSEventModifierFlagCommand)) {
            [menu performActionForItemAtIndex:i];
            return YES;
        }
    }
    return NO;
}

void flash_app_menu(const uint8_t *key, size_t n) {
    @autoreleasepool {
        NSString *k = [[NSString alloc] initWithBytes:key length:n encoding:NSUTF8StringEncoding];
        if (k) flash_app_press(NSApp.mainMenu, k);
    }
}

// `ui` n'applique pas toujours la place d'une fenêtre qu'il vient d'ouvrir
// (elle reste au centre) : on la repose tant qu'elle n'y est pas.
void flash_app_place(const uint8_t *title, size_t title_n, double x, double y) {
    @autoreleasepool {
        NSWindow *w = window_titled(string(title, title_n));
        if (!w) return;
        NSPoint at = w.frame.origin;
        if (fabs(at.x - x) > 0.5 || fabs(at.y - y) > 0.5) [w setFrameOrigin:NSMakePoint(x, y)];
    }
}
