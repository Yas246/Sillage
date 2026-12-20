//! Découpe le flux audio en segments de parole (port exact de `src/segmenter.py`).
//! Hystérésis `th_on`/`th_off`, silence de fin `silence_s`, durée min `min_speech_s`,
//! max `max_s`, pré-roulage de 10 chunks (320 ms) réinjectés au démarrage.

use std::collections::VecDeque;
use std::time::{Duration, Instant};

use crate::audio::vad::TAILLE_CHUNK;

pub struct Segmenter {
    th_on: f32,
    th_off: f32,
    silence_s: f32,
    min_speech_s: f32,
    max_s: f32,
    speech: VecDeque<Vec<f32>>,
    speech_s: f32,
    silence_chunks: usize,
    in_speech: bool,
    last_partial_t: Option<Instant>,
    preroll: VecDeque<Vec<f32>>,
}

impl Segmenter {
    pub fn nouveau(
        th_on: f32,
        th_off: f32,
        silence_s: f32,
        min_speech_s: f32,
        max_s: f32,
    ) -> Self {
        Self {
            th_on,
            th_off,
            silence_s,
            min_speech_s,
            max_s,
            speech: VecDeque::new(),
            speech_s: 0.0,
            silence_chunks: 0,
            in_speech: false,
            last_partial_t: None,
            preroll: VecDeque::with_capacity(10),
        }
    }

    pub fn depuis_config(cfg: &crate::config::Config) -> Self {
        Self::nouveau(
            cfg.vad_threshold,
            cfg.vad_release,
            cfg.vad_silence_s,
            cfg.min_speech_s,
            cfg.max_segment_s,
        )
    }

    pub fn reset(&mut self) {
        self.speech.clear();
        self.speech_s = 0.0;
        self.silence_chunks = 0;
        self.in_speech = false;
        self.last_partial_t = None;
        self.preroll.clear();
    }

    pub fn is_speaking(&self) -> bool {
        self.in_speech
    }

    pub fn th_on(&self) -> f32 {
        self.th_on
    }

    pub fn th_off(&self) -> f32 {
        self.th_off
    }

    /// Ajoute un chunk VADé. Retourne `(segment_complet, fenetre_partielle)`.
    pub fn feed(&mut self, chunk: &[f32], p: f32) -> (Option<Vec<f32>>, Option<Vec<f32>>) {
        let mut segment = None;
        let mut partial = None;
        let now = Instant::now();
        let chunk_s = chunk.len() as f32 / 16000.0;

        if p >= self.th_on {
            if !self.in_speech {
                for c in &self.preroll {
                    self.speech.push_back(c.clone());
                    self.speech_s += c.len() as f32 / 16000.0;
                }
                self.in_speech = true;
            }
            self.silence_chunks = 0;
            self.speech.push_back(chunk.to_vec());
            self.speech_s += chunk_s;
            if self.speech_s >= 2.0
                && self
                    .last_partial_t
                    .map(|t| now.duration_since(t) > Duration::from_secs(2))
                    .unwrap_or(true)
            {
                self.last_partial_t = Some(now);
                partial = Some(self.tail_window(4.0));
            }
        } else if self.in_speech && p >= self.th_off {
            self.silence_chunks = 0;
            self.speech.push_back(chunk.to_vec());
            self.speech_s += chunk_s;
        } else if self.in_speech {
            self.silence_chunks += 1;
            self.speech.push_back(chunk.to_vec());
            self.speech_s += chunk_s;
            if (self.silence_chunks * TAILLE_CHUNK) as f32 / 16000.0 >= self.silence_s {
                segment = self.close();
            }
        } else if p < self.th_off {
            self.silence_chunks = 0;
        }

        if self.preroll.len() == 10 {
            self.preroll.pop_front();
        }
        self.preroll.push_back(chunk.to_vec());

        if self.in_speech && self.speech_s >= self.max_s {
            segment = self.close();
        }

        (segment, partial)
    }

    pub fn tail_window(&self, seconds: f32) -> Vec<f32> {
        let n_chunks = (seconds * 16000.0 / TAILLE_CHUNK as f32) as usize;
        let len = self.speech.len();
        let start = len.saturating_sub(n_chunks);
        let mut out = Vec::new();
        for c in self.speech.iter().skip(start) {
            out.extend_from_slice(c);
        }
        out
    }

    /// Ferme le segment en cours ; le retourne s'il atteint `min_speech_s`.
    pub fn close(&mut self) -> Option<Vec<f32>> {
        let total_len: usize = self.speech.iter().map(|c| c.len()).sum();
        let mut buf = Vec::with_capacity(total_len);
        for c in self.speech.drain(..) {
            buf.extend_from_slice(&c);
        }
        let dur = self.speech_s;
        self.speech_s = 0.0;
        self.silence_chunks = 0;
        self.in_speech = false;
        self.last_partial_t = None;
        if dur >= self.min_speech_s && !buf.is_empty() {
            Some(buf)
        } else {
            None
        }
    }
}
