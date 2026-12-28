// La partie « app Windows » : file d'événements, raccourcis, icône près de
// l'horloge, démarrage avec la session, seconde copie, apparence.
//
// Un fil à nous porte une fenêtre jamais montrée : raccourcis, icône et messages
// du système y arrivent, sans dépendre des fenêtres de `ui`.
#include "flash_win.h"
#include <shellapi.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// ---- File d'événements ----

#define EVENTS 256
#define EVENT_TEXT 256

typedef struct {
    uint32_t kind, a, b, len;
    char text[EVENT_TEXT];
} Event;

static Event g_events[EVENTS];
static uint32_t g_head, g_count;
static SRWLOCK g_events_lock = SRWLOCK_INIT;

// `ui` ne surveille aucun descripteur sur Windows : c'est `flash_win_wake_ui` qui
// réveille la boucle.
int32_t flash_events_fd(void) { return -1; }

void flash_push_event(uint32_t kind, uint32_t a, uint32_t b, const char *text, size_t len) {
    AcquireSRWLockExclusive(&g_events_lock);
    if (g_count < EVENTS) {
        Event *e = &g_events[(g_head + g_count) % EVENTS];
        e->kind = kind;
        e->a = a;
        e->b = b;
        e->len = (uint32_t)(len > EVENT_TEXT ? EVENT_TEXT : len);
        if (e->len > 0) memcpy(e->text, text, e->len);
        g_count++;
    }
    ReleaseSRWLockExclusive(&g_events_lock);
    flash_win_wake_ui();
}

void flash_event_post(uint32_t kind, uint32_t a, uint32_t b, const uint8_t *text, size_t len) {
    flash_push_event(kind, a, b, (const char *)text, len);
}

// Rend la longueur du texte, -1 s'il n'y a rien.
int64_t flash_event_next(uint32_t *head, size_t head_n, uint8_t *text, size_t cap) {
    int64_t len = -1;
    AcquireSRWLockExclusive(&g_events_lock);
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
    ReleaseSRWLockExclusive(&g_events_lock);
    return len;
}

// ---- Le menu de l'icône, une ligne par entrée ----
// Profondeur, sorte (A, S, C, M), activée, cochée, identifiant, libellé.

typedef struct {
    int depth;
    char kind;
    bool enabled, checked;
    const char *id, *label;
} Line;

// Découpe la ligne sur place et avance `at` ; faux à la fin.
static bool next_line(char **at, Line *out) {
    while (*at != NULL && **at != 0) {
        char *line = *at;
        char *end = strchr(line, '\n');
        *at = end != NULL ? end + 1 : NULL;
        if (end != NULL) *end = 0;
        char *f[6] = { line };
        int n = 1;
        for (char *p = line; *p != 0 && n < 6; p++) {
            if (*p == '\t') {
                *p = 0;
                f[n++] = p + 1;
            }
        }
        if (n < 6) continue;
        *out = (Line){ .depth = atoi(f[0]), .kind = f[1][0], .enabled = f[2][0] == '1', .checked = f[3][0] == '1', .id = f[4], .label = f[5] };
        return true;
    }
    return false;
}

static char *text_of(const uint8_t *text, size_t len) {
    char *copy = malloc(len + 1);
    if (copy == NULL) return NULL;
    memcpy(copy, text, len);
    copy[len] = 0;
    return copy;
}

// Pour les essais : ce que le menu construit contient, sans rien afficher.
uint64_t flash_tray_describe(const uint8_t *menu, size_t len, uint8_t *out, size_t cap) {
    char *copy = text_of(menu, len);
    if (copy == NULL) return 0;
    size_t used = 0;
    int allowed = 0;
    Line l;
    for (char *at = copy; next_line(&at, &l);) {
        if (l.depth > allowed) continue;
        allowed = l.kind == 'M' ? l.depth + 1 : l.depth;
        char said[640];
        int n = l.kind == 'S' ? snprintf(said, sizeof said, "%d -\n", l.depth)
                              : snprintf(said, sizeof said, "%d %s %d %d %s\n", l.depth, l.label, l.enabled ? 1 : 0, l.checked ? 1 : 0, l.kind == 'M' ? "" : l.id);
        if (n < 0 || (size_t)n >= sizeof said || used + (size_t)n > cap) break;
        memcpy(out + used, said, (size_t)n);
        used += (size_t)n;
    }
    free(copy);
    return used;
}

#define DEPTH 8
#define ITEMS 256
static char g_ids[ITEMS][EVENT_TEXT];

// Le menu et ses identifiants : l'entrée `n` rend `g_ids[n - 1]`.
static HMENU menu_from(char *text) {
    HMENU stack[DEPTH] = { CreatePopupMenu() };
    int depth = 0;
    UINT n = 0;
    Line l;
    for (char *at = text; next_line(&at, &l);) {
        if (l.depth > depth || l.depth < 0) continue;
        depth = l.depth;
        HMENU into = stack[depth];
        if (l.kind == 'S') {
            AppendMenuW(into, MF_SEPARATOR, 0, NULL);
            continue;
        }
        wchar_t *label = flash_win_wide((const uint8_t *)l.label, strlen(l.label));
        if (label == NULL) continue;
        UINT flags = MF_STRING | (l.enabled ? MF_ENABLED : MF_GRAYED) | (l.checked ? MF_CHECKED : MF_UNCHECKED);
        if (l.kind == 'M' && depth + 1 < DEPTH) {
            stack[++depth] = CreatePopupMenu();
            AppendMenuW(into, flags | MF_POPUP, (UINT_PTR)stack[depth], label);
        } else if (n < ITEMS) {
            snprintf(g_ids[n], sizeof g_ids[n], "%s", l.id);
            AppendMenuW(into, flags, ++n, label);
        }
        free(label);
    }
    return stack[0];
}

// ---- Le fil et sa fenêtre ----

enum { DO_REGISTER = WM_APP + 1, DO_RELEASE, DO_PAUSE, DO_TRAY, DO_TRAY_GONE, TRAY_SAID };
#define HOTKEYS 32
#define WATCH_KEYS 1
#define ICON_ID 1

typedef struct {
    uint32_t id;
    UINT mods, key;
    bool used, held, on;
} Hotkey;

static HWND g_window;
static HANDLE g_ready;
static Hotkey g_hotkeys[HOTKEYS];
static UINT g_taskbar_back;

// Ce que l'icône montre, posé par n'importe quel fil.
static SRWLOCK g_tray_lock = SRWLOCK_INIT;
static struct {
    HICON icon;
    char *menu;
    wchar_t tip[128];
    bool wanted, shown;
} g_tray;

static void tray_apply(void) {
    NOTIFYICONDATAW data = { .cbSize = sizeof data, .hWnd = g_window, .uID = ICON_ID };
    AcquireSRWLockExclusive(&g_tray_lock);
    data.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP | NIF_SHOWTIP;
    data.uCallbackMessage = TRAY_SAID;
    data.hIcon = g_tray.icon;
    memcpy(data.szTip, g_tray.tip, sizeof data.szTip);
    if (g_tray.wanted) {
        if (!g_tray.shown || !Shell_NotifyIconW(NIM_MODIFY, &data)) {
            g_tray.shown = Shell_NotifyIconW(NIM_ADD, &data) != FALSE;
            data.uVersion = NOTIFYICON_VERSION_4;
            Shell_NotifyIconW(NIM_SETVERSION, &data);
        }
    } else if (g_tray.shown) {
        Shell_NotifyIconW(NIM_DELETE, &data);
        g_tray.shown = false;
    }
    ReleaseSRWLockExclusive(&g_tray_lock);
}

static void tray_menu(void) {
    AcquireSRWLockShared(&g_tray_lock);
    char *copy = g_tray.menu != NULL ? _strdup(g_tray.menu) : NULL;
    ReleaseSRWLockShared(&g_tray_lock);
    if (copy == NULL) return;
    HMENU menu = menu_from(copy);
    free(copy);
    if (menu == NULL) return;
    if (GetMenuItemCount(menu) > 0) {
        POINT at;
        GetCursorPos(&at);
        // Sans ça, un clic ailleurs ne ferme pas le menu.
        SetForegroundWindow(g_window);
        UINT chosen = (UINT)TrackPopupMenu(menu, TPM_RETURNCMD | TPM_NONOTIFY | TPM_RIGHTBUTTON, at.x, at.y, 0, g_window, NULL);
        PostMessageW(g_window, WM_NULL, 0, 0);
        if (chosen > 0 && chosen <= ITEMS) flash_push_event(EVENT_MENU, 0, 0, g_ids[chosen - 1], strlen(g_ids[chosen - 1]));
    }
    DestroyMenu(menu);
}

static Hotkey *hotkey(uint32_t id) {
    for (int i = 0; i < HOTKEYS; i++) {
        if (g_hotkeys[i].used && g_hotkeys[i].id == id) return &g_hotkeys[i];
    }
    return NULL;
}

static bool hotkey_release(uint32_t id) {
    Hotkey *h = hotkey(id);
    if (h == NULL) return false;
    if (h->on) UnregisterHotKey(g_window, (int)id);
    memset(h, 0, sizeof *h);
    return true;
}

static LRESULT hotkey_register(const Hotkey *want) {
    hotkey_release(want->id);
    for (int i = 0; i < HOTKEYS; i++) {
        if (g_hotkeys[i].used) continue;
        if (!RegisterHotKey(g_window, (int)want->id, want->mods | MOD_NOREPEAT, want->key)) return (LRESULT)GetLastError();
        g_hotkeys[i] = *want;
        g_hotkeys[i].used = true;
        g_hotkeys[i].on = true;
        return 0;
    }
    return -1;
}

static void hotkeys_pause(bool paused) {
    for (int i = 0; i < HOTKEYS; i++) {
        Hotkey *h = &g_hotkeys[i];
        if (!h->used || h->key != VK_ESCAPE || h->on == !paused) continue;
        if (paused) UnregisterHotKey(g_window, (int)h->id);
        h->on = paused ? false : RegisterHotKey(g_window, (int)h->id, h->mods | MOD_NOREPEAT, h->key) != FALSE;
    }
}

// Windows ne dit pas qu'un raccourci est relâché : on regarde sa touche.
static void hotkeys_watch(void) {
    bool left = false;
    for (int i = 0; i < HOTKEYS; i++) {
        Hotkey *h = &g_hotkeys[i];
        if (!h->used || !h->held) continue;
        if ((GetAsyncKeyState((int)h->key) & 0x8000) != 0) {
            left = true;
            continue;
        }
        h->held = false;
        flash_push_event(EVENT_HOTKEY, h->id, 0, NULL, 0);
    }
    if (!left) KillTimer(g_window, WATCH_KEYS);
}

static LRESULT CALLBACK on_message(HWND window, UINT what, WPARAM w, LPARAM l) {
    if (what != 0 && what == g_taskbar_back) {
        // L'Explorateur a redémarré : l'icône est à remettre.
        AcquireSRWLockExclusive(&g_tray_lock);
        g_tray.shown = false;
        ReleaseSRWLockExclusive(&g_tray_lock);
        tray_apply();
        return 0;
    }
    switch (what) {
        case WM_HOTKEY: {
            Hotkey *h = hotkey((uint32_t)w);
            if (h == NULL) return 0;
            h->held = true;
            SetTimer(window, WATCH_KEYS, 15, NULL);
            flash_push_event(EVENT_HOTKEY, h->id, 1, NULL, 0);
            return 0;
        }
        case WM_TIMER:
            if (w == WATCH_KEYS) hotkeys_watch();
            return 0;
        case DO_REGISTER:
            return hotkey_register((const Hotkey *)l);
        case DO_RELEASE:
            return hotkey_release((uint32_t)w) ? 1 : 0;
        case DO_PAUSE:
            hotkeys_pause(w != 0);
            return 0;
        case DO_TRAY:
            tray_apply();
            return 0;
        case DO_TRAY_GONE:
            tray_apply();
            return 0;
        case TRAY_SAID:
            if (LOWORD(l) == NIN_SELECT || LOWORD(l) == NIN_KEYSELECT) flash_push_event(EVENT_TRAY, 0, 0, NULL, 0);
            else if (LOWORD(l) == WM_CONTEXTMENU) tray_menu();
            return 0;
        case WM_SETTINGCHANGE:
            // Le thème s'annonce par son nom, les animations par leur numéro.
            if (w == SPI_SETCLIENTAREAANIMATION || (l != 0 && wcscmp((const wchar_t *)l, L"ImmersiveColorSet") == 0)) {
                static uint32_t last_dark = 2, last_still = 2;
                uint32_t dark = flash_system_dark(), still = flash_reduced_motion();
                if (dark != last_dark || still != last_still) flash_push_event(EVENT_APPEARANCE, dark, 0, NULL, 0);
                last_dark = dark;
                last_still = still;
            }
            return 0;
        default:
            return DefWindowProcW(window, what, w, l);
    }
}

static DWORD WINAPI host(void *unused) {
    (void)unused;
    g_taskbar_back = RegisterWindowMessageW(L"TaskbarCreated");
    WNDCLASSEXW shape = { .cbSize = sizeof shape, .lpfnWndProc = on_message, .hInstance = GetModuleHandleW(NULL), .lpszClassName = L"ZeDriverHost" };
    RegisterClassExW(&shape);
    // Une vraie fenêtre, jamais montrée : une fenêtre « message » ne reçoit pas
    // les annonces du système (thème, barre des tâches).
    g_window = CreateWindowExW(WS_EX_TOOLWINDOW, L"ZeDriverHost", L"ZeDriver host", WS_POPUP, 0, 0, 0, 0, NULL, NULL, shape.hInstance, NULL);
    SetEvent(g_ready);
    if (g_window == NULL) return 1;
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) DispatchMessageW(&msg);
    return 0;
}

static BOOL CALLBACK start_host(PINIT_ONCE once, void *unused, void **context) {
    (void)once;
    (void)unused;
    (void)context;
    g_ready = CreateEventW(NULL, TRUE, FALSE, NULL);
    HANDLE thread = g_ready != NULL ? CreateThread(NULL, 0, host, NULL, 0, NULL) : NULL;
    if (thread == NULL) return TRUE;
    WaitForSingleObject(g_ready, 5000);
    CloseHandle(thread);
    return TRUE;
}

static HWND host_window(void) {
    static INIT_ONCE once = INIT_ONCE_STATIC_INIT;
    InitOnceExecuteOnce(&once, start_host, NULL, NULL);
    return g_window;
}

// Au plus une seconde : un menu ouvert ne doit pas figer l'app.
static LRESULT ask(UINT what, WPARAM w, LPARAM l, LRESULT otherwise) {
    HWND to = host_window();
    DWORD_PTR said = 0;
    if (to == NULL || SendMessageTimeoutW(to, what, w, l, SMTO_NORMAL, 1000, &said) == 0) return otherwise;
    return (LRESULT)said;
}

// ---- Raccourcis ----

// Les modificateurs du pont Mac : Cmd 256 (la touche Windows ici), Maj 512,
// Option 2048, Ctrl 4096.
int32_t flash_hotkey_register(uint32_t id, uint32_t code, uint32_t mods) {
    Hotkey want = { .id = id, .key = flash_win_key(code) };
    if (want.key == 0) return -1;
    if (mods & 256u) want.mods |= MOD_WIN;
    if (mods & 512u) want.mods |= MOD_SHIFT;
    if (mods & 2048u) want.mods |= MOD_ALT;
    if (mods & 4096u) want.mods |= MOD_CONTROL;
    return (int32_t)ask(DO_REGISTER, 0, (LPARAM)&want, -1);
}

uint32_t flash_hotkey_unregister(uint32_t id) { return ask(DO_RELEASE, id, 0, 0) == 1 ? 1u : 0u; }

void flash_win_hotkeys_pause(bool paused) { (void)ask(DO_PAUSE, paused ? 1 : 0, 0, 0); }

// ---- Icône près de l'horloge ----

static HICON icon_from(const uint8_t *png, size_t len) {
    if (len < 8 || memcmp(png, "\x89PNG", 4) != 0) return NULL;
    return CreateIconFromResourceEx((PBYTE)png, (DWORD)len, TRUE, 0x00030000, GetSystemMetrics(SM_CXSMICON), GetSystemMetrics(SM_CYSMICON), LR_DEFAULTCOLOR);
}

static void set_icon(HICON icon) {
    AcquireSRWLockExclusive(&g_tray_lock);
    HICON old = g_tray.icon;
    g_tray.icon = icon;
    ReleaseSRWLockExclusive(&g_tray_lock);
    (void)ask(DO_TRAY, 0, 0, 0);
    if (old != NULL) DestroyIcon(old);
}

static void set_menu(const uint8_t *menu, size_t len) {
    char *copy = text_of(menu, len);
    if (copy == NULL) return;
    AcquireSRWLockExclusive(&g_tray_lock);
    char *old = g_tray.menu;
    g_tray.menu = copy;
    ReleaseSRWLockExclusive(&g_tray_lock);
    free(old);
}

static void set_tip(const uint8_t *text, size_t len) {
    wchar_t *wide = flash_win_wide(text, len);
    if (wide == NULL) return;
    AcquireSRWLockExclusive(&g_tray_lock);
    wcsncpy(g_tray.tip, wide, 127);
    g_tray.tip[127] = 0;
    ReleaseSRWLockExclusive(&g_tray_lock);
    free(wide);
}

uint32_t flash_tray_show(const uint8_t *png, size_t png_len, const uint8_t *tooltip, size_t tip_len, const uint8_t *menu, size_t menu_len) {
    HICON icon = icon_from(png, png_len);
    if (icon == NULL) return 0;
    set_tip(tooltip, tip_len);
    set_menu(menu, menu_len);
    AcquireSRWLockExclusive(&g_tray_lock);
    g_tray.wanted = true;
    ReleaseSRWLockExclusive(&g_tray_lock);
    set_icon(icon);
    return 1;
}

void flash_tray_set_menu(const uint8_t *menu, size_t len) { set_menu(menu, len); }

uint32_t flash_tray_set_icon(const uint8_t *png, size_t len) {
    HICON icon = icon_from(png, len);
    if (icon == NULL) return 0;
    set_icon(icon);
    return 1;
}

void flash_tray_set_tooltip(const uint8_t *text, size_t len) {
    set_tip(text, len);
    (void)ask(DO_TRAY, 0, 0, 0);
}

void flash_tray_remove(void) {
    AcquireSRWLockExclusive(&g_tray_lock);
    g_tray.wanted = false;
    ReleaseSRWLockExclusive(&g_tray_lock);
    (void)ask(DO_TRAY_GONE, 0, 0, 0);
}

// ---- Démarrage avec la session ----

#define RUN_KEY L"Software\\Microsoft\\Windows\\CurrentVersion\\Run"
#define RUN_NAME L"ZeDriver"

// 0 pas inscrit, 1 activé.
uint32_t flash_login_status(void) {
    return RegGetValueW(HKEY_CURRENT_USER, RUN_KEY, RUN_NAME, RRF_RT_REG_SZ, NULL, NULL, NULL) == ERROR_SUCCESS ? 1u : 0u;
}

// Rend la longueur de l'explication, 0 si le système a accepté.
uint64_t flash_login_register(uint32_t on, uint8_t *error, size_t cap) {
    LSTATUS r;
    if (on != 0) {
        wchar_t path[2048], line[2112];
        DWORD n = GetModuleFileNameW(NULL, path, 2048);
        if (n == 0 || n >= 2048) return flash_win_put(L"chemin du programme illisible", error, cap);
        swprintf(line, 2112, L"\"%ls\" --autostart", path);
        r = RegSetKeyValueW(HKEY_CURRENT_USER, RUN_KEY, RUN_NAME, REG_SZ, line, (DWORD)((wcslen(line) + 1) * sizeof(wchar_t)));
    } else {
        r = RegDeleteKeyValueW(HKEY_CURRENT_USER, RUN_KEY, RUN_NAME);
        if (r == ERROR_FILE_NOT_FOUND) r = ERROR_SUCCESS;
    }
    return r == ERROR_SUCCESS ? 0 : flash_win_put(L"refusé par le système", error, cap);
}

void flash_login_open_settings(void) {
    ShellExecuteW(NULL, L"open", L"ms-settings:startupapps", NULL, NULL, SW_SHOWNORMAL);
}

void flash_watch_launch(void) {
    bool by_login = wcsstr(GetCommandLineW(), L"--autostart") != NULL;
    flash_push_event(EVENT_LAUNCHED, by_login ? 1 : 0, 0, NULL, 0);
}

// ---- Une seule instance ----

static HANDLE g_only, g_knock;

static DWORD WINAPI listen_for_second(void *unused) {
    (void)unused;
    while (WaitForSingleObject(g_knock, INFINITE) == WAIT_OBJECT_0) flash_push_event(EVENT_SECOND, 0, 0, NULL, 0);
    return 0;
}

// 1 si cette copie est la seule ; sinon prévient la première et rend 0.
uint32_t flash_instance_claim(const uint8_t *path, size_t path_len, const uint8_t *name, size_t name_len) {
    // Le verrou suit le dossier : l'essai et l'app installée ne se gênent pas.
    uint64_t seed = 1469598103934665603ull;
    for (size_t i = 0; i < path_len; i++) seed = (seed ^ path[i]) * 1099511628211ull;
    wchar_t *id = flash_win_wide(name, name_len);
    if (id == NULL) return 1;
    wchar_t only[256], knock[256];
    swprintf(only, 256, L"Local\\%.120ls.%016llx.only", id, (unsigned long long)seed);
    swprintf(knock, 256, L"Local\\%.120ls.%016llx.knock", id, (unsigned long long)seed);
    free(id);
    HANDLE event = CreateEventW(NULL, FALSE, FALSE, knock);
    HANDLE mutex = CreateMutexW(NULL, FALSE, only);
    // Verrou impossible à poser : mieux vaut démarrer que ne rien faire.
    if (mutex == NULL || event == NULL) return 1;
    if (GetLastError() == ERROR_ALREADY_EXISTS) {
        // La première aura le droit de passer devant.
        AllowSetForegroundWindow(ASFW_ANY);
        SetEvent(event);
        CloseHandle(event);
        CloseHandle(mutex);
        return 0;
    }
    g_only = mutex;
    if (g_knock == NULL) {
        g_knock = event;
        HANDLE thread = CreateThread(NULL, 0, listen_for_second, NULL, 0, NULL);
        if (thread != NULL) CloseHandle(thread);
    }
    return 1;
}

void flash_instance_release(void) {
    if (g_only != NULL) CloseHandle(g_only);
    g_only = NULL;
}

// La seconde copie frappe déjà à la porte ouverte par `flash_instance_claim`.
void flash_watch_reopen(void) {}

// ---- Apparence et fenêtres ----

uint32_t flash_system_dark(void) {
    DWORD light = 1, size = sizeof light;
    RegGetValueW(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize", L"AppsUseLightTheme", RRF_RT_REG_DWORD, NULL, &light, &size);
    return light == 0 ? 1u : 0u;
}

// « Effets d'animation », dans Accessibilité > Effets visuels.
uint32_t flash_reduced_motion(void) {
    BOOL moves = TRUE;
    if (!SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, &moves, 0)) return 0;
    return moves ? 0u : 1u;
}

void flash_watch_appearance(void) { (void)host_window(); }

// Une fenêtre a son bouton dans la barre des tâches tant qu'elle est ouverte :
// rien à régler.
void flash_set_dock_visible(uint32_t visible) { (void)visible; }

static BOOL CALLBACK find_main(HWND window, LPARAM user) {
    DWORD pid = 0;
    GetWindowThreadProcessId(window, &pid);
    if (pid != GetCurrentProcessId() || !IsWindowVisible(window)) return TRUE;
    if ((GetWindowLongPtrW(window, GWL_EXSTYLE) & (WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)) != 0) return TRUE;
    *(HWND *)user = window;
    return FALSE;
}

static HWND main_window(void) {
    HWND found = NULL;
    EnumWindows(find_main, (LPARAM)&found);
    return found;
}

// Rend la main à l'app d'avant.
void flash_hide_app(void) {
    HWND window = main_window();
    if (window != NULL) ShowWindowAsync(window, SW_MINIMIZE);
}

void flash_activate_app(void) {
    HWND window = main_window();
    if (window == NULL) return;
    if (IsIconic(window)) ShowWindow(window, SW_RESTORE);
    if (SetForegroundWindow(window)) return;
    // Windows refuse de voler la place : on s'attache un instant à qui l'a.
    DWORD front = GetWindowThreadProcessId(GetForegroundWindow(), NULL), me = GetCurrentThreadId();
    if (front != 0 && front != me && AttachThreadInput(me, front, TRUE)) {
        BringWindowToTop(window);
        SetForegroundWindow(window);
        AttachThreadInput(me, front, FALSE);
    }
}
