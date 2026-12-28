// Petits outils partagés par les fichiers du pont.
#import <Foundation/Foundation.h>
#include <stdint.h>
#include <string.h>

// Copie `text` en UTF-8 dans `out`, au plus `cap` octets, et rend le nombre
// d'octets écrits (un caractère n'est jamais coupé).
static inline uint64_t flash_put(NSString *text, uint8_t *out, size_t cap) {
    if (text == nil || out == NULL || cap == 0) return 0;
    NSUInteger used = 0;
    [text getBytes:out maxLength:cap usedLength:&used encoding:NSUTF8StringEncoding
           options:0 range:NSMakeRange(0, text.length) remainingRange:NULL];
    return used;
}

static inline NSString *flash_string(const uint8_t *bytes, size_t len) {
    if (len == 0) return @"";
    NSString *s = [[NSString alloc] initWithBytes:bytes length:len encoding:NSUTF8StringEncoding];
    return s != nil ? s : @"";
}

// Range un événement pour Blood et réveille qui surveille le descripteur.
void flash_push_event(uint32_t kind, uint32_t a, uint32_t b, const char *text, size_t len);
// Exécute `work` sur le fil principal ; abandonne au bout d'une seconde s'il
// est occupé, plutôt que d'attendre sans fin. Rend 1 si c'est fait.
int flash_on_main(dispatch_block_t work);
