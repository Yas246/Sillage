//! Garde du Bloc-notes Windows 11 à onglets : ne jamais écrire ni envoyer de
//! touche destructrice dans un onglet non enregistré de l'utilisateur.

use std::time::Duration;

use crate::texte::plan_onglet;
use crate::windows::clavier::{clavier_vers, texte_focus};
use crate::windows::fenetres::est_blocnotes;
use crate::windows::premier_plan::ContexteWindows;

/// Garde pour `press_keys` vers le Bloc-notes : sur un onglet ni vide ni le nôtre,
/// refus de toute touche qui modifie ou ferme.
pub fn blocnotes_touche_refusee(ctx: &ContexteWindows, hwnd: isize, keys: &str) -> String {
    if !est_blocnotes(hwnd) {
        return String::new();
    }
    let stocke = ctx.blocnotes_onglet.get(&hwnd).map(|s| s.as_str()).unwrap_or("");
    if let Some(contenu) = texte_focus() {
        if contenu.trim().is_empty()
            || (!stocke.trim().is_empty() && contenu.trim() == stocke.trim())
        {
            return String::new();
        }
    }
    let k = keys.to_uppercase();
    let interdites = [
        "{ENTER}", "{DEL}", "{DELETE}", "{BS}", "{BACKSPACE}", "^A", "^X", "^V", "^W", "^S", "^P",
        "^F", "^H", "^Z", "^Y", "^K", "^N",
    ];
    if interdites.iter().any(|x| k.contains(x)) {
        return format!(
            "touches « {keys} » refusées dans le Bloc-notes : l'onglet actif n'est ni vide ni le nôtre"
        );
    }
    let texte_nu = retire_modificateurs_touches(keys);
    if texte_nu.chars().any(|c| c.is_ascii_alphanumeric()) {
        return format!(
            "touches « {keys} » refusées dans le Bloc-notes : l'onglet actif n'est ni vide ni le nôtre"
        );
    }
    String::new()
}

fn retire_modificateurs_touches(keys: &str) -> String {
    // Retire les séquences ^X / ^{X} / {TOUCHE} / + % ~ ^ (comme la regex Python)
    let chars: Vec<char> = keys.chars().collect();
    let mut out = String::new();
    let mut i = 0;
    while i < chars.len() {
        match chars[i] {
            '{' => {
                while i < chars.len() && chars[i] != '}' {
                    i += 1;
                }
                if i < chars.len() {
                    i += 1;
                }
            }
            '^' => {
                i += 1;
                if i < chars.len() && chars[i] == '{' {
                    while i < chars.len() && chars[i] != '}' {
                        i += 1;
                    }
                    if i < chars.len() {
                        i += 1;
                    }
                } else if i < chars.len() && chars[i].is_ascii_alphabetic() {
                    i += 1;
                    while i < chars.len() && chars[i].is_ascii_alphabetic() {
                        i += 1;
                    }
                }
            }
            '+' | '%' | '~' => {
                i += 1;
            }
            c => {
                out.push(c);
                i += 1;
            }
        }
    }
    out
}

/// Avant de taper dans le Bloc-notes : lire la zone active et suivre `plan_onglet`.
/// Retour : Ok(contenu_precedent) si la frappe est permise, Err(message) si refusée.
pub fn preparer_blocnotes(ctx: &mut ContexteWindows, hwnd: isize) -> Result<String, String> {
    let contenu_opt = texte_focus();
    let stocke = ctx.blocnotes_onglet.get(&hwnd).map(|s| s.as_str());
    let decision = plan_onglet(contenu_opt.as_deref(), stocke);
    match decision {
        "refuser" => Err(
            "la zone de saisie du Bloc-notes ne se laisse pas lire : rien tapé".to_string(),
        ),
        "direct" => Ok(contenu_opt.unwrap_or_default()),
        "réutiliser" => {
            if let Err(e) = clavier_vers(ctx, hwnd, "", "^{END}", "Bloc-notes", false) {
                return Err(format!(
                    "impossible d'atteindre la fin de l'onglet de l'agent ({e}) : rien tapé"
                ));
            }
            Ok(contenu_opt.unwrap_or_default())
        }
        _ => {
            // "neuf" : ouvrir un onglet neuf et vérifier qu'il est vide
            if let Err(e) = clavier_vers(ctx, hwnd, "", "^t", "Bloc-notes", false) {
                return Err(format!(
                    "impossible d'ouvrir un onglet neuf dans le Bloc-notes ({e}) : rien tapé"
                ));
            }
            std::thread::sleep(Duration::from_millis(400));
            match texte_focus() {
                Some(v) if v.trim().is_empty() => Ok(String::new()),
                _ => Err(
                    "le nouvel onglet n'est pas vide (ou ne se laisse pas lire) : rien tapé"
                        .to_string(),
                ),
            }
        }
    }
}
