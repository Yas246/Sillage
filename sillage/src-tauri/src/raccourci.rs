//! Raccourci clavier global (maintenir ou bascule) -> démarre/arrête l'écoute
//! et affiche/masque la capsule sans jamais prendre le focus.

use std::str::FromStr;
use std::sync::atomic::Ordering;
use tauri::{AppHandle, Emitter, Manager};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, Shortcut, ShortcutState};
use windows::Win32::Foundation::HWND;
use windows::Win32::UI::WindowsAndMessaging::{
    GetWindowLongPtrW, SetWindowLongPtrW, SetWindowPos, ShowWindow, GWL_EXSTYLE, HWND_TOPMOST,
    SWP_FRAMECHANGED, SWP_NOACTIVATE, SWP_NOMOVE, SWP_NOSIZE, SW_HIDE, SW_SHOWNOACTIVATE,
    WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TOPMOST,
};

/// Largeur de la capsule ; sa hauteur suit son contenu (voir `ajuster_capsule`).
pub const LARGEUR_CAPSULE: f64 = 400.0;

pub fn enregistrer(app: &AppHandle, raccourci: &str) -> Result<(), String> {
    let gs = app.global_shortcut();
    let _ = gs.unregister_all();
    let sc = Shortcut::from_str(raccourci)
        .map_err(|e| format!("Raccourci invalide « {raccourci} » : {e}"))?;
    gs.register(sc)
        .map_err(|e| format!("Impossible d'enregistrer « {raccourci} » : {e}"))
}

/// Affiche la fenêtre capsule avec `WS_EX_NOACTIVATE` + `SW_SHOWNOACTIVATE`
/// pour garantir qu'elle ne prenne jamais le focus clavier.
pub fn afficher_capsule_sans_focus(app: &AppHandle) {
    let Some(w) = app.get_webview_window("capsule") else {
        return;
    };
    if let Ok(hwnd) = w.hwnd() {
        let h = HWND(hwnd.0);
        unsafe {
            let style = GetWindowLongPtrW(h, GWL_EXSTYLE);
            let voulu = style
                | (WS_EX_NOACTIVATE.0 as isize)
                | (WS_EX_TOOLWINDOW.0 as isize)
                | (WS_EX_TOPMOST.0 as isize);
            if voulu != style {
                SetWindowLongPtrW(h, GWL_EXSTYLE, voulu);
                let _ = SetWindowPos(
                    h,
                    Some(HWND_TOPMOST),
                    0,
                    0,
                    0,
                    0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED,
                );
            }
            let _ = ShowWindow(h, SW_SHOWNOACTIVATE);
        }
    } else {
        let _ = w.show();
    }
}

/// Ajuste la hauteur de la capsule à celle de sa carte : jamais de bande vide sous le
/// contenu, une ligne pour « Écoute… », plus pour le plan ou la confirmation.
pub fn ajuster_capsule(app: &AppHandle, hauteur: f64) {
    redimensionner_capsule(app, LARGEUR_CAPSULE, hauteur.clamp(40.0, 360.0));
}

pub fn positionner_capsule(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("capsule") {
        if let Ok(Some(m)) = w.current_monitor() {
            let scale = m.scale_factor();
            let mw = m.size().width as f64 / scale;
            let mh = m.size().height as f64 / scale;
            let taille = w.outer_size().unwrap_or(tauri::PhysicalSize::new(400, 160));
            let ww = taille.width as f64 / scale;
            let wh = taille.height as f64 / scale;
            let x = ((mw - ww) / 2.0 * scale).round() as i32;
            let y = ((mh - wh - 72.0) * scale).round() as i32;
            let _ = w.set_position(tauri::PhysicalPosition::new(x, y));
        }
    }
}

pub fn redimensionner_capsule(app: &AppHandle, largeur: f64, hauteur: f64) {
    if let Some(w) = app.get_webview_window("capsule") {
        let _ = w.set_size(tauri::LogicalSize::new(largeur, hauteur));
        positionner_capsule(app);
    }
}

pub fn masquer_capsule(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("capsule") {
        // Masquage Win32, symétrique de l'affichage brut ci-dessus : la capsule est montrée
        // hors de Tauri pour ne jamais prendre le focus, donc Tauri la croit déjà cachée et
        // sa propre demande de masquage ne fait rien (mesuré : `hide()` répond Ok, la
        // fenêtre reste à l'écran).
        match w.hwnd() {
            Ok(h) => unsafe {
                let _ = ShowWindow(HWND(h.0), SW_HIDE);
            },
            Err(_) => {
                let _ = w.hide();
            }
        }
    }
    let _ = app.emit(
        "sillage-evenement",
        &noyau::evenements::Evenement::Etat {
            etat: noyau::etat::Etat::Repos,
        },
    );
}

pub fn gerer_evenement(
    app: &AppHandle,
    shortcut: &Shortcut,
    event: tauri_plugin_global_shortcut::ShortcutEvent,
) {
    let state = app.state::<crate::EtatApp>();
    let (sc_str, mode, en_pause) = {
        let r = state
            .reglages
            .read()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        (
            r.raccourci.clone(),
            r.mode_raccourci.clone(),
            state.en_pause.load(Ordering::Relaxed),
        )
    };
    if en_pause {
        return;
    }
    let Ok(attendu) = Shortcut::from_str(&sc_str) else {
        return;
    };
    if shortcut != &attendu {
        return;
    }

    if mode == "bascule" {
        if event.state() != ShortcutState::Pressed {
            return;
        }
        let actif = state.en_ecoute.fetch_xor(true, Ordering::SeqCst);
        if !actif {
            state.capsule_visible.store(true, Ordering::Relaxed);
            positionner_capsule(app);
            let _ = app.emit(
                "sillage-evenement",
                &noyau::evenements::Evenement::Etat {
                    etat: noyau::etat::Etat::Ecoute,
                },
            );
            afficher_capsule_sans_focus(app);
            crate::demarrer_ecoute_interne(app);
            crate::sounds::play(crate::sounds::SoundKind::Start);
        } else {
            state.capsule_visible.store(false, Ordering::Relaxed);
            let _ = app.emit("arreter-segment", ());
            crate::sounds::play(crate::sounds::SoundKind::Stop);
        }
    } else {
        // Mode maintenir (push-to-talk)
        match event.state() {
            ShortcutState::Pressed => {
                if !state.en_ecoute.swap(true, Ordering::SeqCst) {
                    state.capsule_visible.store(true, Ordering::Relaxed);
                    positionner_capsule(app);
                    let _ = app.emit(
                        "sillage-evenement",
                        &noyau::evenements::Evenement::Etat {
                            etat: noyau::etat::Etat::Ecoute,
                        },
                    );
                    afficher_capsule_sans_focus(app);
                    crate::demarrer_ecoute_interne(app);
                    crate::sounds::play(crate::sounds::SoundKind::Start);
                }
            }
            ShortcutState::Released => {
                if state.en_ecoute.swap(false, Ordering::SeqCst) {
                    state.capsule_visible.store(false, Ordering::Relaxed);
                    let _ = app.emit("arreter-segment", ());
                    crate::sounds::play(crate::sounds::SoundKind::Stop);
                }
            }
        }
    }
}
