// Ce que Blood ne sait pas faire : le rappel d'annulation (un pointeur de
// fonction C), la copie des chaînes du moteur, et la lecture des fichiers audio
// par AudioToolbox. Aucune décision ici.
#import <AudioToolbox/AudioToolbox.h>
#include <errno.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "transcribe.h"
#include "transcribe/diarize.h"

// Les noyaux « tensor » de ggml sur M5 donnent un texte vide ou faux ; ceux des
// Mac précédents sont justes, on garde ceux-là partout. Posé avant main : aucun
// autre thread n'existe encore pour lire l'environnement.
__attribute__((constructor)) static void flash_speech_environment(void) {
    setenv("GGML_METAL_TENSOR_DISABLE", "1", 1);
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
    ExtAudioFileRef file;
    uint32_t channels;
};

// Codes : 0 ouvert, 1 fichier illisible (message rempli), 2 format inconnu,
// 3 aucune piste, 4 décodeur.
int flash_speech_audio_open(const char *path, uint64_t *out_handle, double *out_rate,
                            uint32_t *out_channels, int32_t *out_status,
                            uint8_t *message, size_t message_cap) {
    *out_handle = 0;
    *out_status = 0;
    FILE *probe = fopen(path, "rb");
    if (probe == NULL) {
        snprintf((char *)message, message_cap, "%s (os error %d)", strerror(errno), errno);
        return 1;
    }
    fclose(probe);

    CFURLRef url = CFURLCreateFromFileSystemRepresentation(NULL, (const UInt8 *)path,
                                                           (CFIndex)strlen(path), false);
    if (url == NULL) return 2;
    ExtAudioFileRef file = NULL;
    OSStatus status = ExtAudioFileOpenURL(url, &file);
    CFRelease(url);
    if (status != noErr) {
        *out_status = status;
        return 2;
    }
    AudioStreamBasicDescription source = {0};
    UInt32 size = sizeof source;
    status = ExtAudioFileGetProperty(file, kExtAudioFileProperty_FileDataFormat, &size, &source);
    if (status != noErr || source.mChannelsPerFrame == 0 || source.mSampleRate <= 0) {
        *out_status = status;
        ExtAudioFileDispose(file);
        return 3;
    }
    // Flottants entrelacés, au taux et au nombre de canaux du fichier : le
    // mélange en mono et le rééchantillonnage se font en Blood.
    AudioStreamBasicDescription client = {0};
    client.mSampleRate = source.mSampleRate;
    client.mFormatID = kAudioFormatLinearPCM;
    client.mFormatFlags = kAudioFormatFlagsNativeFloatPacked;
    client.mChannelsPerFrame = source.mChannelsPerFrame;
    client.mBitsPerChannel = 32;
    client.mFramesPerPacket = 1;
    client.mBytesPerFrame = 4 * source.mChannelsPerFrame;
    client.mBytesPerPacket = client.mBytesPerFrame;
    status = ExtAudioFileSetProperty(file, kExtAudioFileProperty_ClientDataFormat, sizeof client, &client);
    if (status != noErr) {
        *out_status = status;
        ExtAudioFileDispose(file);
        return 4;
    }
    struct flash_speech_audio *audio = malloc(sizeof *audio);
    if (audio == NULL) {
        ExtAudioFileDispose(file);
        return 4;
    }
    audio->file = file;
    audio->channels = source.mChannelsPerFrame;
    *out_handle = (uint64_t)(uintptr_t)audio;
    *out_rate = source.mSampleRate;
    *out_channels = source.mChannelsPerFrame;
    return 0;
}

// Nombre de trames lues ; 0 à la fin ou sur erreur.
uint32_t flash_speech_audio_read(uint64_t handle, float *out, size_t cap) {
    struct flash_speech_audio *audio = (struct flash_speech_audio *)(uintptr_t)handle;
    UInt32 frames = (UInt32)(cap / audio->channels);
    AudioBufferList list;
    list.mNumberBuffers = 1;
    list.mBuffers[0].mNumberChannels = audio->channels;
    list.mBuffers[0].mDataByteSize = frames * audio->channels * (UInt32)sizeof(float);
    list.mBuffers[0].mData = out;
    if (ExtAudioFileRead(audio->file, &frames, &list) != noErr) return 0;
    return frames;
}

void flash_speech_audio_close(uint64_t handle) {
    struct flash_speech_audio *audio = (struct flash_speech_audio *)(uintptr_t)handle;
    ExtAudioFileDispose(audio->file);
    free(audio);
}

// Zéro : le moteur choisit. Sur Mac la carte graphique dessine et transcrit.
int32_t flash_speech_threads(void) { return 0; }

// --- Aide aux tests ----------------------------------------------------------

// Mémoire physique du processus (celle que montre le Moniteur d'activité) et
// son maximum, en octets.
#include <libproc.h>
#include <unistd.h>
void flash_speech_memory(uint64_t *footprint, uint64_t *peak) {
    struct rusage_info_v4 info = {0};
    *footprint = 0;
    *peak = 0;
    if (proc_pid_rusage(getpid(), RUSAGE_INFO_V4, (rusage_info_t *)&info) == 0) {
        *footprint = info.ri_phys_footprint;
        *peak = info.ri_lifetime_max_phys_footprint;
    }
}
