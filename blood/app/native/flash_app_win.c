// Ce que `ui` ne sait pas faire sur Windows, et rien d'autre : la barre de titre
// sombre, le fichier lâché sur la fenêtre, les deux boîtes de fichier, l'écran où
// poser les bandes, et le veilleur du modèle.
//
// Ce qui arrive de là est rangé dans une file ; on ne rappelle jamais Blood.
#define _WIN32_WINNT 0x0A00
#define NTDDI_VERSION 0x0A000000
#include <windows.h>
#include <commdlg.h>
#include <dwmapi.h>
#include <shellapi.h>
#include <shellscalingapi.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

// Du pont Windows (`flash.mac`), dont ce paquet dépend.
void flash_win_ui_thread(void);
void flash_win_wake_ui(void);
uint32_t flash_win_awake(void);
uint64_t flash_win_put(const wchar_t *text, uint8_t *out, size_t cap);
wchar_t *flash_win_wide(const uint8_t *text, size_t len);

enum { kQuit = 1, kHoverOn = 2, kHoverOff = 3, kDrop = 4, kPicked = 5, kSaved = 6 };

// ---- La file ----

#define SAID 64
static struct {
    uint32_t kind;
    wchar_t *text;
} g_said[SAID];
static uint32_t g_head, g_count;
static SRWLOCK g_lock = SRWLOCK_INIT;

int32_t flash_app_fd(void) { return -1; }
void flash_app_wake(void) { flash_win_wake_ui(); }
void flash_app_drain(void) {}
uint32_t flash_app_awake(void) { return flash_win_awake(); }

static void push(uint32_t kind, const wchar_t *text) {
    wchar_t *copy = _wcsdup(text);
    AcquireSRWLockExclusive(&g_lock);
    if (copy != NULL && g_count < SAID) {
        uint32_t at = (g_head + g_count) % SAID;
        g_said[at].kind = kind;
        g_said[at].text = copy;
        g_count++;
        copy = NULL;
    }
    ReleaseSRWLockExclusive(&g_lock);
    free(copy);
    flash_win_wake_ui();
}

uint32_t flash_app_next(uint8_t *text, size_t cap, uint32_t *len, size_t len_n) {
    if (len_n < 1) return 0;
    uint32_t kind = 0;
    wchar_t *said = NULL;
    AcquireSRWLockExclusive(&g_lock);
    if (g_count > 0) {
        kind = g_said[g_head].kind;
        said = g_said[g_head].text;
        g_said[g_head].text = NULL;
        g_head = (g_head + 1) % SAID;
        g_count--;
    }
    ReleaseSRWLockExclusive(&g_lock);
    len[0] = said != NULL ? (uint32_t)flash_win_put(said, text, cap) : 0;
    free(said);
    return kind;
}

void flash_app_setenv(const char *name, const char *value) {
    (void)_putenv_s(name, value);
    (void)SetEnvironmentVariableA(name, value);
}

// ---- Fin ----

static DWORD WINAPI gone(void *ms) {
    Sleep((DWORD)(uintptr_t)ms);
    TerminateProcess(GetCurrentProcess(), 0);
    return 0;
}

// Tout est enregistré, il ne reste qu'à défaire les fenêtres. Windows s'y fige
// parfois sans carte graphique : l'app quittée ne doit pas rester là, cachée.
void flash_app_gone_within(uint32_t ms) {
    HANDLE thread = CreateThread(NULL, 0, gone, (void *)(uintptr_t)ms, 0, NULL);
    if (thread != NULL) CloseHandle(thread);
}

// ---- Fenêtres ----

typedef struct {
    const wchar_t *title;
    HWND found;
} Search;

static BOOL CALLBACK titled(HWND window, LPARAM user) {
    Search *s = (Search *)user;
    DWORD pid = 0;
    wchar_t title[128];
    GetWindowThreadProcessId(window, &pid);
    // Pas GetWindowText : pour nos propres fenêtres il attend le fil qui les tient,
    // sans limite, et des bibliothèques en ouvrent sur des fils qui n'écoutent pas.
    if (pid != GetCurrentProcessId() || InternalGetWindowText(window, title, 128) == 0 || wcscmp(title, s->title) != 0) return TRUE;
    // Celle à l'écran d'abord : une fenêtre fermée reste un moment dans la liste.
    if (s->found == NULL || IsWindowVisible(window)) s->found = window;
    return IsWindowVisible(window) ? FALSE : TRUE;
}

static HWND window_titled(const uint8_t *title, size_t n) {
    Search s = { .title = flash_win_wide(title, n) };
    if (s.title == NULL) return NULL;
    EnumWindows(titled, (LPARAM)&s);
    free((void *)s.title);
    return s.found;
}

// Appelé au départ, sur le fil de l'interface : c'est lui qu'on réveillera.
// Windows n'a pas de Cmd+Q : on quitte par le menu de l'icône.
void flash_app_hook_quit(void) { flash_win_ui_thread(); }

// Les bandes apparaissent et partent d'un coup : `ui` tient leur transparence.
void flash_app_hook_fade(void) {}
void flash_app_fade(const uint8_t *title, size_t n, uint32_t visible) { (void)title; (void)n; (void)visible; }
void flash_app_alpha(const uint8_t *title, size_t n, uint32_t percent) { (void)title; (void)n; (void)percent; }
void flash_app_lights(const uint8_t *title, size_t n) { (void)title; (void)n; }
void flash_app_menu(const uint8_t *key, size_t n) { (void)key; (void)n; }
// `ui` pose bien ses fenêtres sur Windows.
void flash_app_place(const uint8_t *title, size_t n, double x, double y) { (void)title; (void)n; (void)x; (void)y; }
// Aucune liste d'autorisations où tirer l'app.
uint32_t flash_app_drag(const uint8_t *title, size_t n, const uint8_t *path, size_t path_n) { (void)title; (void)n; (void)path; (void)path_n; return 0; }

uint32_t flash_app_describe(const uint8_t *title, size_t n, double *out, size_t out_n) {
    HWND window = window_titled(title, n);
    RECT r;
    if (window == NULL || out_n < 9 || !GetWindowRect(window, &r)) return 0;
    LONG_PTR style = GetWindowLongPtrW(window, GWL_EXSTYLE);
    out[0] = r.left;
    out[1] = r.top;
    out[2] = r.right - r.left;
    out[3] = r.bottom - r.top;
    out[4] = IsWindowVisible(window) ? 1 : 0;
    out[5] = (style & WS_EX_TRANSPARENT) != 0 ? 1 : 0;
    out[6] = GetForegroundWindow() == window ? 1 : 0;
    out[7] = (style & WS_EX_TOPMOST) != 0 ? 1 : 0;
    out[8] = 1;
    return 1;
}

void flash_app_appearance(const uint8_t *title, size_t n, uint32_t dark) {
    HWND window = window_titled(title, n);
    BOOL on = dark != 0;
    // DWMWA_USE_IMMERSIVE_DARK_MODE, absent des anciens en-têtes.
    if (window != NULL) DwmSetWindowAttribute(window, 20, &on, sizeof on);
}

// ---- Fichier lâché sur la fenêtre ----

static WNDPROC g_before;
static wchar_t *g_extensions;

static bool accepted(const wchar_t *path) {
    const wchar_t *dot = wcsrchr(path, L'.');
    if (dot == NULL || g_extensions == NULL) return false;
    size_t n = wcslen(dot + 1);
    for (const wchar_t *at = g_extensions; *at != 0;) {
        const wchar_t *end = wcschr(at, L',');
        size_t len = end != NULL ? (size_t)(end - at) : wcslen(at);
        if (len == n && _wcsnicmp(at, dot + 1, n) == 0) return true;
        if (end == NULL) break;
        at = end + 1;
    }
    return false;
}

static LRESULT CALLBACK on_drop(HWND window, UINT what, WPARAM w, LPARAM l) {
    if (what == WM_DROPFILES) {
        HDROP drop = (HDROP)w;
        UINT count = DragQueryFileW(drop, 0xFFFFFFFF, NULL, 0);
        for (UINT i = 0; i < count; i++) {
            wchar_t path[2048];
            if (DragQueryFileW(drop, i, path, 2048) > 0 && accepted(path)) {
                push(kDrop, path);
                break;
            }
        }
        DragFinish(drop);
        return 0;
    }
    return CallWindowProcW(g_before, window, what, w, l);
}

void flash_app_drop(const uint8_t *title, size_t n, const uint8_t *exts, size_t exts_n) {
    HWND window = window_titled(title, n);
    wchar_t *list = flash_win_wide(exts, exts_n);
    if (window == NULL || list == NULL) {
        free(list);
        return;
    }
    free(g_extensions);
    g_extensions = list;
    if ((WNDPROC)GetWindowLongPtrW(window, GWLP_WNDPROC) != on_drop) g_before = (WNDPROC)SetWindowLongPtrW(window, GWLP_WNDPROC, (LONG_PTR)on_drop);
    DragAcceptFiles(window, TRUE);
}

// ---- Boîtes de fichier ----

typedef struct {
    HWND owner;
    bool save;
    wchar_t path[2048], filter[512];
} Dialog;

static DWORD WINAPI ask_file(void *user) {
    Dialog *d = user;
    OPENFILENAMEW o = { .lStructSize = sizeof o, .hwndOwner = d->owner, .lpstrFilter = d->filter, .lpstrFile = d->path, .nMaxFile = 2048 };
    o.Flags = OFN_EXPLORER | OFN_NOCHANGEDIR | (d->save ? OFN_OVERWRITEPROMPT | OFN_PATHMUSTEXIST : OFN_FILEMUSTEXIST | OFN_HIDEREADONLY);
    o.lpstrTitle = d->save ? L"Exporter les enregistrements" : L"Transcrire un fichier";
    o.lpstrDefExt = d->save ? L"zip" : NULL;
    if (d->save ? GetSaveFileNameW(&o) : GetOpenFileNameW(&o)) push(d->save ? kSaved : kPicked, d->path);
    free(d);
    return 0;
}

static void show_dialog(Dialog *d) {
    // Sur un fil à part : l'app continue de vivre derrière la boîte.
    HANDLE thread = CreateThread(NULL, 0, ask_file, d, 0, NULL);
    if (thread != NULL) CloseHandle(thread);
    else free(d);
}

// « nom\0*.a;*.b\0\0 », la forme que Windows attend.
static void set_filter(Dialog *d, const wchar_t *name, const wchar_t *exts) {
    size_t at = 0, room = sizeof d->filter / sizeof *d->filter - 2;
    for (; *name != 0 && at < room; name++) d->filter[at++] = *name;
    d->filter[at++] = 0;
    while (*exts != 0 && at + 3 < room) {
        d->filter[at++] = L'*';
        d->filter[at++] = L'.';
        while (*exts != 0 && *exts != L',' && at + 1 < room) d->filter[at++] = *exts++;
        if (*exts == L',') {
            exts++;
            d->filter[at++] = L';';
        }
    }
    d->filter[at++] = 0;
    d->filter[at] = 0;
}

void flash_app_pick(const uint8_t *window, size_t window_n, const uint8_t *exts, size_t exts_n) {
    Dialog *d = calloc(1, sizeof *d);
    wchar_t *list = flash_win_wide(exts, exts_n);
    if (d == NULL || list == NULL) {
        free(d);
        free(list);
        return;
    }
    d->owner = window_titled(window, window_n);
    set_filter(d, L"Audio", list);
    free(list);
    show_dialog(d);
}

void flash_app_save(const uint8_t *window, size_t window_n, const uint8_t *name, size_t name_n) {
    Dialog *d = calloc(1, sizeof *d);
    wchar_t *wide = flash_win_wide(name, name_n);
    if (d == NULL || wide == NULL) {
        free(d);
        free(wide);
        return;
    }
    d->owner = window_titled(window, window_n);
    d->save = true;
    wcsncpy(d->path, wide, 2047);
    free(wide);
    set_filter(d, L"Archive zip", L"zip");
    show_dialog(d);
}

// ---- Écran ----

// La hauteur de l'écran principal, puis la place libre (sans la barre des
// tâches) de celui où est la souris : points de `ui`, origine en haut à gauche.
void flash_app_screen(double *out, size_t n) {
    if (n < 5) return;
    for (size_t i = 0; i < n; i++) out[i] = 0;
    POINT mouse = { 0, 0 };
    GetCursorPos(&mouse);
    HMONITOR all[2] = { MonitorFromPoint((POINT){ 0, 0 }, MONITOR_DEFAULTTOPRIMARY), MonitorFromPoint(mouse, MONITOR_DEFAULTTONEAREST) };
    for (int i = 0; i < 2; i++) {
        MONITORINFO info = { .cbSize = sizeof info };
        UINT x = 96, y = 96;
        if (!GetMonitorInfoW(all[i], &info)) return;
        if (GetDpiForMonitor(all[i], MDT_EFFECTIVE_DPI, &x, &y) != S_OK || x < 48) x = 96;
        double scale = x / 96.0;
        RECT whole = info.rcMonitor, open = info.rcWork;
        if (i == 0) {
            out[0] = (whole.bottom - whole.top) / scale;
            continue;
        }
        out[1] = whole.left + (open.left - whole.left) / scale;
        out[2] = whole.top + (open.top - whole.top) / scale;
        out[3] = (open.right - open.left) / scale;
        out[4] = (open.bottom - open.top) / scale;
    }
}

// ---- Le veilleur du modèle ----

static DWORD WINAPI wait_for_end(void *unused) {
    (void)unused;
    // L'app tient l'autre bout : il se ferme avec elle, même brutalement.
    uint8_t sink[64];
    DWORD n = 0;
    HANDLE in = GetStdHandle(STD_INPUT_HANDLE);
    while (ReadFile(in, sink, sizeof sink, &n, NULL) && n > 0) {
    }
    ExitProcess(0);
}

// `zedriver.exe head <programme> <options…>` : lance le modèle et disparaît avec
// lui, ou l'emporte. Il pèse plusieurs Go : rien ne doit rester derrière l'app.
uint32_t flash_app_watch(void) {
    const wchar_t *line = GetCommandLineW();
    // Saute notre nom, puis « head ».
    for (int skip = 0; skip < 2; skip++) {
        bool quoted = false;
        while (*line != 0 && (quoted || *line != L' ')) {
            if (*line == L'"') quoted = !quoted;
            line++;
        }
        while (*line == L' ') line++;
    }
    if (*line == 0) return 2;
    HANDLE job = CreateJobObjectW(NULL, NULL);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits = { 0 };
    limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if (job == NULL || !SetInformationJobObject(job, JobObjectExtendedLimitInformation, &limits, sizeof limits)) return 3;
    wchar_t *command = _wcsdup(line);
    STARTUPINFOW start = { .cb = sizeof start };
    PROCESS_INFORMATION child = { 0 };
    if (command == NULL || !CreateProcessW(NULL, command, NULL, NULL, FALSE, CREATE_NO_WINDOW | CREATE_SUSPENDED, NULL, NULL, &start, &child)) return 4;
    if (!AssignProcessToJobObject(job, child.hProcess)) {
        TerminateProcess(child.hProcess, 1);
        return 5;
    }
    ResumeThread(child.hThread);
    HANDLE watch = CreateThread(NULL, 0, wait_for_end, NULL, 0, NULL);
    if (watch == NULL) return 6;
    WaitForSingleObject(child.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(child.hProcess, &code);
    return code;
}
