// Pont Windows de ZeDriver : temps, fenêtres, clavier, souris, presse-papier et
// sons. Les décisions sont prises en Blood.
#include "flash_win.h"
#include <mmsystem.h>
#include <objbase.h>
#include <shellscalingapi.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

// ---- Textes ----

uint64_t flash_win_put(const wchar_t *text, uint8_t *out, size_t cap) {
    if (text == NULL || out == NULL || cap == 0) return 0;
    int need = WideCharToMultiByte(CP_UTF8, 0, text, -1, NULL, 0, NULL, NULL);
    if (need <= 1) return 0;
    char *all = malloc((size_t)need);
    if (all == NULL) return 0;
    WideCharToMultiByte(CP_UTF8, 0, text, -1, all, need, NULL, NULL);
    size_t n = (size_t)need - 1;
    if (n > cap) {
        n = cap;
        while (n > 0 && ((uint8_t)all[n] & 0xC0u) == 0x80u) n--;
    }
    memcpy(out, all, n);
    free(all);
    return n;
}

wchar_t *flash_win_wide(const uint8_t *text, size_t len) {
    int n = len == 0 ? 0 : MultiByteToWideChar(CP_UTF8, 0, (const char *)text, (int)len, NULL, 0);
    wchar_t *out = malloc(((size_t)n + 1) * sizeof(wchar_t));
    if (out == NULL) return NULL;
    if (n > 0) MultiByteToWideChar(CP_UTF8, 0, (const char *)text, (int)len, out, n);
    out[n] = 0;
    return out;
}

void flash_win_com(void) {
    static _Thread_local bool ready;
    if (ready) return;
    ready = true;
    // Déjà ouvert autrement par ce fil : ce qui existe suffit.
    (void)CoInitializeEx(NULL, COINIT_MULTITHREADED);
}

// ---- Réveil de l'interface ----

static _Atomic uint32_t g_ui_thread;
static _Atomic uint32_t g_awake;

void flash_win_ui_thread(void) { atomic_store(&g_ui_thread, GetCurrentThreadId()); }

void flash_win_wake_ui(void) {
    atomic_store(&g_awake, 1);
    DWORD id = atomic_load(&g_ui_thread);
    if (id != 0) PostThreadMessageW(id, WM_NULL, 0, 0);
}

// 1 si quelque chose est arrivé depuis la dernière question.
uint32_t flash_win_awake(void) { return atomic_exchange(&g_awake, 0); }

// ---- Temps ----

int64_t flash_now_secs(void) { return (int64_t)time(NULL); }

uint64_t flash_monotonic_ms(void) { return GetTickCount64(); }

void flash_sleep_ms(uint64_t ms) { Sleep(ms > 0xFFFFFFFEu ? 0xFFFFFFFEu : (DWORD)ms); }

void flash_local_time(int64_t secs, int32_t *out, size_t n) {
    // FILETIME : intervalles de 100 ns depuis 1601.
    ULARGE_INTEGER ticks = { .QuadPart = (ULONGLONG)((secs + 11644473600LL) * 10000000LL) };
    FILETIME file = { .dwLowDateTime = ticks.LowPart, .dwHighDateTime = ticks.HighPart };
    SYSTEMTIME utc = { 0 }, here = { 0 };
    FileTimeToSystemTime(&file, &utc);
    SystemTimeToTzSpecificLocalTime(NULL, &utc, &here);
    int32_t all[6] = { here.wYear, here.wMonth, here.wDay, here.wHour, here.wMinute, here.wSecond };
    for (size_t i = 0; i < n && i < 6; i++) out[i] = all[i];
}

// ---- Écrans ----

static double scale_of(HMONITOR monitor) {
    UINT x = 96, y = 96;
    if (monitor == NULL || GetDpiForMonitor(monitor, MDT_EFFECTIVE_DPI, &x, &y) != S_OK || x < 48) return 1.0;
    return x / 96.0;
}

double flash_win_scale_at(LONG px, LONG py) {
    return scale_of(MonitorFromPoint((POINT){ px, py }, MONITOR_DEFAULTTONEAREST));
}

void flash_win_to_points(LONG px, LONG py, double *x, double *y) {
    HMONITOR monitor = MonitorFromPoint((POINT){ px, py }, MONITOR_DEFAULTTONEAREST);
    MONITORINFO info = { .cbSize = sizeof info };
    double scale = scale_of(monitor);
    if (monitor == NULL || !GetMonitorInfoW(monitor, &info)) info.rcMonitor = (RECT){ 0 };
    *x = info.rcMonitor.left + (px - info.rcMonitor.left) / scale;
    *y = info.rcMonitor.top + (py - info.rcMonitor.top) / scale;
}

typedef struct {
    double x, y;
    POINT at;
    bool found;
} Lookup;

static BOOL CALLBACK look_on(HMONITOR monitor, HDC dc, LPRECT rect, LPARAM user) {
    (void)dc;
    (void)rect;
    Lookup *l = (Lookup *)user;
    MONITORINFO info = { .cbSize = sizeof info };
    if (!GetMonitorInfoW(monitor, &info)) return TRUE;
    RECT r = info.rcMonitor;
    double scale = scale_of(monitor);
    if (l->x < r.left || l->y < r.top || l->x >= r.left + (r.right - r.left) / scale || l->y >= r.top + (r.bottom - r.top) / scale) return TRUE;
    l->at.x = r.left + (LONG)((l->x - r.left) * scale + 0.5);
    l->at.y = r.top + (LONG)((l->y - r.top) * scale + 0.5);
    l->found = true;
    return FALSE;
}

POINT flash_win_to_pixels(double x, double y) {
    Lookup l = { .x = x, .y = y, .at = { (LONG)x, (LONG)y } };
    EnumDisplayMonitors(NULL, NULL, look_on, (LPARAM)&l);
    return l.at;
}

// ---- Accord, fenêtres, système ----

// Windows laisse toute app écrire dans les autres : rien à demander.
uint32_t flash_can_type(void) { return 1; }
void flash_ask_to_type(void) {}

uint32_t flash_in_front(void) {
    DWORD pid = 0;
    GetWindowThreadProcessId(GetForegroundWindow(), &pid);
    return pid == GetCurrentProcessId() ? 1u : 0u;
}

uint32_t flash_mouse_down(void) {
    // Boutons échangés pour les gauchers : on lit le bouton physique qui clique.
    int key = GetSystemMetrics(SM_SWAPBUTTON) ? VK_RBUTTON : VK_LBUTTON;
    return (GetAsyncKeyState(key) & 0x8000) != 0 ? 1u : 0u;
}

// Rien à montrer dans les réglages du système : aucun accord n'y est demandé.
uint32_t flash_settings_window(double *out, size_t n) {
    (void)out;
    (void)n;
    return 0;
}

uint32_t flash_os_version(uint32_t *out, size_t n) {
    (void)out;
    (void)n;
    return 0;
}

uint64_t flash_executable(uint8_t *out, size_t cap) {
    wchar_t path[2048];
    DWORD n = GetModuleFileNameW(NULL, path, 2048);
    return n == 0 || n >= 2048 ? 0 : flash_win_put(path, out, cap);
}

uint64_t flash_bundle_id(uint8_t *out, size_t cap) {
    (void)out;
    (void)cap;
    return 0;
}

// ---- Clavier ----

#define COMMAND (1ull << 20)
#define OPTION (1ull << 19)
#define CONTROL (1ull << 18)
#define SHIFT (1ull << 17)
// Une touche déjà donnée en code Windows (`flash_key_for`).
#define DIRECT 0x1000u

WORD flash_win_key(uint32_t code) {
    if (code >= DIRECT) return (WORD)(code & 0xFFu);
    // Les positions du clavier Mac, dans l'ordre des codes. Les lettres suivent
    // la disposition de la personne : A est A, en AZERTY aussi.
    static const WORD keys[128] = {
        [0] = 'A', [1] = 'S', [2] = 'D', [3] = 'F', [4] = 'H', [5] = 'G', [6] = 'Z', [7] = 'X', [8] = 'C', [9] = 'V',
        [11] = 'B', [12] = 'Q', [13] = 'W', [14] = 'E', [15] = 'R', [16] = 'Y', [17] = 'T',
        [18] = '1', [19] = '2', [20] = '3', [21] = '4', [22] = '6', [23] = '5', [24] = VK_OEM_PLUS, [25] = '9',
        [26] = '7', [27] = VK_OEM_MINUS, [28] = '8', [29] = '0', [30] = VK_OEM_6, [31] = 'O', [32] = 'U', [33] = VK_OEM_4,
        [34] = 'I', [35] = 'P', [36] = VK_RETURN, [37] = 'L', [38] = 'J', [39] = VK_OEM_7, [40] = 'K', [41] = VK_OEM_1,
        [42] = VK_OEM_5, [43] = VK_OEM_COMMA, [44] = VK_OEM_2, [45] = 'N', [46] = 'M', [47] = VK_OEM_PERIOD,
        [48] = VK_TAB, [49] = VK_SPACE, [50] = VK_OEM_3, [51] = VK_BACK, [53] = VK_ESCAPE,
        [64] = VK_F17, [65] = VK_DECIMAL, [67] = VK_MULTIPLY, [69] = VK_ADD, [75] = VK_DIVIDE, [78] = VK_SUBTRACT,
        [79] = VK_F18, [80] = VK_F19,
        // Un pavé de PC n'a pas de « = » : Entrée y fait le total.
        [81] = VK_RETURN,
        [82] = VK_NUMPAD0, [83] = VK_NUMPAD1, [84] = VK_NUMPAD2, [85] = VK_NUMPAD3, [86] = VK_NUMPAD4, [87] = VK_NUMPAD5,
        [88] = VK_NUMPAD6, [89] = VK_NUMPAD7, [90] = VK_F20, [91] = VK_NUMPAD8, [92] = VK_NUMPAD9,
        [96] = VK_F5, [97] = VK_F6, [98] = VK_F7, [99] = VK_F3, [100] = VK_F8, [101] = VK_F9, [103] = VK_F11,
        [105] = VK_F13, [106] = VK_F16, [107] = VK_F14, [109] = VK_F10, [111] = VK_F12, [113] = VK_F15,
        [114] = VK_INSERT, [115] = VK_HOME, [116] = VK_PRIOR, [117] = VK_DELETE, [118] = VK_F4, [119] = VK_END,
        [120] = VK_F2, [121] = VK_NEXT, [122] = VK_F1, [123] = VK_LEFT, [124] = VK_RIGHT, [125] = VK_DOWN, [126] = VK_UP,
    };
    return code < 128 ? keys[code] : 0;
}

static bool extended(WORD key) {
    switch (key) {
        case VK_INSERT: case VK_DELETE: case VK_HOME: case VK_END: case VK_PRIOR: case VK_NEXT:
        case VK_LEFT: case VK_RIGHT: case VK_UP: case VK_DOWN: case VK_DIVIDE:
        case VK_RCONTROL: case VK_RMENU: case VK_LWIN: case VK_RWIN:
            return true;
        default:
            return false;
    }
}

static INPUT stroke(WORD key, bool down) {
    INPUT in = { .type = INPUT_KEYBOARD };
    in.ki.wVk = key;
    in.ki.wScan = (WORD)MapVirtualKeyW(key, MAPVK_VK_TO_VSC);
    in.ki.dwFlags = (down ? 0u : KEYEVENTF_KEYUP) | (extended(key) ? KEYEVENTF_EXTENDEDKEY : 0u);
    return in;
}

static INPUT unit(uint16_t code, bool down) {
    INPUT in = { .type = INPUT_KEYBOARD };
    in.ki.wScan = code;
    in.ki.dwFlags = KEYEVENTF_UNICODE | (down ? 0u : KEYEVENTF_KEYUP);
    return in;
}

static bool send_all(INPUT *all, UINT n) { return n == 0 || SendInput(n, all, sizeof *all) == n; }

// Les touches du raccourci encore enfoncées changeraient ce qu'on tape.
static UINT let_go(INPUT *out, uint64_t flags) {
    static const struct { WORD key; uint64_t wanted; } held[8] = {
        { VK_LCONTROL, COMMAND | CONTROL }, { VK_RCONTROL, COMMAND | CONTROL }, { VK_LSHIFT, SHIFT }, { VK_RSHIFT, SHIFT },
        { VK_LMENU, OPTION }, { VK_RMENU, OPTION }, { VK_LWIN, 0 }, { VK_RWIN, 0 },
    };
    UINT n = 0;
    for (int i = 0; i < 8; i++) {
        if ((flags & held[i].wanted) == 0 && (GetAsyncKeyState(held[i].key) & 0x8000) != 0) out[n++] = stroke(held[i].key, false);
    }
    return n;
}

static UINT modifiers(INPUT *out, uint64_t flags, bool down) {
    UINT n = 0;
    if ((flags & (COMMAND | CONTROL)) != 0) out[n++] = stroke(VK_LCONTROL, down);
    if ((flags & SHIFT) != 0) out[n++] = stroke(VK_LSHIFT, down);
    if ((flags & OPTION) != 0) out[n++] = stroke(VK_LMENU, down);
    return n;
}

uint32_t flash_post_key(uint32_t code, uint32_t down, uint64_t flags, const uint16_t *text, size_t len) {
    INPUT all[80];
    UINT n = 0;
    if (down) n += let_go(all, flags);
    if (len > 0) {
        for (size_t i = 0; i < len && n < 78; i++) {
            // Une fin de ligne écrite comme un caractère est ignorée par bien des
            // apps : c'est la touche qu'elles attendent.
            if (text[i] == '\n') all[n++] = stroke(VK_RETURN, down != 0);
            else if (text[i] != '\r') all[n++] = unit(text[i], down != 0);
        }
        return send_all(all, n) ? 1u : 0u;
    }
    WORD key = flash_win_key(code);
    if (key == 0) return 0;
    if (down) n += modifiers(all + n, flags, true);
    all[n++] = stroke(key, down != 0);
    if (!down) n += modifiers(all + n, flags, false);
    return send_all(all, n) ? 1u : 0u;
}

// Pour l'app `pid` seulement : si une autre est passée devant, rien ne part.
uint32_t flash_post_key_in(int32_t pid, uint32_t code, uint32_t down, uint64_t flags) {
    DWORD front = 0;
    GetWindowThreadProcessId(GetForegroundWindow(), &front);
    if (front != (DWORD)pid) return 0;
    // Le pavé numérique n'est pas un modificateur ici.
    flags &= COMMAND | OPTION | CONTROL | SHIFT;
    bool escape = flash_win_key(code) == VK_ESCAPE;
    if (escape && down) flash_win_hotkeys_pause(true);
    uint32_t ok = flash_post_key(code, down, flags, NULL, 0);
    if (escape && (!down || !ok)) {
        Sleep(30);
        flash_win_hotkeys_pause(false);
    }
    return ok;
}

int32_t flash_key_for(uint32_t letter) {
    HKL layout = GetKeyboardLayout(GetWindowThreadProcessId(GetForegroundWindow(), NULL));
    SHORT found = VkKeyScanExW((wchar_t)letter, layout);
    if (found == -1) return -1;
    return (int32_t)(DIRECT | ((uint32_t)found & 0xFFu));
}

// ---- Souris ----

static bool mouse(DWORD what, double x, double y, DWORD data) {
    POINT at = flash_win_to_pixels(x, y);
    LONG left = GetSystemMetrics(SM_XVIRTUALSCREEN), top = GetSystemMetrics(SM_YVIRTUALSCREEN);
    LONG w = GetSystemMetrics(SM_CXVIRTUALSCREEN), h = GetSystemMetrics(SM_CYVIRTUALSCREEN);
    if (w < 2 || h < 2) return false;
    INPUT in = { .type = INPUT_MOUSE };
    in.mi.dx = (LONG)(((int64_t)(at.x - left) * 65536 + w / 2) / w);
    in.mi.dy = (LONG)(((int64_t)(at.y - top) * 65536 + h / 2) / h);
    in.mi.mouseData = data;
    in.mi.dwFlags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK | what;
    bool ok = SendInput(1, &in, sizeof in) == 1;
    Sleep(15);
    return ok;
}

static DWORD button(bool down) {
    bool swapped = GetSystemMetrics(SM_SWAPBUTTON) != 0;
    if (down) return swapped ? MOUSEEVENTF_RIGHTDOWN : MOUSEEVENTF_LEFTDOWN;
    return swapped ? MOUSEEVENTF_RIGHTUP : MOUSEEVENTF_LEFTUP;
}

static bool click(double x, double y) {
    // Un bouton enfoncé est toujours relâché.
    bool down = mouse(button(true), x, y, 0);
    bool up = mouse(button(false), x, y, 0);
    return down && up;
}

uint32_t flash_click_at(double x, double y) { return mouse(0, x, y, 0) && click(x, y) ? 1u : 0u; }

uint32_t flash_double_click_at(double x, double y) {
    return mouse(0, x, y, 0) && click(x, y) && click(x, y) ? 1u : 0u;
}

uint32_t flash_mouse_at(double *out, size_t n) {
    POINT at;
    if (n < 2 || !GetCursorPos(&at)) return 0;
    flash_win_to_points(at.x, at.y, &out[0], &out[1]);
    return 1;
}

uint32_t flash_drag(double x, double y, double to_x, double to_y) {
    if (!mouse(0, x, y, 0) || !mouse(button(true), x, y, 0)) return 0;
    // Bien des apps ne commencent à glisser qu'après un temps et un petit trajet.
    Sleep(120);
    const int steps = 16;
    for (int i = 1; i <= steps; i++) {
        double t = (double)i / steps;
        mouse(0, x + (to_x - x) * t, y + (to_y - y) * t, 0);
    }
    Sleep(120);
    return mouse(button(false), to_x, to_y, 0) ? 1u : 0u;
}

// `lines` négatif : vers le bas de la page. Un cran de molette fait 3 lignes.
uint32_t flash_scroll(double x, double y, int32_t lines) {
    return mouse(0, x, y, 0) && mouse(MOUSEEVENTF_WHEEL, x, y, (DWORD)(lines * WHEEL_DELTA / 3)) ? 1u : 0u;
}

// ---- Presse-papier ----

// Un presse-papier à nous (les essais) reste dans le programme.
#define BOARDS 8
static struct { char name[64]; char *text; size_t len; } g_boards[BOARDS];
static SRWLOCK g_boards_lock = SRWLOCK_INIT;

static int board_at(const uint8_t *name, size_t len, bool make) {
    if (len == 0 || len >= sizeof g_boards[0].name) return -1;
    int empty = -1;
    for (int i = 0; i < BOARDS; i++) {
        if (g_boards[i].name[0] == 0) {
            if (empty < 0) empty = i;
        } else if (strlen(g_boards[i].name) == len && memcmp(g_boards[i].name, name, len) == 0) {
            return i;
        }
    }
    if (!make || empty < 0) return -1;
    memcpy(g_boards[empty].name, name, len);
    g_boards[empty].name[len] = 0;
    return empty;
}

static bool open_clipboard(void) {
    // Une autre app le tient souvent quelques millisecondes.
    for (int i = 0; i < 20; i++) {
        if (OpenClipboard(NULL)) return true;
        Sleep(10);
    }
    return false;
}

static bool clipboard_set(const uint8_t *text, size_t len) {
    wchar_t *wide = flash_win_wide(text, len);
    if (wide == NULL) return false;
    size_t bytes = (wcslen(wide) + 1) * sizeof(wchar_t);
    HGLOBAL block = GlobalAlloc(GMEM_MOVEABLE, bytes);
    void *into = block != NULL ? GlobalLock(block) : NULL;
    bool ok = false;
    if (into != NULL) {
        memcpy(into, wide, bytes);
        GlobalUnlock(block);
        if (open_clipboard()) {
            EmptyClipboard();
            ok = SetClipboardData(CF_UNICODETEXT, block) != NULL;
            CloseClipboard();
        }
    }
    if (!ok && block != NULL) GlobalFree(block);
    free(wide);
    return ok;
}

uint32_t flash_pasteboard_write(const uint8_t *name, size_t name_len, const uint8_t *text, size_t len) {
    if (name_len == 0) return clipboard_set(text, len) ? 1u : 0u;
    AcquireSRWLockExclusive(&g_boards_lock);
    int at = board_at(name, name_len, true);
    char *copy = at >= 0 ? malloc(len + 1) : NULL;
    if (copy != NULL) {
        memcpy(copy, text, len);
        free(g_boards[at].text);
        g_boards[at].text = copy;
        g_boards[at].len = len;
    }
    ReleaseSRWLockExclusive(&g_boards_lock);
    return copy != NULL ? 1u : 0u;
}

// Rend la taille du texte, -1 s'il n'y en a pas ; écrit ce qui tient.
int64_t flash_pasteboard_read(const uint8_t *name, size_t name_len, uint8_t *out, size_t cap) {
    int64_t n = -1;
    if (name_len > 0) {
        AcquireSRWLockShared(&g_boards_lock);
        int at = board_at(name, name_len, false);
        if (at >= 0 && g_boards[at].text != NULL) {
            size_t len = g_boards[at].len;
            if (cap > 0 && len > cap) len = cap;
            if (cap > 0) memcpy(out, g_boards[at].text, len);
            n = (int64_t)len;
        }
        ReleaseSRWLockShared(&g_boards_lock);
        return n;
    }
    if (!open_clipboard()) return -1;
    HANDLE block = GetClipboardData(CF_UNICODETEXT);
    const wchar_t *text = block != NULL ? GlobalLock(block) : NULL;
    if (text != NULL) {
        n = cap == 0 ? WideCharToMultiByte(CP_UTF8, 0, text, -1, NULL, 0, NULL, NULL) - 1 : (int64_t)flash_win_put(text, out, cap);
        GlobalUnlock(block);
    }
    CloseClipboard();
    return n;
}

void flash_pasteboard_release(const uint8_t *name, size_t len) {
    AcquireSRWLockExclusive(&g_boards_lock);
    int at = board_at(name, len, false);
    if (at >= 0) {
        free(g_boards[at].text);
        memset(&g_boards[at], 0, sizeof g_boards[at]);
    }
    ReleaseSRWLockExclusive(&g_boards_lock);
}

// ---- Sons ----

// Bit 8 : activés ; bits 0..7 : volume (70 au départ).
static _Atomic uint32_t g_sound = 256u | 70u;

void flash_sound_set(uint32_t enabled, uint32_t volume) {
    atomic_store(&g_sound, (enabled ? 256u : 0u) | (volume > 100u ? 100u : volume));
}

uint32_t flash_sound_get(void) { return atomic_load(&g_sound); }

static DWORD WINAPI play(void *wav) {
    PlaySoundW((LPCWSTR)wav, NULL, SND_MEMORY | SND_SYNC | SND_NODEFAULT);
    free(wav);
    return 0;
}

uint32_t flash_play_wav(const uint8_t *wav, size_t len) {
    if (len < 44 || waveOutGetNumDevs() == 0) return 0;
    uint8_t *copy = malloc(len);
    if (copy == NULL) return 0;
    memcpy(copy, wav, len);
    HANDLE thread = CreateThread(NULL, 0, play, copy, 0, NULL);
    if (thread == NULL) {
        free(copy);
        return 0;
    }
    CloseHandle(thread);
    return 1;
}
