#import <Foundation/Foundation.h>
#include <time.h>
#import "flash_common.h"

#define FLASH_BUFFERED (8u * 1024u * 1024u)

@interface FlashRequest : NSObject <NSURLSessionDataDelegate>
@property(strong) NSCondition *ready;
@property(strong) NSMutableData *data;
@property(strong) NSURLSession *session;
@property(strong) NSURLSessionDataTask *task;
@property(copy) NSString *error;
@property(copy) NSString *range;
@property NSUInteger taken;
@property NSInteger status;
@property int64_t length;
@property BOOL answered, finished, closed;
@end

@implementation FlashRequest
- (void)URLSession:(NSURLSession *)session dataTask:(NSURLSessionDataTask *)task didReceiveResponse:(NSURLResponse *)response completionHandler:(void (^)(NSURLSessionResponseDisposition))done {
    (void)session;
    (void)task;
    [self.ready lock];
    self.status = [response isKindOfClass:NSHTTPURLResponse.class] ? ((NSHTTPURLResponse *)response).statusCode : 200;
    self.length = response.expectedContentLength;
    self.answered = YES;
    [self.ready broadcast];
    [self.ready unlock];
    done(NSURLSessionResponseAllow);
}
- (void)URLSession:(NSURLSession *)session dataTask:(NSURLSessionDataTask *)task didReceiveData:(NSData *)piece {
    (void)session;
    (void)task;
    [self.ready lock];
    while (self.data.length - self.taken > FLASH_BUFFERED && !self.closed) [self.ready wait];
    if (!self.closed) [self.data appendData:piece];
    [self.ready broadcast];
    [self.ready unlock];
}
- (void)URLSession:(NSURLSession *)session task:(NSURLSessionTask *)task didCompleteWithError:(NSError *)error {
    (void)session;
    (void)task;
    [self.ready lock];
    if (error != nil) self.error = error.localizedDescription;
    self.finished = YES;
    [self.ready broadcast];
    [self.ready unlock];
}
- (void)URLSession:(NSURLSession *)session task:(NSURLSessionTask *)task willPerformHTTPRedirection:(NSHTTPURLResponse *)response newRequest:(NSURLRequest *)request completionHandler:(void (^)(NSURLRequest *))done {
    (void)session;
    (void)task;
    (void)response;
    NSMutableURLRequest *next = [request mutableCopy];
    [next setValue:@"identity" forHTTPHeaderField:@"Accept-Encoding"];
    if (self.range != nil) [next setValue:self.range forHTTPHeaderField:@"Range"];
    done(next);
}
@end

static FlashRequest *request_of(uint64_t handle) { return (__bridge FlashRequest *)(void *)(uintptr_t)handle; }

uint64_t flash_http_open(const uint8_t *url, size_t len, uint64_t from) {
    @autoreleasepool {
        NSURL *to = [NSURL URLWithString:flash_string(url, len)];
        if (to == nil || to.scheme == nil) return 0;
        FlashRequest *r = [[FlashRequest alloc] init];
        r.ready = [[NSCondition alloc] init];
        r.data = [NSMutableData data];
        r.length = -1;
        NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:to];
        request.timeoutInterval = 60;
        [request setValue:@"identity" forHTTPHeaderField:@"Accept-Encoding"];
        if (from > 0) {
            r.range = [NSString stringWithFormat:@"bytes=%llu-", (unsigned long long)from];
            [request setValue:r.range forHTTPHeaderField:@"Range"];
        }
        NSURLSessionConfiguration *config = NSURLSessionConfiguration.ephemeralSessionConfiguration;
        config.URLCache = nil;
        config.requestCachePolicy = NSURLRequestReloadIgnoringLocalCacheData;
        NSOperationQueue *queue = [[NSOperationQueue alloc] init];
        queue.maxConcurrentOperationCount = 1;
        r.session = [NSURLSession sessionWithConfiguration:config delegate:r delegateQueue:queue];
        r.task = [r.session dataTaskWithRequest:request];
        [r.task resume];
        return (uint64_t)(uintptr_t)(__bridge_retained void *)r;
    }
}

uint32_t flash_http_response(uint64_t handle, int64_t *head, size_t n) {
    FlashRequest *r = request_of(handle);
    if (r == nil || n < 2) return 0;
    [r.ready lock];
    while (!r.answered && !r.finished) [r.ready wait];
    BOOL ok = r.answered;
    head[0] = r.status;
    head[1] = r.length;
    [r.ready unlock];
    return ok ? 1u : 0u;
}

int64_t flash_http_read(uint64_t handle, uint8_t *out, size_t cap, uint64_t timeout_ms) {
    FlashRequest *r = request_of(handle);
    if (r == nil || cap == 0) return -1;
    int64_t n = -2;
    @autoreleasepool {
        NSDate *end = [NSDate dateWithTimeIntervalSinceNow:(double)timeout_ms / 1000.0];
        [r.ready lock];
        while (r.data.length == r.taken && !r.finished) {
            if (![r.ready waitUntilDate:end]) break;
        }
        NSUInteger left = r.data.length - r.taken;
        if (left > 0) {
            NSUInteger take = left < cap ? left : cap;
            [r.data getBytes:out range:NSMakeRange(r.taken, take)];
            r.taken += take;
            if (r.taken == r.data.length || r.taken > FLASH_BUFFERED / 2) {
                [r.data replaceBytesInRange:NSMakeRange(0, r.taken) withBytes:NULL length:0];
                r.taken = 0;
            }
            n = (int64_t)take;
            [r.ready broadcast];
        } else if (r.finished) {
            n = r.error == nil ? 0 : -1;
        }
        [r.ready unlock];
    }
    return n;
}

uint64_t flash_http_error(uint64_t handle, uint8_t *out, size_t cap) {
    FlashRequest *r = request_of(handle);
    if (r == nil) return 0;
    @autoreleasepool {
        [r.ready lock];
        NSString *why = r.error;
        [r.ready unlock];
        return flash_put(why ?: @"connexion coupée", out, cap);
    }
}

void flash_http_close(uint64_t handle) {
    if (handle == 0) return;
    @autoreleasepool {
        FlashRequest *r = (__bridge_transfer FlashRequest *)(void *)(uintptr_t)handle;
        [r.ready lock];
        r.closed = YES;
        [r.ready broadcast];
        [r.ready unlock];
        [r.session invalidateAndCancel];
    }
}

uint32_t flash_http_post(const uint8_t *url, size_t len, const uint8_t *body, size_t size, const uint8_t *agent, size_t agent_len) {
    @autoreleasepool {
        NSURL *to = [NSURL URLWithString:flash_string(url, len)];
        if (to == nil || to.scheme == nil) return 0;
        NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:to];
        request.HTTPMethod = @"POST";
        request.HTTPBody = [NSData dataWithBytes:body length:size];
        request.timeoutInterval = 8;
        [request setValue:@"application/json" forHTTPHeaderField:@"Content-Type"];
        [request setValue:flash_string(agent, agent_len) forHTTPHeaderField:@"User-Agent"];
        NSURLSession *session = [NSURLSession sessionWithConfiguration:NSURLSessionConfiguration.ephemeralSessionConfiguration];
        dispatch_semaphore_t done = dispatch_semaphore_create(0);
        __block NSInteger status = 0;
        [[session dataTaskWithRequest:request completionHandler:^(NSData *data, NSURLResponse *response, NSError *error) {
            (void)data;
            if (error == nil && [response isKindOfClass:NSHTTPURLResponse.class]) status = ((NSHTTPURLResponse *)response).statusCode;
            dispatch_semaphore_signal(done);
        }] resume];
        dispatch_semaphore_wait(done, DISPATCH_TIME_FOREVER);
        [session finishTasksAndInvalidate];
        return (uint32_t)status;
    }
}
