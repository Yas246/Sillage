// La même cale que `flash_speech.m`, pour Windows : le rappel d'annulation, la
// copie des chaînes du moteur, et la lecture des fichiers audio par Media
// Foundation. Aucune décision ici.
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <errno.h>
#include <mfapi.h>
#include <mfidl.h>
#include <mfreadwrite.h>
#include <psapi.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "transcribe.h"

// --- Carte graphique ----------------------------------------------------------
// Sans pilote Vulkan, ggml doit rester sur le processeur : il lit cette variable
// à son premier appel, donc on la pose avant `main`.
__attribute__((constructor)) static void without_vulkan(void) {
    HMODULE driver = LoadLibraryExW(L"vulkan-1.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (driver == NULL) (void)_putenv_s("GGML_DISABLE_VULKAN", "1");
}

// --- Annulation --------------------------------------------------------------
// Une case par transcripteur vivant, jamais libérée : un jeton gardé après le
// déchargement ne touche plus rien. Mot : génération << 2 | occupée | annulée.

#define SLOTS 64
#define USED 2u
#define CANCELLED 1u
static _Atomic uint64_t slots[SLOTS];

// Identifiant : génération << 8 | case. 0 = plus de case libre.
uint64_t flash_speech_cancel_new(void) {
    for (uint64_t i = 0; i < SLOTS; i++) {
        uint64_t old = atomic_load(&slots[i]);
        if (old & USED) continue;
        uint64_t gen = (old >> 2) + 1;
        if (atomic_compare_exchange_strong(&slots[i], &old, gen << 2 | USED)) return gen << 8 | i;
    }
    return 0;
}

static void cancel_update(uint64_t id, uint64_t set, uint64_t clear) {
    uint64_t i = id & 0xff;
    if (i >= SLOTS) return;
    uint64_t old = atomic_load(&slots[i]);
    while ((old & USED) && (old >> 2) == (id >> 8)) {
        if (atomic_compare_exchange_weak(&slots[i], &old, (old | set) & ~clear)) return;
    }
}

void flash_speech_cancel_set(uint64_t id, bool cancelled) {
    cancel_update(id, cancelled ? CANCELLED : 0, cancelled ? 0 : CANCELLED);
}

bool flash_speech_cancel_get(uint64_t id) {
    uint64_t i = id & 0xff;
    if (i >= SLOTS) return false;
    uint64_t now = atomic_load(&slots[i]);
    return (now >> 2) == (id >> 8) && (now & CANCELLED);
}

void flash_speech_cancel_free(uint64_t id) { cancel_update(id, 0, USED | CANCELLED); }

static bool cancel_requested(void *slot) {
    return atomic_load((_Atomic uint64_t *)slot) & CANCELLED;
}

void flash_speech_cancel_install(struct transcribe_session *session, uint64_t id) {
    transcribe_set_abort_callback(session, cancel_requested, &slots[id & 0xff]);
}

// --- Chaînes -----------------------------------------------------------------

// Copie au plus `cap` octets de `text` et retourne sa longueur entière.
size_t flash_speech_copy_text(const char *text, uint8_t *out, size_t cap) {
    if (text == NULL) return 0;
    size_t n = strlen(text);
    if (cap > 0) memcpy(out, text, n < cap ? n : cap);
    return n;
}

// --- Fichiers audio ----------------------------------------------------------

struct flash_speech_audio {
    IMFSourceReader *reader;
    uint32_t channels;
    float *left;
    size_t left_n, left_at, left_room;
};

static bool media_ready(void) {
    static _Thread_local bool com;
    static INIT_ONCE once = INIT_ONCE_STATIC_INIT;
    if (!com) {
        com = true;
        (void)CoInitializeEx(NULL, COINIT_MULTITHREADED);
    }
    BOOL first = FALSE;
    if (!InitOnceBeginInitialize(&once, 0, &first, NULL)) return false;
    if (!first) return true;
    // Les éditions « N » de Windows n'ont pas Media Foundation.
    bool there = LoadLibraryExW(L"mfplat.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32) != NULL
        && LoadLibraryExW(L"mfreadwrite.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32) != NULL && SUCCEEDED(MFStartup(MF_VERSION, MFSTARTUP_LITE));
    InitOnceComplete(&once, there ? 0 : INIT_ONCE_INIT_FAILED, NULL);
    return there;
}

static void audio_free(struct flash_speech_audio *audio) {
    if (audio == NULL) return;
    if (audio->reader != NULL) IMFSourceReader_Release(audio->reader);
    free(audio->left);
    free(audio);
}

#define FIRST_AUDIO ((DWORD)MF_SOURCE_READER_FIRST_AUDIO_STREAM)

static bool audio_more(struct flash_speech_audio *audio);

// Codes : 0 ouvert, 1 fichier illisible (message rempli), 2 format inconnu,
// 3 aucune piste, 4 décodeur.
int flash_speech_audio_open(const char *path, uint64_t *out_handle, double *out_rate,
                            uint32_t *out_channels, int32_t *out_status,
                            uint8_t *message, size_t message_cap) {
    *out_handle = 0;
    *out_status = 0;
    int n = MultiByteToWideChar(CP_UTF8, 0, path, -1, NULL, 0);
    wchar_t *wide = calloc((size_t)(n > 0 ? n : 1), sizeof *wide);
    if (wide == NULL) return 4;
    MultiByteToWideChar(CP_UTF8, 0, path, -1, wide, n);
    FILE *probe = _wfopen(wide, L"rb");
    if (probe == NULL) {
        snprintf((char *)message, message_cap, "%s (os error %d)", strerror(errno), errno);
        free(wide);
        return 1;
    }
    fclose(probe);
    struct flash_speech_audio *audio = calloc(1, sizeof *audio);
    if (audio == NULL || !media_ready()) {
        free(wide);
        free(audio);
        return 4;
    }
    HRESULT r = MFCreateSourceReaderFromURL(wide, NULL, &audio->reader);
    free(wide);
    if (FAILED(r)) {
        *out_status = (int32_t)r;
        audio->reader = NULL;
        audio_free(audio);
        return 2;
    }
    IMFMediaType *native = NULL, *want = NULL, *got = NULL;
    r = IMFSourceReader_GetNativeMediaType(audio->reader, FIRST_AUDIO, 0, &native);
    if (FAILED(r)) {
        *out_status = (int32_t)r;
        audio_free(audio);
        return 3;
    }
    IMFMediaType_Release(native);
    IMFSourceReader_SetStreamSelection(audio->reader, (DWORD)MF_SOURCE_READER_ALL_STREAMS, FALSE);
    IMFSourceReader_SetStreamSelection(audio->reader, FIRST_AUDIO, TRUE);
    // Flottants entrelacés, au taux et au nombre de canaux du fichier : le
    // mélange en mono et le rééchantillonnage se font en Blood.
    UINT32 rate = 0, channels = 0;
    r = MFCreateMediaType(&want);
    if (SUCCEEDED(r)) r = IMFMediaType_SetGUID(want, &MF_MT_MAJOR_TYPE, &MFMediaType_Audio);
    if (SUCCEEDED(r)) r = IMFMediaType_SetGUID(want, &MF_MT_SUBTYPE, &MFAudioFormat_Float);
    if (SUCCEEDED(r)) r = IMFSourceReader_SetCurrentMediaType(audio->reader, FIRST_AUDIO, NULL, want);
    // Un AAC à bas débit s'annonce en stéréo au double du taux, puis le décodeur se
    // corrige au premier morceau : on lit celui-ci avant de demander le format.
    if (SUCCEEDED(r)) (void)audio_more(audio);
    if (SUCCEEDED(r)) r = IMFSourceReader_GetCurrentMediaType(audio->reader, FIRST_AUDIO, &got);
    if (SUCCEEDED(r)) r = IMFMediaType_GetUINT32(got, &MF_MT_AUDIO_SAMPLES_PER_SECOND, &rate);
    if (SUCCEEDED(r)) r = IMFMediaType_GetUINT32(got, &MF_MT_AUDIO_NUM_CHANNELS, &channels);
    if (want != NULL) IMFMediaType_Release(want);
    if (got != NULL) IMFMediaType_Release(got);
    if (FAILED(r) || rate == 0 || channels == 0) {
        *out_status = (int32_t)r;
        audio_free(audio);
        return 4;
    }
    audio->channels = channels;
    *out_handle = (uint64_t)(uintptr_t)audio;
    *out_rate = rate;
    *out_channels = channels;
    return 0;
}

// Le morceau suivant du fichier dans `left` ; faux à la fin ou sur erreur.
static bool audio_more(struct flash_speech_audio *audio) {
    for (;;) {
        DWORD flags = 0;
        IMFSample *sample = NULL;
        if (FAILED(IMFSourceReader_ReadSample(audio->reader, FIRST_AUDIO, 0, NULL, &flags, NULL, &sample))) return false;
        if (sample != NULL) {
            IMFMediaBuffer *buffer = NULL;
            BYTE *data = NULL;
            DWORD bytes = 0;
            bool kept = false;
            if (SUCCEEDED(IMFSample_ConvertToContiguousBuffer(sample, &buffer))) {
                if (SUCCEEDED(IMFMediaBuffer_Lock(buffer, &data, NULL, &bytes))) {
                    size_t n = bytes / sizeof(float);
                    if (n > audio->left_room) {
                        float *more = realloc(audio->left, n * sizeof(float));
                        if (more != NULL) {
                            audio->left = more;
                            audio->left_room = n;
                        }
                    }
                    if (n > 0 && n <= audio->left_room) {
                        memcpy(audio->left, data, n * sizeof(float));
                        audio->left_n = n;
                        audio->left_at = 0;
                        kept = true;
                    }
                    IMFMediaBuffer_Unlock(buffer);
                }
                IMFMediaBuffer_Release(buffer);
            }
            IMFSample_Release(sample);
            if (kept) return true;
        }
        if ((flags & (MF_SOURCE_READERF_ENDOFSTREAM | MF_SOURCE_READERF_ERROR)) != 0) return false;
    }
}

// Nombre de trames lues ; 0 à la fin ou sur erreur.
uint32_t flash_speech_audio_read(uint64_t handle, float *out, size_t cap) {
    struct flash_speech_audio *audio = (struct flash_speech_audio *)(uintptr_t)handle;
    size_t want = cap / audio->channels * audio->channels, done = 0;
    while (done < want) {
        if (audio->left_at == audio->left_n && !audio_more(audio)) break;
        size_t n = audio->left_n - audio->left_at;
        if (n > want - done) n = want - done;
        memcpy(out + done, audio->left + audio->left_at, n * sizeof(float));
        audio->left_at += n;
        done += n;
    }
    return (uint32_t)(done / audio->channels);
}

void flash_speech_audio_close(uint64_t handle) { audio_free((struct flash_speech_audio *)(uintptr_t)handle); }

// Zéro laisse le moteur prendre tous les processeurs, huit au plus. Sans carte
// graphique, la page se dessine sur les mêmes : chacun attend l'autre, et le même
// fichier prend quatre fois plus de temps. On en garde un pour elle.
int32_t flash_speech_threads(void) {
    DWORD_PTR ours = 0, all = 0;
    if (!GetProcessAffinityMask(GetCurrentProcess(), &ours, &all)) return 0;
    int32_t n = 0;
    for (; ours != 0; ours &= ours - 1) n++;
    return n >= 3 && n <= 8 ? n - 1 : 0;
}

// --- Aide aux tests ----------------------------------------------------------

// Mémoire propre au processus et son maximum, en octets.
void flash_speech_memory(uint64_t *footprint, uint64_t *peak) {
    PROCESS_MEMORY_COUNTERS_EX info = { .cb = sizeof info };
    *footprint = 0;
    *peak = 0;
    if (GetProcessMemoryInfo(GetCurrentProcess(), (PROCESS_MEMORY_COUNTERS *)&info, sizeof info)) {
        *footprint = info.PrivateUsage;
        *peak = info.PeakPagefileUsage;
    }
}
