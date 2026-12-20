//! Recherche sémantique MiniLM multilingue (paraphrase-multilingual-MiniLM-L12-v2)
//! en Rust pur via `candle` sur CPU, avec cache binaire sur disque.
//! Port exact de `src/appsearch.py` et du spike validé S5 (cosinus min = 1,000000).

use std::path::{Path, PathBuf};
use std::sync::Mutex;

use candle_core::{DType, Device, Tensor};
use candle_nn::VarBuilder;
use candle_transformers::models::bert::{BertModel, Config as BertConfig};
use tokenizers::Tokenizer;

use crate::texte::sans_accents_trim;

pub const DIM_MINILM: usize = 384;

/// Trouve le snapshot Hugging Face local de paraphrase-multilingual-MiniLM-L12-v2.
pub fn trouver_snapshot_minilm() -> Option<PathBuf> {
    if let Ok(p) = std::env::var("SILLAGE_MINILM_DIR") {
        let pb = PathBuf::from(p);
        if pb.join("model.safetensors").is_file() && pb.join("tokenizer.json").is_file() {
            return Some(pb);
        }
    }
    let home = std::env::var("USERPROFILE")
        .or_else(|_| std::env::var("HOME"))
        .unwrap_or_else(|_| r"C:\Users\Administrator".to_string());
    let base = PathBuf::from(home)
        .join(r".cache\huggingface\hub\models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2\snapshots");
    let entries = std::fs::read_dir(base).ok()?;
    for entry in entries.flatten() {
        let p = entry.path();
        if p.join("model.safetensors").is_file()
            && p.join("tokenizer.json").is_file()
            && p.join("config.json").is_file()
        {
            return Some(p);
        }
    }
    None
}

pub struct EncodeurMiniLM {
    model: BertModel,
    tokenizer: Tokenizer,
    device: Device,
}

impl EncodeurMiniLM {
    pub fn nouveau() -> Result<Self, String> {
        let snap = trouver_snapshot_minilm()
            .ok_or("snapshot local MiniLM paraphrase-multilingual-MiniLM-L12-v2 introuvable")?;
        Self::depuis_dossier(&snap)
    }

    pub fn depuis_dossier(snap: &Path) -> Result<Self, String> {
        let cfg_str = std::fs::read_to_string(snap.join("config.json"))
            .map_err(|e| format!("MiniLM config.json : {e}"))?;
        let cfg: BertConfig =
            serde_json::from_str(&cfg_str).map_err(|e| format!("MiniLM parse config : {e}"))?;
        let device = Device::Cpu;
        let vb = unsafe {
            VarBuilder::from_mmaped_safetensors(&[snap.join("model.safetensors")], DType::F32, &device)
                .map_err(|e| format!("MiniLM safetensors : {e}"))?
        };
        let model = BertModel::load(vb, &cfg).map_err(|e| format!("MiniLM BertModel::load : {e}"))?;
        let mut tokenizer = Tokenizer::from_file(snap.join("tokenizer.json"))
            .map_err(|e| format!("MiniLM tokenizer : {e}"))?;
        tokenizer.with_padding(Some(tokenizers::PaddingParams {
            strategy: tokenizers::PaddingStrategy::BatchLongest,
            ..Default::default()
        }));
        tokenizer
            .with_truncation(Some(tokenizers::TruncationParams {
                max_length: 128,
                ..Default::default()
            }))
            .map_err(|e| format!("MiniLM truncation : {e}"))?;
        Ok(Self {
            model,
            tokenizer,
            device,
        })
    }

    pub fn encoder(&self, textes: &[String]) -> Result<Vec<Vec<f32>>, String> {
        if textes.is_empty() {
            return Ok(Vec::new());
        }
        let mut out = Vec::with_capacity(textes.len());
        for chunk in textes.chunks(64) {
            let refs: Vec<&str> = chunk.iter().map(|s| s.as_str()).collect();
            let encs = self
                .tokenizer
                .encode_batch(refs, true)
                .map_err(|e| format!("MiniLM encode_batch : {e}"))?;
            let max_len = encs.iter().map(|e| e.get_ids().len()).max().unwrap_or(1);
            let b = chunk.len();
            let mut ids = Vec::with_capacity(b * max_len);
            let mut mask = Vec::with_capacity(b * max_len);
            let mut type_ids = Vec::with_capacity(b * max_len);
            for e in &encs {
                let pad = max_len.saturating_sub(e.get_ids().len());
                ids.extend_from_slice(e.get_ids());
                ids.extend(std::iter::repeat(0u32).take(pad));
                mask.extend_from_slice(e.get_attention_mask());
                mask.extend(std::iter::repeat(0u32).take(pad));
                type_ids.extend_from_slice(e.get_type_ids());
                type_ids.extend(std::iter::repeat(0u32).take(pad));
            }
            let t_ids = Tensor::from_vec(ids, (b, max_len), &self.device)
                .map_err(|e| e.to_string())?;
            let t_mask = Tensor::from_vec(mask, (b, max_len), &self.device)
                .map_err(|e| e.to_string())?;
            let t_type = Tensor::from_vec(type_ids, (b, max_len), &self.device)
                .map_err(|e| e.to_string())?;
            let hidden = self
                .model
                .forward(&t_ids, &t_type, Some(&t_mask))
                .map_err(|e| e.to_string())?;
            let mask_f = t_mask
                .unsqueeze(2)
                .and_then(|t| t.to_dtype(DType::F32))
                .map_err(|e| e.to_string())?;
            let sum_h = hidden
                .broadcast_mul(&mask_f)
                .and_then(|t| t.sum(1))
                .map_err(|e| e.to_string())?;
            let sum_m = mask_f
                .sum(1)
                .and_then(|t| t.clamp(1e-9, f64::INFINITY))
                .map_err(|e| e.to_string())?;
            let mean = sum_h.broadcast_div(&sum_m).map_err(|e| e.to_string())?;
            let norm = mean
                .sqr()
                .and_then(|t| t.sum_keepdim(1))
                .and_then(|t| t.sqrt())
                .and_then(|t| t.clamp(1e-12, f64::INFINITY))
                .map_err(|e| e.to_string())?;
            let normed = mean.broadcast_div(&norm).map_err(|e| e.to_string())?;
            let v2: Vec<Vec<f32>> = normed.to_vec2().map_err(|e| e.to_string())?;
            out.extend(v2);
        }
        Ok(out)
    }
}

/// Encodeur paresseux protégé par Mutex (partageable entre threads).
pub struct EncodeurPartage {
    inner: Mutex<Option<EncodeurMiniLM>>,
}

impl EncodeurPartage {
    pub const fn nouveau() -> Self {
        Self {
            inner: Mutex::new(None),
        }
    }

    pub fn encoder(&self, textes: &[String]) -> Result<Vec<Vec<f32>>, String> {
        let mut guard = self.inner.lock().map_err(|_| "verrou MiniLM empoisonné".to_string())?;
        if guard.is_none() {
            *guard = Some(EncodeurMiniLM::nouveau()?);
        }
        guard.as_ref().unwrap().encoder(textes)
    }

    pub fn prechauffer(&self) -> Result<(), String> {
        let _ = self.encoder(&["ListItem Système".to_string()])?;
        Ok(())
    }
}

pub static MINILM_GLOBAL: EncodeurPartage = EncodeurPartage::nouveau();

pub fn produit_scalaire(a: &[f32], b: &[f32]) -> f32 {
    a.iter().zip(b.iter()).map(|(x, y)| x * y).sum()
}

/// Cache binaire de vecteurs (nombre + dimension + clés + matrice f32), lu tel quel.
pub fn lire_cache_vecteurs(chemin: &Path) -> Option<(Vec<String>, Vec<Vec<f32>>)> {
    let bytes = std::fs::read(chemin).ok()?;
    if bytes.len() < 12 {
        return None;
    }
    let n = u32::from_le_bytes(bytes[0..4].try_into().ok()?) as usize;
    let dim = u32::from_le_bytes(bytes[4..8].try_into().ok()?) as usize;
    if dim == 0 {
        return None;
    }
    let mut pos = 8usize;
    if pos + n * 4 > bytes.len() {
        return None;
    }
    let mut cles = Vec::with_capacity(n);
    for _ in 0..n {
        if pos + 4 > bytes.len() {
            return None;
        }
        let len = u32::from_le_bytes(bytes[pos..pos + 4].try_into().ok()?) as usize;
        pos += 4;
        if pos + len > bytes.len() {
            return None;
        }
        cles.push(String::from_utf8_lossy(&bytes[pos..pos + len]).to_string());
        pos += len;
    }
    if pos + n * dim * 4 != bytes.len() {
        return None;
    }
    let mut vecs = Vec::with_capacity(n);
    for _ in 0..n {
        let mut v = Vec::with_capacity(dim);
        for _ in 0..dim {
            v.push(f32::from_le_bytes(bytes[pos..pos + 4].try_into().ok()?));
            pos += 4;
        }
        vecs.push(v);
    }
    Some((cles, vecs))
}

/// Vecteurs du cache si et seulement si ses clés sont exactement `cles`, dans le même ordre.
pub fn charger_cache_vecteurs(chemin: &Path, cles: &[String]) -> Option<Vec<Vec<f32>>> {
    let (c, v) = lire_cache_vecteurs(chemin)?;
    if &c == cles {
        Some(v)
    } else {
        None
    }
}

pub fn sauver_cache_vecteurs(chemin: &Path, cles: &[String], vecs: &[Vec<f32>]) -> Result<(), String> {
    if cles.len() != vecs.len() {
        return Err("taille clés != taille vecteurs".into());
    }
    let dim = vecs.first().map(|v| v.len()).unwrap_or(0);
    let mut buf = Vec::with_capacity(8 + cles.len() * 24 + cles.len() * dim * 4);
    buf.extend_from_slice(&(cles.len() as u32).to_le_bytes());
    buf.extend_from_slice(&(dim as u32).to_le_bytes());
    for c in cles {
        let b = c.as_bytes();
        buf.extend_from_slice(&(b.len() as u32).to_le_bytes());
        buf.extend_from_slice(b);
    }
    for v in vecs {
        for &x in v {
            buf.extend_from_slice(&x.to_le_bytes());
        }
    }
    if let Some(p) = chemin.parent() {
        let _ = std::fs::create_dir_all(p);
    }
    std::fs::write(chemin, buf).map_err(|e| format!("écriture cache {} : {e}", chemin.display()))
}

/// Calcule le score hybride exact de `appsearch.recherche` entre une clé normalisée
/// et un nom d'application normalisé (fuzzy + max cosinus + bonus 0.85 si inclusion).
pub fn score_app_hybride(cle: &str, nom_norm: &str, cos_opt: Option<f32>) -> f32 {
    let mut score = rapidfuzz::fuzz::ratio(cle.chars(), nom_norm.chars()) as f32;
    if let Some(cos) = cos_opt {
        if cos > score {
            score = cos;
        }
    }
    if !cle.is_empty() && !nom_norm.is_empty() && (nom_norm.contains(cle) || cle.contains(nom_norm)) {
        score = score.max(0.85);
    }
    score.min(1.0)
}

/// Filtre et normalise les noms exactement comme `appsearch._charger` (apps exécutables uniques <= 60 chars).
pub fn nom_app_retenu(nom: &str) -> Option<String> {
    let trimmed = nom.trim();
    let cle = sans_accents_trim(trimmed);
    if cle.is_empty() || trimmed.chars().count() > 60 {
        return None;
    }
    Some(cle)
}
