//! Silero VAD via sherpa-onnx (un seul ONNX Runtime dans le processus).
//! Deux instances légères (`th_on` et `th_off`) reproduisent exactement
//! l'hystérésis du `Segmenter` Python (`vad_threshold=0.5`, `vad_release=0.35`)
//! avec pré-roulage 10 chunks, sans seconde DLL ONNX Runtime.

use std::ffi::{c_void, CString};
use std::path::Path;

use crate::ecoute::sherpa_ffi::{
    SherpaOnnxCreateVoiceActivityDetector, SherpaOnnxDestroyVoiceActivityDetector,
    SherpaOnnxSileroVadModelConfig, SherpaOnnxTenVadModelConfig, SherpaOnnxVadModelConfig,
    SherpaOnnxVoiceActivityDetectorAcceptWaveform, SherpaOnnxVoiceActivityDetectorClear,
    SherpaOnnxVoiceActivityDetectorDetected, SherpaOnnxVoiceActivityDetectorReset,
};

pub const TAILLE_CHUNK: usize = 512;

struct VadHandle(*const c_void);
unsafe impl Send for VadHandle {}

impl Drop for VadHandle {
    fn drop(&mut self) {
        if !self.0.is_null() {
            unsafe { SherpaOnnxDestroyVoiceActivityDetector(self.0) };
        }
    }
}

pub struct SileroVad {
    haut: VadHandle,
    bas: VadHandle,
    th_on: f32,
    th_off: f32,
}

impl SileroVad {
    pub fn nouveau(chemin_modele: &Path, th_on: f32, th_off: f32) -> Result<Self, String> {
        let p_str = chemin_modele
            .to_str()
            .ok_or_else(|| format!("chemin VAD non UTF-8 : {}", chemin_modele.display()))?;
        let c_path = CString::new(p_str).map_err(|e| e.to_string())?;
        let c_cpu = CString::new("cpu").unwrap();

        let creer = |seuil: f32| -> Result<VadHandle, String> {
            let mut cfg: SherpaOnnxVadModelConfig = unsafe { std::mem::zeroed() };
            cfg.silero_vad = SherpaOnnxSileroVadModelConfig {
                model: c_path.as_ptr(),
                threshold: seuil,
                min_silence_duration: 0.1,
                min_speech_duration: 0.05,
                window_size: TAILLE_CHUNK as i32,
                max_speech_duration: 20.0,
            };
            cfg.sample_rate = 16000;
            cfg.num_threads = 1;
            cfg.provider = c_cpu.as_ptr();
            cfg.ten_vad = SherpaOnnxTenVadModelConfig {
                model: std::ptr::null(),
                threshold: 0.5,
                min_silence_duration: 0.5,
                min_speech_duration: 0.25,
                window_size: 256,
                max_speech_duration: 20.0,
            };
            let ptr = unsafe { SherpaOnnxCreateVoiceActivityDetector(&cfg, 10.0) };
            if ptr.is_null() {
                Err(format!("échec création Silero VAD ({})", chemin_modele.display()))
            } else {
                Ok(VadHandle(ptr))
            }
        };

        let haut = creer(th_on)?;
        let bas = creer(th_off)?;
        Ok(Self {
            haut,
            bas,
            th_on,
            th_off,
        })
    }

    pub fn reset(&mut self) {
        unsafe {
            SherpaOnnxVoiceActivityDetectorReset(self.haut.0);
            SherpaOnnxVoiceActivityDetectorReset(self.bas.0);
        }
    }

    /// Évalue un chunk de 512 échantillons f32 @ 16 kHz.
    /// Retourne un niveau compatible avec `Segmenter::feed` (`>= th_on`, `>= th_off`, ou `< th_off`).
    pub fn evaluer(&mut self, chunk: &[f32]) -> f32 {
        assert_eq!(chunk.len(), TAILLE_CHUNK, "chunk Silero doit faire 512 échantillons");
        unsafe {
            SherpaOnnxVoiceActivityDetectorAcceptWaveform(
                self.haut.0,
                chunk.as_ptr(),
                TAILLE_CHUNK as i32,
            );
            SherpaOnnxVoiceActivityDetectorAcceptWaveform(
                self.bas.0,
                chunk.as_ptr(),
                TAILLE_CHUNK as i32,
            );
            let d_haut = SherpaOnnxVoiceActivityDetectorDetected(self.haut.0) != 0;
            let d_bas = SherpaOnnxVoiceActivityDetectorDetected(self.bas.0) != 0;
            // Empêcher l'accumulation inutile dans le tampon interne du VAD
            SherpaOnnxVoiceActivityDetectorClear(self.haut.0);
            SherpaOnnxVoiceActivityDetectorClear(self.bas.0);
            if d_haut {
                self.th_on
            } else if d_bas {
                (self.th_on + self.th_off) * 0.5
            } else {
                0.0
            }
        }
    }
}
