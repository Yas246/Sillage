//! Vérification des réglages directs, verbes de fenêtre et contradictions.
//! Port exact de `src/agent.py` (l. 1342-1474).

use regex::Regex;
use serde_json::Value;
use std::sync::OnceLock;

use crate::cerveau::ancrage::texte::NOMS_PARAMETRES;
use crate::texte::{mots, sans_accents};

pub const REFUS_FENETRE: &str = "fenêtre";
pub const REFUS_TEXTE: &str = "texte non dicté";
pub const REFUS_REGLAGE: &str = "réglage";
pub const REFUS_FENETRE_REGLAGE: &str = "fenêtre pour un réglage";
pub const REFUS_SENS: &str = "sens contraire";

pub const MOTIF_NOTER: &str =
    r"(?<!-)\b(not(e|es|ez|er|oi|ons)|tap(e|es|er|ez|oi)|ecris|saisi)";
pub const MOTIF_DESTRUCTEUR: &str =
    r"desinstall|supprim|effac|retir|formater|deconnect|reinitiali";

pub fn motif_fenetre(op: &str) -> &'static str {
    match op {
        "maximize" => r"\b(agrandi|maximis)",
        "minimize" => r"\bredui|\bminimis",
        "close" => r"\b(ferm|quitt)",
        "restore" => r"\b(restaur|retabl)",
        _ => r"\bfenetre",
    }
}

fn libelle_fenetre(op: &str) -> &'static str {
    match op {
        "maximize" => "agrandir",
        "minimize" => "réduire",
        "close" => "fermer",
        "restore" => "restaurer",
        _ => "modifier",
    }
}

pub fn verbe_fenetre(op: &str, dicte: &str) -> bool {
    let d = sans_accents(dicte);
    let re = match op {
        "maximize" => Regex::new(r"\bagrandi|\bmaximis|plein\w* ecran").unwrap(),
        "minimize" => Regex::new(r"\bredui|\bminimis").unwrap(),
        "close" => Regex::new(r"\bferm|\bquitt").unwrap(),
        "restore" => Regex::new(r"\brestaur|\bretabl").unwrap(),
        _ => return true,
    };
    re.is_match(&d)
}

pub fn motif_reglage(cle: &str) -> Option<&'static str> {
    match cle.trim().to_lowercase().as_str() {
        "brightness" => Some(r"luminos|brillance|lumi[eè]re"),
        "dark_mode" => Some(r"mode sombre|sombre|mode clair|\bclair\b|theme|couleur"),
        "wifi" => Some(r"wi-?fi|ouaifi|ouifi|wiffi|wifi"),
        "bluetooth" => Some(r"blu\s?-?too|blouto|blutut|bluetoo"),
        "airplane_mode" => Some(r"avion"),
        _ => None,
    }
}

pub fn nom_reglage(cle: &str) -> &'static str {
    match cle {
        "brightness" => "la luminosité",
        "dark_mode" => "le mode sombre",
        "wifi" => "le wi-fi",
        "bluetooth" => "le bluetooth",
        "airplane_mode" => "le mode avion",
        _ => "",
    }
}

pub fn reglage_nomme(reglage: &str, dicte: &str) -> bool {
    let Some(motif) = motif_reglage(reglage) else {
        return false;
    };
    Regex::new(motif).unwrap().is_match(&sans_accents(dicte))
}

pub fn reglage_systeme_str(s: &str) -> bool {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| {
        Regex::new(
            r"luminos|brillance|volume|mode sombre|mode clair|mode nuit|nuit|veille|wi-?fi|bluetooth|resolution|echelle|verrouill",
        )
        .unwrap()
    });
    re.is_match(s)
}

pub fn reglage_sans_fenetre(dicte: &str, app_installee: &dyn Fn(&str) -> Option<String>) -> bool {
    static RE_FEN: OnceLock<Regex> = OnceLock::new();
    let re_fen = RE_FEN.get_or_init(|| Regex::new(r"\bfenetr").unwrap());
    let d = sans_accents(dicte);
    if !reglage_systeme_str(&d) || re_fen.is_match(&d) {
        return false;
    }
    for w in mots(dicte) {
        if w.chars().count() >= 3 {
            if let Some(nom) = app_installee(&w) {
                if !NOMS_PARAMETRES.contains(&sans_accents(&nom).trim()) {
                    return false;
                }
            }
        }
    }
    true
}

pub fn sens_du_reglage(dicte: &str, reglage: &str, op: &str) -> String {
    static RE_ACT: OnceLock<Regex> = OnceLock::new();
    static RE_COUP: OnceLock<Regex> = OnceLock::new();
    static RE_BAISS: OnceLock<Regex> = OnceLock::new();
    static RE_AUG: OnceLock<Regex> = OnceLock::new();
    let re_act = RE_ACT.get_or_init(|| Regex::new(r"\b(active|actives|activez|activer|allume|allumes|allumer|reactive|reactives|reactiver)\b").unwrap());
    let re_coup = RE_COUP.get_or_init(|| Regex::new(r"\b(desactive|desactives|desactivez|desactiver|coup(e|es|ez|er)|arrete|arret(e|er|ez))\b").unwrap());
    let re_baiss = RE_BAISS.get_or_init(|| Regex::new(r"\b(baisse|baisser|baissez|reduis|reduire|reduit|diminue|diminuer|descends|descendre)\b").unwrap());
    let re_aug = RE_AUG.get_or_init(|| Regex::new(r"\b(augmente|augmenter|augmentez|monte|monter|remonte|remonter)\b").unwrap());

    let d = sans_accents(dicte);
    let oppose = if op == "on" && re_coup.is_match(&d) && !re_act.is_match(&d) {
        "activer"
    } else if op == "off" && re_act.is_match(&d) && !re_coup.is_match(&d) {
        "désactiver"
    } else if reglage == "brightness" && op == "up" && re_baiss.is_match(&d) && !re_aug.is_match(&d) {
        "baisser"
    } else if reglage == "brightness" && op == "down" && re_aug.is_match(&d) && !re_baiss.is_match(&d) {
        "augmenter"
    } else {
        return String::new();
    };
    let verbe = match op {
        "on" => "activer",
        "off" => "désactiver",
        "up" => "augmenter",
        "down" => "baisser",
        _ => op,
    };
    let demande = match oppose {
        "activer" => "d'activer",
        "désactiver" => "de désactiver",
        "augmenter" => "d'augmenter",
        "baisser" => "de baisser",
        _ => oppose,
    };
    let nr = {
        let s = nom_reglage(reglage);
        if s.is_empty() { reglage } else { s }
    };
    format!("{verbe} {nr} : la dictée demande {demande}")
}

/// Retourne `Some((motif_refus, non_fait, motif_retrait))` ou `None`.
pub fn contradiction(
    action: &str,
    args: &Value,
    dicte: &str,
    app_installee: &dyn Fn(&str) -> Option<String>,
) -> Option<(String, String, String)> {
    static RE_AUTRE: OnceLock<Regex> = OnceLock::new();
    static RE_SON: OnceLock<Regex> = OnceLock::new();
    static RE_REM: OnceLock<Regex> = OnceLock::new();
    static RE_COUP: OnceLock<Regex> = OnceLock::new();
    let re_autre = RE_AUTRE.get_or_init(|| {
        Regex::new(r"luminos|brillance|mode sombre|mode clair|mode nuit|veille|wi-?fi|bluetooth|resolution|echelle|verrouill").unwrap()
    });
    let re_son = RE_SON.get_or_init(|| Regex::new(r"volume|\bson\b|\bsons?\b|fort\b|faible|mute|silenc").unwrap());
    let re_rem = RE_REM.get_or_init(|| Regex::new(r"\b(remets|remettre|retabli|retablis|retablir|reactive|reactives|reactiver)\b").unwrap());
    let re_coup = RE_COUP.get_or_init(|| Regex::new(r"\b(desactive|desactives|desactivez|desactiver|coup(e|es|ez|er)|arrete|arret(e|er|ez))\b").unwrap());

    let op = args.get("op").and_then(|v| v.as_str()).unwrap_or("");
    if action == "window" && !verbe_fenetre(op, dicte) {
        return Some((
            REFUS_FENETRE.to_string(),
            format!("{} une fenêtre : aucun mot d'ordre dans la dictée", libelle_fenetre(op)),
            motif_fenetre(op).to_string(),
        ));
    }
    if action == "window"
        && matches!(op, "maximize" | "minimize" | "restore")
        && reglage_sans_fenetre(dicte, app_installee)
    {
        return Some((
            REFUS_FENETRE_REGLAGE.to_string(),
            format!("{} une fenêtre : la dictée demande un réglage de Windows", libelle_fenetre(op)),
            r"\bfenetr".to_string(),
        ));
    }
    let d = sans_accents(dicte);
    if action == "media"
        && matches!(op, "volume_up" | "volume_down" | "sound_off" | "sound_on")
        && re_autre.is_match(&d)
        && !re_son.is_match(&d)
    {
        let verbe = match op {
            "volume_up" => "monter",
            "volume_down" => "baisser",
            "sound_off" => "couper",
            "sound_on" => "rétablir",
            _ => "toucher à",
        };
        return Some((
            REFUS_REGLAGE.to_string(),
            format!("{verbe} le volume : la dictée demande un autre réglage"),
            "volume".to_string(),
        ));
    }
    if action == "media" && matches!(op, "sound_off" | "sound_on") {
        if op == "sound_off" && re_rem.is_match(&d) && !re_coup.is_match(&d) {
            return Some((
                REFUS_SENS.to_string(),
                "couper le son : la dictée demande de rétablir".into(),
                r"volume|son".into(),
            ));
        }
        if op == "sound_on" && re_coup.is_match(&d) && !re_rem.is_match(&d) {
            return Some((
                REFUS_SENS.to_string(),
                "rétablir le son : la dictée demande de couper".into(),
                r"volume|son".into(),
            ));
        }
    }
    if action == "system" {
        let setting = args.get("setting").and_then(|v| v.as_str()).unwrap_or("");
        let contraire = sens_du_reglage(dicte, setting, op);
        if !contraire.is_empty() {
            return Some((
                REFUS_SENS.to_string(),
                contraire,
                r"\b(regl|luminos|wi-?fi|bluetooth|avion)".into(),
            ));
        }
    }
    None
}
