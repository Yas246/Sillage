// Pont macOS de ZeDriver : temps, accord, fenêtres, clavier, souris, apps,
// presse-papier et sons. Les décisions sont prises en Blood.
#import <AppKit/AppKit.h>
#import <ApplicationServices/ApplicationServices.h>
#import <AVFoundation/AVFoundation.h>
#include <libproc.h>
#include <mach-o/dyld.h>
#include <pthread.h>
#include <stdatomic.h>
#include <sys/sysctl.h>
#include <time.h>
#include <unistd.h>
#import "flash_common.h"

// ---- Temps ----

int64_t flash_now_secs(void) { return (int64_t)time(NULL); }

uint64_t flash_monotonic_ms(void) { return clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / 1000000u; }

void flash_sleep_ms(uint64_t ms) {
    struct timespec left = { .tv_sec = (time_t)(ms / 1000u), .tv_nsec = (long)(ms % 1000u) * 1000000L };
    while (nanosleep(&left, &left) != 0) {
    }
}

void flash_local_time(int64_t secs, int32_t *out, size_t n) {
    time_t t = (time_t)secs;
    struct tm tm = { 0 };
    localtime_r(&t, &tm);
    int32_t all[6] = { tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec };
    for (size_t i = 0; i < n && i < 6; i++) out[i] = all[i];
}

// ---- Accord, fenêtres, système ----

uint32_t flash_can_type(void) { return AXIsProcessTrusted() ? 1u : 0u; }

void flash_ask_to_type(void) {
    @autoreleasepool {
        NSDictionary *options = @{ (__bridge NSString *)kAXTrustedCheckOptionPrompt : @YES };
        AXIsProcessTrustedWithOptions((__bridge CFDictionaryRef)options);
    }
}

uint32_t flash_in_front(void) {
    @autoreleasepool {
        return [NSRunningApplication currentApplication].isActive ? 1u : 0u;
    }
}

uint32_t flash_mouse_down(void) {
    return CGEventSourceButtonState(kCGEventSourceStateCombinedSessionState, kCGMouseButtonLeft) ? 1u : 0u;
}

// Le nom affiché change avec la langue, pas le chemin.
static bool is_settings(pid_t pid) {
    char buf[PROC_PIDPATHINFO_MAXSIZE];
    int n = proc_pidpath(pid, buf, sizeof buf);
    static const char end[] = "/System Settings";
    size_t len = sizeof end - 1;
    return n >= (int)len && memcmp(buf + n - len, end, len) == 0;
}

// La fenêtre Réglages Système : 0 fermée, 1 derrière, 2 devant (cadre rendu).
uint32_t flash_settings_window(double *out, size_t n) {
    uint32_t found = 0;
    @autoreleasepool {
        CFArrayRef list = CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID);
        if (list == NULL) return 0;
        bool front = true;
        for (CFIndex i = 0; i < CFArrayGetCount(list); i++) {
            NSDictionary *w = (__bridge NSDictionary *)CFArrayGetValueAtIndex(list, i);
            NSNumber *layer = w[(__bridge NSString *)kCGWindowLayer];
            if (layer == nil || layer.intValue != 0) continue;
            NSDictionary *bounds = w[(__bridge NSString *)kCGWindowBounds];
            CGRect r = CGRectZero;
            if (bounds == nil || !CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)bounds, &r) || r.size.width < 300 || r.size.height < 200) continue;
            NSNumber *pid = w[(__bridge NSString *)kCGWindowOwnerPID];
            if (pid != nil && is_settings(pid.intValue)) {
                found = front ? 2 : 1;
                if (front && n >= 4) {
                    out[0] = r.origin.x;
                    out[1] = r.origin.y;
                    out[2] = r.size.width;
                    out[3] = r.size.height;
                }
                break;
            }
            front = false;
        }
        CFRelease(list);
    }
    return found;
}

uint32_t flash_os_version(uint32_t *out, size_t n) {
    char buf[32] = { 0 };
    size_t len = sizeof buf - 1;
    if (n < 2 || sysctlbyname("kern.osproductversion", buf, &len, NULL, 0) != 0) return 0;
    char *dot = NULL;
    out[0] = (uint32_t)strtoul(buf, &dot, 10);
    out[1] = dot != NULL && *dot == '.' ? (uint32_t)strtoul(dot + 1, NULL, 10) : 0;
    return 1;
}

uint64_t flash_executable(uint8_t *out, size_t cap) {
    char buf[4096];
    uint32_t size = sizeof buf;
    if (_NSGetExecutablePath(buf, &size) != 0) return 0;
    size_t len = strnlen(buf, sizeof buf);
    if (len > cap) return 0;
    memcpy(out, buf, len);
    return len;
}

uint64_t flash_bundle_id(uint8_t *out, size_t cap) {
    @autoreleasepool {
        return flash_put([NSBundle mainBundle].bundleIdentifier, out, cap);
    }
}

// ---- Clavier et souris ----

uint32_t flash_post_key(uint32_t key, uint32_t down, uint64_t flags, const uint16_t *text, size_t len) {
    CGEventRef event = CGEventCreateKeyboardEvent(NULL, (CGKeyCode)key, down != 0);
    if (event == NULL) return 0;
    CGEventSetFlags(event, (CGEventFlags)flags);
    if (len > 0) CGEventKeyboardSetUnicodeString(event, len, text);
    CGEventPost(kCGHIDEventTap, event);
    CFRelease(event);
    return 1;
}

// Droit dans une app, sans passer par les raccourcis globaux : Échap, tenu par
// ZeDriver pour « stop », l'arrêterait lui-même.
uint32_t flash_post_key_in(int32_t pid, uint32_t key, uint32_t down, uint64_t flags) {
    CGEventRef event = CGEventCreateKeyboardEvent(NULL, (CGKeyCode)key, down != 0);
    if (event == NULL) return 0;
    CGEventSetFlags(event, (CGEventFlags)flags);
    CGEventPostToPid(pid, event);
    CFRelease(event);
    return 1;
}

uint32_t flash_click_at(double x, double y) {
    // Aller, bouton gauche enfoncé, relâché.
    const CGEventType kinds[3] = { kCGEventMouseMoved, kCGEventLeftMouseDown, kCGEventLeftMouseUp };
    for (int i = 0; i < 3; i++) {
        CGEventRef e = CGEventCreateMouseEvent(NULL, kinds[i], CGPointMake(x, y), kCGMouseButtonLeft);
        if (e == NULL) return 0;
        CGEventSetFlags(e, 0);
        CGEventPost(kCGHIDEventTap, e);
        CFRelease(e);
        usleep(15000);
    }
    return 1;
}

// Où est la souris de la personne, depuis le coin de l'écran principal.
uint32_t flash_mouse_at(double *out, size_t n) {
    CGEventRef e = n >= 2 ? CGEventCreate(NULL) : NULL;
    if (e == NULL) return 0;
    CGPoint at = CGEventGetLocation(e);
    CFRelease(e);
    out[0] = at.x;
    out[1] = at.y;
    return 1;
}

static bool mouse_event(CGEventType kind, double x, double y, int64_t clicks) {
    CGEventRef e = CGEventCreateMouseEvent(NULL, kind, CGPointMake(x, y), kCGMouseButtonLeft);
    if (e == NULL) return false;
    CGEventSetFlags(e, 0);
    if (clicks > 0) CGEventSetIntegerValueField(e, kCGMouseEventClickState, clicks);
    CGEventPost(kCGHIDEventTap, e);
    CFRelease(e);
    usleep(15000);
    return true;
}

uint32_t flash_double_click_at(double x, double y) {
    if (!mouse_event(kCGEventMouseMoved, x, y, 0)) return 0;
    // Un bouton enfoncé est toujours relâché.
    for (int64_t i = 1; i <= 2; i++) {
        bool down = mouse_event(kCGEventLeftMouseDown, x, y, i);
        bool up = mouse_event(kCGEventLeftMouseUp, x, y, i);
        if (!down || !up) return 0;
    }
    return 1;
}

uint32_t flash_drag(double x, double y, double to_x, double to_y) {
    if (!mouse_event(kCGEventMouseMoved, x, y, 0) || !mouse_event(kCGEventLeftMouseDown, x, y, 1)) return 0;
    // Bien des apps ne commencent à glisser qu'après un temps et un petit trajet.
    usleep(120000);
    const int steps = 16;
    for (int i = 1; i <= steps; i++) {
        double t = (double)i / steps;
        mouse_event(kCGEventLeftMouseDragged, x + (to_x - x) * t, y + (to_y - y) * t, 1);
    }
    usleep(120000);
    return mouse_event(kCGEventLeftMouseUp, to_x, to_y, 1) ? 1u : 0u;
}

// `lines` négatif : vers le bas de la page.
uint32_t flash_scroll(double x, double y, int32_t lines) {
    CGEventRef e = CGEventCreateScrollWheelEvent(NULL, kCGScrollEventUnitLine, 1, lines);
    if (e == NULL) return 0;
    CGEventSetLocation(e, CGPointMake(x, y));
    CGEventSetFlags(e, 0);
    CGEventPost(kCGHIDEventTap, e);
    CFRelease(e);
    return 1;
}

static int32_t find_key(uint32_t letter) {
    for (int key = 0; key < 50; key++) {
        UniChar out[4] = { 0 };
        UniCharCount len = 0;
        CGEventRef e = CGEventCreateKeyboardEvent(NULL, (CGKeyCode)key, true);
        if (e == NULL) continue;
        CGEventSetFlags(e, 0);
        CGEventKeyboardGetUnicodeString(e, 4, &len, out);
        CFRelease(e);
        if (len == 1 && out[0] == letter) return key;
    }
    return -1;
}

int32_t flash_key_for(uint32_t letter) {
    __block int32_t key = -1;
    if (!flash_on_main(^{ key = find_key(letter); })) return -1;
    return key;
}

// ---- Apps ----

int32_t flash_front_app(uint8_t *path, size_t cap, uint64_t *len, size_t len_n) {
    @autoreleasepool {
        NSRunningApplication *app = NSWorkspace.sharedWorkspace.frontmostApplication;
        if (app == nil) return 0;
        uint64_t n = flash_put(app.bundleURL.path, path, cap);
        if (len_n > 0) len[0] = n;
        return app.processIdentifier;
    }
}

uint32_t flash_quit_app(const uint8_t *path, size_t len) {
    @autoreleasepool {
        NSString *wanted = flash_string(path, len);
        for (NSRunningApplication *one in NSWorkspace.sharedWorkspace.runningApplications) {
            NSString *its = one.bundleURL.path;
            if (its != nil && [its isEqualToString:wanted] && [one terminate]) return 1;
        }
    }
    return 0;
}

// La corbeille, jamais une suppression : la personne peut la reprendre.
uint32_t flash_trash(const uint8_t *path, size_t len) {
    @autoreleasepool {
        NSURL *app = [NSURL fileURLWithPath:flash_string(path, len)];
        return [NSFileManager.defaultManager trashItemAtURL:app resultingItemURL:nil error:nil] ? 1 : 0;
    }
}

// Sur Mac, ces trois-là se font en Blood (`open`, `osascript`) ; elles
// n'existent ici que pour Windows (`win/flash_win_apps.c`).
uint64_t flash_apps_list(uint8_t *out, size_t cap) { (void)out; (void)cap; return 0; }
uint32_t flash_open_target(const uint8_t *target, size_t len) { (void)target; (void)len; return 0; }
uint32_t flash_open_path(const uint8_t *path, size_t len, uint32_t reveal) { (void)path; (void)len; (void)reveal; return 0; }

// ---- Presse-papier ----

static NSPasteboard *board_named(const uint8_t *name, size_t len) {
    return len == 0 ? NSPasteboard.generalPasteboard : [NSPasteboard pasteboardWithName:flash_string(name, len)];
}

uint32_t flash_pasteboard_write(const uint8_t *name, size_t name_len, const uint8_t *text, size_t len) {
    @autoreleasepool {
        NSPasteboard *board = board_named(name, name_len);
        [board clearContents];
        return [board setString:flash_string(text, len) forType:NSPasteboardTypeString] ? 1u : 0u;
    }
}

// Rend la taille du texte, -1 s'il n'y en a pas ; écrit ce qui tient.
int64_t flash_pasteboard_read(const uint8_t *name, size_t name_len, uint8_t *out, size_t cap) {
    @autoreleasepool {
        NSString *text = [board_named(name, name_len) stringForType:NSPasteboardTypeString];
        if (text == nil) return -1;
        if (cap == 0) return (int64_t)[text lengthOfBytesUsingEncoding:NSUTF8StringEncoding];
        return (int64_t)flash_put(text, out, cap);
    }
}

// Seulement pour un presse-papier à nous : le général ne se rend pas.
void flash_pasteboard_release(const uint8_t *name, size_t len) {
    @autoreleasepool {
        if (len > 0) [board_named(name, len) releaseGlobally];
    }
}

// ---- Sons ----

// Bit 8 : activés ; bits 0..7 : volume (70 au départ).
static _Atomic uint32_t g_sound = 256u | 70u;

void flash_sound_set(uint32_t enabled, uint32_t volume) {
    atomic_store(&g_sound, (enabled ? 256u : 0u) | (volume > 100u ? 100u : volume));
}

uint32_t flash_sound_get(void) { return atomic_load(&g_sound); }

// Les lecteurs vivent jusqu'à la fin de leur son.
static NSMutableArray<AVAudioPlayer *> *g_players;
static pthread_mutex_t g_players_lock = PTHREAD_MUTEX_INITIALIZER;

uint32_t flash_play_wav(const uint8_t *wav, size_t len) {
    @autoreleasepool {
        NSData *data = [NSData dataWithBytes:wav length:len];
        NSError *error = nil;
        AVAudioPlayer *player = [[AVAudioPlayer alloc] initWithData:data error:&error];
        if (player == nil) return 0;
        pthread_mutex_lock(&g_players_lock);
        if (g_players == nil) g_players = [NSMutableArray array];
        for (NSInteger i = (NSInteger)g_players.count - 1; i >= 0; i--) {
            if (!g_players[(NSUInteger)i].playing) [g_players removeObjectAtIndex:(NSUInteger)i];
        }
        BOOL ok = [player play];
        if (ok) [g_players addObject:player];
        pthread_mutex_unlock(&g_players_lock);
        return ok ? 1u : 0u;
    }
}
