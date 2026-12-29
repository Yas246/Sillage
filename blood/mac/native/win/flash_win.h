#pragma once
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#ifndef NTDDI_VERSION
#define NTDDI_VERSION 0x0A000000
#endif
#include <windows.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <wchar.h>

enum { EVENT_HOTKEY = 1, EVENT_TRAY = 2, EVENT_MENU = 3, EVENT_SECOND = 4, EVENT_APPEARANCE = 5, EVENT_LAUNCHED = 6 };

uint32_t flash_system_dark(void);
uint32_t flash_reduced_motion(void);

void flash_push_event(uint32_t kind, uint32_t a, uint32_t b, const char *text, size_t len);

void flash_win_ui_thread(void);
void flash_win_wake_ui(void);
uint32_t flash_win_awake(void);

void flash_win_com(void);

uint64_t flash_win_put(const wchar_t *text, uint8_t *out, size_t cap);
wchar_t *flash_win_wide(const uint8_t *text, size_t len);

void flash_win_to_points(LONG px, LONG py, double *x, double *y);
POINT flash_win_to_pixels(double x, double y);
double flash_win_scale_at(LONG px, LONG py);

WORD flash_win_key(uint32_t code);

void flash_win_hotkeys_pause(bool paused);

wchar_t *flash_win_identity(HWND window);
