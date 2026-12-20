//! Spike S5 : MiniLM multilingue en Rust via candle (CPU), pooling moyen masqué + L2,
//! comparé au cache Python docs/apps-embeddings.npz (cosinus >= 0,999).

use candle_core::{DType, Device, Tensor};
use candle_nn::VarBuilder;
use candle_transformers::models::bert::{BertModel, Config};
use std::path::{Path, PathBuf};
use std::time::Instant;
use tokenizers::Tokenizer;
use unicode_normalization::UnicodeNormalization;

fn sans_accents(s: &str) -> String {
    s.nfd()
        .filter(|c| !unicode_normalization::char::is_combining_mark(*c))
        .collect::<String>()
        .to_lowercase()
        .trim()
        .to_string()
}

fn trouver_snapshot_hf() -> PathBuf {
    let base = Path::new(r"C:\Users\Administrator\.cache\huggingface\hub\models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2\snapshots");
    for entry in std::fs::read_dir(base).expect("dossier snapshots HF introuvable") {
        let p = entry.unwrap().path();
        if p.join("model.safetensors").exists() && p.join("tokenizer.json").exists() {
            return p;
        }
    }
    panic!("snapshot MiniLM introuvable dans {:?}", base);
}

fn cosinus(a: &[f32], b: &[f32]) -> f32 {
    let mut dot = 0.0f32;
    let mut na = 0.0f32;
    let mut nb = 0.0f32;
    for (x, y) in a.iter().zip(b.iter()) {
        dot += x * y;
        na += x * x;
        nb += y * y;
    }
    dot / (na.sqrt() * nb.sqrt()).max(1e-12)
}

fn main() {
    let racine = Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent().unwrap().parent().unwrap().parent().unwrap();
    let snap = trouver_snapshot_hf();
    println!("Snapshot MiniLM : {}", snap.display());

    let t_load = Instant::now();
    let cfg_str = std::fs::read_to_string(snap.join("config.json")).unwrap();
    let cfg: Config = serde_json::from_str(&cfg_str).unwrap();
    let device = Device::Cpu;
    let vb = unsafe {
        VarBuilder::from_mmaped_safetensors(&[snap.join("model.safetensors")], DType::F32, &device).unwrap()
    };
    let model = BertModel::load(vb, &cfg).unwrap();
    let mut tok = Tokenizer::from_file(snap.join("tokenizer.json")).unwrap();
    tok.with_padding(Some(tokenizers::PaddingParams {
        strategy: tokenizers::PaddingStrategy::BatchLongest,
        ..Default::default()
    }));
    tok.with_truncation(Some(tokenizers::TruncationParams {
        max_length: 128,
        ..Default::default()
    })).unwrap();
    println!("Chargé en {} ms", t_load.elapsed().as_millis());

    let noms: Vec<String> = serde_json::from_str(
        &std::fs::read_to_string(racine.join("sillage/fixtures/apps_noms_py.json")).unwrap(),
    ).unwrap();
    let py_bytes = std::fs::read(racine.join("sillage/fixtures/apps_embeddings_py.bin")).unwrap();
    let dim = 384usize;
    assert_eq!(py_bytes.len(), noms.len() * dim * 4);
    let py_vecs: Vec<f32> = py_bytes
        .chunks_exact(4)
        .map(|c| f32::from_le_bytes([c[0], c[1], c[2], c[3]]))
        .collect();

    let encoder_lot = |textes: &[String]| -> Vec<Vec<f32>> {
        let mut out = Vec::with_capacity(textes.len());
        for chunk in textes.chunks(64) {
            let refs: Vec<&str> = chunk.iter().map(|s| s.as_str()).collect();
            let encs = tok.encode_batch(refs, true).unwrap();
            let max_len = encs.iter().map(|e| e.get_ids().len()).max().unwrap_or(1);
            let b = chunk.len();
            let mut ids = Vec::with_capacity(b * max_len);
            let mut mask = Vec::with_capacity(b * max_len);
            let mut type_ids = Vec::with_capacity(b * max_len);
            for e in &encs {
                let pad = max_len - e.get_ids().len();
                ids.extend_from_slice(e.get_ids());
                ids.extend(std::iter::repeat(0u32).take(pad));
                mask.extend_from_slice(e.get_attention_mask());
                mask.extend(std::iter::repeat(0u32).take(pad));
                type_ids.extend_from_slice(e.get_type_ids());
                type_ids.extend(std::iter::repeat(0u32).take(pad));
            }
            let t_ids = Tensor::from_vec(ids, (b, max_len), &device).unwrap();
            let t_mask = Tensor::from_vec(mask, (b, max_len), &device).unwrap();
            let t_type = Tensor::from_vec(type_ids, (b, max_len), &device).unwrap();
            let hidden = model.forward(&t_ids, &t_type, Some(&t_mask)).unwrap();
            let mask_f = t_mask.unsqueeze(2).unwrap().to_dtype(DType::F32).unwrap();
            let sum_h = hidden.broadcast_mul(&mask_f).unwrap().sum(1).unwrap();
            let sum_m = mask_f.sum(1).unwrap().clamp(1e-9, f64::INFINITY).unwrap();
            let mean = sum_h.broadcast_div(&sum_m).unwrap();
            let norm = mean.sqr().unwrap().sum_keepdim(1).unwrap().sqrt().unwrap().clamp(1e-12, f64::INFINITY).unwrap();
            let normed = mean.broadcast_div(&norm).unwrap();
            let v2: Vec<Vec<f32>> = normed.to_vec2().unwrap();
            out.extend(v2);
        }
        out
    };

    let t_enc = Instant::now();
    let rust_vecs = encoder_lot(&noms);
    println!("Encodage de {} apps en {} ms", noms.len(), t_enc.elapsed().as_millis());

    let mut min_cos = 1.0f32;
    let mut sum_cos = 0.0f32;
    let mut pire_nom = "";
    for (i, rv) in rust_vecs.iter().enumerate() {
        let pv = &py_vecs[i * dim..(i + 1) * dim];
        let c = cosinus(rv, pv);
        sum_cos += c;
        if c < min_cos {
            min_cos = c;
            pire_nom = &noms[i];
        }
    }
    println!(
        "Comparaison {} apps vs Python : cosinus min={min_cos:.6} (pire={pire_nom:?}), moy={:.6}",
        noms.len(),
        sum_cos / noms.len() as f32
    );

    let t_q = Instant::now();
    let qv = encoder_lot(&["spotify".to_string()]);
    let dt_q = t_q.elapsed().as_micros();
    println!("Requête unitaire 'spotify' : {} us (dim={})", dt_q, qv[0].len());
    assert!(min_cos >= 0.999, "cosinus trop bas : {min_cos}");
}
