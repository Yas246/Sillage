//! Réglages directs de Windows (`system`) : luminosité, mode sombre, Wi-Fi,
//! Bluetooth, mode avion. Lit l'état, n'agit que s'il diffère, vérifie.

pub mod luminosite;
pub mod mode_avion;
pub mod radios;
pub mod son;
pub mod theme;

use crate::windows::systeme::luminosite::{fixer_luminosite, luminosite_ecran};
use crate::windows::systeme::mode_avion::basculer_mode_avion;
use crate::windows::systeme::radios::{basculer_radio, lire_radios};
use crate::windows::systeme::theme::{poser_theme, theme_sombre_actif};

const PAS_LUMINOSITE: i32 = 10;

pub fn regler_systeme(
    setting: &str,
    op: &str,
    valeur: Option<f64>,
    pas: i32,
) -> (bool, String) {
    let setting = setting.trim().to_lowercase();
    let op = op.trim().to_lowercase();
    let pas = pas.clamp(1, 10);

    match setting.as_str() {
        "brightness" => {
            let Some(actuelle) = luminosite_ecran() else {
                return (
                    false,
                    "cet écran ne publie pas sa luminosité (écran externe ?) : rien changé".into(),
                );
            };
            let cible: u8 = match op.as_str() {
                "set" => match valeur {
                    Some(v) => v.round().clamp(0.0, 100.0) as u8,
                    None => {
                        return (
                            false,
                            "aucune valeur demandée pour la luminosité : rien changé".into(),
                        )
                    }
                },
                "up" => (actuelle as i32 + PAS_LUMINOSITE * pas).min(100) as u8,
                "down" => (actuelle as i32 - PAS_LUMINOSITE * pas).max(0) as u8,
                "toggle" => {
                    if actuelle > 0 {
                        0
                    } else {
                        100
                    }
                }
                _ => return (false, format!("opération inconnue pour la luminosité : « {op} »")),
            };
            if cible == actuelle {
                let bord = if actuelle >= 100 {
                    " (au maximum)"
                } else if actuelle == 0 {
                    " (au minimum)"
                } else {
                    ""
                };
                return (true, format!("la luminosité est déjà à {actuelle}{bord}"));
            }
            match fixer_luminosite(cible) {
                Some(obtenue) if (obtenue as i32 - cible as i32).abs() <= 2 => {
                    (true, format!("luminosité de {actuelle} à {obtenue}"))
                }
                autre => (
                    false,
                    format!(
                        "la luminosité n'a pas pu être réglée à {cible} (lue : {:?})",
                        autre
                    ),
                ),
            }
        }
        "dark_mode" => {
            if !matches!(op.as_str(), "on" | "off" | "toggle") {
                return (
                    false,
                    format!("opération inconnue pour le mode sombre : « {op} »"),
                );
            }
            let actuel = theme_sombre_actif();
            let voulu = if op == "toggle" { !actuel } else { op == "on" };
            if voulu == actuel {
                return (
                    true,
                    format!(
                        "le mode {} est déjà actif",
                        if actuel { "sombre" } else { "clair" }
                    ),
                );
            }
            if !poser_theme(voulu) {
                return (false, "le registre des thèmes n'a pas pu être modifié".into());
            }
            if theme_sombre_actif() != voulu {
                return (
                    false,
                    "le mode sombre n'a pas pu être confirmé dans le registre".into(),
                );
            }
            (
                true,
                format!("mode {} activé", if voulu { "sombre" } else { "clair" }),
            )
        }
        "wifi" | "bluetooth" => {
            if !matches!(op.as_str(), "on" | "off" | "toggle") {
                return (
                    false,
                    format!("opération inconnue pour le {setting} : « {op} »"),
                );
            }
            let voulu = if op == "toggle" {
                match lire_radios() {
                    Ok((_, etats)) => etats.get(setting.as_str()).map(|s| s.as_str()) != Some("On"),
                    Err(_) => true,
                }
            } else {
                op == "on"
            };
            basculer_radio(&setting, voulu)
        }
        "airplane_mode" => {
            if !matches!(op.as_str(), "on" | "off" | "toggle") {
                return (
                    false,
                    format!("opération inconnue pour le mode avion : « {op} »"),
                );
            }
            basculer_mode_avion(if op == "toggle" {
                None
            } else {
                Some(op == "on")
            })
        }
        _ => (false, format!("réglage inconnu : « {setting} »")),
    }
}

#[cfg(test)]
mod tests_lecture_seule {
    use super::*;

    #[test]
    fn lecture_etat_systeme_sans_effet_de_bord() {
        // Lecture seule uniquement (jamais de bascule Wi-Fi/BT/mode avion)
        let _ = theme_sombre_actif();
        if let Ok((statut, _etats)) = lire_radios() {
            assert!(!statut.is_empty());
        }
        if let Ok((_mute, vol)) = son::etat_du_son() {
            assert!((0.0..=1.0).contains(&vol));
        }
        if let Some(l) = luminosite_ecran() {
            assert!(l <= 100);
        }
    }
}
