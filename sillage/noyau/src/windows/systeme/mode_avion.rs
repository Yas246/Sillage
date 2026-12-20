//! Bascule du mode avion via la page Paramètres et l'AutomationId stable
//! `SystemSettings_Radio_IsAirplaneModeEnabl` (port exact de `actions.mode_avion`).

use std::time::{Duration, Instant};

use uiautomation::patterns::UITogglePattern;
use uiautomation::types::ToggleState;
use windows::Win32::UI::WindowsAndMessaging::{PostMessageW, WM_CLOSE};

use crate::windows::fenetres::{est_fenetre, hwnd_from_isize, hwnds_de_process};
use crate::windows::uia::interrupteur_mode_avion;

fn ouvrir_uri(uri: &str) {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    let _ = std::process::Command::new("cmd")
        .args(["/c", "start", "", uri])
        .creation_flags(CREATE_NO_WINDOW)
        .spawn();
}

fn refermer_parametres(ouverts_avant: &[isize]) {
    std::thread::sleep(Duration::from_millis(600));
    for h in hwnds_de_process("SystemSettings.exe") {
        if !ouverts_avant.contains(&h) && est_fenetre(h) {
            unsafe {
                let _ = PostMessageW(
                    Some(hwnd_from_isize(h)),
                    WM_CLOSE,
                    Default::default(),
                    Default::default(),
                );
            }
        }
    }
}

/// Active (`Some(true)`), désactive (`Some(false)`) ou bascule (`None`) le mode avion.
pub fn basculer_mode_avion(voulu: Option<bool>) -> (bool, String) {
    let ouverts = hwnds_de_process("SystemSettings.exe");
    ouvrir_uri("ms-settings:network-airplanemode");
    let Some((interrupteur, etat)) = interrupteur_mode_avion(10.0) else {
        refermer_parametres(&ouverts);
        return (
            false,
            "l'interrupteur du mode avion est introuvable dans les Paramètres : rien changé"
                .to_string(),
        );
    };
    let cible = voulu.unwrap_or(!etat);
    if etat == cible {
        refermer_parametres(&ouverts);
        return (
            true,
            format!(
                "le mode avion est déjà {}",
                if etat { "activé" } else { "désactivé" }
            ),
        );
    }
    let bascule_ok = interrupteur
        .get_pattern::<UITogglePattern>()
        .and_then(|p| p.toggle())
        .is_ok();
    if !bascule_ok {
        refermer_parametres(&ouverts);
        return (false, "impossible de basculer l'interrupteur du mode avion".to_string());
    }
    let t0 = Instant::now();
    while t0.elapsed().as_secs_f64() < 6.0 {
        std::thread::sleep(Duration::from_millis(400));
        let attendu = if cible {
            ToggleState::On
        } else {
            ToggleState::Off
        };
        if interrupteur
            .get_pattern::<UITogglePattern>()
            .and_then(|p| p.get_toggle_state())
            .map(|s| s == attendu)
            .unwrap_or(false)
        {
            refermer_parametres(&ouverts);
            return (
                true,
                format!(
                    "mode avion {}",
                    if cible { "activé" } else { "désactivé" }
                ),
            );
        }
    }
    refermer_parametres(&ouverts);
    (false, "le mode avion n'a pas basculé".to_string())
}
