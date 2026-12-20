//! Ordre des étapes de navigation, cibles et ancrage d'objectifs.
//! Port exact de `src/agent.py` (`ordre_dictée`, `_objectif_ancré`, `_mots_cible`,
//! `_nom_dans`, `_meme_nom_elargi`, `_porte`, `_sens_du_but`).

use regex::Regex;
use serde_json::Value;
use std::collections::HashSet;
use std::sync::OnceLock;

use crate::cerveau::ancrage::verbes::MOTS_GRAMMAIRE;
use crate::texte::{mots, sans_accents};

pub const GENERIQUES: &[&str] = &[
    "section", "onglet", "page", "rubrique", "menu", "le", "la", "les", "de", "du", "des", "un",
    "une", "aller", "cliquer", "clique", "sur", "bouton", "dans", "vers", "ouvrir", "ouvre",
    "faire", "puis", "pour", "avec", "et", "au", "aux", "ce", "cette", "fenetre", "exacte",
    "desinstaller", "installer", "chercher", "rechercher", "recherche", "supprimer", "fermer",
    "ferme", "regler", "regle", "taper", "baisser", "augmenter", "monter", "descendre", "lancer",
    "executer", "activer", "cocher", "decocher", "selectionner", "choisir", "afficher",
    "montrer", "masquer", "l", "d", "application", "applications", "app", "logiciel", "programme",
];

pub fn mots_cible(cible: &str) -> Vec<String> {
    mots(cible)
        .into_iter()
        .filter(|m| !GENERIQUES.contains(&m.as_str()) && m.chars().count() > 1)
        .collect()
}

pub fn nom_dans(cible: &str, nom: &str) -> bool {
    let a = mots(cible);
    let b = mots(nom);
    if a.is_empty() || b.is_empty() {
        return false;
    }
    let (court, long_) = if a.len() <= b.len() { (a, b) } else { (b, a) };
    (0..=long_.len() - court.len()).any(|i| long_[i..i + court.len()] == court[..])
}

pub fn meme_nom_elargi(nom: &str, candidat: &str) -> bool {
    let a = mots(nom);
    let b = mots(candidat);
    if a.is_empty() || b.is_empty() {
        return false;
    }
    a == b || (b.len() > a.len() && (0..=b.len() - a.len()).any(|i| b[i..i + a.len()] == a[..]))
}

pub fn porte(nom: &str, mots_list: &[String]) -> bool {
    if mots_list.is_empty() {
        return false;
    }
    let n: HashSet<String> = mots(nom).into_iter().collect();
    mots_list.iter().all(|m| n.contains(m))
}

pub fn but_destructeur(s: &str) -> bool {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| {
        Regex::new(r"désinstall|desinstall|supprim|effac|déconnecter|deconnecter|réinitialis|reinitiali|formater").unwrap()
    });
    re.is_match(s)
}

pub fn reglage_systeme(s: &str) -> bool {
    crate::cerveau::ancrage::reglages::reglage_systeme_str(s)
}

pub fn page_parametres(s: &str) -> bool {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| {
        Regex::new(
            r"applications?|systeme|reglage|reseau et internet|bluetooth|windows update|personnalisation|accessibilite|comptes|heure et langue|jeux|confidentialit|impression|defauts|\becran\b",
        )
        .unwrap()
    });
    re.is_match(s)
}

pub fn sens_du_but(but: &str) -> &'static str {
    static RE_B: OnceLock<Regex> = OnceLock::new();
    static RE_A: OnceLock<Regex> = OnceLock::new();
    let re_b = RE_B.get_or_init(|| {
        Regex::new(r"\b(baisse|baisser|diminue|diminuer|reduis|reduire|descends|descendre|moins)\b").unwrap()
    });
    let re_a = RE_A.get_or_init(|| {
        Regex::new(r"\b(augmente|augmenter|monte|monter|plus)\b").unwrap()
    });
    let b = sans_accents(but);
    if re_b.is_match(&b) {
        "baisser"
    } else if re_a.is_match(&b) {
        "augmenter"
    } else {
        ""
    }
}

pub fn objectif_ancre(objectif: &str, dicte: &str, suivants: &[String]) -> bool {
    let mots_obj: Vec<String> = mots(objectif)
        .into_iter()
        .filter(|m| m.chars().count() >= 3 && !MOTS_GRAMMAIRE.contains(&m.as_str()))
        .collect();
    if mots_obj.is_empty() {
        return true;
    }
    let joint = mots_obj.join(" ");
    if crate::cerveau::ancrage::verbes::mentionne(&joint, &mots(dicte)) {
        return true;
    }
    if suivants
        .iter()
        .any(|s| crate::cerveau::ancrage::verbes::mentionne(&joint, &mots(s)))
    {
        return true;
    }
    reglage_systeme(&sans_accents(dicte))
}

/// Retourne la liste des inversions `(mot_dicté_avant, mot_dicté_apres)`.
pub fn ordre_dictee(dicte: &str, decision: &Value) -> Vec<(String, String)> {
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
    let mots_d = mots(dicte);
    let mut places: Vec<(usize, String)> = Vec::new();
    for (action, args) in etapes {
        if action != "navigate" {
            continue;
        }
        let goal = args.get("goal").and_then(|v| v.as_str()).unwrap_or("");
        let objet: Vec<String> = mots(goal)
            .into_iter()
            .filter(|m| m.chars().count() >= 3 && !MOTS_GRAMMAIRE.contains(&m.as_str()))
            .collect();
        for o in objet {
            let vus: Vec<usize> = mots_d
                .iter()
                .enumerate()
                .filter(|(_, m)| m.chars().count() >= 3 && m.chars().take(4).eq(o.chars().take(4)))
                .map(|(i, _)| i)
                .collect();
            if let Some(&min_i) = vus.iter().min() {
                places.push((min_i, o));
                break;
            }
        }
    }
    let mut inv = Vec::new();
    for w in places.windows(2) {
        let (i1, m1) = &w[0];
        let (i2, m2) = &w[1];
        if i2 < i1 {
            inv.push((m2.clone(), m1.clone()));
        }
    }
    inv
}
