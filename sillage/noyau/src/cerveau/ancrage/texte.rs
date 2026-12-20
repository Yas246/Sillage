//! Ancrage de texte, nettoyage des clauses et justification des Paramètres.
//! Port exact de `src/agent.py` (`texte_ancré`, `_sans_clauses`, `_est_parametres`).

use fancy_regex::Regex as FancyRegex;
use regex::Regex;
use std::sync::OnceLock;

use crate::cerveau::ancrage::plan::{page_parametres, reglage_systeme};
use crate::texte::{mots, sans_accents};

pub const NOMS_PARAMETRES: &[&str] = &[
    "parametres",
    "windows",
    "settings",
    "windows settings",
    "parametres windows",
];

pub fn texte_ancre(texte: &str, dicte: &str, seuil: f64) -> bool {
    static RE_NUM: OnceLock<Regex> = OnceLock::new();
    let re_num = RE_NUM.get_or_init(|| Regex::new(r"\d+").unwrap());
    let m_texte = mots(texte);
    if m_texte.is_empty() {
        return true;
    }
    let entendus = mots(dicte);
    let sa = sans_accents(dicte);
    let chiffres: String = re_num.find_iter(&sa).map(|m| m.as_str()).collect();
    let mut trouves = 0usize;
    for m in &m_texte {
        let ok = entendus.contains(m)
            || (m.chars().count() >= 4
                && entendus.iter().any(|x| {
                    x.chars().count() >= 4
                        && m.chars().take(4).eq(x.chars().take(4))
                }))
            || (m.chars().all(|c| c.is_ascii_digit()) && !m.is_empty() && chiffres.contains(m.as_str()));
        if ok {
            trouves += 1;
        }
    }
    (trouves as f64 / m_texte.len() as f64) >= seuil
}

pub fn sans_clauses(dire: &str, motif: &str) -> String {
    static RE_SPLIT: OnceLock<Regex> = OnceLock::new();
    let re_split = RE_SPLIT.get_or_init(|| Regex::new(r",\s*|\s+et\s+|\s+puis\s+").unwrap());
    let Ok(re_motif) = FancyRegex::new(motif) else {
        return dire.to_string();
    };
    let morceaux: Vec<&str> = re_split
        .split(dire.trim())
        .map(|s| s.trim())
        .filter(|s| !s.is_empty())
        .collect();
    let gardes: Vec<&str> = morceaux
        .iter()
        .copied()
        .filter(|m| !re_motif.is_match(&sans_accents(m)).unwrap_or(false))
        .collect();
    if morceaux.is_empty() || gardes.len() == morceaux.len() || gardes.is_empty() {
        return dire.to_string();
    }
    let texte = gardes
        .into_iter()
        .map(|m| m.trim_matches(|c| matches!(c, ' ' | '.' | ';' | '!')))
        .collect::<Vec<_>>()
        .join(", ");
    let mut chars = texte.chars();
    match chars.next() {
        None => String::new(),
        Some(c) => format!("{}{}.", c.to_uppercase(), chars.as_str()),
    }
}

pub fn est_parametres(nom: &str, dicte: &str) -> bool {
    let d = sans_accents(dicte);
    NOMS_PARAMETRES.contains(&sans_accents(nom).trim())
        && (page_parametres(&d) || reglage_systeme(&d))
}
