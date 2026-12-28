// Lire et presser ce qui est à l'écran, par UI Automation : l'équivalent
// Windows de l'Accessibilité. Les noms rendus sont ceux du Mac (« AXButton »,
// « AXTitle »), pour que la marche dans l'arbre et les choix restent en Blood
// (`screen.blood`), les mêmes partout.
#include "flash_win.h"
#include <oleauto.h>
#include <stdlib.h>
#include <string.h>
#include <uiautomation.h>

static const GUID kAutomation = { 0xe22ad333, 0xb25f, 0x460c, { 0x83, 0xd0, 0x05, 0x81, 0x10, 0x73, 0x95, 0xc9 } };
static const GUID kAutomationOld = { 0xff48dba4, 0x60ef, 0x4201, { 0xaa, 0x87, 0x54, 0x10, 0x3e, 0xef, 0x59, 0x4e } };
static const GUID kIAutomation = { 0x30cbe57d, 0xd9d0, 0x452a, { 0xab, 0x13, 0x7a, 0xc5, 0xac, 0x48, 0x25, 0xee } };
static const GUID kIAutomation2 = { 0x34723aff, 0x0c9d, 0x49d0, { 0x98, 0x96, 0x7a, 0xb5, 0x2d, 0xf8, 0xcd, 0x8a } };

// ---- L'automate, un pour tout le programme ----

static IUIAutomation *g_uia;
static IUIAutomationCacheRequest *g_cache;
static IUIAutomationCondition *g_shown;

static const PROPERTYID kProperties[] = {
    UIA_ControlTypePropertyId, UIA_NamePropertyId, UIA_HelpTextPropertyId, UIA_BoundingRectanglePropertyId, UIA_IsPasswordPropertyId,
    UIA_AriaRolePropertyId, UIA_ValueValuePropertyId, UIA_ValueIsReadOnlyPropertyId, UIA_IsValuePatternAvailablePropertyId,
    UIA_IsOffscreenPropertyId, UIA_IsKeyboardFocusablePropertyId,
};

static BOOL CALLBACK open_uia(PINIT_ONCE once, void *unused, void **context) {
    (void)once;
    (void)unused;
    (void)context;
    if (FAILED(CoCreateInstance(&kAutomation, NULL, CLSCTX_INPROC_SERVER, &kIAutomation, (void **)&g_uia))
        && FAILED(CoCreateInstance(&kAutomationOld, NULL, CLSCTX_INPROC_SERVER, &kIAutomation, (void **)&g_uia))) return TRUE;
    IUIAutomation2 *newer = NULL;
    if (SUCCEEDED(IUIAutomation_QueryInterface(g_uia, &kIAutomation2, (void **)&newer))) {
        // Une app figée ne doit pas nous figer.
        IUIAutomation2_put_ConnectionTimeout(newer, 1000);
        IUIAutomation2_put_TransactionTimeout(newer, 1000);
        IUIAutomation2_Release(newer);
    }
    IUIAutomation_get_ControlViewCondition(g_uia, &g_shown);
    if (SUCCEEDED(IUIAutomation_CreateCacheRequest(g_uia, &g_cache))) {
        for (size_t i = 0; i < sizeof kProperties / sizeof *kProperties; i++) IUIAutomationCacheRequest_AddProperty(g_cache, kProperties[i]);
    }
    return TRUE;
}

static IUIAutomation *uia(void) {
    static INIT_ONCE once = INIT_ONCE_STATIC_INIT;
    flash_win_com();
    InitOnceExecuteOnce(&once, open_uia, NULL, NULL);
    return g_shown != NULL && g_cache != NULL ? g_uia : NULL;
}

// ---- Les poignées ----

enum { APP = 1, ELEMENT, CLOSER };

typedef struct {
    IUIAutomationElement *ref;
    DWORD pid;
    uint32_t kind, generation, epoch, next_free;
} Slot;

static Slot *g_slots;
static uint32_t g_used, g_capacity, g_free, g_epoch;
static uint64_t g_live;
static SRWLOCK g_lock = SRWLOCK_INIT;

// Prend la possession de `ref` (ou la relâche) et rend sa poignée.
static uint64_t keep(uint32_t kind, IUIAutomationElement *ref, DWORD pid) {
    if (kind != APP && ref == NULL) return 0;
    AcquireSRWLockExclusive(&g_lock);
    uint32_t at;
    if (g_free != 0) {
        at = g_free - 1;
        g_free = g_slots[at].next_free;
    } else {
        if (g_used == g_capacity) {
            uint32_t want = g_capacity == 0 ? 1024 : g_capacity * 2;
            Slot *more = realloc(g_slots, want * sizeof *more);
            if (more == NULL) {
                ReleaseSRWLockExclusive(&g_lock);
                if (ref != NULL) IUIAutomationElement_Release(ref);
                return 0;
            }
            memset(more + g_capacity, 0, (want - g_capacity) * sizeof *more);
            g_slots = more;
            g_capacity = want;
        }
        at = g_used++;
    }
    Slot *s = &g_slots[at];
    s->ref = ref;
    s->pid = pid;
    s->kind = kind;
    s->epoch = g_epoch;
    g_live++;
    uint64_t handle = ((uint64_t)s->generation << 32) | (uint64_t)(at + 1);
    ReleaseSRWLockExclusive(&g_lock);
    return handle;
}

static Slot *slot_of(uint64_t handle) {
    uint32_t at = (uint32_t)handle;
    if (at == 0 || at > g_used) return NULL;
    Slot *s = &g_slots[at - 1];
    return s->kind != 0 && s->generation == (uint32_t)(handle >> 32) ? s : NULL;
}

// Ce que tient la poignée, retenu pour la durée d'un appel ; `ref` est à relâcher.
static uint32_t borrow(uint64_t handle, IUIAutomationElement **ref, DWORD *pid) {
    uint32_t kind = 0;
    *ref = NULL;
    AcquireSRWLockShared(&g_lock);
    Slot *s = slot_of(handle);
    if (s != NULL) {
        kind = s->kind;
        *ref = s->ref;
        if (pid != NULL) *pid = s->pid;
        if (s->ref != NULL) IUIAutomationElement_AddRef(s->ref);
    }
    ReleaseSRWLockShared(&g_lock);
    return kind;
}

static IUIAutomationElement *drop_locked(Slot *s) {
    IUIAutomationElement *ref = s->ref;
    s->ref = NULL;
    s->kind = 0;
    s->generation++;
    s->next_free = g_free;
    g_free = (uint32_t)(s - g_slots) + 1;
    g_live--;
    return ref;
}

void flash_ax_free(uint64_t handle) {
    AcquireSRWLockExclusive(&g_lock);
    Slot *s = slot_of(handle);
    IUIAutomationElement *ref = s != NULL ? drop_locked(s) : NULL;
    ReleaseSRWLockExclusive(&g_lock);
    if (ref != NULL) IUIAutomationElement_Release(ref);
}

// Une nouvelle lecture : ce qui date d'avant la précédente est rendu.
void flash_ax_epoch(void) {
    AcquireSRWLockExclusive(&g_lock);
    g_epoch++;
    for (uint32_t i = 0; i < g_used; i++) {
        if (g_slots[i].kind == 0 || g_slots[i].epoch + 1 >= g_epoch) continue;
        IUIAutomationElement *ref = drop_locked(&g_slots[i]);
        if (ref != NULL) IUIAutomationElement_Release(ref);
    }
    ReleaseSRWLockExclusive(&g_lock);
}

uint64_t flash_ax_live(void) {
    AcquireSRWLockShared(&g_lock);
    uint64_t n = g_live;
    ReleaseSRWLockShared(&g_lock);
    return n;
}

uint64_t flash_ax_app(int32_t pid) { return pid > 0 ? keep(APP, NULL, (DWORD)pid) : 0; }

// ---- Fenêtres d'une app ----

typedef struct {
    DWORD pid;
    HWND found;
} Search;

static bool readable(HWND window) {
    RECT r;
    return IsWindowVisible(window) && !IsIconic(window) && (GetWindowLongPtrW(window, GWL_EXSTYLE) & WS_EX_TOOLWINDOW) == 0 && GetWindowRect(window, &r)
        && r.right - r.left > 1 && r.bottom - r.top > 1;
}

static BOOL CALLBACK first_window(HWND window, LPARAM user) {
    Search *s = (Search *)user;
    DWORD pid = 0;
    GetWindowThreadProcessId(window, &pid);
    if (pid != s->pid || !readable(window)) return TRUE;
    s->found = window;
    return FALSE;
}

static HWND window_of(DWORD pid, bool front_only) {
    HWND front = GetForegroundWindow();
    DWORD its = 0;
    GetWindowThreadProcessId(front, &its);
    if (its == pid) return front;
    if (front_only) return NULL;
    Search s = { .pid = pid };
    EnumWindows(first_window, (LPARAM)&s);
    return s.found;
}

static IUIAutomationElement *element_of(HWND window) {
    IUIAutomation *a = uia();
    IUIAutomationElement *out = NULL;
    if (a == NULL || window == NULL || FAILED(IUIAutomation_ElementFromHandleBuildCache(a, window, g_cache, &out))) return NULL;
    return out;
}

// ---- Propriétés ----

static bool is(const uint8_t *name, size_t len, const char *what) { return strlen(what) == len && memcmp(name, what, len) == 0; }

static bool flag(IUIAutomationElement *e, PROPERTYID what) {
    VARIANT v;
    VariantInit(&v);
    bool on = SUCCEEDED(IUIAutomationElement_GetCachedPropertyValue(e, what, &v)) && v.vt == VT_BOOL && v.boolVal != VARIANT_FALSE;
    VariantClear(&v);
    return on;
}

// Un texte d'au plus 2047 octets ; -1 s'il n'y en a pas (ou s'il est plus long).
static int64_t text_of(IUIAutomationElement *e, PROPERTYID what, uint8_t *out, size_t cap) {
    VARIANT v;
    VariantInit(&v);
    int64_t n = -1;
    if (SUCCEEDED(IUIAutomationElement_GetCachedPropertyValue(e, what, &v)) && v.vt == VT_BSTR && v.bstrVal != NULL && v.bstrVal[0] != 0) {
        int need = WideCharToMultiByte(CP_UTF8, 0, v.bstrVal, -1, NULL, 0, NULL, NULL) - 1;
        if (need > 0 && need < 2048 && (size_t)need <= cap) n = (int64_t)flash_win_put(v.bstrVal, out, cap);
    }
    VariantClear(&v);
    return n;
}

static int64_t put(const char *text, uint8_t *out, size_t cap) {
    size_t n = strlen(text);
    if (n > cap) return -1;
    memcpy(out, text, n);
    return (int64_t)n;
}

static CONTROLTYPEID type_of(IUIAutomationElement *e) {
    CONTROLTYPEID type = 0;
    (void)IUIAutomationElement_get_CachedControlType(e, &type);
    return type;
}

static bool writable(IUIAutomationElement *e) {
    return flag(e, UIA_IsValuePatternAvailablePropertyId) && !flag(e, UIA_ValueIsReadOnlyPropertyId);
}

static const char *role_of(IUIAutomationElement *e) {
    switch (type_of(e)) {
        case UIA_ButtonControlTypeId: case UIA_SplitButtonControlTypeId: case UIA_HeaderItemControlTypeId: return "AXButton";
        case UIA_HyperlinkControlTypeId: return "AXLink";
        case UIA_MenuItemControlTypeId: return "AXMenuItem";
        case UIA_CheckBoxControlTypeId: return "AXCheckBox";
        // Un onglet est un choix parmi d'autres, comme sur Mac.
        case UIA_RadioButtonControlTypeId: case UIA_TabItemControlTypeId: return "AXRadioButton";
        case UIA_ComboBoxControlTypeId: return writable(e) ? "AXComboBox" : "AXPopUpButton";
        case UIA_EditControlTypeId: return flag(e, UIA_ValueIsReadOnlyPropertyId) ? "AXStaticText" : "AXTextField";
        // Une page web est aussi un « document », mais on n'écrit pas dedans.
        case UIA_DocumentControlTypeId: return writable(e) ? "AXTextArea" : "AXWebArea";
        case UIA_SpinnerControlTypeId: return "AXTextField";
        case UIA_ListItemControlTypeId: case UIA_TreeItemControlTypeId: case UIA_DataItemControlTypeId: return "AXRow";
        case UIA_ImageControlTypeId: return "AXImage";
        case UIA_TextControlTypeId: return "AXStaticText";
        case UIA_MenuBarControlTypeId: return "AXMenuBar";
        case UIA_WindowControlTypeId: return "AXWindow";
        case UIA_SliderControlTypeId: return "AXSlider";
        default: return "AXGroup";
    }
}

static bool takes_text(const char *role) {
    return strcmp(role, "AXTextField") == 0 || strcmp(role, "AXTextArea") == 0 || strcmp(role, "AXComboBox") == 0;
}

static const char *subrole_of(IUIAutomationElement *e) {
    if (flag(e, UIA_IsPasswordPropertyId)) return "AXSecureTextField";
    uint8_t aria[32];
    int64_t n = text_of(e, UIA_AriaRolePropertyId, aria, sizeof aria);
    return n == 9 && memcmp(aria, "searchbox", 9) == 0 ? "AXSearchField" : NULL;
}

static bool frame_of(IUIAutomationElement *e, double *out) {
    RECT r = { 0 };
    if (FAILED(IUIAutomationElement_get_CachedBoundingRectangle(e, &r)) || r.right <= r.left || r.bottom <= r.top) return false;
    double x, y, to_x, to_y;
    double scale = flash_win_scale_at((r.left + r.right) / 2, (r.top + r.bottom) / 2);
    flash_win_to_points((r.left + r.right) / 2, (r.top + r.bottom) / 2, &x, &y);
    to_x = (r.right - r.left) / scale;
    to_y = (r.bottom - r.top) / scale;
    out[0] = x - to_x / 2;
    out[1] = y - to_y / 2;
    out[2] = to_x;
    out[3] = to_y;
    return true;
}

static int64_t string_of(IUIAutomationElement *e, const uint8_t *name, size_t len, uint8_t *out, size_t cap) {
    const char *role = role_of(e);
    if (is(name, len, "AXRole")) return put(role, out, cap);
    if (is(name, len, "AXSubrole")) {
        const char *sub = subrole_of(e);
        return sub != NULL ? put(sub, out, cap) : -1;
    }
    bool plain = strcmp(role, "AXStaticText") == 0;
    if (is(name, len, "AXTitle")) return plain ? -1 : text_of(e, UIA_NamePropertyId, out, cap);
    if (is(name, len, "AXHelp")) return text_of(e, UIA_HelpTextPropertyId, out, cap);
    if (is(name, len, "AXValue")) {
        // Jamais ce qu'il y a dans un mot de passe.
        if (flag(e, UIA_IsPasswordPropertyId)) return -1;
        if (plain) {
            int64_t n = text_of(e, UIA_NamePropertyId, out, cap);
            return n >= 0 ? n : text_of(e, UIA_ValueValuePropertyId, out, cap);
        }
        // La « valeur » d'un lien est son adresse, pas un texte à l'écran.
        return takes_text(role) ? text_of(e, UIA_ValueValuePropertyId, out, cap) : -1;
    }
    return -1;
}

int64_t flash_ax_string(uint64_t element, const uint8_t *name, size_t len, uint8_t *out, size_t cap) {
    IUIAutomationElement *e;
    if (borrow(element, &e, NULL) != ELEMENT) {
        if (e != NULL) IUIAutomationElement_Release(e);
        return -1;
    }
    int64_t n = string_of(e, name, len, out, cap);
    IUIAutomationElement_Release(e);
    return n;
}

// Tout ce que contient un champ : sa longueur en octets, même si `out` n'en reçoit
// que le début. -1 : rien de lisible, ou un mot de passe.
int64_t flash_ax_text(uint64_t element, uint8_t *out, size_t cap) {
    IUIAutomationElement *e;
    if (borrow(element, &e, NULL) != ELEMENT) {
        if (e != NULL) IUIAutomationElement_Release(e);
        return -1;
    }
    VARIANT v;
    VariantInit(&v);
    int64_t n = -1;
    // Sans ce motif, Windows répond « vide » pour un champ qu'il ne sait pas lire.
    bool told = flag(e, UIA_IsValuePatternAvailablePropertyId) && !flag(e, UIA_IsPasswordPropertyId) && takes_text(role_of(e));
    if (told && SUCCEEDED(IUIAutomationElement_GetCachedPropertyValue(e, UIA_ValueValuePropertyId, &v)) && v.vt == VT_BSTR) {
        int need = v.bstrVal == NULL ? 0 : WideCharToMultiByte(CP_UTF8, 0, v.bstrVal, -1, NULL, 0, NULL, NULL);
        n = need > 1 ? need - 1 : 0;
        if (n > 0) (void)flash_win_put(v.bstrVal, out, cap);
    }
    VariantClear(&v);
    IUIAutomationElement_Release(e);
    return n;
}

uint64_t flash_ax_get(uint64_t element, const uint8_t *name, size_t len) {
    IUIAutomationElement *e;
    DWORD pid = 0;
    uint32_t kind = borrow(element, &e, &pid);
    uint64_t out = 0;
    if (kind == APP) {
        IUIAutomation *a = uia();
        if (a == NULL) return 0;
        if (is(name, len, "AXFocusedWindow")) out = keep(ELEMENT, element_of(window_of(pid, true)), pid);
        else if (is(name, len, "AXMainWindow")) out = keep(ELEMENT, element_of(window_of(pid, false)), pid);
        else if (is(name, len, "AXFocusedUIElement")) {
            IUIAutomationElement *at = NULL;
            if (SUCCEEDED(IUIAutomation_GetFocusedElementBuildCache(a, g_cache, &at))) out = keep(ELEMENT, at, pid);
        } else if (is(name, len, "AXMenuBar")) {
            IUIAutomationElement *window = element_of(window_of(pid, false));
            VARIANT want = { .vt = VT_I4, .lVal = UIA_MenuBarControlTypeId };
            IUIAutomationCondition *bars = NULL;
            IUIAutomationElement *bar = NULL;
            if (window != NULL && SUCCEEDED(IUIAutomation_CreatePropertyCondition(a, UIA_ControlTypePropertyId, want, &bars))) {
                (void)IUIAutomationElement_FindFirstBuildCache(window, TreeScope_Children, bars, g_cache, &bar);
                IUIAutomationCondition_Release(bars);
            }
            if (window != NULL) IUIAutomationElement_Release(window);
            out = keep(ELEMENT, bar, pid);
        }
    } else if (kind == ELEMENT && is(name, len, "AXCloseButton")) {
        IUIAutomationElement_AddRef(e);
        out = keep(CLOSER, e, pid);
    }
    if (e != NULL) IUIAutomationElement_Release(e);
    return out;
}

static uint64_t kids_of(IUIAutomationElement *e, uint64_t *out, size_t cap) {
    IUIAutomationElementArray *all = NULL;
    if (uia() == NULL || FAILED(IUIAutomationElement_FindAllBuildCache(e, TreeScope_Children, g_shown, g_cache, &all)) || all == NULL) return 0;
    int count = 0;
    uint64_t n = 0;
    (void)IUIAutomationElementArray_get_Length(all, &count);
    for (int i = 0; i < count && n < cap; i++) {
        IUIAutomationElement *one = NULL;
        if (FAILED(IUIAutomationElementArray_GetElement(all, i, &one)) || one == NULL) continue;
        uint64_t h = keep(ELEMENT, one, 0);
        if (h != 0) out[n++] = h;
    }
    IUIAutomationElementArray_Release(all);
    return n;
}

uint64_t flash_ax_children(uint64_t element, const uint8_t *name, size_t len, uint64_t *out, size_t cap) {
    IUIAutomationElement *e;
    uint32_t kind = borrow(element, &e, NULL);
    // Windows ne donne déjà que les lignes faites : pas de liste à part.
    uint64_t n = kind == ELEMENT && is(name, len, "AXChildren") ? kids_of(e, out, cap) : 0;
    if (e != NULL) IUIAutomationElement_Release(e);
    return n;
}

uint32_t flash_ax_frame(uint64_t element, double *out, size_t n) {
    IUIAutomationElement *e;
    uint32_t kind = borrow(element, &e, NULL);
    uint32_t ok = 0;
    if (kind == ELEMENT && n >= 4) {
        // Il a pu bouger depuis la lecture.
        IUIAutomationElement *now = NULL;
        if (uia() != NULL && SUCCEEDED(IUIAutomationElement_BuildUpdatedCache(e, g_cache, &now)) && now != NULL) {
            ok = frame_of(now, out) ? 1u : 0u;
            IUIAutomationElement_Release(now);
        }
    }
    if (e != NULL) IUIAutomationElement_Release(e);
    return ok;
}

// ---- Agir ----

#define WITH_PATTERN(id, Type, body) \
    do { \
        IUnknown *raw = NULL; \
        if (!done && SUCCEEDED(IUIAutomationElement_GetCurrentPattern(e, id, &raw)) && raw != NULL) { \
            Type *p = (Type *)raw; \
            done = SUCCEEDED(body); \
            IUnknown_Release(raw); \
        } \
    } while (0)

static bool press(IUIAutomationElement *e) {
    bool done = false;
    WITH_PATTERN(UIA_InvokePatternId, IUIAutomationInvokePattern, IUIAutomationInvokePattern_Invoke(p));
    WITH_PATTERN(UIA_TogglePatternId, IUIAutomationTogglePattern, IUIAutomationTogglePattern_Toggle(p));
    WITH_PATTERN(UIA_SelectionItemPatternId, IUIAutomationSelectionItemPattern, IUIAutomationSelectionItemPattern_Select(p));
    WITH_PATTERN(UIA_ExpandCollapsePatternId, IUIAutomationExpandCollapsePattern, IUIAutomationExpandCollapsePattern_Expand(p));
    return done;
}

static bool close_window(IUIAutomationElement *e) {
    bool done = false;
    WITH_PATTERN(UIA_WindowPatternId, IUIAutomationWindowPattern, IUIAutomationWindowPattern_Close(p));
    return done;
}

uint32_t flash_ax_press(uint64_t element, const uint8_t *action, size_t len) {
    IUIAutomationElement *e;
    uint32_t kind = borrow(element, &e, NULL);
    bool ok = false;
    if (uia() != NULL && is(action, len, "AXPress")) {
        if (kind == CLOSER) ok = close_window(e);
        else if (kind == ELEMENT) ok = press(e);
    }
    if (e != NULL) IUIAutomationElement_Release(e);
    return ok ? 1u : 0u;
}

// Un navigateur ne décrit sa page qu'après la première question : on la pose
// une fois par app, et Blood relit un peu plus tard.
static bool first_time(DWORD pid) {
    static DWORD asked[64];
    static uint32_t next;
    bool fresh = true;
    AcquireSRWLockExclusive(&g_lock);
    for (int i = 0; i < 64; i++) {
        if (asked[i] == pid) fresh = false;
    }
    if (fresh) asked[next++ % 64] = pid;
    ReleaseSRWLockExclusive(&g_lock);
    return fresh;
}

uint32_t flash_ax_turn_on(uint64_t element, const uint8_t *attribute, size_t len) {
    IUIAutomationElement *e;
    DWORD pid = 0;
    uint32_t kind = borrow(element, &e, &pid);
    bool ok = false;
    if (kind == ELEMENT && uia() != NULL && is(attribute, len, "AXFocused")) ok = SUCCEEDED(IUIAutomationElement_SetFocus(e));
    if (kind == APP && is(attribute, len, "AXManualAccessibility")) {
        wchar_t shape[64] = { 0 };
        GetClassNameW(window_of(pid, false), shape, 64);
        bool browser = wcsncmp(shape, L"Chrome_WidgetWin", 16) == 0 || wcscmp(shape, L"MozillaWindowClass") == 0;
        ok = browser && first_time(pid);
    }
    if (e != NULL) IUIAutomationElement_Release(e);
    return ok ? 1u : 0u;
}

// Tout d'un coup. `lengths` : rôle, sous-rôle, titre, description, valeur, texte
// d'attente, aide (-1 : absent), mis bout à bout dans `text`. `frame` : gauche,
// haut, largeur, hauteur, puis 1 si connus. Rend le nombre d'enfants, ou -1.
int64_t flash_ax_node(uint64_t element, uint8_t *text, size_t text_cap, int64_t *lengths, size_t lengths_n, double *frame, size_t frame_n, uint64_t *kids, size_t kids_cap) {
    static const char *const names[7] = { "AXRole", "AXSubrole", "AXTitle", "AXDescription", "AXValue", "AXPlaceholderValue", "AXHelp" };
    if (lengths_n < 7 || frame_n < 5) return -1;
    IUIAutomationElement *e;
    if (borrow(element, &e, NULL) != ELEMENT) {
        if (e != NULL) IUIAutomationElement_Release(e);
        return -1;
    }
    size_t at = 0;
    for (int i = 0; i < 7; i++) {
        lengths[i] = string_of(e, (const uint8_t *)names[i], strlen(names[i]), text + at, text_cap - at);
        if (lengths[i] > 0) at += (size_t)lengths[i];
    }
    frame[4] = frame_of(e, frame) ? 1.0 : 0.0;
    // Un groupe entier hors de l'écran (page défilée) ne se visite pas ; un cadre
    // vide ne suffit pas à le dire, des conteneurs n'en ont pas.
    uint64_t n = frame[4] == 1.0 && flag(e, UIA_IsOffscreenPropertyId) ? 0 : kids_of(e, kids, kids_cap);
    IUIAutomationElement_Release(e);
    return (int64_t)n;
}
