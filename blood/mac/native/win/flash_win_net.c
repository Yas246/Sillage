#include "flash_win.h"
#include <stdlib.h>
#include <string.h>
#include <winhttp.h>

#define BUFFERED (8u * 1024u * 1024u)
#define PIECE (64u * 1024u)

typedef struct {
    SRWLOCK lock;
    CONDITION_VARIABLE changed;
    uint8_t *ring;
    size_t head, count;
    wchar_t *url;
    uint64_t from;
    HINTERNET session, connection, request;
    int64_t length;
    DWORD status, error;
    bool answered, finished, closed;
    LONG holders;
} Request;

static void let_go(Request *r) {
    if (InterlockedDecrement(&r->holders) != 0) return;
    free(r->ring);
    free(r->url);
    free(r);
}

static bool step(BOOL ok, DWORD *error) {
    if (!ok) *error = GetLastError();
    return ok != FALSE;
}

static bool hold(Request *r, HINTERNET *place, HINTERNET handle, DWORD *error) {
    if (handle == NULL) {
        *error = GetLastError();
        return false;
    }
    AcquireSRWLockExclusive(&r->lock);
    bool closed = r->closed;
    if (!closed) *place = handle;
    ReleaseSRWLockExclusive(&r->lock);
    if (closed) WinHttpCloseHandle(handle);
    return !closed;
}

static bool open_request(Request *r, DWORD *error) {
    URL_COMPONENTS u = { .dwStructSize = sizeof u, .dwSchemeLength = (DWORD)-1, .dwHostNameLength = (DWORD)-1, .dwUrlPathLength = (DWORD)-1, .dwExtraInfoLength = (DWORD)-1 };
    if (!step(WinHttpCrackUrl(r->url, 0, 0, &u), error)) return false;
    wchar_t host[256];
    if (u.dwHostNameLength == 0 || u.dwHostNameLength >= 256) return false;
    wcsncpy(host, u.lpszHostName, u.dwHostNameLength);
    host[u.dwHostNameLength] = 0;
    if (!hold(r, &r->session, WinHttpOpen(L"ZeDriver", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, NULL, NULL, 0), error)) return false;
    WinHttpSetTimeouts(r->session, 30000, 30000, 60000, 60000);
    if (!hold(r, &r->connection, WinHttpConnect(r->session, host, u.nPort, 0), error)) return false;
    const wchar_t *path = u.dwUrlPathLength > 0 ? u.lpszUrlPath : (u.dwExtraInfoLength > 0 ? u.lpszExtraInfo : L"/");
    DWORD secure = u.nScheme == INTERNET_SCHEME_HTTPS ? WINHTTP_FLAG_SECURE : 0;
    if (!hold(r, &r->request, WinHttpOpenRequest(r->connection, L"GET", path, NULL, WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES, secure | WINHTTP_FLAG_REFRESH), error)) return false;
    wchar_t head[96];
    if (r->from > 0) swprintf(head, 96, L"Accept-Encoding: identity\r\nRange: bytes=%llu-", (unsigned long long)r->from);
    else swprintf(head, 96, L"Accept-Encoding: identity");
    if (!step(WinHttpSendRequest(r->request, head, (DWORD)-1, WINHTTP_NO_REQUEST_DATA, 0, 0, 0), error)) return false;
    return step(WinHttpReceiveResponse(r->request, NULL), error);
}

static void read_head(Request *r) {
    DWORD status = 0, size = sizeof status;
    WinHttpQueryHeaders(r->request, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, WINHTTP_HEADER_NAME_BY_INDEX, &status, &size, WINHTTP_NO_HEADER_INDEX);
    wchar_t said[32];
    DWORD said_size = sizeof said;
    int64_t length = -1;
    if (WinHttpQueryHeaders(r->request, WINHTTP_QUERY_CONTENT_LENGTH, WINHTTP_HEADER_NAME_BY_INDEX, said, &said_size, WINHTTP_NO_HEADER_INDEX)) length = _wcstoi64(said, NULL, 10);
    AcquireSRWLockExclusive(&r->lock);
    r->status = status;
    r->length = length;
    r->answered = true;
    WakeAllConditionVariable(&r->changed);
    ReleaseSRWLockExclusive(&r->lock);
}

static bool store(Request *r, const uint8_t *piece, size_t n) {
    AcquireSRWLockExclusive(&r->lock);
    while (r->count + n > BUFFERED && !r->closed) SleepConditionVariableSRW(&r->changed, &r->lock, INFINITE, 0);
    bool open = !r->closed;
    if (open) {
        size_t at = (r->head + r->count) % BUFFERED;
        size_t first = n < BUFFERED - at ? n : BUFFERED - at;
        memcpy(r->ring + at, piece, first);
        memcpy(r->ring, piece + first, n - first);
        r->count += n;
        WakeAllConditionVariable(&r->changed);
    }
    ReleaseSRWLockExclusive(&r->lock);
    return open;
}

static DWORD WINAPI fetch(void *user) {
    Request *r = user;
    DWORD error = 0;
    bool ok = open_request(r, &error);
    if (ok) {
        read_head(r);
        uint8_t *piece = malloc(PIECE);
        ok = piece != NULL;
        while (ok) {
            DWORD n = 0;
            ok = step(WinHttpReadData(r->request, piece, PIECE, &n), &error);
            if (!ok || n == 0) break;
            ok = store(r, piece, n);
        }
        free(piece);
    }
    AcquireSRWLockExclusive(&r->lock);
    if (!ok) r->error = error != 0 ? error : ERROR_WINHTTP_CONNECTION_ERROR;
    r->finished = true;
    HINTERNET request = r->request, connection = r->connection, session = r->session;
    r->request = r->connection = r->session = NULL;
    WakeAllConditionVariable(&r->changed);
    ReleaseSRWLockExclusive(&r->lock);
    if (request != NULL) WinHttpCloseHandle(request);
    if (connection != NULL) WinHttpCloseHandle(connection);
    if (session != NULL) WinHttpCloseHandle(session);
    let_go(r);
    return 0;
}

uint64_t flash_http_open(const uint8_t *url, size_t len, uint64_t from) {
    Request *r = calloc(1, sizeof *r);
    if (r == NULL) return 0;
    InitializeSRWLock(&r->lock);
    InitializeConditionVariable(&r->changed);
    r->holders = 2;
    r->length = -1;
    r->from = from;
    r->url = flash_win_wide(url, len);
    r->ring = malloc(BUFFERED);
    HANDLE thread = NULL;
    if (r->url != NULL && r->ring != NULL && wcsstr(r->url, L"://") != NULL) thread = CreateThread(NULL, 0, fetch, r, 0, NULL);
    if (thread == NULL) {
        r->holders = 1;
        let_go(r);
        return 0;
    }
    CloseHandle(thread);
    return (uint64_t)(uintptr_t)r;
}

uint32_t flash_http_response(uint64_t handle, int64_t *head, size_t n) {
    Request *r = (Request *)(uintptr_t)handle;
    if (r == NULL || n < 2) return 0;
    AcquireSRWLockExclusive(&r->lock);
    while (!r->answered && !r->finished) SleepConditionVariableSRW(&r->changed, &r->lock, INFINITE, 0);
    bool ok = r->answered;
    head[0] = r->status;
    head[1] = r->length;
    ReleaseSRWLockExclusive(&r->lock);
    return ok ? 1u : 0u;
}

int64_t flash_http_read(uint64_t handle, uint8_t *out, size_t cap, uint64_t timeout_ms) {
    Request *r = (Request *)(uintptr_t)handle;
    if (r == NULL || cap == 0) return -1;
    int64_t n = -2;
    ULONGLONG end = GetTickCount64() + timeout_ms;
    AcquireSRWLockExclusive(&r->lock);
    while (r->count == 0 && !r->finished) {
        ULONGLONG now = GetTickCount64();
        if (now >= end || !SleepConditionVariableSRW(&r->changed, &r->lock, (DWORD)(end - now), 0)) break;
    }
    if (r->count > 0) {
        size_t take = r->count < cap ? r->count : cap;
        size_t first = take < BUFFERED - r->head ? take : BUFFERED - r->head;
        memcpy(out, r->ring + r->head, first);
        memcpy(out + first, r->ring, take - first);
        r->head = (r->head + take) % BUFFERED;
        r->count -= take;
        n = (int64_t)take;
        WakeAllConditionVariable(&r->changed);
    } else if (r->finished) {
        n = r->error == 0 ? 0 : -1;
    }
    ReleaseSRWLockExclusive(&r->lock);
    return n;
}

uint64_t flash_http_error(uint64_t handle, uint8_t *out, size_t cap) {
    Request *r = (Request *)(uintptr_t)handle;
    if (r == NULL) return 0;
    AcquireSRWLockShared(&r->lock);
    DWORD error = r->error;
    ReleaseSRWLockShared(&r->lock);
    const wchar_t *why = L"connexion coupée";
    if (error == ERROR_WINHTTP_NAME_NOT_RESOLVED) why = L"pas de connexion internet";
    else if (error == ERROR_WINHTTP_TIMEOUT) why = L"le serveur ne répond pas";
    else if (error == ERROR_WINHTTP_CANNOT_CONNECT) why = L"connexion au serveur impossible";
    else if (error == ERROR_WINHTTP_SECURE_FAILURE) why = L"connexion sécurisée refusée";
    return flash_win_put(why, out, cap);
}

void flash_http_close(uint64_t handle) {
    Request *r = (Request *)(uintptr_t)handle;
    if (r == NULL) return;
    AcquireSRWLockExclusive(&r->lock);
    r->closed = true;
    HINTERNET request = r->request;
    r->request = NULL;
    WakeAllConditionVariable(&r->changed);
    ReleaseSRWLockExclusive(&r->lock);
    if (request != NULL) WinHttpCloseHandle(request);
    let_go(r);
}

uint32_t flash_http_post(const uint8_t *url, size_t len, const uint8_t *body, size_t size, const uint8_t *agent, size_t agent_len) {
    DWORD status = 0;
    wchar_t *to = flash_win_wide(url, len);
    wchar_t *who = flash_win_wide(agent, agent_len);
    HINTERNET session = NULL, connection = NULL, request = NULL;
    URL_COMPONENTS u = { .dwStructSize = sizeof u, .dwSchemeLength = (DWORD)-1, .dwHostNameLength = (DWORD)-1, .dwUrlPathLength = (DWORD)-1, .dwExtraInfoLength = (DWORD)-1 };
    wchar_t host[256];
    if (to != NULL && who != NULL && WinHttpCrackUrl(to, 0, 0, &u) && u.dwHostNameLength > 0 && u.dwHostNameLength < 256) {
        wcsncpy(host, u.lpszHostName, u.dwHostNameLength);
        host[u.dwHostNameLength] = 0;
        session = WinHttpOpen(who, WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, NULL, NULL, 0);
    }
    if (session != NULL) {
        WinHttpSetTimeouts(session, 8000, 8000, 8000, 8000);
        connection = WinHttpConnect(session, host, u.nPort, 0);
    }
    if (connection != NULL) {
        DWORD secure = u.nScheme == INTERNET_SCHEME_HTTPS ? WINHTTP_FLAG_SECURE : 0;
        request = WinHttpOpenRequest(connection, L"POST", u.dwUrlPathLength > 0 ? u.lpszUrlPath : L"/", NULL, WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES, secure);
    }
    if (request != NULL && WinHttpSendRequest(request, L"Content-Type: application/json", (DWORD)-1, (LPVOID)body, (DWORD)size, (DWORD)size, 0) && WinHttpReceiveResponse(request, NULL)) {
        DWORD room = sizeof status;
        if (!WinHttpQueryHeaders(request, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, WINHTTP_HEADER_NAME_BY_INDEX, &status, &room, WINHTTP_NO_HEADER_INDEX)) status = 0;
    }
    if (request != NULL) WinHttpCloseHandle(request);
    if (connection != NULL) WinHttpCloseHandle(connection);
    if (session != NULL) WinHttpCloseHandle(session);
    free(to);
    free(who);
    return status;
}
