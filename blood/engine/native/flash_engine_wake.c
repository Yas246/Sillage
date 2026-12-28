// Un tube pour réveiller la boucle de l'interface : un octet par événement.
// Aucune décision ici, tout est en Blood.
#include <fcntl.h>
#include <poll.h>
#include <stddef.h>
#include <stdint.h>
#include <unistd.h>

// `fds` reçoit le côté lecture puis le côté écriture ; 0 si le tube s'ouvre.
int32_t flash_engine_wake_open(int32_t *fds, size_t n) {
    int ends[2];
    if (n < 2 || pipe(ends) != 0) return -1;
    for (int i = 0; i < 2; i++) {
        fcntl(ends[i], F_SETFL, O_NONBLOCK);
        fcntl(ends[i], F_SETFD, FD_CLOEXEC);
        fds[i] = ends[i];
    }
    return 0;
}

// Tube plein : il est déjà lisible, rien à ajouter.
void flash_engine_wake_signal(int32_t fd) {
    uint8_t one = 1;
    (void)write(fd, &one, 1);
}

void flash_engine_wake_drain(int32_t fd) {
    uint8_t sink[256];
    while (read(fd, sink, sizeof sink) > 0) {
    }
}

uint32_t flash_engine_wake_wait(int32_t fd, uint32_t timeout_ms) {
    struct pollfd at = { .fd = fd, .events = POLLIN };
    return poll(&at, 1, (int)timeout_ms) > 0 ? 1u : 0u;
}

void flash_engine_wake_close(int32_t read_end, int32_t write_end) {
    close(read_end);
    close(write_end);
}
