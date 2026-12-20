//! Moteur STT : Parakeet TDT 0.6B v3 int8 (offline, nemo_transducer) contrôlé
//! par le témoin français zipformer-fr (streaming, online).
//! Port exact de `ParakeetSTT` (`src/stt.py`), plus mode streaming pour `Evenement::Apercu`.

use std::ffi::{c_void, CStr, CString};
use std::path::Path;
use std::time::Instant;

use crate::config::Config;
use crate::ecoute::accord::accord;
use crate::ecoute::sherpa_ffi::{
    SherpaOnnxAcceptWaveformOffline, SherpaOnnxCreateOfflineRecognizer,
    SherpaOnnxCreateOfflineStream, SherpaOnnxCreateOnlineRecognizer, SherpaOnnxCreateOnlineStream,
    SherpaOnnxDecodeOfflineStream, SherpaOnnxDecodeOnlineStream, SherpaOnnxDestroyOfflineRecognizer,
    SherpaOnnxDestroyOfflineRecognizerResult, SherpaOnnxDestroyOfflineStream,
    SherpaOnnxDestroyOnlineRecognizer, SherpaOnnxDestroyOnlineRecognizerResult,
    SherpaOnnxDestroyOnlineStream, SherpaOnnxFeatureConfig, SherpaOnnxGetOfflineStreamResult,
    SherpaOnnxGetOnlineStreamResult, SherpaOnnxIsOnlineStreamReady,
    SherpaOnnxOfflineRecognizerConfig,
    SherpaOnnxOnlineRecognizerConfig,
    SherpaOnnxOnlineStreamAcceptWaveform,
};
use crate::texte::assez_alphanum;

struct RecHandle(*const c_void);
unsafe impl Send for RecHandle {}
impl Drop for RecHandle {
    fn drop(&mut self) {
        if !self.0.is_null() {
            unsafe { SherpaOnnxDestroyOfflineRecognizer(self.0) };
        }
    }
}

struct OnlineRecHandle(*const c_void);
unsafe impl Send for OnlineRecHandle {}
impl Drop for OnlineRecHandle {
    fn drop(&mut self) {
        if !self.0.is_null() {
            unsafe { SherpaOnnxDestroyOnlineRecognizer(self.0) };
        }
    }
}

#[derive(Debug, Clone)]
pub struct ResultatStt {
    pub texte: String,
    pub temoin: String,
    pub parakeet: String,
    pub accord: f32,
    pub motif: String,
    pub duree_s: f32,
}

pub struct MoteurStt {
    parakeet: RecHandle,
    temoin: Option<OnlineRecHandle>,
    seuil_accord: f32,
}

impl MoteurStt {
    pub fn depuis_config(cfg: &Config) -> Result<Self, String> {
        let enc = cfg.chemin(&cfg.parakeet_encoder);
        let dec = cfg.chemin(&cfg.parakeet_decoder);
        let joi = cfg.chemin(&cfg.parakeet_joiner);
        let tok = cfg.chemin(&cfg.parakeet_tokens);
        let temoin_dir = if cfg.stt_temoin_dir.is_empty() {
            None
        } else {
            Some(cfg.chemin(&cfg.stt_temoin_dir))
        };
        Self::nouveau(&enc, &dec, &joi, &tok, temoin_dir.as_deref(), cfg.stt_accord_min)
    }

    pub fn nouveau(
        enc: &Path,
        dec: &Path,
        joi: &Path,
        tok: &Path,
        temoin_dir: Option<&Path>,
        seuil_accord: f32,
    ) -> Result<Self, String> {
        for p in [enc, dec, joi, tok] {
            if !p.is_file() {
                return Err(format!("modèle Parakeet introuvable : {}", p.display()));
            }
        }
        let c_enc = cstr(enc)?;
        let c_dec = cstr(dec)?;
        let c_joi = cstr(joi)?;
        let c_tok = cstr(tok)?;
        let c_mt = CString::new("nemo_transducer").unwrap();
        let c_dm = CString::new("greedy_search").unwrap();
        let c_cpu = CString::new("cpu").unwrap();

        let mut off: SherpaOnnxOfflineRecognizerConfig = unsafe { std::mem::zeroed() };
        off.feat_config = SherpaOnnxFeatureConfig { sample_rate: 16000, feature_dim: 80 };
        off.model_config.transducer.encoder = c_enc.as_ptr();
        off.model_config.transducer.decoder = c_dec.as_ptr();
        off.model_config.transducer.joiner = c_joi.as_ptr();
        off.model_config.tokens = c_tok.as_ptr();
        off.model_config.num_threads = 4;
        off.model_config.provider = c_cpu.as_ptr();
        off.model_config.model_type = c_mt.as_ptr();
        off.decoding_method = c_dm.as_ptr();

        let ptr_off = unsafe { SherpaOnnxCreateOfflineRecognizer(&off) };
        if ptr_off.is_null() {
            return Err("échec création Parakeet OfflineRecognizer".into());
        }

        let temoin = if let Some(dir) = temoin_dir {
            let zt = dir.join("tokens.txt");
            let ze = dir.join("encoder.onnx");
            let zd = dir.join("decoder.onnx");
            let zj = dir.join("joiner.onnx");
            if zt.is_file() && ze.is_file() && zd.is_file() && zj.is_file() {
                let c_zt = cstr(&zt)?;
                let c_ze = cstr(&ze)?;
                let c_zd = cstr(&zd)?;
                let c_zj = cstr(&zj)?;
                let mut on: SherpaOnnxOnlineRecognizerConfig = unsafe { std::mem::zeroed() };
                on.feat_config = SherpaOnnxFeatureConfig { sample_rate: 16000, feature_dim: 80 };
                on.model_config.transducer.encoder = c_ze.as_ptr();
                on.model_config.transducer.decoder = c_zd.as_ptr();
                on.model_config.transducer.joiner = c_zj.as_ptr();
                on.model_config.tokens = c_zt.as_ptr();
                on.model_config.num_threads = 2;
                on.model_config.provider = c_cpu.as_ptr();
                on.decoding_method = c_dm.as_ptr();
                let ptr_on = unsafe { SherpaOnnxCreateOnlineRecognizer(&on) };
                if ptr_on.is_null() {
                    None
                } else {
                    Some(OnlineRecHandle(ptr_on))
                }
            } else {
                None
            }
        } else {
            None
        };

        Ok(Self {
            parakeet: RecHandle(ptr_off),
            temoin,
            seuil_accord,
        })
    }

    /// Décode le témoin streaming sur un segment complet (ajoute 1 s de zéros en fin).
    pub fn decoder_temoin(&self, pcm: &[f32]) -> Option<String> {
        let rec = self.temoin.as_ref()?;
        let zeros = vec![0.0f32; 16000];
        unsafe {
            let s = SherpaOnnxCreateOnlineStream(rec.0);
            if !pcm.is_empty() {
                SherpaOnnxOnlineStreamAcceptWaveform(s, 16000, pcm.as_ptr(), pcm.len() as i32);
            }
            SherpaOnnxOnlineStreamAcceptWaveform(s, 16000, zeros.as_ptr(), zeros.len() as i32);
            while SherpaOnnxIsOnlineStreamReady(rec.0, s) != 0 {
                SherpaOnnxDecodeOnlineStream(rec.0, s);
            }
            let res = SherpaOnnxGetOnlineStreamResult(rec.0, s);
            let txt = if res.is_null() || (*res).text.is_null() {
                String::new()
            } else {
                CStr::from_ptr((*res).text).to_string_lossy().trim().to_string()
            };
            if !res.is_null() {
                SherpaOnnxDestroyOnlineRecognizerResult(res);
            }
            SherpaOnnxDestroyOnlineStream(s);
            Some(txt)
        }
    }

    /// Décode Parakeet offline sur un segment 16 kHz mono.
    pub fn decoder_parakeet(&self, pcm: &[f32]) -> String {
        unsafe {
            let s = SherpaOnnxCreateOfflineStream(self.parakeet.0);
            if !pcm.is_empty() {
                SherpaOnnxAcceptWaveformOffline(s, 16000, pcm.as_ptr(), pcm.len() as i32);
            }
            SherpaOnnxDecodeOfflineStream(self.parakeet.0, s);
            let res = SherpaOnnxGetOfflineStreamResult(s);
            let txt = if res.is_null() || (*res).text.is_null() {
                String::new()
            } else {
                CStr::from_ptr((*res).text).to_string_lossy().trim().to_string()
            };
            if !res.is_null() {
                SherpaOnnxDestroyOfflineRecognizerResult(res);
            }
            SherpaOnnxDestroyOfflineStream(s);
            txt
        }
    }

    /// Transcription complète avec contrôle croisé (identique à `ParakeetSTT.transcrire`).
    pub fn transcrire(&self, pcm: &[f32]) -> ResultatStt {
        let t0 = Instant::now();
        let pcm_propre: Vec<f32> = pcm.iter().map(|&v| v.clamp(-1.0, 1.0)).collect();
        let t_opt = self.decoder_temoin(&pcm_propre);
        if let Some(ref t) = t_opt {
            if t.is_empty() {
                return ResultatStt {
                    texte: String::new(),
                    temoin: String::new(),
                    parakeet: String::new(),
                    accord: 1.0,
                    motif: "témoin muet (bruit)".into(),
                    duree_s: t0.elapsed().as_secs_f32(),
                };
            }
        }
        let p = self.decoder_parakeet(&pcm_propre);
        match t_opt {
            None => ResultatStt {
                texte: p.clone(),
                temoin: String::new(),
                parakeet: p,
                accord: 1.0,
                motif: "sans témoin".into(),
                duree_s: t0.elapsed().as_secs_f32(),
            },
            Some(t) => {
                let a = accord(&p, &t);
                let fiable = !p.is_empty() && a >= self.seuil_accord && assez_alphanum(&p);
                let motif = if !p.is_empty() && a >= self.seuil_accord && !assez_alphanum(&p) {
                    "trop court (< 2 alphanum)".into()
                } else if fiable {
                    "ok".into()
                } else {
                    "désaccord des moteurs".into()
                };
                ResultatStt {
                    texte: if fiable { p.clone() } else { String::new() },
                    temoin: t,
                    parakeet: p,
                    accord: (a * 100.0).round() / 100.0,
                    motif,
                    duree_s: t0.elapsed().as_secs_f32(),
                }
            }
        }
    }

    /// Préchauffe les deux moteurs sur un wav de parole ou un signal synthétique.
    pub fn prechauffer(&self) {
        let mut x = Vec::with_capacity(16000);
        for i in 0..16000 {
            let t = i as f32 / 16000.0;
            x.push((t * 440.0 * std::f32::consts::TAU).sin() * 0.05);
        }
        let _ = self.transcrire(&x);
    }

    /// Crée un flux de prévisualisation temps réel basé sur le témoin streaming.
    pub fn flux_apercu(&self) -> Option<FluxTemoin> {
        let rec = self.temoin.as_ref()?;
        let s = unsafe { SherpaOnnxCreateOnlineStream(rec.0) };
        if s.is_null() {
            return None;
        }
        Some(FluxTemoin { rec: rec.0, stream: s, dernier: String::new() })
    }
}

/// Flux streaming du témoin pour émettre `Evenement::Apercu` pendant la parole.
pub struct FluxTemoin {
    rec: *const c_void,
    stream: *const c_void,
    dernier: String,
}

unsafe impl Send for FluxTemoin {}

impl FluxTemoin {
    /// Pousse un chunk 16 kHz, décode ce qui est prêt, retourne `Some(texte)` si changé.
    pub fn pousser(&mut self, chunk: &[f32]) -> Option<String> {
        if chunk.is_empty() {
            return None;
        }
        unsafe {
            SherpaOnnxOnlineStreamAcceptWaveform(self.stream, 16000, chunk.as_ptr(), chunk.len() as i32);
            let mut decode = false;
            while SherpaOnnxIsOnlineStreamReady(self.rec, self.stream) != 0 {
                SherpaOnnxDecodeOnlineStream(self.rec, self.stream);
                decode = true;
            }
            if !decode {
                return None;
            }
            let res = SherpaOnnxGetOnlineStreamResult(self.rec, self.stream);
            let txt = if res.is_null() || (*res).text.is_null() {
                String::new()
            } else {
                CStr::from_ptr((*res).text).to_string_lossy().trim().to_string()
            };
            if !res.is_null() {
                SherpaOnnxDestroyOnlineRecognizerResult(res);
            }
            if !txt.is_empty() && txt != self.dernier {
                self.dernier = txt.clone();
                return Some(txt);
            }
            None
        }
    }
}

impl Drop for FluxTemoin {
    fn drop(&mut self) {
        if !self.stream.is_null() {
            unsafe { SherpaOnnxDestroyOnlineStream(self.stream) };
        }
    }
}

fn cstr(p: &Path) -> Result<CString, String> {
    CString::new(p.to_str().ok_or_else(|| format!("chemin non UTF-8 : {}", p.display()))?)
        .map_err(|e| e.to_string())
}
