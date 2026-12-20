//! Réglages persistants de l'interface (thème, accent, raccourci, démarrage, sons).

use serde::{Deserialize, Serialize};
use std::path::PathBuf;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReglagesInterface {
    #[serde(default = "def_theme")]
    pub theme: String,
    #[serde(default = "def_accent")]
    pub accent: String,
    #[serde(default = "def_raccourci")]
    pub raccourci: String,
    #[serde(default = "def_mode")]
    pub mode_raccourci: String,
    #[serde(default)]
    pub demarrage_auto: bool,
    #[serde(default = "def_true")]
    pub sons_actifs: bool,
    #[serde(default = "def_volume")]
    pub volume_sons: u32,
    #[serde(default = "def_delai")]
    pub delai_confirmation_s: u32,
}

fn def_theme() -> String { "system".into() }
fn def_accent() -> String { "blue".into() }
fn def_raccourci() -> String { "Ctrl+Alt+Space".into() }
fn def_mode() -> String { "maintenir".into() }
fn def_true() -> bool { true }
fn def_volume() -> u32 { 70 }
fn def_delai() -> u32 { 15 }

impl Default for ReglagesInterface {
    fn default() -> Self {
        Self {
            theme: def_theme(),
            accent: def_accent(),
            raccourci: def_raccourci(),
            mode_raccourci: def_mode(),
            demarrage_auto: false,
            sons_actifs: true,
            volume_sons: 70,
            delai_confirmation_s: 15,
        }
    }
}

pub fn chemin_reglages(dossier: &std::path::Path) -> PathBuf {
    dossier.join("interface.json")
}

pub fn charger(dossier: &std::path::Path) -> ReglagesInterface {
    let p = chemin_reglages(dossier);
    std::fs::read_to_string(p)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default()
}

pub fn enregistrer(dossier: &std::path::Path, r: &ReglagesInterface) -> Result<(), String> {
    std::fs::create_dir_all(dossier).map_err(|e| e.to_string())?;
    let txt = serde_json::to_string_pretty(r).map_err(|e| e.to_string())?;
    std::fs::write(chemin_reglages(dossier), txt).map_err(|e| e.to_string())
}
