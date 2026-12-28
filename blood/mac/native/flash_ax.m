// Accessibilité : des poignées sur les éléments des apps. La marche dans
// l'arbre et les choix sont en Blood (`screen.blood`).
#import <ApplicationServices/ApplicationServices.h>
#include <pthread.h>
#include <stdlib.h>
#import "flash_common.h"

typedef struct {
    CFTypeRef ref;
    uint32_t generation;
    uint32_t epoch;
    uint32_t next_free;
} Slot;

static Slot *g_slots;
static uint32_t g_used, g_capacity, g_free, g_epoch;
static uint64_t g_live;
static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;

// Prend la possession de `ref` (ou le relâche) et rend sa poignée.
static uint64_t keep(CFTypeRef ref) {
    if (ref == NULL) return 0;
    pthread_mutex_lock(&g_lock);
    uint32_t at;
    if (g_free != 0) {
        at = g_free - 1;
        g_free = g_slots[at].next_free;
    } else {
        if (g_used == g_capacity) {
            uint32_t want = g_capacity == 0 ? 1024 : g_capacity * 2;
            Slot *more = realloc(g_slots, want * sizeof *more);
            if (more == NULL) {
                pthread_mutex_unlock(&g_lock);
                CFRelease(ref);
                return 0;
            }
            memset(more + g_capacity, 0, (want - g_capacity) * sizeof *more);
            g_slots = more;
            g_capacity = want;
        }
        at = g_used++;
    }
    g_slots[at].ref = ref;
    g_slots[at].epoch = g_epoch;
    g_live++;
    uint64_t handle = ((uint64_t)g_slots[at].generation << 32) | (uint64_t)(at + 1);
    pthread_mutex_unlock(&g_lock);
    return handle;
}

static Slot *slot_of(uint64_t handle) {
    uint32_t at = (uint32_t)handle;
    if (at == 0 || at > g_used) return NULL;
    Slot *s = &g_slots[at - 1];
    return s->ref != NULL && s->generation == (uint32_t)(handle >> 32) ? s : NULL;
}

// Une référence retenue pour la durée d'un appel ; l'appelant la relâche.
static CFTypeRef borrow(uint64_t handle) {
    pthread_mutex_lock(&g_lock);
    Slot *s = slot_of(handle);
    CFTypeRef ref = s != NULL ? CFRetain(s->ref) : NULL;
    pthread_mutex_unlock(&g_lock);
    return ref;
}

static CFTypeRef drop_locked(Slot *s) {
    CFTypeRef ref = s->ref;
    s->ref = NULL;
    s->generation++;
    s->next_free = g_free;
    g_free = (uint32_t)(s - g_slots) + 1;
    g_live--;
    return ref;
}

void flash_ax_free(uint64_t handle) {
    pthread_mutex_lock(&g_lock);
    Slot *s = slot_of(handle);
    CFTypeRef ref = s != NULL ? drop_locked(s) : NULL;
    pthread_mutex_unlock(&g_lock);
    if (ref != NULL) CFRelease(ref);
}

// Une nouvelle lecture : ce qui date d'avant la précédente est rendu.
void flash_ax_epoch(void) {
    pthread_mutex_lock(&g_lock);
    g_epoch++;
    for (uint32_t i = 0; i < g_used; i++) {
        if (g_slots[i].ref != NULL && g_slots[i].epoch + 1 < g_epoch) CFRelease(drop_locked(&g_slots[i]));
    }
    pthread_mutex_unlock(&g_lock);
}

uint64_t flash_ax_live(void) {
    pthread_mutex_lock(&g_lock);
    uint64_t n = g_live;
    pthread_mutex_unlock(&g_lock);
    return n;
}

uint64_t flash_ax_app(int32_t pid) {
    AXUIElementRef app = AXUIElementCreateApplication(pid);
    if (app == NULL) return 0;
    // Une app figée ne doit pas nous figer.
    AXUIElementSetMessagingTimeout(app, 1.0f);
    return keep(app);
}

static CFStringRef name_of(const uint8_t *name, size_t len) {
    return CFStringCreateWithBytes(NULL, name, (CFIndex)len, kCFStringEncodingUTF8, false);
}

// La valeur d'un attribut (à relâcher), ou NULL.
static CFTypeRef copy(uint64_t element, const uint8_t *name, size_t len) {
    CFTypeRef of = borrow(element);
    if (of == NULL) return NULL;
    CFStringRef key = name_of(name, len);
    CFTypeRef out = NULL;
    AXError r = key != NULL ? AXUIElementCopyAttributeValue((AXUIElementRef)of, key, &out) : kAXErrorFailure;
    if (key != NULL) CFRelease(key);
    CFRelease(of);
    if (r != kAXErrorSuccess && out != NULL) {
        CFRelease(out);
        return NULL;
    }
    return out;
}

uint64_t flash_ax_get(uint64_t element, const uint8_t *name, size_t len) {
    CFTypeRef v = copy(element, name, len);
    return v != NULL ? keep(v) : 0;
}

#define FLASH_TEXT 2048

// Un texte d'au plus 2047 octets ; -1 s'il n'y en a pas (ou s'il est plus long).
static int64_t text_of(CFTypeRef v, uint8_t *out, size_t cap) {
    char buf[FLASH_TEXT];
    if (v == NULL || CFGetTypeID(v) != CFStringGetTypeID() || !CFStringGetCString((CFStringRef)v, buf, sizeof buf, kCFStringEncodingUTF8)) return -1;
    size_t n = strnlen(buf, sizeof buf);
    if (n > cap) return -1;
    memcpy(out, buf, n);
    return (int64_t)n;
}

int64_t flash_ax_string(uint64_t element, const uint8_t *name, size_t len, uint8_t *out, size_t cap) {
    CFTypeRef v = copy(element, name, len);
    int64_t n = text_of(v, out, cap);
    if (v != NULL) CFRelease(v);
    return n;
}

// Tout ce que contient un champ : sa longueur en octets, même si `out` n'en reçoit
// que le début. -1 : rien de lisible.
int64_t flash_ax_text(uint64_t element, uint8_t *out, size_t cap) {
    CFTypeRef v = copy(element, (const uint8_t *)"AXValue", 7);
    CFIndex need = -1;
    if (v != NULL && CFGetTypeID(v) == CFStringGetTypeID()) {
        CFRange all = CFRangeMake(0, CFStringGetLength((CFStringRef)v));
        CFIndex put = 0;
        need = 0;
        CFStringGetBytes((CFStringRef)v, all, kCFStringEncodingUTF8, '?', false, NULL, 0, &need);
        CFStringGetBytes((CFStringRef)v, all, kCFStringEncodingUTF8, '?', false, out, (CFIndex)cap, &put);
    }
    if (v != NULL) CFRelease(v);
    return (int64_t)need;
}

static uint64_t keep_all(CFTypeRef v, uint64_t *out, size_t cap) {
    if (v == NULL || CFGetTypeID(v) != CFArrayGetTypeID()) return 0;
    CFArrayRef list = (CFArrayRef)v;
    uint64_t n = 0;
    for (CFIndex i = 0; i < CFArrayGetCount(list) && n < cap; i++) {
        uint64_t h = keep(CFRetain(CFArrayGetValueAtIndex(list, i)));
        if (h != 0) out[n++] = h;
    }
    return n;
}

uint64_t flash_ax_children(uint64_t element, const uint8_t *name, size_t len, uint64_t *out, size_t cap) {
    CFTypeRef v = copy(element, name, len);
    uint64_t n = keep_all(v, out, cap);
    if (v != NULL) CFRelease(v);
    return n;
}

static bool frame_of(CFTypeRef at, CFTypeRef size, double *out) {
    CGPoint p = CGPointZero;
    CGSize s = CGSizeZero;
    if (at == NULL || size == NULL || CFGetTypeID(at) != AXValueGetTypeID() || CFGetTypeID(size) != AXValueGetTypeID()) return false;
    if (!AXValueGetValue((AXValueRef)at, kAXValueTypeCGPoint, &p) || !AXValueGetValue((AXValueRef)size, kAXValueTypeCGSize, &s)) return false;
    out[0] = p.x;
    out[1] = p.y;
    out[2] = s.width;
    out[3] = s.height;
    return true;
}

uint32_t flash_ax_frame(uint64_t element, double *out, size_t n) {
    if (n < 4) return 0;
    CFTypeRef at = copy(element, (const uint8_t *)"AXPosition", 10);
    CFTypeRef size = copy(element, (const uint8_t *)"AXSize", 6);
    bool ok = frame_of(at, size, out);
    if (at != NULL) CFRelease(at);
    if (size != NULL) CFRelease(size);
    return ok ? 1u : 0u;
}

uint32_t flash_ax_press(uint64_t element, const uint8_t *action, size_t len) {
    CFTypeRef of = borrow(element);
    if (of == NULL) return 0;
    CFStringRef name = name_of(action, len);
    bool ok = name != NULL && AXUIElementPerformAction((AXUIElementRef)of, name) == kAXErrorSuccess;
    if (name != NULL) CFRelease(name);
    CFRelease(of);
    return ok ? 1u : 0u;
}

uint32_t flash_ax_turn_on(uint64_t element, const uint8_t *attribute, size_t len) {
    CFTypeRef of = borrow(element);
    if (of == NULL) return 0;
    CFStringRef name = name_of(attribute, len);
    bool ok = name != NULL && AXUIElementSetAttributeValue((AXUIElementRef)of, name, kCFBooleanTrue) == kAXErrorSuccess;
    if (name != NULL) CFRelease(name);
    CFRelease(of);
    return ok ? 1u : 0u;
}

// Onze attributs d'un coup. `lengths` : rôle, sous-rôle, titre, description,
// valeur, texte d'attente, aide (-1 : absent), mis bout à bout dans `text`.
// `frame` : gauche, haut, largeur, hauteur, puis 1 si connus. Rend le nombre
// d'enfants (les lignes visibles d'abord), ou -1.
int64_t flash_ax_node(uint64_t element, uint8_t *text, size_t text_cap, int64_t *lengths, size_t lengths_n, double *frame, size_t frame_n, uint64_t *kids, size_t kids_cap) {
    static const CFStringRef names_c[11] = { CFSTR("AXRole"), CFSTR("AXSubrole"), CFSTR("AXTitle"), CFSTR("AXDescription"), CFSTR("AXValue"),
        CFSTR("AXPlaceholderValue"), CFSTR("AXPosition"), CFSTR("AXSize"), CFSTR("AXVisibleRows"), CFSTR("AXChildren"), CFSTR("AXHelp") };
    static const int strings[7] = { 0, 1, 2, 3, 4, 5, 10 };
    if (lengths_n < 7 || frame_n < 5) return -1;
    CFTypeRef of = borrow(element);
    if (of == NULL) return -1;
    CFArrayRef names = CFArrayCreate(NULL, (const void **)names_c, 11, &kCFTypeArrayCallBacks);
    CFArrayRef values = NULL;
    AXError r = names != NULL ? AXUIElementCopyMultipleAttributeValues((AXUIElementRef)of, names, 0, &values) : kAXErrorFailure;
    if (names != NULL) CFRelease(names);
    CFRelease(of);
    if (r != kAXErrorSuccess || values == NULL || CFArrayGetCount(values) != 11) {
        if (values != NULL) CFRelease(values);
        return -1;
    }
    size_t at = 0;
    for (int i = 0; i < 7; i++) {
        lengths[i] = text_of(CFArrayGetValueAtIndex(values, strings[i]), text + at, text_cap - at);
        if (lengths[i] > 0) at += (size_t)lengths[i];
    }
    frame[4] = frame_of(CFArrayGetValueAtIndex(values, 6), CFArrayGetValueAtIndex(values, 7), frame) ? 1.0 : 0.0;
    uint64_t n = keep_all(CFArrayGetValueAtIndex(values, 8), kids, kids_cap);
    if (n == 0) n = keep_all(CFArrayGetValueAtIndex(values, 9), kids, kids_cap);
    CFRelease(values);
    return (int64_t)n;
}
