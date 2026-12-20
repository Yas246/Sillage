//! Verbes d'action, couverture, tolérence de transcription et mention.
//! Port exact de `src/agent.py` (`VERBES`, `couverture`, `_verbes_seuls`, `verbe_dans`, `_à_une_lettre`, `_mentionné`).

use fancy_regex::Regex as FancyRegex;
use regex::Regex;
use serde_json::Value;
use std::sync::OnceLock;

use crate::cerveau::ancrage::reglages::reglage_sans_fenetre;
use crate::texte::{mots, sans_accents};

pub const MOTS_GRAMMAIRE: &[&str] = &[
    "aller", "va", "dans", "le", "la", "les", "de", "du", "des", "un", "une", "section", "onglet",
    "page", "ouvrir", "ouvre", "cliquer", "clique", "clic", "sur", "vers", "au", "aux", "et",
    "puis", "pour", "avec", "faire", "a", "en", "l", "d",
];

fn nav_motif(args: &Value, motif: &str) -> bool {
    static CACHE: OnceLock<std::collections::HashMap<&'static str, Regex>> = OnceLock::new();
    let map = CACHE.get_or_init(|| {
        let mut m = std::collections::HashMap::new();
        for (k, pat) in [
            ("ouvr", r"ouvr|lancer"),
            ("cherch", r"cherch|recherch"),
            ("regl", r"regl|baiss|augment|luminos"),
            ("activ", r"activ|desactiv"),
            ("coup", r"coup"),
            ("taper", r"taper|ecrire"),
        ] {
            m.insert(k, Regex::new(pat).unwrap());
        }
        m
    });
    let goal = args.get("goal").and_then(|v| v.as_str()).unwrap_or("");
    map.get(motif)
        .map(|r| r.is_match(&sans_accents(goal)))
        .unwrap_or(false)
}

fn couvert_par_etape(nom_verbe: &str, action: &str, args: &Value) -> bool {
    let op = args.get("op").and_then(|v| v.as_str()).unwrap_or("");
    let setting = args.get("setting").and_then(|v| v.as_str()).unwrap_or("");
    match nom_verbe {
        "ouvrir ou lancer une application" => {
            matches!(action, "open_app" | "open_url" | "focus_app") || nav_motif(args, "ouvr")
        }
        "aller quelque part" => {
            matches!(action, "navigate" | "open_app" | "focus_app" | "open_url")
        }
        "chercher" => {
            nav_motif(args, "cherch")
                || (action == "media" && op == "search")
                || action == "open_url"
        }
        "régler, baisser ou augmenter" => {
            nav_motif(args, "regl")
                || (action == "media" && matches!(op, "volume_up" | "volume_down"))
                || (action == "system" && setting == "brightness")
        }
        "activer ou désactiver" => {
            matches!(action, "system" | "media" | "open_app" | "focus_app" | "press_keys")
                || nav_motif(args, "activ")
        }
        "couper" => {
            action == "media"
                || action == "press_keys"
                || (action == "window" && op == "close")
                || nav_motif(args, "coup")
                || (action == "system" && matches!(setting, "wifi" | "bluetooth" | "airplane_mode"))
        }
        "taper ou noter un texte" => action == "type_text" || nav_motif(args, "taper"),
        "fermer" => (action == "window" && op == "close") || action == "stop",
        "agrandir ou réduire une fenêtre" => {
            action == "window" && matches!(op, "maximize" | "minimize")
        }
        "jouer ou écouter" => action == "media",
        _ => false,
    }
}

pub fn noms_verbes() -> &'static [&'static str] {
    &[
        "ouvrir ou lancer une application",
        "aller quelque part",
        "chercher",
        "régler, baisser ou augmenter",
        "activer ou désactiver",
        "couper",
        "taper ou noter un texte",
        "fermer",
        "agrandir ou réduire une fenêtre",
        "jouer ou écouter",
    ]
}

fn regex_verbe(nom_verbe: &str) -> Option<Regex> {
    match nom_verbe {
        "ouvrir ou lancer une application" => Some(Regex::new(r"\b(ouvre|ouvrez|ouvrir|lance|lancez|lancer|demarre|demarrer)\b").unwrap()),
        "aller quelque part" => Some(Regex::new(r"\b(va|vas|allez|aller)\b").unwrap()),
        "chercher" => Some(Regex::new(r"\b(cherche|cherches|cherchez|chercher|recherche|rechercher)\b").unwrap()),
        "régler, baisser ou augmenter" => Some(Regex::new(r"\b(regle|regler|baisse|baisser|augmente|augmenter|monte|monter|diminue|diminuer)\b").unwrap()),
        "activer ou désactiver" => Some(Regex::new(r"\b(active|activer|desactive|desactiver|reactive|reactiver)\b").unwrap()),
        "couper" => Some(Regex::new(r"\b(coupe|couper)\b").unwrap()),
        "fermer" => Some(Regex::new(r"\b(ferme|fermer|quitte|quitter)\b").unwrap()),
        "agrandir ou réduire une fenêtre" => Some(Regex::new(r"\bagrandis|\bmaximise|\breduis|\bminimise").unwrap()),
        "jouer ou écouter" => Some(Regex::new(r"\b(joue|jouer|ecoute|ecouter)\b").unwrap()),
        _ => None,
    }
}

fn regex_noter() -> &'static FancyRegex {
    static RE: OnceLock<FancyRegex> = OnceLock::new();
    RE.get_or_init(|| {
        FancyRegex::new(
            r"(?<!bloc-)(?<!bloc )(?<!\bla )(?<!\bune )(?<!\bmes )(?<!\bma )(?<!\bdes )(?<!\bces )(?<!\bta )(?<!\bsa )(?<!\bnotre )\b(tape|taper|ecris|ecrire|note|notes|notez|noter|saisis)\b",
        )
        .unwrap()
    })
}

pub fn verbes_seuls(d: &str) -> String {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| {
        Regex::new(r"\b(de|la|le|une|un|du|des|les|ma|ta|sa|mon|ton|son|cette|ces|mes|tes|ses|nos|d')\s+recherch(e|es)\b").unwrap()
    });
    re.replace_all(d, " ").into_owned()
}

pub fn couverture(
    dicte: &str,
    decision: &Value,
    app_installee: &dyn Fn(&str) -> Option<String>,
) -> Vec<String> {
    if !decision
        .get("ready")
        .and_then(|v| v.as_bool())
        .unwrap_or(false)
    {
        return Vec::new();
    }
    let mut etapes: Vec<(String, Value)> = vec![(
        decision.get("action").and_then(|v| v.as_str()).unwrap_or("").to_string(),
        decision.get("args").cloned().unwrap_or(serde_json::json!({})),
    )];
    if let Some(plan) = decision.get("plan").and_then(|v| v.as_array()) {
        for e in plan {
            etapes.push((
                e.get("action").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                e.get("args").cloned().unwrap_or(serde_json::json!({})),
            ));
        }
    }
    let d = verbes_seuls(&sans_accents(dicte));
    let has_wait = decision
        .get("wait")
        .and_then(|v| v.as_str())
        .map(|s| !s.is_empty())
        .unwrap_or(false);
    let sans_fen = reglage_sans_fenetre(dicte, app_installee);

    let mut manques = Vec::new();
    for &nom in noms_verbes() {
        if nom.starts_with("taper") && has_wait {
            continue;
        }
        if nom == "agrandir ou réduire une fenêtre" && sans_fen {
            continue;
        }
        let matched = if nom == "taper ou noter un texte" {
            regex_noter().is_match(&d).unwrap_or(false)
        } else {
            regex_verbe(nom).map(|r| r.is_match(&d)).unwrap_or(false)
        };
        if matched && !etapes.iter().any(|(a, args)| couvert_par_etape(nom, a, args)) {
            manques.push(nom.to_string());
        }
    }
    manques
}

pub fn a_une_lettre(a: &str, b: &str) -> bool {
    if a == b {
        return true;
    }
    let ac: Vec<char> = a.chars().collect();
    let bc: Vec<char> = b.chars().collect();
    if ac.len().abs_diff(bc.len()) > 1 {
        return false;
    }
    let (court, long_) = if ac.len() <= bc.len() { (ac, bc) } else { (bc, ac) };
    let (mut i, mut j, mut diffs) = (0usize, 0usize, 0usize);
    while i < court.len() && j < long_.len() {
        if court[i] == long_[j] {
            i += 1;
            j += 1;
            continue;
        }
        diffs += 1;
        if diffs > 1 {
            return false;
        }
        if court.len() == long_.len() {
            i += 1;
        }
        j += 1;
    }
    diffs + (long_.len() - j) + (court.len() - i) <= 1
}

pub fn verbe_dans(verbe: &str, dicte: &str) -> bool {
    let v = mots(verbe);
    if v.is_empty() || v[0].chars().count() < 3 {
        return false;
    }
    let v0 = &v[0];
    for m in mots(dicte) {
        if m.chars().count() >= 3
            && (m.chars().take(4).eq(v0.chars().take(4)) || a_une_lettre(&m, v0))
        {
            return true;
        }
    }
    false
}

pub fn mentionne(nom: &str, mots_list: &[String]) -> bool {
    for w in mots(nom) {
        if w.chars().count() >= 3
            && mots_list
                .iter()
                .any(|m| m.chars().count() >= 3 && m.chars().take(4).eq(w.chars().take(4)))
        {
            return true;
        }
    }
    false
}
