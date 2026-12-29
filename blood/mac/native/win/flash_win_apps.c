// Les apps du menu Démarrer : les lister, les ouvrir, reconnaître celle qui est
// devant, la fermer.
#include "flash_win.h"
#include <appmodel.h>
#include <propsys.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shobjidl.h>
#include <stdlib.h>
#include <string.h>
#include <winreg.h>

static const GUID kAppsFolder = { 0x1e87508d, 0x89c2, 0x42f0, { 0x8a, 0x7e, 0x64, 0x5a, 0x0f, 0x50, 0xca, 0x58 } };
static const GUID kIShellItem = { 0x43826d1e, 0xe718, 0x42ee, { 0xbc, 0x55, 0xa1, 0xe2, 0x61, 0xc3, 0x7b, 0xfe } };
static const GUID kIShellItem2 = { 0x7e9fb0d3, 0x919f, 0x4307, { 0xab, 0x2e, 0x9b, 0x18, 0x60, 0x31, 0x0c, 0x93 } };
static const GUID kIEnumShellItems = { 0x70629033, 0xe363, 0x4a28, { 0xa5, 0x67, 0x0d, 0xb7, 0x80, 0x06, 0xe6, 0xd7 } };
static const GUID kEnumItems = { 0x94f60519, 0x2850, 0x4924, { 0xaa, 0x5a, 0xd1, 0x5e, 0x84, 0x86, 0x80, 0x39 } };
static const GUID kIPropertyStore = { 0x886d8eeb, 0x8cf2, 0x4446, { 0x8d, 0x02, 0xcd, 0xba, 0x1d, 0xbd, 0xcf, 0x99 } };
static const PROPERTYKEY kTarget = { { 0xb9b4b3fc, 0x2b51, 0x4a42, { 0xb5, 0xd8, 0x32, 0x41, 0x46, 0xaf, 0xcf, 0x25 } }, 2 };
static const PROPERTYKEY kAppId = { { 0x9f4c2855, 0x9f79, 0x4b39, { 0xa8, 0xd0, 0xe1, 0xd4, 0x2d, 0xe1, 0xd5, 0xf3 } }, 5 };

// Ce que la dernière liste a appris : le programme derrière chaque identifiant.
typedef struct {
    wchar_t *id, *program;
} Known;

static Known *g_known;
static size_t g_known_n;
static SRWLOCK g_known_lock = SRWLOCK_INIT;

static void forget(Known *all, size_t n) {
    for (size_t i = 0; i < n; i++) {
        free(all[i].id);
        free(all[i].program);
    }
    free(all);
}

// Une app candidate, avant écriture de la liste : le nom montré, l'identifiant
// qui l'ouvre, et le programme derrière (pour se retrouver devant une fenêtre).
typedef struct {
    wchar_t *name, *id, *program;
} Candidate;

typedef struct {
    Candidate *all;
    size_t n, room;
} Candidates;

static wchar_t *dupw(const wchar_t *s) {
    return s != NULL ? _wcsdup(s) : NULL;
}

static bool same_text(const wchar_t *a, const wchar_t *b) {
    return a != NULL && b != NULL && _wcsicmp(a, b) == 0;
}

static bool ends_with_exe(const wchar_t *p) {
    size_t n = p != NULL ? wcslen(p) : 0;
    return n >= 4 && _wcsicmp(p + n - 4, L".exe") == 0;
}

// Déjà dans la liste, par identifiant ou par programme ? Une même app arrive
// des trois sources : le dossier Applications, un raccourci, le registre.
static bool candidate_present(const Candidates *c, const wchar_t *id, const wchar_t *program) {
    for (size_t i = 0; i < c->n; i++) {
        if (same_text(c->all[i].id, id)) return true;
        if (program != NULL && same_text(c->all[i].program, program)) return true;
    }
    return false;
}

// Prend possession des trois textes, même quand il les refuse (vide, doublon).
static void add_candidate(Candidates *c, wchar_t *name, wchar_t *id, wchar_t *program) {
    if (name == NULL || id == NULL || name[0] == 0 || id[0] == 0 ||
        candidate_present(c, id, program)) {
        free(name);
        free(id);
        free(program);
        return;
    }
    if (c->n == c->room) {
        size_t bigger = c->room == 0 ? 128 : c->room * 2;
        Candidate *grown = realloc(c->all, bigger * sizeof *grown);
        if (grown == NULL) {
            free(name);
            free(id);
            free(program);
            return;
        }
        c->all = grown;
        c->room = bigger;
    }
    c->all[c->n++] = (Candidate){ .name = name, .id = id, .program = program };
}

static void free_candidates(Candidates *c) {
    for (size_t i = 0; i < c->n; i++) {
        free(c->all[i].name);
        free(c->all[i].id);
        free(c->all[i].program);
    }
    free(c->all);
    c->all = NULL;
    c->n = 0;
    c->room = 0;
}

// Une valeur texte du registre, à rendre avec `free` (NULL : absente).
static wchar_t *registry_text(HKEY key, const wchar_t *value) {
    DWORD type = 0, bytes = 0;
    if (RegQueryValueExW(key, value, NULL, &type, NULL, &bytes) != ERROR_SUCCESS) return NULL;
    if ((type != REG_SZ && type != REG_EXPAND_SZ) || bytes < sizeof(wchar_t) || bytes > 8192) return NULL;
    wchar_t *raw = malloc((size_t)bytes + sizeof(wchar_t));
    if (raw == NULL) return NULL;
    if (RegQueryValueExW(key, value, NULL, NULL, (BYTE *)raw, &bytes) != ERROR_SUCCESS) {
        free(raw);
        return NULL;
    }
    raw[bytes / sizeof(wchar_t)] = 0;
    if (type == REG_EXPAND_SZ) {
        wchar_t wide[1024];
        if (ExpandEnvironmentStringsW(raw, wide, 1024) > 0 && wide[0] != 0) {
            free(raw);
            return _wcsdup(wide);
        }
    }
    return raw;
}

// Un entier du registre (rend -1 : absent ou d'un autre type).
static long registry_number(HKEY key, const wchar_t *value) {
    DWORD type = 0, data = 0, bytes = sizeof data;
    if (RegQueryValueExW(key, value, NULL, &type, (BYTE *)&data, &bytes) != ERROR_SUCCESS ||
        (type != REG_DWORD && type != REG_DWORD_BIG_ENDIAN) || bytes != sizeof(DWORD)) {
        return -1;
    }
    return (long)data;
}

// « "C:\chemin\app.exe", 0 » : garde le chemin de l'exécutable, sans l'icône.
static wchar_t *program_of_icon(wchar_t *icon) {
    wchar_t *comma = wcschr(icon, L',');
    if (comma != NULL) *comma = 0;
    wchar_t *p = icon;
    while (*p == L' ') p++;
    size_t len = wcslen(p);
    while (len > 0 && p[len - 1] == L' ') len--;
    if (len >= 2 && p[0] == L'"' && p[len - 1] == L'"') {
        p[len - 1] = 0;
        p++;
        len -= 2;
    }
    p[len] = 0;
    return ends_with_exe(p) && GetFileAttributesW(p) != INVALID_FILE_ATTRIBUTES ? p : NULL;
}

// Le registre des programmes installés : beaucoup d'apps (Spotify, les apps
// portables) n'ont aucun raccourci, et le dossier Applications ne les voit pas.
static void add_registry_apps(Candidates *c) {
    static const wchar_t *roots[] = {
        L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall",
        L"Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall",
    };
    const HKEY hives[2] = { HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE };
    for (size_t r = 0; r < sizeof roots / sizeof *roots; r++) {
        for (size_t h = 0; h < 2; h++) {
            HKEY key;
            if (RegOpenKeyExW(hives[h], roots[r], 0, KEY_READ, &key) != ERROR_SUCCESS) continue;
            DWORD subs = 0, longest = 0;
            if (RegQueryInfoKeyW(key, NULL, NULL, NULL, &subs, &longest, NULL, NULL, NULL, NULL, NULL, NULL) == ERROR_SUCCESS) {
                wchar_t sub[512];
                for (DWORD i = 0; i < subs; i++) {
                    DWORD len = sizeof sub / sizeof *sub;
                    if (RegEnumKeyExW(key, i, sub, &len, NULL, NULL, NULL, NULL) != ERROR_SUCCESS) continue;
                    HKEY one;
                    if (RegOpenKeyExW(key, sub, 0, KEY_READ, &one) != ERROR_SUCCESS) continue;
                    // Composants système, mises à jour cachées, paquets MSI : rien à ouvrir.
                    if (registry_number(one, L"SystemComponent") == 1 ||
                        registry_number(one, L"WindowsInstaller") > 0) {
                        RegCloseKey(one);
                        continue;
                    }
                    wchar_t *name = registry_text(one, L"DisplayName");
                    wchar_t *icon = registry_text(one, L"DisplayIcon");
                    wchar_t *path = icon != NULL ? program_of_icon(icon) : NULL;
                    if (name != NULL && path != NULL && wcsstr(name, L"uninstall") == NULL &&
                        wcsstr(name, L"Uninstall") == NULL && wcsstr(name, L"Désinstaller") == NULL) {
                        add_candidate(c, name, dupw(path), dupw(path));
                        name = NULL;
                    }
                    free(name);
                    free(icon);
                    RegCloseKey(one);
                }
            }
            RegCloseKey(key);
        }
    }
}

// Les raccourcis d'un dossier du menu Démarrer, et de ses dossiers enfants.
static void add_menu_items(IEnumShellItems *all, Candidates *c, int depth);

static void add_menu_folder(IShellItem *folder, Candidates *c, int depth) {
    IEnumShellItems *all = NULL;
    if (SUCCEEDED(IShellItem_BindToHandler(folder, NULL, &kEnumItems, &kIEnumShellItems, (void **)&all))) {
        add_menu_items(all, c, depth);
        IEnumShellItems_Release(all);
    }
}

static void add_menu_items(IEnumShellItems *all, Candidates *c, int depth) {
    IShellItem *item = NULL;
    while (IEnumShellItems_Next(all, 1, &item, NULL) == S_OK) {
        LPWSTR name = NULL, target = NULL;
        IShellItem_GetDisplayName(item, SIGDN_NORMALDISPLAY, &name);
        IShellItem2 *more = NULL;
        if (SUCCEEDED(IShellItem_QueryInterface(item, &kIShellItem2, (void **)&more))) {
            IShellItem2_GetString(more, &kTarget, &target);
            IShellItem2_Release(more);
        }
        if (ends_with_exe(target) && GetFileAttributesW(target) != INVALID_FILE_ATTRIBUTES) {
            add_candidate(c, dupw(name), dupw(target), dupw(target));
        } else {
            SFGAOF flags = 0;
            if (depth > 1 && SUCCEEDED(IShellItem_GetAttributes(item, SFGAO_FOLDER, &flags)) &&
                (flags & SFGAO_FOLDER) != 0) {
                add_menu_folder(item, c, depth - 1);
            }
        }
        CoTaskMemFree(name);
        CoTaskMemFree(target);
        IShellItem_Release(item);
    }
}

// Les deux dossiers Programmes du menu Démarrer : le vrai chemin de l'exécutable
// derrière chaque raccourci, là où le dossier Applications peut n'en donner qu'un
// nom d'analyse.
static void add_start_menu(Candidates *c) {
    static const GUID kPrograms = { 0xa77f5d77, 0x2e2b, 0x44c3, { 0xa6, 0xa2, 0xab, 0xa6, 0x01, 0x05, 0x4a, 0x51 } };
    static const GUID kCommonPrograms = { 0x0139d44e, 0x6afe, 0x49f2, { 0x86, 0x90, 0x3d, 0xaf, 0xca, 0xe6, 0xff, 0xb8 } };
    const GUID *folders[2] = { &kPrograms, &kCommonPrograms };
    for (size_t f = 0; f < 2; f++) {
        IShellItem *root = NULL;
        if (SUCCEEDED(SHGetKnownFolderItem(folders[f], 0, NULL, &kIShellItem, (void **)&root))) {
            add_menu_folder(root, c, 2);
            IShellItem_Release(root);
        }
    }
}

// Une ligne « nom \t identifiant » par app ; rend les octets écrits. Trois
// sources réunies et dédoublonnées : le dossier Applications du menu Démarrer,
// les raccourcis des dossiers Programmes, le registre des programmes installés.
uint64_t flash_apps_list(uint8_t *out, size_t cap) {
    flash_win_com();
    Candidates c = { 0 };
    IShellItem *folder = NULL;
    IEnumShellItems *all = NULL;
    if (SUCCEEDED(SHGetKnownFolderItem(&kAppsFolder, 0, NULL, &kIShellItem, (void **)&folder))) {
        if (SUCCEEDED(IShellItem_BindToHandler(folder, NULL, &kEnumItems, &kIEnumShellItems, (void **)&all))) {
            IShellItem *item = NULL;
            while (IEnumShellItems_Next(all, 1, &item, NULL) == S_OK) {
                LPWSTR name = NULL, id = NULL, program = NULL;
                IShellItem_GetDisplayName(item, SIGDN_NORMALDISPLAY, &name);
                IShellItem_GetDisplayName(item, SIGDN_PARENTRELATIVEPARSING, &id);
                IShellItem2 *more = NULL;
                if (SUCCEEDED(IShellItem_QueryInterface(item, &kIShellItem2, (void **)&more))) {
                    IShellItem2_GetString(more, &kTarget, &program);
                    IShellItem2_Release(more);
                }
                add_candidate(&c, dupw(name), dupw(id), dupw(program));
                CoTaskMemFree(name);
                CoTaskMemFree(id);
                CoTaskMemFree(program);
                IShellItem_Release(item);
            }
            IEnumShellItems_Release(all);
        }
        IShellItem_Release(folder);
    }
    add_start_menu(&c);
    add_registry_apps(&c);
    // Une app disparue ne doit plus être proposée : le dossier Applications
    // garde parfois des entrées périmées après une désinstallation. Les
    // identifiants qui commencent par un dossier connu (« {GUID}\... ») se
    // résolvent par le Shell et ne se vérifient pas comme un chemin.
    for (size_t i = 0; i < c.n;) {
        wchar_t *id = c.all[i].id;
        bool chemin = id[0] == L'\\' || (id[0] != 0 && id[1] == L':');
        if (chemin && ends_with_exe(id) && GetFileAttributesW(id) == INVALID_FILE_ATTRIBUTES) {
            free(c.all[i].name);
            free(c.all[i].id);
            free(c.all[i].program);
            c.all[i] = c.all[c.n - 1];
            c.n--;
        } else {
            i++;
        }
    }
    Known *known = NULL;
    size_t n = 0, room = 0, used = 0;
    for (size_t i = 0; i < c.n; i++) {
        char line[2048];
        size_t a = flash_win_put(c.all[i].name, (uint8_t *)line, 900);
        if (a == 0 || a >= 900) continue;
        line[a] = '\t';
        size_t b = flash_win_put(c.all[i].id, (uint8_t *)line + a + 1, 1100);
        if (b == 0 || b >= 1100) continue;
        line[a + 1 + b] = '\n';
        size_t len = a + b + 2;
        if (used + len > cap) break;
        memcpy(out + used, line, len);
        used += len;
        if (n == room) {
            size_t bigger = room == 0 ? 128 : room * 2;
            Known *grown = realloc(known, bigger * sizeof *known);
            if (grown != NULL) {
                known = grown;
                room = bigger;
            }
        }
        if (n < room) known[n++] = (Known){ .id = dupw(c.all[i].id), .program = dupw(c.all[i].program) };
    }
    free_candidates(&c);
    AcquireSRWLockExclusive(&g_known_lock);
    Known *old = g_known;
    size_t old_n = g_known_n;
    g_known = known;
    g_known_n = n;
    ReleaseSRWLockExclusive(&g_known_lock);
    forget(old, old_n);
    return used;
}

// L'identifiant du menu Démarrer pour ce programme, s'il est connu.
static wchar_t *id_of(const wchar_t *program) {
    wchar_t *found = NULL;
    AcquireSRWLockShared(&g_known_lock);
    for (size_t i = 0; i < g_known_n && found == NULL; i++) {
        if (g_known[i].program != NULL && _wcsicmp(g_known[i].program, program) == 0) found = _wcsdup(g_known[i].id);
    }
    ReleaseSRWLockShared(&g_known_lock);
    return found;
}

static wchar_t *id_on(HWND window) {
    IPropertyStore *store = NULL;
    wchar_t *found = NULL;
    if (FAILED(SHGetPropertyStoreForWindow(window, &kIPropertyStore, (void **)&store))) return NULL;
    PROPVARIANT v;
    memset(&v, 0, sizeof v);
    if (SUCCEEDED(IPropertyStore_GetValue(store, &kAppId, &v)) && v.vt == VT_LPWSTR && v.pwszVal != NULL && v.pwszVal[0] != 0) found = _wcsdup(v.pwszVal);
    PropVariantClear(&v);
    IPropertyStore_Release(store);
    return found;
}

static bool listed(const wchar_t *id) {
    bool found = false;
    AcquireSRWLockShared(&g_known_lock);
    for (size_t i = 0; i < g_known_n && !found; i++) found = _wcsicmp(g_known[i].id, id) == 0;
    ReleaseSRWLockShared(&g_known_lock);
    return found;
}

wchar_t *flash_win_identity(HWND window) {
    if (window == NULL) return NULL;
    flash_win_com();
    // Dans l'ordre : ce que la fenêtre dit d'elle (Calculatrice, Chrome), ce que
    // le paquet du programme dit de lui (Bloc-notes), puis le programme.
    wchar_t *own = id_on(window);
    if (own != NULL && listed(own)) return own;
    DWORD pid = 0;
    GetWindowThreadProcessId(window, &pid);
    HANDLE process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    wchar_t *found = NULL;
    if (process != NULL) {
        wchar_t id[256], path[2048];
        UINT32 id_len = 256;
        DWORD path_len = 2048;
        if (GetApplicationUserModelId(process, &id_len, id) == ERROR_SUCCESS) found = _wcsdup(id);
        else if (QueryFullProcessImageNameW(process, 0, path, &path_len)) {
            found = id_of(path);
            if (found == NULL) {
                // Écrit comme sur Mac : Blood y cherche le nom après la dernière barre.
                for (wchar_t *p = path; *p != 0; p++) {
                    if (*p == L'\\') *p = L'/';
                }
                found = _wcsdup(path);
            }
        }
        CloseHandle(process);
    }
    if (found == NULL) return own;
    free(own);
    return found;
}

int32_t flash_front_app(uint8_t *path, size_t cap, uint64_t *len, size_t len_n) {
    HWND window = GetForegroundWindow();
    DWORD pid = 0;
    if (window == NULL || GetWindowThreadProcessId(window, &pid) == 0) return 0;
    wchar_t *id = flash_win_identity(window);
    uint64_t n = id != NULL ? flash_win_put(id, path, cap) : 0;
    free(id);
    if (len_n > 0) len[0] = n;
    return (int32_t)pid;
}

uint32_t flash_open_target(const uint8_t *target, size_t len) {
    wchar_t *id = flash_win_wide(target, len);
    if (id == NULL) return 0;
    flash_win_com();
    uint32_t ok = 0;
    // Un chemin d'exécutable s'ouvre directement ; les autres identifiants
    // passent par le dossier Applications. En échec, chacun essaie la forme
    // de l'autre.
    bool direct = id[0] == L'\\' || (id[0] != 0 && id[1] == L':');
    if (direct) {
        // Le premier plan passe à ce qui s'ouvre, pas à nous.
        AllowSetForegroundWindow(ASFW_ANY);
        ok = (INT_PTR)ShellExecuteW(NULL, L"open", id, NULL, NULL, SW_SHOWNORMAL) > 32 ? 1u : 0u;
    }
    if (!ok) {
        size_t room = wcslen(id) + 32;
        wchar_t *what = malloc(room * sizeof *what);
        if (what != NULL) {
            swprintf(what, room, L"shell:AppsFolder\\%ls", id);
            AllowSetForegroundWindow(ASFW_ANY);
            ok = (INT_PTR)ShellExecuteW(NULL, L"open", what, NULL, NULL, SW_SHOWNORMAL) > 32 ? 1u : 0u;
            free(what);
        }
    }
    free(id);
    return ok;
}

// Sur Windows, une app se désinstalle par `winget` (`removal.blood`).
uint32_t flash_trash(const uint8_t *path, size_t len) {
    (void)path;
    (void)len;
    return 0;
}

// Une adresse, un dossier ou un fichier, avec l'app de la personne. `reveal` :
// montré dans son dossier.
uint32_t flash_open_path(const uint8_t *path, size_t len, uint32_t reveal) {
    wchar_t *what = flash_win_wide(path, len);
    if (what == NULL) return 0;
    flash_win_com();
    bool address = wcsstr(what, L"://") != NULL || wcsncmp(what, L"ms-settings:", 12) == 0;
    if (!address) {
        for (wchar_t *p = what; *p != 0; p++) {
            if (*p == L'/') *p = L'\\';
        }
    }
    INT_PTR r;
    if (reveal && !address) {
        size_t room = wcslen(what) + 16;
        wchar_t *args = malloc(room * sizeof *args);
        if (args == NULL) {
            free(what);
            return 0;
        }
        swprintf(args, room, L"/select,\"%ls\"", what);
        r = (INT_PTR)ShellExecuteW(NULL, L"open", L"explorer.exe", args, NULL, SW_SHOWNORMAL);
        free(args);
    } else {
        r = (INT_PTR)ShellExecuteW(NULL, L"open", what, NULL, NULL, SW_SHOWNORMAL);
    }
    free(what);
    return r > 32 ? 1u : 0u;
}

typedef struct {
    const wchar_t *id;
    bool asked;
} Closing;

static BOOL CALLBACK close_if(HWND window, LPARAM user) {
    Closing *c = (Closing *)user;
    if (!IsWindowVisible(window) || GetWindow(window, GW_OWNER) != NULL || (GetWindowLongPtrW(window, GWL_EXSTYLE) & WS_EX_TOOLWINDOW) != 0) return TRUE;
    wchar_t *id = flash_win_identity(window);
    if (id != NULL && _wcsicmp(id, c->id) == 0 && PostMessageW(window, WM_CLOSE, 0, 0)) c->asked = true;
    free(id);
    return TRUE;
}

// Comme la croix de chaque fenêtre : l'app peut demander d'enregistrer.
uint32_t flash_quit_app(const uint8_t *path, size_t len) {
    wchar_t *id = flash_win_wide(path, len);
    if (id == NULL) return 0;
    Closing c = { .id = id };
    EnumWindows(close_if, (LPARAM)&c);
    free(id);
    return c.asked ? 1u : 0u;
}
