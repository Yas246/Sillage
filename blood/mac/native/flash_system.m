// Ce que macOS règle lui-même : luminosité, apparence, Wi-Fi, Bluetooth, son,
// lecture, fenêtres. Lire et poser une valeur, rien de plus : où aller, attendre
// et vérifier est en Blood (`system.blood`).
#import <AppKit/AppKit.h>
#import <ApplicationServices/ApplicationServices.h>
#import <AudioToolbox/AudioToolbox.h>
#import <CoreAudio/CoreAudio.h>
#import <CoreBluetooth/CoreBluetooth.h>
#import <CoreWLAN/CoreWLAN.h>
#import <IOKit/hidsystem/ev_keymap.h>
#include <dlfcn.h>
#include <math.h>
#include <unistd.h>
#import "flash_common.h"

// Les mêmes numéros que `Setting` en Blood.
enum { LIGHT = 0, DARK = 1, WIFI = 2, BLUETOOTH = 3, AIRPLANE = 4, SOUND = 5, SILENCE = 6 };
enum { ABSENT = -1, REFUSED = -2 };

static void *symbol(const char *library, const char *name) {
    void *lib = dlopen(library, RTLD_LAZY | RTLD_LOCAL);
    return lib != NULL ? dlsym(lib, name) : NULL;
}

// ---- Luminosité ----

// La même bibliothèque que les touches du clavier. Un écran branché d'une autre
// marque se règle sur l'écran lui-même.
#define DISPLAY_SERVICES "/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices"

static uint32_t screens(CGDirectDisplayID *out, uint32_t most) {
    bool (*can)(CGDirectDisplayID) = symbol(DISPLAY_SERVICES, "DisplayServicesCanChangeBrightness");
    CGDirectDisplayID all[16];
    uint32_t n = 0, kept = 0;
    if (can == NULL || CGGetOnlineDisplayList(16, all, &n) != kCGErrorSuccess) return 0;
    for (uint32_t i = 0; i < n && kept < most; i++) {
        if (can(all[i])) out[kept++] = all[i];
    }
    return kept;
}

static int32_t light(void) {
    int (*get)(CGDirectDisplayID, float *) = symbol(DISPLAY_SERVICES, "DisplayServicesGetBrightness");
    CGDirectDisplayID one[1];
    float now = 0.0f;
    if (get == NULL || screens(one, 1) == 0 || get(one[0], &now) != 0) return ABSENT;
    return (int32_t)lroundf(now * 100.0f);
}

static bool set_light(int32_t value) {
    int (*set)(CGDirectDisplayID, float) = symbol(DISPLAY_SERVICES, "DisplayServicesSetBrightness");
    CGDirectDisplayID all[16];
    uint32_t n = set != NULL ? screens(all, 16) : 0;
    bool ok = n > 0;
    for (uint32_t i = 0; i < n; i++) ok = set(all[i], (float)value / 100.0f) == 0 && ok;
    return ok;
}

// ---- Apparence ----

#define SKYLIGHT "/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight"

static int32_t dark(void) {
    bool (*get)(void) = symbol(SKYLIGHT, "SLSGetAppearanceThemeLegacy");
    return get == NULL ? ABSENT : get() ? 1 : 0;
}

static bool set_dark(int32_t value) {
    void (*set)(bool) = symbol(SKYLIGHT, "SLSSetAppearanceThemeLegacy");
    if (set == NULL) return false;
    set(value != 0);
    return true;
}

// ---- Wi-Fi, Bluetooth ----

static int32_t wifi(void) {
    CWInterface *one = CWWiFiClient.sharedWiFiClient.interface;
    return one == nil ? ABSENT : one.powerOn ? 1 : 0;
}

static bool set_wifi(int32_t value) {
    return [CWWiFiClient.sharedWiFiClient.interface setPower:value != 0 error:NULL];
}

#define IO_BLUETOOTH "/System/Library/Frameworks/IOBluetooth.framework/IOBluetooth"

// macOS arrête un programme qui touche au Bluetooth sans dire pourquoi dans sa
// fiche : un essai lancé du terminal n'en a pas.
static bool may_ask_bluetooth(void) {
    return [NSBundle.mainBundle objectForInfoDictionaryKey:@"NSBluetoothAlwaysUsageDescription"] != nil;
}

static int32_t bluetooth(void) {
    if (!may_ask_bluetooth()) return ABSENT;
    if (CBManager.authorization == CBManagerAuthorizationDenied || CBManager.authorization == CBManagerAuthorizationRestricted) return REFUSED;
    int (*there)(void) = symbol(IO_BLUETOOTH, "IOBluetoothPreferencesAvailable");
    int (*get)(void) = symbol(IO_BLUETOOTH, "IOBluetoothPreferenceGetControllerPowerState");
    if (there == NULL || get == NULL || !there()) return ABSENT;
    return get() != 0 ? 1 : 0;
}

static bool set_bluetooth(int32_t value) {
    if (bluetooth() < 0) return false;
    void (*set)(int) = symbol(IO_BLUETOOTH, "IOBluetoothPreferenceSetControllerPowerState");
    if (set == NULL) return false;
    set(value != 0 ? 1 : 0);
    return true;
}

// Un Mac n'a pas de mode avion : c'est le Wi-Fi et le Bluetooth coupés.
static int32_t airplane(void) {
    int32_t w = wifi(), b = bluetooth();
    if (w < 0 && b < 0) return ABSENT;
    return w == 1 || b == 1 ? 0 : 1;
}

static bool set_airplane(int32_t value) {
    bool did = false;
    if (wifi() >= 0) did = set_wifi(value == 0) || did;
    if (bluetooth() >= 0) did = set_bluetooth(value == 0) || did;
    return did;
}

// ---- Son ----

static AudioObjectID output(void) {
    AudioObjectPropertyAddress at = { kAudioHardwarePropertyDefaultOutputDevice, kAudioObjectPropertyScopeGlobal, kAudioObjectPropertyElementMain };
    AudioObjectID device = kAudioObjectUnknown;
    UInt32 size = sizeof device;
    return AudioObjectGetPropertyData(kAudioObjectSystemObject, &at, 0, NULL, &size, &device) == noErr ? device : kAudioObjectUnknown;
}

static const AudioObjectPropertyAddress kVolume = { kAudioHardwareServiceDeviceProperty_VirtualMainVolume, kAudioObjectPropertyScopeOutput, kAudioObjectPropertyElementMain };
static const AudioObjectPropertyAddress kMute = { kAudioDevicePropertyMute, kAudioObjectPropertyScopeOutput, kAudioObjectPropertyElementMain };

static int32_t sound(void) {
    AudioObjectID device = output();
    Float32 now = 0.0f;
    UInt32 size = sizeof now;
    if (device == kAudioObjectUnknown || AudioObjectGetPropertyData(device, &kVolume, 0, NULL, &size, &now) != noErr) return ABSENT;
    return (int32_t)lroundf(now * 100.0f);
}

static bool set_sound(int32_t value) {
    Float32 want = (Float32)value / 100.0f;
    return AudioObjectSetPropertyData(output(), &kVolume, 0, NULL, sizeof want, &want) == noErr;
}

static int32_t silence(void) {
    AudioObjectID device = output();
    UInt32 now = 0, size = sizeof now;
    if (device == kAudioObjectUnknown || AudioObjectGetPropertyData(device, &kMute, 0, NULL, &size, &now) != noErr) return ABSENT;
    return now != 0 ? 1 : 0;
}

static bool set_silence(int32_t value) {
    UInt32 want = value != 0 ? 1 : 0;
    return AudioObjectSetPropertyData(output(), &kMute, 0, NULL, sizeof want, &want) == noErr;
}

int32_t flash_system_get(uint32_t what) {
    @autoreleasepool {
        switch (what) {
            case LIGHT: return light();
            case DARK: return dark();
            case WIFI: return wifi();
            case BLUETOOTH: return bluetooth();
            case AIRPLANE: return airplane();
            case SOUND: return sound();
            case SILENCE: return silence();
            default: return ABSENT;
        }
    }
}

uint32_t flash_system_set(uint32_t what, int32_t value) {
    @autoreleasepool {
        bool ok = false;
        switch (what) {
            case LIGHT: ok = set_light(value); break;
            case DARK: ok = set_dark(value); break;
            case WIFI: ok = set_wifi(value); break;
            case BLUETOOTH: ok = set_bluetooth(value); break;
            case AIRPLANE: ok = set_airplane(value); break;
            case SOUND: ok = set_sound(value); break;
            case SILENCE: ok = set_silence(value); break;
            default: break;
        }
        return ok ? 1u : 0u;
    }
}

// ---- Lecture ----

// 1 : une autre app que la nôtre fait du son en ce moment ; 0 : aucune ; -1 : on
// ne peut pas le savoir. La touche lecture bascule : sans cela, « pause »
// relancerait une musique arrêtée.
int32_t flash_media_state(void) {
    AudioObjectPropertyAddress list = { kAudioHardwarePropertyProcessObjectList, kAudioObjectPropertyScopeGlobal, kAudioObjectPropertyElementMain };
    UInt32 size = 0;
    if (AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &list, 0, NULL, &size) != noErr) return -1;
    if (size == 0) return 0;
    AudioObjectID *all = malloc(size);
    if (all == NULL) return -1;
    int32_t playing = AudioObjectGetPropertyData(kAudioObjectSystemObject, &list, 0, NULL, &size, all) == noErr ? 0 : -1;
    for (UInt32 i = 0; playing == 0 && i < size / sizeof *all; i++) {
        AudioObjectPropertyAddress who = { kAudioProcessPropertyPID, kAudioObjectPropertyScopeGlobal, kAudioObjectPropertyElementMain };
        AudioObjectPropertyAddress runs = { kAudioProcessPropertyIsRunningOutput, kAudioObjectPropertyScopeGlobal, kAudioObjectPropertyElementMain };
        pid_t pid = 0;
        UInt32 on = 0, a = sizeof pid, b = sizeof on;
        if (AudioObjectGetPropertyData(all[i], &who, 0, NULL, &a, &pid) != noErr || pid == getpid()) continue;
        if (AudioObjectGetPropertyData(all[i], &runs, 0, NULL, &b, &on) == noErr && on != 0) playing = 1;
    }
    free(all);
    return playing;
}

// Les touches du clavier : 0 et 1 lecture ou pause, 2 suivant, 3 précédent.
uint32_t flash_media_do(uint32_t what) {
    @autoreleasepool {
        int key = what == 2 ? NX_KEYTYPE_NEXT : what == 3 ? NX_KEYTYPE_PREVIOUS : NX_KEYTYPE_PLAY;
        for (int down = 1; down >= 0; down--) {
            NSInteger state = down ? 0xA : 0xB;
            NSEvent *event = [NSEvent otherEventWithType:NSEventTypeSystemDefined
                                                location:NSZeroPoint
                                           modifierFlags:(NSEventModifierFlags)(state << 8)
                                               timestamp:0
                                            windowNumber:0
                                                 context:nil
                                                 subtype:8
                                                   data1:((NSInteger)key << 16) | (state << 8)
                                                   data2:-1];
            CGEventRef raw = event.CGEvent;
            if (raw == NULL) return 0;
            CGEventPost(kCGHIDEventTap, raw);
        }
    }
    return 1;
}

// ---- Fenêtres ----

static AXUIElementRef front_window(int32_t pid) {
    AXUIElementRef app = AXUIElementCreateApplication(pid);
    if (app == NULL) return NULL;
    AXUIElementSetMessagingTimeout(app, 1.0f);
    CFTypeRef found = NULL;
    if (AXUIElementCopyAttributeValue(app, kAXFocusedWindowAttribute, &found) != kAXErrorSuccess) {
        found = NULL;
        if (AXUIElementCopyAttributeValue(app, kAXMainWindowAttribute, &found) != kAXErrorSuccess) found = NULL;
    }
    CFRelease(app);
    return (AXUIElementRef)found;
}

static bool is_full(AXUIElementRef window) {
    CFTypeRef value = NULL;
    bool full = AXUIElementCopyAttributeValue(window, CFSTR("AXFullScreen"), &value) == kAXErrorSuccess && value == kCFBooleanTrue;
    if (value != NULL) CFRelease(value);
    return full;
}

static bool frame_of(AXUIElementRef window, CGRect *out) {
    CFTypeRef at = NULL, size = NULL;
    bool ok = AXUIElementCopyAttributeValue(window, kAXPositionAttribute, &at) == kAXErrorSuccess && AXValueGetValue(at, kAXValueTypeCGPoint, &out->origin)
        && AXUIElementCopyAttributeValue(window, kAXSizeAttribute, &size) == kAXErrorSuccess && AXValueGetValue(size, kAXValueTypeCGSize, &out->size);
    if (at != NULL) CFRelease(at);
    if (size != NULL) CFRelease(size);
    return ok;
}

static void place(AXUIElementRef window, CGRect to) {
    AXValueRef at = AXValueCreate(kAXValueTypeCGPoint, &to.origin);
    AXValueRef size = AXValueCreate(kAXValueTypeCGSize, &to.size);
    // La taille deux fois : trop grande pour l'endroit où elle est, macOS la rogne.
    AXUIElementSetAttributeValue(window, kAXSizeAttribute, size);
    AXUIElementSetAttributeValue(window, kAXPositionAttribute, at);
    AXUIElementSetAttributeValue(window, kAXSizeAttribute, size);
    CFRelease(at);
    CFRelease(size);
}

// La place libre de l'écran où est cette fenêtre, depuis le coin haut gauche.
static CGRect room_for(CGRect window) {
    __block CGRect best = CGRectZero;
    flash_on_main(^{
        CGFloat top = NSMaxY(NSScreen.screens.firstObject.frame), most = -1.0;
        for (NSScreen *one in NSScreen.screens) {
            NSRect whole = one.frame, free = one.visibleFrame;
            CGRect flipped = CGRectMake(whole.origin.x, top - NSMaxY(whole), whole.size.width, whole.size.height);
            CGRect shared = CGRectIntersection(flipped, window);
            CGFloat area = CGRectIsNull(shared) ? 0.0 : shared.size.width * shared.size.height;
            if (area <= most) continue;
            most = area;
            best = CGRectMake(free.origin.x, top - NSMaxY(free), free.size.width, free.size.height);
        }
    });
    return best;
}

static bool fills(CGRect window, CGRect room) {
    return room.size.width > 0 && window.size.width >= room.size.width * 0.95 && window.size.height >= room.size.height * 0.92;
}

// La taille d'avant, pour y revenir.
static int32_t g_grown_pid;
static CGRect g_grown_from;

// 0 normale, 1 agrandie, 2 plein écran, -1 aucune.
int32_t flash_window_state(int32_t pid) {
    @autoreleasepool {
        AXUIElementRef window = front_window(pid);
        if (window == NULL) return -1;
        CGRect now = CGRectZero;
        int32_t state = is_full(window) ? 2 : frame_of(window, &now) && fills(now, room_for(now)) ? 1 : 0;
        CFRelease(window);
        return state;
    }
}

// Vers 0 normale, 1 agrandie, 2 plein écran.
uint32_t flash_window_do(int32_t pid, uint32_t to) {
    @autoreleasepool {
        AXUIElementRef window = front_window(pid);
        if (window == NULL) return 0;
        bool ok = false, full = is_full(window);
        CGRect now = CGRectZero;
        if (to == 2 || full) {
            ok = AXUIElementSetAttributeValue(window, CFSTR("AXFullScreen"), to == 2 ? kCFBooleanTrue : kCFBooleanFalse) == kAXErrorSuccess;
        } else if (frame_of(window, &now)) {
            if (to == 1) {
                CGRect room = room_for(now);
                if (room.size.width > 0) {
                    g_grown_pid = pid;
                    g_grown_from = now;
                    place(window, room);
                    ok = true;
                }
            } else if (g_grown_pid == pid && g_grown_from.size.width > 0) {
                place(window, g_grown_from);
                g_grown_pid = 0;
                ok = true;
            } else {
                // Agrandie sans nous : le bouton vert sait d'où elle vient.
                CFTypeRef zoom = NULL;
                ok = AXUIElementCopyAttributeValue(window, kAXZoomButtonAttribute, &zoom) == kAXErrorSuccess
                    && AXUIElementPerformAction((AXUIElementRef)zoom, CFSTR("AXZoomWindow")) == kAXErrorSuccess;
                if (zoom != NULL) CFRelease(zoom);
            }
        }
        CFRelease(window);
        return ok ? 1u : 0u;
    }
}

// Le bureau est visible : aucune fenêtre ordinaire ne couvre le milieu de l'écran.
uint32_t flash_desktop_shown(void) {
    CFArrayRef all = CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID);
    if (all == NULL) return 0;
    CGRect screen = CGRectInset(CGDisplayBounds(CGMainDisplayID()), 80, 80);
    bool shown = true;
    for (CFIndex i = 0; i < CFArrayGetCount(all) && shown; i++) {
        CFDictionaryRef one = CFArrayGetValueAtIndex(all, i);
        int layer = -1;
        CGRect at = CGRectZero;
        CFNumberRef its = CFDictionaryGetValue(one, kCGWindowLayer);
        CFDictionaryRef where = CFDictionaryGetValue(one, kCGWindowBounds);
        if (its == NULL || where == NULL || !CFNumberGetValue(its, kCFNumberIntType, &layer) || layer != 0) continue;
        if (CGRectMakeWithDictionaryRepresentation(where, &at) && at.size.width > 60 && at.size.height > 60 && CGRectIntersectsRect(at, screen)) shown = false;
    }
    CFRelease(all);
    return shown ? 1u : 0u;
}

// Le geste du trackpad qui écarte les fenêtres ; le même les remet.
uint32_t flash_desktop(uint32_t show) {
    void (*send)(CFStringRef, int) = dlsym(RTLD_DEFAULT, "CoreDockSendNotification");
    if (send == NULL) return 0;
    if (flash_desktop_shown() == show) return 1;
    send(CFSTR("com.apple.showdesktop.awake"), 0);
    return 1;
}
