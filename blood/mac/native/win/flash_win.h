// Petits outils partagés par les fichiers du pont Windows. Les décisions sont
// en Blood ; ici on parle à Windows avec le même vocabulaire que le pont Mac
// (codes de touches, modificateurs, rôles), pour que Blood n'ait qu'un code.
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

// L'apparence du système, lue par `flash_win_host.c`.
uint32_t flash_system_dark(void);
uint32_t flash_reduced_motion(void);

// Range un événement pour Blood et réveille l'interface.
void flash_push_event(uint32_t kind, uint32_t a, uint32_t b, const char *text, size_t len);

// Le fil de l'interface : on le réveille en lui postant un message.
void flash_win_ui_thread(void);
void flash_win_wake_ui(void);
uint32_t flash_win_awake(void);

// COM pour le fil courant ; sans effet s'il l'a déjà.
void flash_win_com(void);

// Copie en UTF-8, au plus `cap` octets, sans couper un caractère.
uint64_t flash_win_put(const wchar_t *text, uint8_t *out, size_t cap);
// Le texte en UTF-16, à rendre avec `free`. Jamais NULL sauf mémoire pleine.
wchar_t *flash_win_wide(const uint8_t *text, size_t len);

// « Points » : ceux de `ui`. Chaque écran part de son coin physique, ses
// distances sont divisées par son échelle.
void flash_win_to_points(LONG px, LONG py, double *x, double *y);
POINT flash_win_to_pixels(double x, double y);
double flash_win_scale_at(LONG px, LONG py);

// Le code de touche Windows pour un code de touche Mac ; 0 s'il n'y en a pas.
WORD flash_win_key(uint32_t code);

// Échap est tenu par ZeDriver pour « stop » : on le lâche le temps de l'envoyer
// à une app.
void flash_win_hotkeys_pause(bool paused);

// L'identité d'une fenêtre : celle du menu Démarrer si elle est connue, sinon
// le chemin du programme. À rendre avec `free`.
wchar_t *flash_win_identity(HWND window);
