// Micro : WASAPI, sur un fil à lui qui ne fait que mélanger en mono et ranger
// dans un tampon sans verrou. Blood le vide. Les mêmes tranches que sur Mac.
#include "flash_win.h"
#include <audioclient.h>
#include <avrt.h>
#include <mmdeviceapi.h>
#include <propsys.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>

#define RING (1u << 21) // échantillons : plus de 40 s à 48 kHz
#define CHUNKS (1u << 13)
#define FRAMES 512u

static const GUID kDevices = { 0xbcde0395, 0xe52f, 0x467c, { 0x8e, 0x3d, 0xc4, 0x57, 0x92, 0x91, 0x69, 0x2e } };
static const GUID kIDevices = { 0xa95664d2, 0x9614, 0x4f35, { 0xa7, 0x46, 0xde, 0x8d, 0xb6, 0x36, 0x17, 0xe6 } };
static const GUID kIClient = { 0x1cb9ad4c, 0xdbfa, 0x4c32, { 0xb1, 0x78, 0xc2, 0xf5, 0x68, 0xa7, 0x03, 0xb2 } };
static const GUID kICapture = { 0xc8adbd64, 0xe71e, 0x48a0, { 0xa4, 0xde, 0x18, 0x5c, 0x39, 0x5c, 0xd3, 0x17 } };
static const GUID kFloat = { 0x00000003, 0x0000, 0x0010, { 0x80, 0x00, 0x00, 0xaa, 0x00, 0x38, 0x9b, 0x71 } };
static const PROPERTYKEY kName = { { 0xa45c254e, 0xdf1c, 0x4efd, { 0x80, 0x20, 0x67, 0xd1, 0x46, 0xa8, 0x50, 0xe0 } }, 14 };

typedef struct {
    float *ring;
    _Atomic uint64_t written, read;
    uint32_t sizes[CHUNKS];
    _Atomic uint64_t pushed, popped;
    _Atomic uint64_t dropped;
    HANDLE ready, stop, started, thread;
    wchar_t *name;
    uint32_t channels, rate;
    int32_t stage, code;
} Capture;

// Côté producteur : ni allocation, ni verrou. `samples` NULL : du silence.
static void push(Capture *c, const float *samples, size_t frames, uint32_t channels) {
    while (frames > 0) {
        uint32_t n = frames > FRAMES ? FRAMES : (uint32_t)frames;
        uint64_t written = atomic_load_explicit(&c->written, memory_order_relaxed);
        uint64_t read = atomic_load_explicit(&c->read, memory_order_acquire);
        uint64_t pushed = atomic_load_explicit(&c->pushed, memory_order_relaxed);
        uint64_t popped = atomic_load_explicit(&c->popped, memory_order_acquire);
        if (RING - (written - read) < n || pushed - popped >= CHUNKS) {
            atomic_fetch_add_explicit(&c->dropped, n, memory_order_relaxed);
        } else {
            for (uint32_t f = 0; f < n; f++) {
                float sum = 0.0f;
                if (samples != NULL) {
                    for (uint32_t ch = 0; ch < channels; ch++) sum += samples[(size_t)f * channels + ch];
                }
                c->ring[(written + f) % RING] = sum / (float)channels;
            }
            c->sizes[pushed % CHUNKS] = n;
            atomic_store_explicit(&c->written, written + n, memory_order_release);
            atomic_store_explicit(&c->pushed, pushed + 1, memory_order_release);
            SetEvent(c->ready);
        }
        if (samples != NULL) samples += (size_t)n * channels;
        frames -= n;
    }
}

static void capture_free(Capture *c) {
    if (c == NULL) return;
    if (c->ready != NULL) CloseHandle(c->ready);
    if (c->stop != NULL) CloseHandle(c->stop);
    if (c->started != NULL) CloseHandle(c->started);
    free(c->name);
    free(c->ring);
    free(c);
}

static Capture *capture_new(void) {
    Capture *c = calloc(1, sizeof *c);
    if (c == NULL) return NULL;
    c->ring = malloc(RING * sizeof(float));
    c->ready = CreateEventW(NULL, FALSE, FALSE, NULL);
    c->stop = CreateEventW(NULL, TRUE, FALSE, NULL);
    c->started = CreateEventW(NULL, TRUE, FALSE, NULL);
    c->channels = 1;
    if (c->ring == NULL || c->ready == NULL || c->stop == NULL || c->started == NULL) {
        capture_free(c);
        return NULL;
    }
    return c;
}

// ---- Les appareils ----

static IMMDeviceEnumerator *devices(void) {
    IMMDeviceEnumerator *all = NULL;
    flash_win_com();
    return SUCCEEDED(CoCreateInstance(&kDevices, NULL, CLSCTX_ALL, &kIDevices, (void **)&all)) ? all : NULL;
}

// Le nom montré par Windows ; à rendre avec `free`.
static wchar_t *name_of(IMMDevice *device) {
    IPropertyStore *store = NULL;
    wchar_t *found = NULL;
    if (FAILED(IMMDevice_OpenPropertyStore(device, STGM_READ, &store))) return NULL;
    PROPVARIANT v;
    memset(&v, 0, sizeof v);
    if (SUCCEEDED(IPropertyStore_GetValue(store, &kName, &v)) && v.vt == VT_LPWSTR && v.pwszVal != NULL) found = _wcsdup(v.pwszVal);
    PropVariantClear(&v);
    IPropertyStore_Release(store);
    return found;
}

// Les micros branchés, un nom par ligne ; `found` reçoit celui qui porte `wanted`.
static uint64_t inputs(const wchar_t *wanted, IMMDevice **found, uint8_t *out, size_t cap) {
    IMMDeviceEnumerator *all = devices();
    IMMDeviceCollection *list = NULL;
    uint64_t used = 0;
    UINT count = 0;
    if (all == NULL) return 0;
    if (SUCCEEDED(IMMDeviceEnumerator_EnumAudioEndpoints(all, eCapture, DEVICE_STATE_ACTIVE, &list))) {
        IMMDeviceCollection_GetCount(list, &count);
        for (UINT i = 0; i < count; i++) {
            IMMDevice *device = NULL;
            if (FAILED(IMMDeviceCollection_Item(list, i, &device))) continue;
            wchar_t *name = name_of(device);
            if (name != NULL && out != NULL) {
                if (used > 0 && used < cap) out[used++] = '\n';
                used += flash_win_put(name, out + used, cap - used);
            }
            if (name != NULL && found != NULL && *found == NULL && wcscmp(name, wanted) == 0) {
                *found = device;
                device = NULL;
            }
            free(name);
            if (device != NULL) IMMDevice_Release(device);
        }
        IMMDeviceCollection_Release(list);
    }
    IMMDeviceEnumerator_Release(all);
    return used;
}

static IMMDevice *default_input(void) {
    IMMDeviceEnumerator *all = devices();
    IMMDevice *device = NULL;
    if (all == NULL) return NULL;
    if (FAILED(IMMDeviceEnumerator_GetDefaultAudioEndpoint(all, eCapture, eConsole, &device))) device = NULL;
    IMMDeviceEnumerator_Release(all);
    return device;
}

static bool denied(HKEY root, const wchar_t *under) {
    wchar_t said[16];
    DWORD size = sizeof said;
    return RegGetValueW(root, under, L"Value", RRF_RT_REG_SZ, NULL, said, &size) == ERROR_SUCCESS && wcscmp(said, L"Deny") == 0;
}

// Comme sur Mac : 2 refusé, 3 permis. Windows ne pose pas la question à une app
// classique : c'est ouvert, sauf si la personne l'a coupé dans ses réglages.
uint32_t flash_mic_permission(void) {
#define CONSENT L"Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\microphone"
    bool off = denied(HKEY_LOCAL_MACHINE, CONSENT) || denied(HKEY_CURRENT_USER, CONSENT) || denied(HKEY_CURRENT_USER, CONSENT L"\\NonPackaged");
    return off ? 2u : 3u;
}

uint64_t flash_input_devices(uint8_t *out, size_t cap) { return inputs(L"", NULL, out, cap); }

uint64_t flash_default_input(uint8_t *out, size_t cap) {
    IMMDevice *device = default_input();
    if (device == NULL) return 0;
    wchar_t *name = name_of(device);
    uint64_t n = name != NULL ? flash_win_put(name, out, cap) : 0;
    free(name);
    IMMDevice_Release(device);
    return n;
}

// ---- La capture ----

static HRESULT failed_at(Capture *c, int32_t stage, HRESULT r) {
    if (FAILED(r)) {
        c->stage = stage;
        c->code = (int32_t)r;
    }
    return r;
}

static DWORD WINAPI capture(void *user) {
    Capture *c = user;
    IMMDevice *device = NULL;
    IAudioClient *client = NULL;
    IAudioCaptureClient *from = NULL;
    WAVEFORMATEX *mix = NULL;
    HANDLE filled = CreateEventW(NULL, FALSE, FALSE, NULL);
    flash_win_com();
    if (c->name == NULL) {
        device = default_input();
        if (device == NULL) c->stage = 1;
    } else {
        (void)inputs(c->name, &device, NULL, 0);
        if (device == NULL) c->stage = 2;
    }
    HRESULT r = device != NULL ? S_OK : E_FAIL;
    if (SUCCEEDED(r)) r = failed_at(c, 4, IMMDevice_Activate(device, &kIClient, CLSCTX_ALL, NULL, (void **)&client));
    if (SUCCEEDED(r)) r = failed_at(c, 3, IAudioClient_GetMixFormat(client, &mix));
    if (SUCCEEDED(r)) {
        c->rate = mix->nSamplesPerSec;
        c->channels = mix->nChannels;
        // Toujours des flottants, au taux et aux canaux de l'appareil.
        WAVEFORMATEXTENSIBLE want = { 0 };
        want.Format.wFormatTag = WAVE_FORMAT_EXTENSIBLE;
        want.Format.nChannels = mix->nChannels;
        want.Format.nSamplesPerSec = mix->nSamplesPerSec;
        want.Format.wBitsPerSample = 32;
        want.Format.nBlockAlign = (WORD)(mix->nChannels * 4);
        want.Format.nAvgBytesPerSec = mix->nSamplesPerSec * want.Format.nBlockAlign;
        want.Format.cbSize = sizeof want - sizeof want.Format;
        want.Samples.wValidBitsPerSample = 32;
        want.dwChannelMask = mix->wFormatTag == WAVE_FORMAT_EXTENSIBLE ? ((WAVEFORMATEXTENSIBLE *)mix)->dwChannelMask : 0;
        want.SubFormat = kFloat;
        r = failed_at(c, 4, IAudioClient_Initialize(client, AUDCLNT_SHAREMODE_SHARED,
            AUDCLNT_STREAMFLAGS_EVENTCALLBACK | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY,
            2000000, 0, &want.Format, NULL));
    }
    if (SUCCEEDED(r)) r = failed_at(c, 4, IAudioClient_SetEventHandle(client, filled));
    if (SUCCEEDED(r)) r = failed_at(c, 4, IAudioClient_GetService(client, &kICapture, (void **)&from));
    if (SUCCEEDED(r)) r = failed_at(c, 5, IAudioClient_Start(client));
    SetEvent(c->started);
    if (SUCCEEDED(r)) {
        DWORD task = 0;
        HANDLE urgent = AvSetMmThreadCharacteristicsW(L"Audio", &task);
        HANDLE both[2] = { c->stop, filled };
        while (WaitForMultipleObjects(2, both, FALSE, 1000) != WAIT_OBJECT_0) {
            UINT32 next = 0;
            HRESULT got = IAudioCaptureClient_GetNextPacketSize(from, &next);
            while (SUCCEEDED(got) && next > 0) {
                BYTE *data = NULL;
                UINT32 frames = 0;
                DWORD flags = 0;
                got = IAudioCaptureClient_GetBuffer(from, &data, &frames, &flags, NULL, NULL);
                if (FAILED(got)) break;
                push(c, (flags & AUDCLNT_BUFFERFLAGS_SILENT) != 0 ? NULL : (const float *)data, frames, c->channels);
                IAudioCaptureClient_ReleaseBuffer(from, frames);
                got = IAudioCaptureClient_GetNextPacketSize(from, &next);
            }
            // Micro débranché : Blood voit qu'il n'arrive plus rien.
            if (FAILED(got)) break;
        }
        IAudioClient_Stop(client);
        if (urgent != NULL) AvRevertMmThreadCharacteristics(urgent);
    }
    if (mix != NULL) CoTaskMemFree(mix);
    if (from != NULL) IAudioCaptureClient_Release(from);
    if (client != NULL) IAudioClient_Release(client);
    if (device != NULL) IMMDevice_Release(device);
    if (filled != NULL) CloseHandle(filled);
    return 0;
}

// `error` : étape (1 pas de micro, 2 introuvable, 3 config, 4 ouverture,
// 5 démarrage) puis le code de Windows.
uint64_t flash_audio_start(const uint8_t *name, size_t len, uint32_t *rate, size_t rate_n, int32_t *error, size_t error_n) {
    if (rate_n < 1 || error_n < 2) return 0;
    Capture *c = capture_new();
    if (c == NULL) {
        error[0] = 4;
        return 0;
    }
    if (len > 0) c->name = flash_win_wide(name, len);
    c->thread = CreateThread(NULL, 0, capture, c, 0, NULL);
    if (c->thread == NULL) c->stage = 4;
    else WaitForSingleObject(c->started, INFINITE);
    if (c->stage != 0) {
        error[0] = c->stage;
        error[1] = c->code;
        if (c->thread != NULL) {
            WaitForSingleObject(c->thread, INFINITE);
            CloseHandle(c->thread);
        }
        capture_free(c);
        return 0;
    }
    rate[0] = c->rate;
    return (uint64_t)(uintptr_t)c;
}

uint64_t flash_audio_loopback(uint32_t rate) {
    (void)rate;
    return (uint64_t)(uintptr_t)capture_new();
}

void flash_audio_feed(uint64_t handle, const float *samples, size_t n, uint32_t channels) {
    Capture *c = (Capture *)(uintptr_t)handle;
    if (c == NULL || channels == 0) return;
    push(c, samples, n / channels, channels);
}

static bool waiting(Capture *c) {
    return atomic_load_explicit(&c->pushed, memory_order_acquire) != atomic_load_explicit(&c->popped, memory_order_relaxed);
}

// La tranche suivante (au plus 512 échantillons) ; 0 s'il n'y en a pas.
uint64_t flash_audio_read(uint64_t handle, float *out, size_t cap) {
    Capture *c = (Capture *)(uintptr_t)handle;
    if (c == NULL || !waiting(c)) return 0;
    uint64_t popped = atomic_load_explicit(&c->popped, memory_order_relaxed);
    uint32_t n = c->sizes[popped % CHUNKS];
    if (n > cap) return 0;
    uint64_t read = atomic_load_explicit(&c->read, memory_order_relaxed);
    for (uint32_t i = 0; i < n; i++) out[i] = c->ring[(read + i) % RING];
    atomic_store_explicit(&c->read, read + n, memory_order_release);
    atomic_store_explicit(&c->popped, popped + 1, memory_order_release);
    return n;
}

uint32_t flash_audio_wait(uint64_t handle, uint64_t timeout_ms) {
    Capture *c = (Capture *)(uintptr_t)handle;
    if (c == NULL) return 0;
    ULONGLONG end = GetTickCount64() + timeout_ms;
    while (!waiting(c)) {
        ULONGLONG now = GetTickCount64();
        if (now >= end || WaitForSingleObject(c->ready, (DWORD)(end - now)) != WAIT_OBJECT_0) return waiting(c) ? 1u : 0u;
    }
    return 1;
}

// Rien à surveiller par un descripteur sur Windows : `flash_audio_wait` suffit.
int32_t flash_audio_fd(uint64_t handle) {
    (void)handle;
    return -1;
}

uint64_t flash_audio_dropped(uint64_t handle) {
    Capture *c = (Capture *)(uintptr_t)handle;
    return c == NULL ? 0 : atomic_load(&c->dropped);
}

// Arrête le micro ; ce qui est déjà rangé reste à lire.
void flash_audio_stop(uint64_t handle) {
    Capture *c = (Capture *)(uintptr_t)handle;
    if (c == NULL || c->thread == NULL) return;
    SetEvent(c->stop);
    WaitForSingleObject(c->thread, INFINITE);
    CloseHandle(c->thread);
    c->thread = NULL;
}

void flash_audio_close(uint64_t handle) {
    Capture *c = (Capture *)(uintptr_t)handle;
    if (c == NULL) return;
    flash_audio_stop(handle);
    capture_free(c);
}
