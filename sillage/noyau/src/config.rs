//! Configuration de Sillage (sillage/config.json).

use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum ErreurConfig {
    #[error("lecture de {0} impossible : {1}")]
    Lecture(PathBuf, #[source] std::io::Error),
    #[error("JSON de configuration invalide : {0}")]
    Json(#[from] serde_json::Error),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, Default)]
#[serde(rename_all = "lowercase")]
pub enum Theme {
    #[default]
    System,
    Light,
    Dark,
}

impl Theme {
    pub fn as_str(&self) -> &'static str {
        match self {
            Theme::System => "system",
            Theme::Light => "light",
            Theme::Dark => "dark",
        }
    }

    pub fn depuis_str(s: &str) -> Self {
        match s {
            "light" => Theme::Light,
            "dark" => Theme::Dark,
            _ => Theme::System,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, Default)]
#[serde(rename_all = "lowercase")]
pub enum ModeRaccourci {
    #[default]
    Maintenir,
    Bascule,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Interface {
    #[serde(default)]
    pub theme: Theme,
    #[serde(default = "def_accent")]
    pub accent: String,
    #[serde(default = "def_raccourci")]
    pub raccourci: String,
    #[serde(default)]
    pub mode_raccourci: ModeRaccourci,
    #[serde(default)]
    pub demarrage_auto: bool,
    #[serde(default = "def_true")]
    pub sons_actifs: bool,
    #[serde(default = "def_volume")]
    pub volume_sons: u32,
    #[serde(default = "def_delai")]
    pub delai_confirmation_s: u32,
}

fn def_accent() -> String { "blue".into() }
fn def_raccourci() -> String { "Ctrl+Alt+Space".into() }
fn def_true() -> bool { true }
fn def_volume() -> u32 { 70 }
fn def_delai() -> u32 { 15 }

impl Default for Interface {
    fn default() -> Self {
        Self {
            theme: Theme::System,
            accent: def_accent(),
            raccourci: def_raccourci(),
            mode_raccourci: ModeRaccourci::Maintenir,
            demarrage_auto: false,
            sons_actifs: true,
            volume_sons: 70,
            delai_confirmation_s: 15,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Config {
    #[serde(default = "def_micro_nom")]
    pub micro_nom: String,
    #[serde(default = "def_vad_threshold")]
    pub vad_threshold: f32,
    #[serde(default = "def_vad_release")]
    pub vad_release: f32,
    #[serde(default = "def_vad_silence_s")]
    pub vad_silence_s: f32,
    #[serde(default = "def_min_speech_s")]
    pub min_speech_s: f32,
    #[serde(default = "def_max_segment_s")]
    pub max_segment_s: f32,
    #[serde(default = "def_llama_port")]
    pub llama_port: u16,
    #[serde(default = "def_llama_ctx")]
    pub llama_ctx: u32,
    #[serde(default = "def_llama_ngl")]
    pub llama_ngl: u32,
    #[serde(default)]
    pub llama_model: String,
    #[serde(default)]
    pub llama_server_exe: String,
    #[serde(default)]
    pub llama_args_extra: Vec<String>,
    #[serde(default = "def_accord_min")]
    pub stt_accord_min: f32,
    #[serde(default)]
    pub stt_temoin_dir: String,
    #[serde(default = "def_nav_max_lignes")]
    pub nav_max_lignes: usize,
    #[serde(default = "def_max_uia_nodes")]
    pub max_uia_nodes: usize,
    #[serde(default = "def_tache_timeout_s")]
    pub tache_timeout_s: u64,
    #[serde(default = "def_anti_echo_s")]
    pub anti_echo_s: f32,
    #[serde(default)]
    pub parakeet_encoder: String,
    #[serde(default)]
    pub parakeet_decoder: String,
    #[serde(default)]
    pub parakeet_joiner: String,
    #[serde(default)]
    pub parakeet_tokens: String,
    #[serde(default)]
    pub vad_model: String,
    #[serde(default)]
    pub interface: Interface,
    /// Racine de résolution des chemins relatifs (dossier contenant `models/`).
    #[serde(skip)]
    pub racine: PathBuf,
}

fn def_micro_nom() -> String { "Intel".into() }
fn def_vad_threshold() -> f32 { 0.5 }
fn def_vad_release() -> f32 { 0.35 }
fn def_vad_silence_s() -> f32 { 0.55 }
fn def_min_speech_s() -> f32 { 0.4 }
fn def_max_segment_s() -> f32 { 15.0 }
fn def_llama_port() -> u16 { 8317 }
fn def_llama_ctx() -> u32 { 12288 }
fn def_llama_ngl() -> u32 { 99 }
fn def_accord_min() -> f32 { 0.7 }
fn def_nav_max_lignes() -> usize { 26 }
fn def_max_uia_nodes() -> usize { 50 }
fn def_tache_timeout_s() -> u64 { 90 }
fn def_anti_echo_s() -> f32 { 3.0 }

impl Config {
    /// Charge la configuration depuis `chemin` et déduit la racine du dépôt (dossier qui contient `models/` et `sillage/`).
    pub fn charger(chemin: &Path) -> Result<Self, ErreurConfig> {
        let brut = std::fs::read_to_string(chemin)
            .map_err(|e| ErreurConfig::Lecture(chemin.to_path_buf(), e))?;
        let mut cfg: Config = serde_json::from_str(&brut)?;
        cfg.racine = Self::deduire_racine(chemin);
        Ok(cfg)
    }

    /// Cherche `sillage/config.json` en remontant depuis le dossier courant ou l'exe.
    pub fn charger_defaut() -> Result<Self, ErreurConfig> {
        if let Ok(p) = std::env::var("SILLAGE_CONFIG") {
            let pb = PathBuf::from(p);
            if pb.exists() {
                return Self::charger(&pb);
            }
        }
        let mut candidats = Vec::new();
        if let Ok(cur) = std::env::current_dir() {
            for anc in cur.ancestors() {
                candidats.push(anc.join("sillage").join("config.json"));
                candidats.push(anc.join("config.json"));
            }
        }
        if let Ok(exe) = std::env::current_exe() {
            if let Some(dir) = exe.parent() {
                for anc in dir.ancestors() {
                    candidats.push(anc.join("sillage").join("config.json"));
                    candidats.push(anc.join("config.json"));
                }
            }
        }
        for c in candidats {
            if c.is_file() {
                return Self::charger(&c);
            }
        }
        Err(ErreurConfig::Lecture(
            PathBuf::from("sillage/config.json"),
            std::io::Error::new(std::io::ErrorKind::NotFound, "sillage/config.json introuvable"),
        ))
    }

    fn deduire_racine(chemin: &Path) -> PathBuf {
        let abs = std::fs::canonicalize(chemin).unwrap_or_else(|_| chemin.to_path_buf());
        if let Some(dir) = abs.parent() {
            if dir.file_name().and_then(|n| n.to_str()) == Some("sillage") {
                if let Some(parent) = dir.parent() {
                    return parent.to_path_buf();
                }
            }
            return dir.to_path_buf();
        }
        PathBuf::from(".")
    }

    /// Résout un chemin relatif par rapport à la racine du dépôt (réutilise `models/` sans copie).
    pub fn chemin(&self, relatif: &str) -> PathBuf {
        let p = Path::new(relatif);
        if p.is_absolute() {
            p.to_path_buf()
        } else if self.racine.as_os_str().is_empty() {
            p.to_path_buf()
        } else {
            self.racine.join(p)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn charge_les_cles_de_la_reference() {
        let json = r#"{"micro_nom":"Intel","vad_threshold":0.5,"vad_release":0.35,"vad_silence_s":0.55,
          "min_speech_s":0.4,"max_segment_s":15.0,"llama_port":8317,"llama_ctx":12288,"llama_ngl":99,
          "llama_model":"models\\Qwen3-1.7B-Q4_K_M.gguf","llama_server_exe":"C:\\x\\llama-server.exe",
          "stt_accord_min":0.7,"stt_temoin_dir":"models\\zipformer-fr","nav_max_lignes":26,
          "max_uia_nodes":50,"tache_timeout_s":90,"anti_echo_s":3.0,
          "parakeet_encoder":"models\\parakeet-encoder.int8.onnx","parakeet_decoder":"models\\parakeet-decoder.int8.onnx",
          "parakeet_joiner":"models\\parakeet-joiner.int8.onnx","parakeet_tokens":"models\\parakeet-tokens.txt",
          "vad_model":"models\\silero_vad.onnx","llama_args_extra":[],
          "interface":{"theme":"system","accent":"bleu","raccourci":"Ctrl+Alt+Space","mode_raccourci":"maintenir"}}"#;
        let c: Config = serde_json::from_str(json).unwrap();
        assert_eq!(c.micro_nom, "Intel");
        assert_eq!(c.llama_ctx, 12288);
        assert_eq!(c.interface.mode_raccourci, ModeRaccourci::Maintenir);
    }
}
