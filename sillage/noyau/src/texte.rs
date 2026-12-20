//! Fonctions pures de normalisation de texte, touches et garde d'onglets.
//! Port exact de `stt.sans_accents`, `agent.sans_accent`, `agent._mots`,
//! `actions.sans_accents`, `actions.normaliser_touches`, `actions.plan_onglet`.

use unicode_normalization::UnicodeNormalization;

/// NFD -> retrait des marques combinantes (Mn) -> minuscules (SANS trim).
/// Identique à `stt.sans_accents` et `agent.sans_accent`.
pub fn sans_accents(s: &str) -> String {
    s.nfd()
        .filter(|c| !unicode_normalization::char::is_combining_mark(*c))
        .collect::<String>()
        .to_lowercase()
}

/// NFD -> retrait des marques combinantes -> minuscules -> trim.
/// Identique à `actions.sans_accents`.
pub fn sans_accents_trim(s: &str) -> String {
    sans_accents(s).trim().to_string()
}

/// Mots alphanumériques Unicode (`\w+`) après `sans_accents`.
/// Identique à `agent._mots`.
pub fn mots(s: &str) -> Vec<String> {
    static RE_MOT: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    let re = RE_MOT.get_or_init(|| regex::Regex::new(r"\w+").unwrap());
    let n = sans_accents(s);
    re.find_iter(&n).map(|m| m.as_str().to_string()).collect()
}

/// Normalisation des noms de touches (identique à `actions.normaliser_touches`).
pub fn normaliser_touches(keys: &str) -> String {
    let k = keys.trim();
    match k.to_uppercase().as_str() {
        "ENTER" | "RETURN" => "{ENTER}".to_string(),
        "TAB" => "{TAB}".to_string(),
        "ESC" | "ESCAPE" => "{ESC}".to_string(),
        "SPACE" => "{SPACE}".to_string(),
        "SUPPR" | "DELETE" => "{DELETE}".to_string(),
        "BACKSPACE" => "{BACKSPACE}".to_string(),
        _ => k.to_string(),
    }
}

/// Décision d'onglet Bloc-notes (pure, identique à `actions.plan_onglet`).
/// Retourne `"direct"`, `"réutiliser"`, `"neuf"` ou `"refuser"`.
pub fn plan_onglet(contenu: Option<&str>, stocke: Option<&str>) -> &'static str {
    let Some(c) = contenu else {
        return "refuser";
    };
    let c = c.trim();
    if c.is_empty() {
        return "direct";
    }
    if let Some(s) = stocke {
        let s = s.trim();
        if !s.is_empty() && c == s {
            return "réutiliser";
        }
    }
    "neuf"
}

/// Garde-fou : segment < 2 caractères alphanumériques -> ignoré (port de `src/main.py`).
pub fn assez_alphanum(texte: &str) -> bool {
    texte.chars().filter(|c| c.is_alphanumeric()).count() >= 2
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn normalisation_et_mots() {
        assert_eq!(sans_accents("Écran à Noël "), "ecran a noel ");
        assert_eq!(sans_accents_trim("  Écran à Noël "), "ecran a noel");
        assert_eq!(mots("L'été à 100 % !"), vec!["l", "ete", "a", "100"]);
        assert!(assez_alphanum("Oui"));
        assert!(!assez_alphanum("a."));
    }

    #[test]
    fn touches_et_plan_onglet() {
        assert_eq!(normaliser_touches("enter"), "{ENTER}");
        assert_eq!(normaliser_touches("SUPPR"), "{DELETE}");
        assert_eq!(normaliser_touches("^t"), "^t");
        assert_eq!(plan_onglet(Some(""), Some("")), "direct");
        assert_eq!(plan_onglet(Some("bonjour"), Some("bonjour")), "réutiliser");
        assert_eq!(plan_onglet(Some("notes user"), Some("bonjour")), "neuf");
        assert_eq!(plan_onglet(None, Some("")), "refuser");
    }
}
