//! Radios Windows (Wi-Fi, Bluetooth) via WinRT natif `windows::Devices::Radios::Radio`
//! (zéro script PowerShell, validé en Spike S4).

use std::collections::HashMap;

use windows::Devices::Radios::{Radio, RadioAccessStatus, RadioKind, RadioState};

fn genre_vers_kind(genre: &str) -> Option<(&'static str, RadioKind)> {
    match genre.trim().to_lowercase().as_str() {
        "wifi" => Some(("Wi-Fi", RadioKind::WiFi)),
        "bluetooth" => Some(("Bluetooth", RadioKind::Bluetooth)),
        _ => None,
    }
}

fn nom_genre(kind: RadioKind) -> Option<&'static str> {
    match kind {
        RadioKind::WiFi => Some("wifi"),
        RadioKind::Bluetooth => Some("bluetooth"),
        _ => None,
    }
}

fn statut_str(st: RadioAccessStatus) -> &'static str {
    match st {
        RadioAccessStatus::Allowed => "Allowed",
        RadioAccessStatus::DeniedByUser => "DeniedByUser",
        RadioAccessStatus::DeniedBySystem => "DeniedBySystem",
        RadioAccessStatus::Unspecified => "Unspecified",
        _ => "Unknown",
    }
}

fn etat_str(st: RadioState) -> &'static str {
    match st {
        RadioState::On => "On",
        RadioState::Off => "Off",
        RadioState::Disabled => "Disabled",
        _ => "Unknown",
    }
}

/// Lit les états des radios Wi-Fi et Bluetooth (lecture seule).
pub fn lire_radios() -> Result<(String, HashMap<String, String>), String> {
    let access = Radio::RequestAccessAsync()
        .map_err(|e| format!("RequestAccessAsync : {e}"))?
        .get()
        .map_err(|e| format!("RequestAccess get : {e}"))?;
    let statut = statut_str(access).to_string();
    let mut etats = HashMap::new();
    let radios = Radio::GetRadiosAsync()
        .map_err(|e| format!("GetRadiosAsync : {e}"))?
        .get()
        .map_err(|e| format!("GetRadios get : {e}"))?;
    for r in radios {
        if let (Ok(k), Ok(s)) = (r.Kind(), r.State()) {
            if let Some(g) = nom_genre(k) {
                etats.entry(g.to_string())
                    .and_modify(|existing: &mut String| {
                        // Si plusieurs adaptateurs : On gagne si au moins un est On (comme radio.ps1)
                        if s == RadioState::On {
                            *existing = "On".to_string();
                        }
                    })
                    .or_insert_with(|| etat_str(s).to_string());
            }
        }
    }
    Ok((statut, etats))
}

/// Active (`voulu = true`) ou coupe (`false`) le Wi-Fi ou le Bluetooth, avec vérification.
pub fn basculer_radio(genre: &str, voulu: bool) -> (bool, String) {
    let Some((nom, kind)) = genre_vers_kind(genre) else {
        return (false, format!("radio inconnue : « {genre} »"));
    };
    let cle = match kind {
        RadioKind::WiFi => "wifi",
        RadioKind::Bluetooth => "bluetooth",
        _ => return (false, format!("radio non gérée : « {genre} »")),
    };
    let cible_str = if voulu { "On" } else { "Off" };

    let (_, avant) = match lire_radios() {
        Ok(v) => v,
        Err(e) => return (false, format!("impossible de lire l'état de {nom} : {e}")),
    };
    let Some(etat_avant) = avant.get(cle) else {
        return (false, format!("aucun {nom} sur cet appareil : rien changé"));
    };
    if etat_avant == cible_str {
        return (
            true,
            format!(
                "le {nom} est déjà {}",
                if voulu { "activé" } else { "désactivé" }
            ),
        );
    }

    let access = match Radio::RequestAccessAsync().and_then(|a| a.get()) {
        Ok(a) => a,
        Err(e) => return (false, format!("accès aux radios refusé pour {nom} : {e}")),
    };
    if access != RadioAccessStatus::Allowed {
        return (
            false,
            format!("le {nom} : Windows a refusé le changement ({})", statut_str(access)),
        );
    }

    let radios = match Radio::GetRadiosAsync().and_then(|a| a.get()) {
        Ok(r) => r,
        Err(e) => return (false, format!("liste des radios indisponible : {e}")),
    };
    let cibles: Vec<Radio> = radios
        .into_iter()
        .filter(|r| r.Kind().map(|k| k == kind).unwrap_or(false))
        .collect();
    if cibles.is_empty() {
        return (false, format!("aucun {nom} sur cet appareil : rien changé"));
    }
    for r in &cibles {
        if let Err(e) = r.SetStateAsync(if voulu { RadioState::On } else { RadioState::Off }) {
            return (false, format!("échec du changement d'état de {nom} : {e}"));
        }
    }

    let (_, apres) = match lire_radios() {
        Ok(v) => v,
        Err(e) => return (false, format!("relecture de {nom} impossible : {e}")),
    };
    if apres.get(cle).map(|s| s.as_str()) != Some(cible_str) {
        let lu = apres.get(cle).map(|s| s.as_str()).unwrap_or("rien");
        return (false, format!("le {nom} n'a pas changé d'état (lu : {lu})"));
    }
    (
        true,
        format!("{nom} {}", if voulu { "activé" } else { "désactivé" }),
    )
}
