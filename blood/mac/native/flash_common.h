#import <Foundation/Foundation.h>
#include <stdint.h>
#include <string.h>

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

void flash_push_event(uint32_t kind, uint32_t a, uint32_t b, const char *text, size_t len);
int flash_on_main(dispatch_block_t work);
