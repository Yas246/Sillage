// Micro : une file CoreAudio dont le rappel temps réel ne fait que mélanger en
// mono et ranger dans un tampon sans verrou. Blood le vide.
#import <AVFoundation/AVFoundation.h>
#import <AudioToolbox/AudioToolbox.h>
#import <CoreAudio/CoreAudio.h>
#include <fcntl.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <unistd.h>
#import "flash_common.h"

#define RING (1u << 21) // échantillons : plus de 40 s à 48 kHz
#define CHUNKS (1u << 13)
#define FRAMES 512u
#define BUFFERS 4

typedef struct {
    float *ring;
    _Atomic uint64_t written, read;
    uint32_t sizes[CHUNKS];
    _Atomic uint64_t pushed, popped;
    _Atomic uint64_t dropped;
    AudioQueueRef queue;
    uint32_t channels;
    int wake[2];
    dispatch_semaphore_t ready;
} Capture;

// Côté producteur : ni allocation, ni verrou.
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
                for (uint32_t ch = 0; ch < channels; ch++) sum += samples[(size_t)f * channels + ch];
                c->ring[(written + f) % RING] = sum / (float)channels;
            }
            c->sizes[pushed % CHUNKS] = n;
            atomic_store_explicit(&c->written, written + n, memory_order_release);
            atomic_store_explicit(&c->pushed, pushed + 1, memory_order_release);
            uint8_t one = 1;
            (void)write(c->wake[1], &one, 1);
            dispatch_semaphore_signal(c->ready);
        }
        samples += (size_t)n * channels;
        frames -= n;
    }
}

static void on_input(void *user, AudioQueueRef queue, AudioQueueBufferRef buffer, const AudioTimeStamp *start, UInt32 packets, const AudioStreamPacketDescription *desc) {
    (void)start;
    (void)packets;
    (void)desc;
    Capture *c = user;
    size_t frames = buffer->mAudioDataByteSize / (sizeof(float) * c->channels);
    push(c, buffer->mAudioData, frames, c->channels);
    AudioQueueEnqueueBuffer(queue, buffer, 0, NULL);
}

static Capture *capture_new(void) {
    Capture *c = calloc(1, sizeof *c);
    if (c == NULL) return NULL;
    c->ring = malloc(RING * sizeof(float));
    if (c->ring == NULL || pipe(c->wake) != 0) {
        free(c->ring);
        free(c);
        return NULL;
    }
    for (int i = 0; i < 2; i++) {
        fcntl(c->wake[i], F_SETFL, O_NONBLOCK);
        fcntl(c->wake[i], F_SETFD, FD_CLOEXEC);
    }
    c->ready = dispatch_semaphore_create(0);
    c->channels = 1;
    return c;
}

// ---- Les appareils ----

static OSStatus property(AudioObjectID of, AudioObjectPropertySelector what, AudioObjectPropertyScope scope, UInt32 *size, void *out) {
    AudioObjectPropertyAddress at = { what, scope, kAudioObjectPropertyElementMain };
    return AudioObjectGetPropertyData(of, &at, 0, NULL, size, out);
}

static uint32_t input_channels(AudioDeviceID device) {
    AudioObjectPropertyAddress at = { kAudioDevicePropertyStreamConfiguration, kAudioDevicePropertyScopeInput, kAudioObjectPropertyElementMain };
    UInt32 size = 0;
    if (AudioObjectGetPropertyDataSize(device, &at, 0, NULL, &size) != noErr || size == 0) return 0;
    AudioBufferList *list = malloc(size);
    if (list == NULL) return 0;
    uint32_t n = 0;
    if (AudioObjectGetPropertyData(device, &at, 0, NULL, &size, list) == noErr) {
        for (UInt32 i = 0; i < list->mNumberBuffers; i++) n += list->mBuffers[i].mNumberChannels;
    }
    free(list);
    return n;
}

static NSString *device_string(AudioDeviceID device, AudioObjectPropertySelector what) {
    CFStringRef text = NULL;
    UInt32 size = sizeof text;
    if (property(device, what, kAudioObjectPropertyScopeGlobal, &size, &text) != noErr || text == NULL) return nil;
    return (__bridge_transfer NSString *)text;
}

static AudioDeviceID default_input(void) {
    AudioDeviceID device = kAudioObjectUnknown;
    UInt32 size = sizeof device;
    property(kAudioObjectSystemObject, kAudioHardwarePropertyDefaultInputDevice, kAudioObjectPropertyScopeGlobal, &size, &device);
    return device;
}

// Les appareils qui ont une entrée ; `found` reçoit celui qui porte `wanted`.
static NSArray<NSString *> *inputs(NSString *wanted, AudioDeviceID *found) {
    NSMutableArray<NSString *> *names = [NSMutableArray array];
    AudioObjectPropertyAddress at = { kAudioHardwarePropertyDevices, kAudioObjectPropertyScopeGlobal, kAudioObjectPropertyElementMain };
    UInt32 size = 0;
    if (AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &at, 0, NULL, &size) != noErr || size == 0) return names;
    AudioDeviceID *all = malloc(size);
    if (all == NULL) return names;
    if (AudioObjectGetPropertyData(kAudioObjectSystemObject, &at, 0, NULL, &size, all) == noErr) {
        for (UInt32 i = 0; i < size / sizeof *all; i++) {
            if (input_channels(all[i]) == 0) continue;
            NSString *name = device_string(all[i], kAudioObjectPropertyName);
            if (name == nil) continue;
            [names addObject:name];
            if (found != NULL && *found == kAudioObjectUnknown && [name isEqualToString:wanted]) *found = all[i];
        }
    }
    free(all);
    return names;
}

uint32_t flash_mic_permission(void) {
    return (uint32_t)[AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio];
}

uint64_t flash_input_devices(uint8_t *out, size_t cap) {
    @autoreleasepool {
        return flash_put([inputs(@"", NULL) componentsJoinedByString:@"\n"], out, cap);
    }
}

uint64_t flash_default_input(uint8_t *out, size_t cap) {
    @autoreleasepool {
        AudioDeviceID device = default_input();
        return device == kAudioObjectUnknown ? 0 : flash_put(device_string(device, kAudioObjectPropertyName), out, cap);
    }
}

// ---- La capture ----

void flash_audio_close(uint64_t handle);

// `error` : étape (1 pas de micro, 2 introuvable, 3 config, 4 ouverture,
// 5 démarrage) puis le code de CoreAudio.
uint64_t flash_audio_start(const uint8_t *name, size_t len, uint32_t *rate, size_t rate_n, int32_t *error, size_t error_n) {
    if (rate_n < 1 || error_n < 2) return 0;
    @autoreleasepool {
        AudioDeviceID device = kAudioObjectUnknown;
        if (len == 0) {
            device = default_input();
            if (device == kAudioObjectUnknown) {
                error[0] = 1;
                return 0;
            }
        } else {
            inputs(flash_string(name, len), &device);
            if (device == kAudioObjectUnknown) {
                error[0] = 2;
                return 0;
            }
        }
        Float64 nominal = 0;
        UInt32 size = sizeof nominal;
        OSStatus r = property(device, kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, &size, &nominal);
        uint32_t channels = input_channels(device);
        NSString *uid = device_string(device, kAudioDevicePropertyDeviceUID);
        if (r != noErr || nominal <= 0 || channels == 0 || uid == nil) {
            error[0] = 3;
            error[1] = r;
            return 0;
        }
        Capture *c = capture_new();
        if (c == NULL) {
            error[0] = 4;
            return 0;
        }
        c->channels = channels;
        AudioStreamBasicDescription format = {
            .mSampleRate = nominal,
            .mFormatID = kAudioFormatLinearPCM,
            .mFormatFlags = kAudioFormatFlagIsFloat | kAudioFormatFlagIsPacked,
            .mBytesPerPacket = (UInt32)sizeof(float) * channels,
            .mFramesPerPacket = 1,
            .mBytesPerFrame = (UInt32)sizeof(float) * channels,
            .mChannelsPerFrame = channels,
            .mBitsPerChannel = 32,
        };
        r = AudioQueueNewInput(&format, on_input, c, NULL, NULL, 0, &c->queue);
        if (r == noErr) {
            CFStringRef cf_uid = (__bridge CFStringRef)uid;
            r = AudioQueueSetProperty(c->queue, kAudioQueueProperty_CurrentDevice, &cf_uid, sizeof cf_uid);
        }
        for (int i = 0; r == noErr && i < BUFFERS; i++) {
            AudioQueueBufferRef buffer = NULL;
            r = AudioQueueAllocateBuffer(c->queue, FRAMES * format.mBytesPerFrame, &buffer);
            if (r == noErr) r = AudioQueueEnqueueBuffer(c->queue, buffer, 0, NULL);
        }
        int stage = 4;
        if (r == noErr) {
            stage = 5;
            r = AudioQueueStart(c->queue, NULL);
        }
        if (r != noErr) {
            error[0] = stage;
            error[1] = r;
            flash_audio_close((uint64_t)(uintptr_t)c);
            return 0;
        }
        rate[0] = (uint32_t)nominal;
        return (uint64_t)(uintptr_t)c;
    }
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

static ssize_t read_bytes(int fd, void *into, size_t cap) { return read(fd, into, cap); }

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
    if (!waiting(c)) {
        // Plus rien à lire : le descripteur redevient muet.
        uint8_t sink[256];
        while (read_bytes(c->wake[0], sink, sizeof sink) > 0) {
        }
        if (waiting(c)) {
            uint8_t one = 1;
            (void)write(c->wake[1], &one, 1);
        }
    }
    return n;
}

uint32_t flash_audio_wait(uint64_t handle, uint64_t timeout_ms) {
    Capture *c = (Capture *)(uintptr_t)handle;
    if (c == NULL) return 0;
    dispatch_time_t end = dispatch_time(DISPATCH_TIME_NOW, (int64_t)(timeout_ms * NSEC_PER_MSEC));
    while (!waiting(c)) {
        if (dispatch_semaphore_wait(c->ready, end) != 0) return waiting(c) ? 1u : 0u;
    }
    return 1;
}

int32_t flash_audio_fd(uint64_t handle) {
    Capture *c = (Capture *)(uintptr_t)handle;
    return c == NULL ? -1 : c->wake[0];
}

uint64_t flash_audio_dropped(uint64_t handle) {
    Capture *c = (Capture *)(uintptr_t)handle;
    return c == NULL ? 0 : atomic_load(&c->dropped);
}

// Arrête le micro ; ce qui est déjà rangé reste à lire.
void flash_audio_stop(uint64_t handle) {
    Capture *c = (Capture *)(uintptr_t)handle;
    if (c == NULL || c->queue == NULL) return;
    AudioQueueStop(c->queue, true);
    AudioQueueDispose(c->queue, true);
    c->queue = NULL;
}

void flash_audio_close(uint64_t handle) {
    Capture *c = (Capture *)(uintptr_t)handle;
    if (c == NULL) return;
    flash_audio_stop(handle);
    close(c->wake[0]);
    close(c->wake[1]);
    c->ready = nil;
    free(c->ring);
    free(c);
}
