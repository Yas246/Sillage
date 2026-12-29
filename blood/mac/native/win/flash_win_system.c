// Ce que Windows règle lui-même : luminosité, apparence, Wi-Fi, Bluetooth, mode
// avion, son, lecture, fenêtres. Lire et poser une valeur, rien de plus : où
// aller, attendre et vérifier est en Blood (`system.blood`).
#include "flash_win.h"
#include <endpointvolume.h>
#include <mmdeviceapi.h>
#include <objbase.h>
#include <oleauto.h>
#include <physicalmonitorenumerationapi.h>
#include <highlevelmonitorconfigurationapi.h>
#include <shellapi.h>
#include <shldisp.h>
#include <stdlib.h>
#include <string.h>
#include <wbemcli.h>

// Les mêmes numéros que `Setting` en Blood.
enum { LIGHT = 0, DARK = 1, WIFI = 2, BLUETOOTH = 3, AIRPLANE = 4, SOUND = 5, SILENCE = 6 };
enum { ABSENT = -1, REFUSED = -2 };

// ---- Luminosité : l'écran d'un portable ----

static const GUID kLocator = { 0x4590f811, 0x1d3a, 0x11d0, { 0x89, 0x1f, 0x00, 0xaa, 0x00, 0x4b, 0x2e, 0x24 } };
static const GUID kILocator = { 0xdc12a687, 0x737f, 0x11cf, { 0x88, 0x4d, 0x00, 0xaa, 0x00, 0x4b, 0x2e, 0x24 } };

static void trust(void *proxy) {
    CoSetProxyBlanket((IUnknown *)proxy, RPC_C_AUTHN_WINNT, RPC_C_AUTHZ_NONE, NULL, RPC_C_AUTHN_LEVEL_CALL, RPC_C_IMP_LEVEL_IMPERSONATE, NULL, EOAC_NONE);
}

static IWbemServices *screens_service(void) {
    flash_win_com();
    IWbemLocator *locator = NULL;
    IWbemServices *service = NULL;
    if (FAILED(CoCreateInstance(&kLocator, NULL, CLSCTX_INPROC_SERVER, &kILocator, (void **)&locator))) return NULL;
    BSTR where = SysAllocString(L"ROOT\\WMI");
    if (FAILED(IWbemLocator_ConnectServer(locator, where, NULL, NULL, NULL, 0, NULL, NULL, &service))) service = NULL;
    SysFreeString(where);
    IWbemLocator_Release(locator);
    if (service != NULL) trust(service);
    return service;
}

static IEnumWbemClassObject *asked(IWbemServices *service, const wchar_t *query) {
    IEnumWbemClassObject *rows = NULL;
    BSTR language = SysAllocString(L"WQL"), text = SysAllocString(query);
    if (FAILED(IWbemServices_ExecQuery(service, language, text, WBEM_FLAG_FORWARD_ONLY | WBEM_FLAG_RETURN_IMMEDIATELY, NULL, &rows))) rows = NULL;
    SysFreeString(language);
    SysFreeString(text);
    if (rows != NULL) trust(rows);
    return rows;
}

static int32_t panel_light(void) {
    IWbemServices *service = screens_service();
    if (service == NULL) return ABSENT;
    IEnumWbemClassObject *rows = asked(service, L"SELECT CurrentBrightness FROM WmiMonitorBrightness");
    int32_t found = ABSENT;
    IWbemClassObject *row = NULL;
    ULONG n = 0;
    if (rows != NULL && IEnumWbemClassObject_Next(rows, 3000, 1, &row, &n) == S_OK && n == 1) {
        VARIANT v;
        VariantInit(&v);
        if (SUCCEEDED(IWbemClassObject_Get(row, L"CurrentBrightness", 0, &v, NULL, NULL)) && v.vt == VT_UI1) found = v.bVal;
        VariantClear(&v);
        IWbemClassObject_Release(row);
    }
    if (rows != NULL) IEnumWbemClassObject_Release(rows);
    IWbemServices_Release(service);
    return found;
}

static bool put(IWbemClassObject *into, const wchar_t *name, VARTYPE type, int32_t value) {
    VARIANT v;
    VariantInit(&v);
    v.vt = type;
    if (type == VT_UI1) v.bVal = (BYTE)value;
    else v.lVal = value;
    if (SUCCEEDED(IWbemClassObject_Put(into, name, 0, &v, 0))) return true;
    // Certains Windows ne prennent que l'entier ordinaire.
    v.vt = VT_I4;
    v.lVal = value;
    return SUCCEEDED(IWbemClassObject_Put(into, name, 0, &v, 0));
}

static bool set_panel_light(int32_t value) {
    IWbemServices *service = screens_service();
    if (service == NULL) return false;
    IWbemClassObject *class = NULL, *shape = NULL, *row = NULL;
    BSTR name = SysAllocString(L"WmiMonitorBrightnessMethods"), method = SysAllocString(L"WmiSetBrightness");
    bool did = false;
    if (SUCCEEDED(IWbemServices_GetObject(service, name, 0, NULL, &class, NULL)) && class != NULL) IWbemClassObject_GetMethod(class, method, 0, &shape, NULL);
    IEnumWbemClassObject *rows = shape != NULL ? asked(service, L"SELECT * FROM WmiMonitorBrightnessMethods") : NULL;
    ULONG n = 0;
    while (rows != NULL && IEnumWbemClassObject_Next(rows, 3000, 1, &row, &n) == S_OK && n == 1) {
        IWbemClassObject *args = NULL;
        VARIANT path;
        VariantInit(&path);
        if (SUCCEEDED(IWbemClassObject_SpawnInstance(shape, 0, &args)) && put(args, L"Timeout", VT_I4, 1) && put(args, L"Brightness", VT_UI1, value)
            && SUCCEEDED(IWbemClassObject_Get(row, L"__RELPATH", 0, &path, NULL, NULL)) && path.vt == VT_BSTR)
            did = SUCCEEDED(IWbemServices_ExecMethod(service, path.bstrVal, method, 0, NULL, args, NULL, NULL)) || did;
        VariantClear(&path);
        if (args != NULL) IWbemClassObject_Release(args);
        IWbemClassObject_Release(row);
        row = NULL;
    }
    if (rows != NULL) IEnumWbemClassObject_Release(rows);
    if (shape != NULL) IWbemClassObject_Release(shape);
    if (class != NULL) IWbemClassObject_Release(class);
    SysFreeString(name);
    SysFreeString(method);
    IWbemServices_Release(service);
    return did;
}

// ---- Luminosité : un écran branché, par son câble ----

typedef struct {
    int32_t want;
    int32_t first;
    bool did;
} Monitors;

static BOOL CALLBACK each_monitor(HMONITOR monitor, HDC dc, LPRECT rect, LPARAM user) {
    (void)dc;
    (void)rect;
    Monitors *m = (Monitors *)user;
    PHYSICAL_MONITOR all[8];
    DWORD n = 0;
    if (!GetNumberOfPhysicalMonitorsFromHMONITOR(monitor, &n) || n == 0) return TRUE;
    if (n > 8) n = 8;
    if (!GetPhysicalMonitorsFromHMONITOR(monitor, n, all)) return TRUE;
    for (DWORD i = 0; i < n; i++) {
        DWORD least = 0, now = 0, most = 0;
        if (!GetMonitorBrightness(all[i].hPhysicalMonitor, &least, &now, &most) || most <= least) continue;
        if (m->first == ABSENT) m->first = (int32_t)(((now - least) * 100 + (most - least) / 2) / (most - least));
        if (m->want >= 0 && SetMonitorBrightness(all[i].hPhysicalMonitor, least + (DWORD)m->want * (most - least) / 100)) m->did = true;
    }
    DestroyPhysicalMonitors(n, all);
    return TRUE;
}

static int32_t light(void) {
    int32_t panel = panel_light();
    if (panel >= 0) return panel;
    Monitors m = { .want = -1, .first = ABSENT };
    EnumDisplayMonitors(NULL, NULL, each_monitor, (LPARAM)&m);
    return m.first;
}

static bool set_light(int32_t value) {
    if (panel_light() >= 0) return set_panel_light(value);
    Monitors m = { .want = value, .first = ABSENT };
    EnumDisplayMonitors(NULL, NULL, each_monitor, (LPARAM)&m);
    return m.did;
}

// ---- Apparence ----

static const wchar_t kThemes[] = L"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize";

static int32_t dark(void) {
    DWORD light_apps = 1, size = sizeof light_apps;
    // Jamais choisi : Windows est clair.
    if (RegGetValueW(HKEY_CURRENT_USER, kThemes, L"AppsUseLightTheme", RRF_RT_REG_DWORD, NULL, &light_apps, &size) != ERROR_SUCCESS) return 0;
    return light_apps == 0 ? 1 : 0;
}

static bool set_dark(int32_t value) {
    DWORD light_theme = value != 0 ? 0 : 1;
    bool ok = RegSetKeyValueW(HKEY_CURRENT_USER, kThemes, L"AppsUseLightTheme", REG_DWORD, &light_theme, sizeof light_theme) == ERROR_SUCCESS;
    ok = RegSetKeyValueW(HKEY_CURRENT_USER, kThemes, L"SystemUsesLightTheme", REG_DWORD, &light_theme, sizeof light_theme) == ERROR_SUCCESS && ok;
    DWORD_PTR ignored = 0;
    SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0, (LPARAM)L"ImmersiveColorSet", SMTO_ABORTIFHUNG, 200, &ignored);
    return ok;
}

// ---- Objets de Windows 10 (radios, lecture) ----
//
// Leurs en-têtes ne sont pas dans tous les kits : seules les places utiles de
// chaque table sont nommées. Les six premières sont communes à tous.

typedef void *HSTRING_;
HRESULT WINAPI WindowsCreateString(const wchar_t *text, UINT32 len, HSTRING_ *out);
HRESULT WINAPI WindowsDeleteString(HSTRING_ text);
HRESULT WINAPI RoGetActivationFactory(HSTRING_ name, const GUID *iid, void **out);

typedef struct Object {
    void **does;
} Object;

typedef HRESULT(STDMETHODCALLTYPE *Gives)(Object *, void *);
typedef HRESULT(STDMETHODCALLTYPE *TakesInt)(Object *, int32_t, void *);
typedef HRESULT(STDMETHODCALLTYPE *Asks)(Object *, const GUID *, void **);
typedef ULONG(STDMETHODCALLTYPE *Drops)(Object *);

static void drop(Object *o) {
    if (o != NULL) ((Drops)o->does[2])(o);
}

static HRESULT give(Object *o, int at, void *out) { return ((Gives)o->does[at])(o, out); }

static const GUID kAsync = { 0x00000036, 0x0000, 0x0000, { 0xc0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46 } };

static Object *factory(const wchar_t *name, const GUID *iid) {
    flash_win_com();
    HSTRING_ text = NULL;
    Object *found = NULL;
    if (FAILED(WindowsCreateString(name, (UINT32)wcslen(name), &text))) return NULL;
    if (FAILED(RoGetActivationFactory(text, iid, (void **)&found))) found = NULL;
    WindowsDeleteString(text);
    return found;
}

// Attend la fin de l'opération, au plus `ms`, et prend son résultat. La rend.
static bool finished(Object *operation, DWORD ms, void *out) {
    if (operation == NULL) return false;
    Object *info = NULL;
    bool ok = false;
    if (SUCCEEDED(((Asks)operation->does[0])(operation, &kAsync, (void **)&info)) && info != NULL) {
        int32_t status = 0;
        for (DWORD spent = 0; SUCCEEDED(give(info, 7, &status)) && status == 0 && spent < ms; spent += 20) Sleep(20);
        ok = status == 1 && SUCCEEDED(give(operation, 8, out));
        drop(info);
    }
    drop(operation);
    return ok;
}

// ---- Wi-Fi, Bluetooth ----

static const GUID kRadios = { 0x5fb6a12e, 0x67cb, 0x46ae, { 0xaa, 0xe9, 0x65, 0x91, 0x9f, 0x86, 0xef, 0xf4 } };
enum { RADIO_WIFI = 1, RADIO_BLUETOOTH = 3 };
enum { RADIO_ON = 1, RADIO_OFF = 2 };

// `want` : -1 pour lire seulement, sinon 1 ou 0. Rend l'état trouvé : allumé si
// un seul des appareils l'est.
static int32_t radio(int32_t kind, int32_t want) {
    Object *all = factory(L"Windows.Devices.Radios.Radio", &kRadios);
    if (all == NULL) return ABSENT;
    Object *operation = NULL, *list = NULL;
    int32_t allowed = 0, state = ABSENT;
    if (SUCCEEDED(give(all, 9, &operation))) finished(operation, 3000, &allowed);
    operation = NULL;
    if (SUCCEEDED(give(all, 6, &operation)) && finished(operation, 3000, &list) && list != NULL) {
        uint32_t n = 0;
        give(list, 7, &n);
        for (uint32_t i = 0; i < n; i++) {
            Object *one = NULL;
            if (FAILED(((TakesInt)list->does[6])(list, (int32_t)i, &one)) || one == NULL) continue;
            int32_t its = 0, now = 0;
            if (SUCCEEDED(give(one, 11, &its)) && its == kind && SUCCEEDED(give(one, 9, &now))) {
                if (want >= 0) {
                    int32_t answer = 0;
                    operation = NULL;
                    if (SUCCEEDED(((TakesInt)one->does[6])(one, want != 0 ? RADIO_ON : RADIO_OFF, &operation))) finished(operation, 5000, &answer);
                    if (answer != 1) allowed = answer;
                }
                if (state != 1) state = now == RADIO_ON ? 1 : 0;
            }
            drop(one);
        }
        drop(list);
    }
    drop(all);
    // 1 : permis. Sinon Windows a dit non, pour cette app ou pour toutes.
    return state >= 0 && want >= 0 && allowed != 1 ? REFUSED : state;
}

// ---- Mode avion ----

// Le service de Windows derrière le bouton « Mode avion ». Pas documenté : s'il
// disparaît, le mode avion est dit absent, rien d'autre n'est essayé.
static const GUID kAirplane = { 0x581333f6, 0x28db, 0x41be, { 0xbc, 0x7a, 0xff, 0x20, 0x1f, 0x12, 0xf3, 0xf6 } };
static const GUID kIAirplane = { 0xdb3afbfb, 0x08e6, 0x46c6, { 0xaa, 0x70, 0xbf, 0x9a, 0x34, 0xc3, 0x0a, 0xb7 } };
typedef HRESULT(STDMETHODCALLTYPE *AirplaneReads)(Object *, int32_t *, int32_t *, int32_t *);
typedef HRESULT(STDMETHODCALLTYPE *AirplaneSets)(Object *, int32_t);

static Object *airplane_service(void) {
    flash_win_com();
    Object *found = NULL;
    return SUCCEEDED(CoCreateInstance(&kAirplane, NULL, CLSCTX_ALL, &kIAirplane, (void **)&found)) ? found : NULL;
}

static int32_t airplane(void) {
    Object *service = airplane_service();
    if (service == NULL) return ABSENT;
    int32_t radios_on = 0, other = 0, reason = 0;
    HRESULT r = ((AirplaneReads)service->does[5])(service, &radios_on, &other, &reason);
    drop(service);
    return FAILED(r) ? ABSENT : radios_on != 0 ? 0 : 1;
}

static bool set_airplane(int32_t value) {
    Object *service = airplane_service();
    if (service == NULL) return false;
    HRESULT r = ((AirplaneSets)service->does[6])(service, value != 0 ? 0 : 1);
    drop(service);
    return SUCCEEDED(r);
}

// ---- Son ----

static const GUID kDevices = { 0xbcde0395, 0xe52f, 0x467c, { 0x8e, 0x3d, 0xc4, 0x57, 0x92, 0x91, 0x69, 0x2e } };
static const GUID kIDevices = { 0xa95664d2, 0x9614, 0x4f35, { 0xa7, 0x46, 0xde, 0x8d, 0xb6, 0x36, 0x17, 0xe6 } };
static const GUID kIVolume = { 0x5cdf2c82, 0x841e, 0x4546, { 0x97, 0x22, 0x0c, 0xf7, 0x40, 0x78, 0x22, 0x9a } };

static IAudioEndpointVolume *speaker(void) {
    flash_win_com();
    IMMDeviceEnumerator *all = NULL;
    IMMDevice *device = NULL;
    IAudioEndpointVolume *volume = NULL;
    HRESULT r = CoCreateInstance(&kDevices, NULL, CLSCTX_ALL, &kIDevices, (void **)&all);
    if (SUCCEEDED(r)) r = IMMDeviceEnumerator_GetDefaultAudioEndpoint(all, eRender, eConsole, &device);
    if (SUCCEEDED(r)) r = IMMDevice_Activate(device, &kIVolume, CLSCTX_ALL, NULL, (void **)&volume);
    if (device != NULL) IMMDevice_Release(device);
    if (all != NULL) IMMDeviceEnumerator_Release(all);
    return SUCCEEDED(r) ? volume : NULL;
}

static int32_t sound(void) {
    IAudioEndpointVolume *volume = speaker();
    if (volume == NULL) return ABSENT;
    float now = 0.0f;
    HRESULT r = IAudioEndpointVolume_GetMasterVolumeLevelScalar(volume, &now);
    IAudioEndpointVolume_Release(volume);
    return FAILED(r) ? ABSENT : (int32_t)(now * 100.0f + 0.5f);
}

static bool set_sound(int32_t value) {
    IAudioEndpointVolume *volume = speaker();
    if (volume == NULL) return false;
    HRESULT r = IAudioEndpointVolume_SetMasterVolumeLevelScalar(volume, (float)value / 100.0f, NULL);
    IAudioEndpointVolume_Release(volume);
    return SUCCEEDED(r);
}

static int32_t silence(void) {
    IAudioEndpointVolume *volume = speaker();
    if (volume == NULL) return ABSENT;
    BOOL now = FALSE;
    HRESULT r = IAudioEndpointVolume_GetMute(volume, &now);
    IAudioEndpointVolume_Release(volume);
    return FAILED(r) ? ABSENT : now ? 1 : 0;
}

static bool set_silence(int32_t value) {
    IAudioEndpointVolume *volume = speaker();
    if (volume == NULL) return false;
    HRESULT r = IAudioEndpointVolume_SetMute(volume, value != 0, NULL);
    IAudioEndpointVolume_Release(volume);
    // S_FALSE : il était déjà comme on le voulait.
    return SUCCEEDED(r);
}

int32_t flash_system_get(uint32_t what) {
    switch (what) {
        case LIGHT: return light();
        case DARK: return dark();
        case WIFI: return radio(RADIO_WIFI, -1);
        case BLUETOOTH: return radio(RADIO_BLUETOOTH, -1);
        case AIRPLANE: return airplane();
        case SOUND: return sound();
        case SILENCE: return silence();
        default: return ABSENT;
    }
}

uint32_t flash_system_set(uint32_t what, int32_t value) {
    bool ok = false;
    switch (what) {
        case LIGHT: ok = set_light(value); break;
        case DARK: ok = set_dark(value); break;
        case WIFI: ok = radio(RADIO_WIFI, value != 0) >= 0; break;
        case BLUETOOTH: ok = radio(RADIO_BLUETOOTH, value != 0) >= 0; break;
        case AIRPLANE: ok = set_airplane(value); break;
        case SOUND: ok = set_sound(value); break;
        case SILENCE: ok = set_silence(value); break;
        default: break;
    }
    return ok ? 1u : 0u;
}

// ---- Lecture ----

static const GUID kSessions = { 0x2050c4ee, 0x11a0, 0x57de, { 0xae, 0xd7, 0xc9, 0x7c, 0x70, 0x33, 0x82, 0x45 } };
enum { MEDIA_PLAYING = 4 };

// L'app que Windows montre dans ses commandes de lecture : Spotify, un site.
static Object *player(void) {
    Object *all = factory(L"Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager", &kSessions);
    if (all == NULL) return NULL;
    Object *operation = NULL, *manager = NULL, *session = NULL;
    if (SUCCEEDED(give(all, 6, &operation)) && finished(operation, 3000, &manager) && manager != NULL) {
        if (FAILED(give(manager, 6, &session))) session = NULL;
        drop(manager);
    }
    drop(all);
    return session;
}

// 1 : ça joue ; 0 : en pause ou rien.
int32_t flash_media_state(void) {
    Object *session = player(), *info = NULL;
    if (session == NULL) return 0;
    int32_t status = 0;
    if (SUCCEEDED(give(session, 9, &info)) && info != NULL) {
        give(info, 7, &status);
        drop(info);
    }
    drop(session);
    return status == MEDIA_PLAYING ? 1 : 0;
}

// 0 lecture, 1 pause, 2 suivant, 3 précédent.
uint32_t flash_media_do(uint32_t what) {
    static const int kPlace[4] = { 10, 11, 16, 17 };
    Object *session = player(), *operation = NULL;
    if (session == NULL || what > 3) {
        drop(session);
        return 0;
    }
    uint8_t done = 0;
    bool ok = SUCCEEDED(give(session, kPlace[what], &operation)) && finished(operation, 3000, &done) && done != 0;
    drop(session);
    return ok ? 1u : 0u;
}

// ---- Fenêtres ----

static HWND front_window(int32_t pid) {
    HWND window = GetForegroundWindow();
    DWORD its = 0;
    if (window == NULL) return NULL;
    window = GetAncestor(window, GA_ROOT);
    GetWindowThreadProcessId(window, &its);
    return (int32_t)its == pid ? window : NULL;
}

// 0 normale, 1 agrandie, 2 plein écran, -1 aucune.
int32_t flash_window_state(int32_t pid) {
    HWND window = front_window(pid);
    if (window == NULL) return -1;
    if (IsZoomed(window)) return 1;
    MONITORINFO screen = { .cbSize = sizeof screen };
    RECT at;
    if (!GetWindowRect(window, &at) || !GetMonitorInfoW(MonitorFromWindow(window, MONITOR_DEFAULTTONEAREST), &screen)) return 0;
    return EqualRect(&at, &screen.rcMonitor) ? 2 : 0;
}

// Vers 0 normale, 1 agrandie, 2 plein écran.
uint32_t flash_window_do(int32_t pid, uint32_t to) {
    HWND window = front_window(pid);
    if (window == NULL) return 0;
    if (to == 1) {
        if ((GetWindowLongPtrW(window, GWL_STYLE) & WS_MAXIMIZEBOX) == 0) return 0;
        ShowWindowAsync(window, SW_MAXIMIZE);
        return 1;
    }
    if (to == 0 && IsZoomed(window)) {
        ShowWindowAsync(window, SW_RESTORE);
        return 1;
    }
    // F11 : le plein écran des navigateurs, de l'Explorateur et de bien des apps.
    INPUT keys[2] = { { .type = INPUT_KEYBOARD, .ki = { .wVk = VK_F11 } }, { .type = INPUT_KEYBOARD, .ki = { .wVk = VK_F11, .dwFlags = KEYEVENTF_KEYUP } } };
    return SendInput(2, keys, sizeof keys[0]) == 2 ? 1u : 0u;
}

uint32_t flash_desktop_shown(void) {
    wchar_t name[64] = L"";
    HWND window = GetForegroundWindow();
    if (window == NULL || GetClassNameW(window, name, 64) == 0) return 0;
    return wcscmp(name, L"Progman") == 0 || wcscmp(name, L"WorkerW") == 0 ? 1u : 0u;
}

static const GUID kShell = { 0x13709620, 0xc279, 0x11ce, { 0xa4, 0x9e, 0x44, 0x45, 0x53, 0x54, 0x00, 0x00 } };
static const GUID kIShell4 = { 0xefd84b2d, 0x4bcf, 0x4298, { 0xbe, 0x25, 0xeb, 0x54, 0x2a, 0x59, 0xfb, 0xda } };

// Comme le bord de la barre des tâches ; le même geste remet les fenêtres.
// Sur une vraie machine, ToggleDesktop réussit mais ne remet pas toujours les
// fenêtres : ici il ne revenait jamais de l'état « bureau montré ». On injecte
// Win+D, qui bascule dans les deux sens, et on attend l'état demandé.
uint32_t flash_desktop(uint32_t show) {
    for (uint32_t essai = 0; essai < 2; essai++) {
        if (flash_desktop_shown() == show) return 1;
        INPUT e[4] = { 0 };
        e[0].type = INPUT_KEYBOARD;
        e[0].ki.wVk = VK_LWIN;
        e[1].type = INPUT_KEYBOARD;
        e[1].ki.wVk = 0x44; /* D */
        e[2].type = INPUT_KEYBOARD;
        e[2].ki.wVk = 0x44;
        e[2].ki.dwFlags = KEYEVENTF_KEYUP;
        e[3].type = INPUT_KEYBOARD;
        e[3].ki.wVk = VK_LWIN;
        e[3].ki.dwFlags = KEYEVENTF_KEYUP;
        SendInput(4, e, sizeof *e);
        for (uint32_t i = 0; i < 10; i++) {
            Sleep(100);
            if (flash_desktop_shown() == show) return 1;
        }
    }
    return 0;
}
