//! Capture microphone via `cpal` (pattern thread-owner, résolution par NOM,
//! ouverture en escalier 16 kHz mono -> natif mono -> natif multicanal,
//! rééchantillonnage en flux vers 16 kHz, chunks EXACTS de 512 échantillons,
//! niveau RMS émis en `Evenement::NiveauAudio`).

use std::sync::mpsc;
use std::sync::Arc;
use std::thread::JoinHandle;

use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};

use crate::audio::segmenteur::Segmenter;
use crate::audio::vad::{SileroVad, TAILLE_CHUNK};
use crate::evenements::{Emetteur, Evenement};
use crate::texte::sans_accents_trim;

pub const TAUX_CIBLE: u32 = 16000;

/// Rééchantillonneur linéaire avec état (sans saut de phase entre chunks).
#[derive(Debug)]
pub struct Downsampler {
    ratio: f64,
    pos: f64,
    tail: Vec<f32>,
    keep: usize,
}

impl Downsampler {
    pub fn new(from_rate: u32, to_rate: u32) -> Self {
        let ratio = from_rate as f64 / to_rate as f64;
        Self {
            ratio,
            pos: 0.0,
            tail: Vec::new(),
            keep: ratio.ceil().max(1.0) as usize,
        }
    }

    pub fn push(&mut self, chunk: &[f32]) -> Vec<f32> {
        if (self.ratio - 1.0).abs() < 1e-9 {
            return chunk.to_vec();
        }
        if chunk.is_empty() {
            return Vec::new();
        }
        let mut buf = Vec::with_capacity(self.tail.len() + chunk.len());
        buf.extend_from_slice(&self.tail);
        buf.extend_from_slice(chunk);
        let mut out = Vec::with_capacity((chunk.len() as f64 / self.ratio) as usize + 2);
        let last = (buf.len() - 1) as f64;
        while self.pos < last {
            let idx = self.pos as usize;
            let frac = (self.pos - idx as f64) as f32;
            let a = buf[idx];
            let b = buf[idx + 1];
            out.push(a + (b - a) * frac);
            self.pos += self.ratio;
        }
        if buf.len() > self.keep {
            let start = buf.len() - self.keep;
            self.tail = buf[start..].to_vec();
            self.pos -= start as f64;
        } else {
            self.tail = buf;
        }
        out
    }
}

pub fn lister_micros() -> Vec<String> {
    let host = cpal::default_host();
    let defaut = host.default_input_device().and_then(|d| d.name().ok());
    let mut noms = Vec::new();
    if let Ok(iter) = host.input_devices() {
        for d in iter {
            if let Ok(n) = d.name() {
                if !noms.contains(&n) {
                    noms.push(n);
                }
            }
        }
    }
    if let Some(def) = defaut {
        if !noms.contains(&def) {
            noms.insert(0, def);
        }
    }
    noms
}

fn resoudre_micro(host: &cpal::Host, nom_voulu: &str) -> Result<cpal::Device, String> {
    let cible = sans_accents_trim(nom_voulu);
    if !cible.is_empty() {
        if let Ok(iter) = host.input_devices() {
            for d in iter {
                if let Ok(n) = d.name() {
                    if sans_accents_trim(&n).contains(&cible) {
                        return Ok(d);
                    }
                }
            }
        }
        log::warn!("micro « {nom_voulu} » introuvable, repli sur le micro par défaut");
    }
    host.default_input_device()
        .ok_or_else(|| "Aucun microphone détecté".to_string())
}

fn ouvrir_flux(
    device: &cpal::Device,
    emetteur: Arc<dyn Emetteur>,
    tx_raw: mpsc::SyncSender<Vec<f32>>,
) -> Result<(cpal::Stream, u32), String> {
    let cfg_16k = cpal::StreamConfig {
        channels: 1,
        sample_rate: cpal::SampleRate(TAUX_CIBLE),
        buffer_size: cpal::BufferSize::Default,
    };
    let configs: Vec<cpal::SupportedStreamConfigRange> = device
        .supported_input_configs()
        .map(|it| it.collect())
        .unwrap_or_default();
    let supporte_16k_f32 = configs.iter().any(|r| {
        r.channels() >= 1
            && r.min_sample_rate().0 <= TAUX_CIBLE
            && r.max_sample_rate().0 >= TAUX_CIBLE
            && r.sample_format() == cpal::SampleFormat::F32
    });

    let (stream, rate_in) = if supporte_16k_f32 {
        let em = Arc::clone(&emetteur);
        let s = device
            .build_input_stream(
                &cfg_16k,
                move |data: &[f32], _| pousser_mono(data, em.as_ref(), &tx_raw),
                |e| log::warn!("erreur flux micro : {e}"),
                None,
            )
            .map_err(|e| format!("flux 16 kHz impossible : {e}"))?;
        (s, TAUX_CIBLE)
    } else {
        let def = device
            .default_input_config()
            .map_err(|e| format!("config micro par défaut indisponible : {e}"))?;
        let rate = def.sample_rate().0;
        let ch = def.channels() as usize;
        let stream_cfg: cpal::StreamConfig = def.clone().into();
        let fmt = def.sample_format();
        let em = Arc::clone(&emetteur);
        let s = match fmt {
            cpal::SampleFormat::F32 => device.build_input_stream(
                &stream_cfg,
                move |data: &[f32], _| {
                    let mono = vers_mono_f32(data, ch);
                    pousser_mono(&mono, em.as_ref(), &tx_raw);
                },
                |e| log::warn!("erreur flux micro f32 : {e}"),
                None,
            ),
            cpal::SampleFormat::I16 => device.build_input_stream(
                &stream_cfg,
                move |data: &[i16], _| {
                    let f: Vec<f32> = data.iter().map(|&v| v as f32 / 32768.0).collect();
                    let mono = vers_mono_f32(&f, ch);
                    pousser_mono(&mono, em.as_ref(), &tx_raw);
                },
                |e| log::warn!("erreur flux micro i16 : {e}"),
                None,
            ),
            cpal::SampleFormat::U16 => device.build_input_stream(
                &stream_cfg,
                move |data: &[u16], _| {
                    let f: Vec<f32> = data.iter().map(|&v| (v as f32 - 32768.0) / 32768.0).collect();
                    let mono = vers_mono_f32(&f, ch);
                    pousser_mono(&mono, em.as_ref(), &tx_raw);
                },
                |e| log::warn!("erreur flux micro u16 : {e}"),
                None,
            ),
            autre => return Err(format!("format audio non géré : {autre:?}")),
        }
        .map_err(|e| format!("ouverture flux natif ({rate} Hz, {ch} ch) impossible : {e}"))?;
        (s, rate)
    };

    stream.play().map_err(|e| format!("stream.play : {e}"))?;
    Ok((stream, rate_in))
}

fn vers_mono_f32(data: &[f32], ch: usize) -> Vec<f32> {
    if ch <= 1 {
        return data.to_vec();
    }
    data.chunks(ch)
        .map(|frame| frame.iter().copied().sum::<f32>() / ch as f32)
        .collect()
}

fn pousser_mono(data: &[f32], emetteur: &dyn Emetteur, tx: &mpsc::SyncSender<Vec<f32>>) {
    if data.is_empty() {
        return;
    }
    let rms = (data.iter().map(|&x| x * x).sum::<f32>() / data.len() as f32).sqrt();
    emetteur.emettre(Evenement::NiveauAudio { niveau: rms });
    let _ = tx.try_send(data.to_vec());
}

enum CmdMicro {
    Stop,
}

/// Capture micro active : émet des chunks EXACTS de 512 échantillons 16 kHz mono via `on_chunk`.
pub struct CaptureMicro {
    cmd_tx: mpsc::Sender<CmdMicro>,
    pub taux_entree: u32,
    pub nom_micro: String,
    worker: Option<JoinHandle<()>>,
}

impl CaptureMicro {
    pub fn demarrer(
        micro_nom: &str,
        emetteur: Arc<dyn Emetteur>,
        mut on_chunk: impl FnMut(&[f32]) + Send + 'static,
    ) -> Result<Self, String> {
        let (init_tx, init_rx) = mpsc::channel::<Result<(u32, String), String>>();
        let (cmd_tx, cmd_rx) = mpsc::channel::<CmdMicro>();

        let nom_voulu = micro_nom.to_string();
        let worker = std::thread::Builder::new()
            .name("sillage-micro".into())
            .spawn(move || {
                let host = cpal::default_host();
                let dev = match resoudre_micro(&host, &nom_voulu) {
                    Ok(d) => d,
                    Err(e) => {
                        let _ = init_tx.send(Err(e));
                        return;
                    }
                };
                let nom_reel = dev.name().unwrap_or_else(|_| nom_voulu.clone());
                let (raw_tx, raw_rx) = mpsc::sync_channel::<Vec<f32>>(128);
                let (_stream, rate) = match ouvrir_flux(&dev, emetteur, raw_tx) {
                    Ok(x) => x,
                    Err(e) => {
                        let _ = init_tx.send(Err(e));
                        return;
                    }
                };
                let _ = init_tx.send(Ok((rate, nom_reel)));

                let mut ds = Downsampler::new(rate, TAUX_CIBLE);
                let mut accum: Vec<f32> = Vec::with_capacity(TAILLE_CHUNK * 4);
                loop {
                    if let Ok(CmdMicro::Stop) = cmd_rx.try_recv() {
                        break;
                    }
                    match raw_rx.recv_timeout(std::time::Duration::from_millis(50)) {
                        Ok(brut) => {
                            let pcm16 = ds.push(&brut);
                            accum.extend_from_slice(&pcm16);
                            while accum.len() >= TAILLE_CHUNK {
                                let chunk: Vec<f32> = accum.drain(..TAILLE_CHUNK).collect();
                                on_chunk(&chunk);
                            }
                        }
                        Err(mpsc::RecvTimeoutError::Timeout) => continue,
                        Err(mpsc::RecvTimeoutError::Disconnected) => break,
                    }
                }
            })
            .map_err(|e| format!("spawn micro : {e}"))?;

        let (taux_entree, nom_micro) = init_rx
            .recv()
            .map_err(|_| "arrêt prématuré du thread micro".to_string())??;

        Ok(Self {
            cmd_tx,
            taux_entree,
            nom_micro,
            worker: Some(worker),
        })
    }

    pub fn arreter(mut self) {
        self.stop_interne();
    }

    fn stop_interne(&mut self) {
        let _ = self.cmd_tx.send(CmdMicro::Stop);
        if let Some(j) = self.worker.take() {
            let _ = j.join();
        }
    }
}

impl Drop for CaptureMicro {
    fn drop(&mut self) {
        self.stop_interne();
    }
}

/// Boucle complète micro -> rééchantillonnage 512 -> Silero VAD -> Segmenter -> segments & aperçus.
pub fn ecouter_segments(
    micro_nom: &str,
    vad_modele: &std::path::Path,
    mut segmenter: Segmenter,
    emetteur: Arc<dyn Emetteur>,
    stop: Arc<std::sync::atomic::AtomicBool>,
    mut on_segment: impl FnMut(Vec<f32>) + Send + 'static,
    mut on_partial: impl FnMut(Vec<f32>) + Send + 'static,
) -> Result<(), String> {
    let mut vad = SileroVad::nouveau(vad_modele, segmenter.th_on(), segmenter.th_off())?;
    let stop_cb = Arc::clone(&stop);
    let cap = CaptureMicro::demarrer(micro_nom, emetteur, move |chunk| {
        if stop_cb.load(std::sync::atomic::Ordering::Relaxed) {
            if let Some(fin) = segmenter.close() {
                on_segment(fin);
            }
            return;
        }
        let p = vad.evaluer(chunk);
        let (seg, part) = segmenter.feed(chunk, p);
        if let Some(s) = seg {
            on_segment(s);
        }
        if let Some(pt) = part {
            on_partial(pt);
        }
    })?;
    while !stop.load(std::sync::atomic::Ordering::Relaxed) {
        std::thread::sleep(std::time::Duration::from_millis(50));
    }
    cap.arreter();
    Ok(())
}
