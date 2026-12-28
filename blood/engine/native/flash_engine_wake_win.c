// Le réveil de l'interface sur Windows : un événement au lieu d'un tube, et un
// message au fil de l'interface. Aucune décision ici, tout est en Blood.
#include <windows.h>
#include <stddef.h>
#include <stdint.h>

// Du pont Windows (`flash.mac`), dont ce paquet dépend.
void flash_win_wake_ui(void);

#define WAKES 256
static HANDLE g_wakes[WAKES];
static SRWLOCK g_lock = SRWLOCK_INIT;

static HANDLE wake_at(int32_t fd) {
    if (fd < 0 || fd >= WAKES) return NULL;
    AcquireSRWLockShared(&g_lock);
    HANDLE event = g_wakes[fd];
    ReleaseSRWLockShared(&g_lock);
    return event;
}

// `fds` reçoit deux fois la même case ; 0 si c'est ouvert.
int32_t flash_engine_wake_open(int32_t *fds, size_t n) {
    HANDLE event = n >= 2 ? CreateEventW(NULL, TRUE, FALSE, NULL) : NULL;
    if (event == NULL) return -1;
    int32_t at = -1;
    AcquireSRWLockExclusive(&g_lock);
    for (int32_t i = 0; i < WAKES && at < 0; i++) {
        if (g_wakes[i] == NULL) at = i;
    }
    if (at >= 0) g_wakes[at] = event;
    ReleaseSRWLockExclusive(&g_lock);
    if (at < 0) {
        CloseHandle(event);
        return -1;
    }
    fds[0] = at;
    fds[1] = at;
    return 0;
}

void flash_engine_wake_signal(int32_t fd) {
    HANDLE event = wake_at(fd);
    if (event != NULL) SetEvent(event);
    flash_win_wake_ui();
}

void flash_engine_wake_drain(int32_t fd) {
    HANDLE event = wake_at(fd);
    if (event != NULL) ResetEvent(event);
}

uint32_t flash_engine_wake_wait(int32_t fd, uint32_t timeout_ms) {
    HANDLE event = wake_at(fd);
    return event != NULL && WaitForSingleObject(event, timeout_ms) == WAIT_OBJECT_0 ? 1u : 0u;
}

void flash_engine_wake_close(int32_t read_end, int32_t write_end) {
    (void)write_end;
    if (read_end < 0 || read_end >= WAKES) return;
    AcquireSRWLockExclusive(&g_lock);
    HANDLE event = g_wakes[read_end];
    g_wakes[read_end] = NULL;
    ReleaseSRWLockExclusive(&g_lock);
    if (event != NULL) CloseHandle(event);
}
