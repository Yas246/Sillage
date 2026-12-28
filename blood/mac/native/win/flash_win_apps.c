// Les apps du menu Démarrer : les lister, les ouvrir, reconnaître celle qui est
// devant, la fermer. Et le volume du PC.
#include "flash_win.h"
#include <appmodel.h>
#include <endpointvolume.h>
#include <mmdeviceapi.h>
#include <propsys.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shobjidl.h>
#include <stdlib.h>
#include <string.h>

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

// Une ligne « nom \t identifiant » par app ; rend les octets écrits.
uint64_t flash_apps_list(uint8_t *out, size_t cap) {
    flash_win_com();
    IShellItem *folder = NULL;
    IEnumShellItems *all = NULL;
    if (FAILED(SHGetKnownFolderItem(&kAppsFolder, 0, NULL, &kIShellItem, (void **)&folder))) return 0;
    HRESULT r = IShellItem_BindToHandler(folder, NULL, &kEnumItems, &kIEnumShellItems, (void **)&all);
    IShellItem_Release(folder);
    if (FAILED(r)) return 0;
    Known *known = NULL;
    size_t n = 0, room = 0, used = 0;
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
        if (name != NULL && id != NULL && name[0] != 0 && id[0] != 0) {
            char line[2048];
            size_t a = flash_win_put(name, (uint8_t *)line, 900);
            line[a] = '\t';
            size_t b = flash_win_put(id, (uint8_t *)line + a + 1, 1100);
            line[a + 1 + b] = '\n';
            size_t len = a + b + 2;
            if (used + len <= cap) {
                memcpy(out + used, line, len);
                used += len;
            }
            if (n == room) {
                size_t bigger = room == 0 ? 128 : room * 2;
                Known *grown = realloc(known, bigger * sizeof *known);
                if (grown != NULL) {
                    known = grown;
                    room = bigger;
                }
            }
            if (n < room) known[n++] = (Known){ .id = _wcsdup(id), .program = program != NULL ? _wcsdup(program) : NULL };
        }
        CoTaskMemFree(name);
        CoTaskMemFree(id);
        CoTaskMemFree(program);
        IShellItem_Release(item);
    }
    IEnumShellItems_Release(all);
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
    size_t room = wcslen(id) + 32;
    wchar_t *what = malloc(room * sizeof *what);
    uint32_t ok = 0;
    if (what != NULL) {
        swprintf(what, room, L"shell:AppsFolder\\%ls", id);
        // Le premier plan passe à ce qui s'ouvre, pas à nous.
        AllowSetForegroundWindow(ASFW_ANY);
        ok = (INT_PTR)ShellExecuteW(NULL, L"open", what, NULL, NULL, SW_SHOWNORMAL) > 32 ? 1u : 0u;
        free(what);
    }
    free(id);
    return ok;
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

// ---- Volume ----

static const GUID kDevices = { 0xbcde0395, 0xe52f, 0x467c, { 0x8e, 0x3d, 0xc4, 0x57, 0x92, 0x91, 0x69, 0x2e } };
static const GUID kIDevices = { 0xa95664d2, 0x9614, 0x4f35, { 0xa7, 0x46, 0xde, 0x8d, 0xb6, 0x36, 0x17, 0xe6 } };
static const GUID kIVolume = { 0x5cdf2c82, 0x841e, 0x4546, { 0x97, 0x22, 0x0c, 0xf7, 0x40, 0x78, 0x22, 0x9a } };

// `change` en points sur cent ; zéro coupe le son.
uint32_t flash_change_volume(int32_t change) {
    flash_win_com();
    IMMDeviceEnumerator *all = NULL;
    IMMDevice *device = NULL;
    IAudioEndpointVolume *volume = NULL;
    HRESULT r = CoCreateInstance(&kDevices, NULL, CLSCTX_ALL, &kIDevices, (void **)&all);
    if (SUCCEEDED(r)) r = IMMDeviceEnumerator_GetDefaultAudioEndpoint(all, eRender, eConsole, &device);
    if (SUCCEEDED(r)) r = IMMDevice_Activate(device, &kIVolume, CLSCTX_ALL, NULL, (void **)&volume);
    if (SUCCEEDED(r)) {
        if (change == 0) {
            r = IAudioEndpointVolume_SetMute(volume, TRUE, NULL);
        } else {
            float now = 0.0f;
            r = IAudioEndpointVolume_GetMasterVolumeLevelScalar(volume, &now);
            float want = now + (float)change / 100.0f;
            want = want < 0.0f ? 0.0f : want > 1.0f ? 1.0f : want;
            if (SUCCEEDED(r)) r = IAudioEndpointVolume_SetMasterVolumeLevelScalar(volume, want, NULL);
            if (SUCCEEDED(r)) r = IAudioEndpointVolume_SetMute(volume, FALSE, NULL);
        }
    }
    if (volume != NULL) IAudioEndpointVolume_Release(volume);
    if (device != NULL) IMMDevice_Release(device);
    if (all != NULL) IMMDeviceEnumerator_Release(all);
    // S_FALSE : il était déjà comme on le voulait.
    return SUCCEEDED(r) ? 1u : 0u;
}
