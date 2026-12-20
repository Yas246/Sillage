//! Accord entre deux transcriptions du même audio (port exact de `src/stt.py`).

use rapidfuzz::fuzz::ratio;
use regex::Regex;
use std::sync::OnceLock;

use crate::texte::sans_accents;

const MOTS_NOMBRE: &[&str] = &[
    "zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix",
    "onze", "douze", "treize", "quatorze", "quinze", "seize", "vingt", "trente", "quarante",
    "cinquante", "soixante", "septante", "huitante", "octante", "nonante", "cent", "cents",
    "mille", "millions", "milliard", "milliards", "billion",
];

fn est_mot_nombre(m: &str) -> bool {
    MOTS_NOMBRE.contains(&m)
}

pub fn nombres(texte: &str) -> Vec<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r"\d+").unwrap());
    re.find_iter(texte).map(|m| m.as_str().to_string()).collect()
}

pub fn sans_nombres(texte: &str) -> String {
    let norm = sans_accents(texte);
    let mut mots = Vec::new();
    for m in norm.split_whitespace() {
        for partie in m.split('-') {
            let p = partie.trim_matches(|c| matches!(c, '.' | ',' | '?' | '!' | '\'' | '’' | '«' | '»'));
            if p.is_empty() || est_mot_nombre(p) || p.chars().all(|c| c.is_ascii_digit()) || p == "et" {
                continue;
            }
            mots.push(p);
        }
    }
    mots.join(" ")
}

/// Similarité 0..=1 entre deux transcriptions du même audio.
pub fn accord(a: &str, b: &str) -> f32 {
    let na = sans_nombres(a);
    let nb = sans_nombres(b);
    if !na.is_empty() && !nb.is_empty() {
        return ratio(na.chars(), nb.chars()) as f32;
    }
    if na.is_empty() && nb.is_empty() {
        return if nombres(a) == nombres(b) { 1.0 } else { 0.6 };
    }
    0.5
}
