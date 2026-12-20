//! Pont entre `noyau` (`Emetteur`, `Confirmateur`) et Tauri (`main` + `capsule`).
//! Gère aussi la sauvegarde WAV des segments dictés et les sondes système (GPU, modèles).

use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Condvar, Mutex, RwLock};
use std::time::{Duration, Instant};

use noyau::config::Config;
use noyau::etat::Etat;
use noyau::evenements::{Confirmateur, Emetteur, Evenement};
use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager};

use crate::{raccourci, sounds, EtatApp};

/// Confirmateur bloquant basé sur `Condvar` + timeout strict (Refus par défaut).
pub struct ConfirmateurTauri {
    app: AppHandle,
    prochain_id: AtomicU64,
    attente: Mutex<Option<(u64, Option<bool>)>>,
    cv: Condvar,
    delai_defaut_s: u32,
}

impl ConfirmateurTauri {
    pub fn nouveau(app: AppHandle, delai_defaut_s: u32) -> Self {
        Self {
            app,
            prochain_id: AtomicU64::new(1),
            attente: Mutex::new(None),
            cv: Condvar::new(),
            delai_defaut_s,
        }
    }

    pub fn repondre(&self, id: u64, accepte: bool) -> bool {
        let mut g = self.attente.lock().unwrap();
        if let Some((attendu, ref mut rep)) = *g {
            if attendu == id {
                *rep = Some(accepte);
                self.cv.notify_all();
                return true;
            }
        }
        false
    }
}

impl Confirmateur for ConfirmateurTauri {
    fn confirmer(&self, question: &str, delai: Duration) -> bool {
        let id = self.prochain_id.fetch_add(1, Ordering::Relaxed);
        let delai_eff = if delai.is_zero() {
            Duration::from_secs(self.delai_defaut_s.max(5) as u64)
        } else {
            delai
        };
        let delai_s = delai_eff.as_secs().max(1) as u32;
        {
            let mut g = self.attente.lock().unwrap();
            *g = Some((id, None));
        }
        // La carte s'agrandit d'elle-même pour Oui/Non + compte à rebours (ajuster_capsule)
        raccourci::afficher_capsule_sans_focus(&self.app);
        let _ = self.app.emit(
            "sillage-evenement",
            &Evenement::Confirmation {
                id,
                question: question.to_string(),
                delai_s,
            },
        );
        sounds::play(sounds::SoundKind::Start);

        let g = self.attente.lock().unwrap();
        let (guard, timeout_res) = self
            .cv
            .wait_timeout_while(g, delai_eff, |etat| matches!(etat, Some((i, None)) if *i == id))
            .unwrap();
        let reponse = match *guard {
            Some((i, Some(v))) if i == id => v,
            _ => false,
        };
        let timed_out = timeout_res.timed_out() && !reponse;
        drop(guard);
        {
            let mut g2 = self.attente.lock().unwrap();
            if matches!(*g2, Some((i, _)) if i == id) {
                *g2 = None;
            }
        }
        let _ = timed_out;
        reponse
    }
}

/// Émetteur qui relaie chaque `Evenement` du noyau vers les fenêtres Tauri et les sons.
pub struct EmetteurTauri {
    app: AppHandle,
    etat_courant: Arc<RwLock<String>>,
    capsule_cachee_gen: Arc<AtomicU64>,
}

impl EmetteurTauri {
    pub fn nouveau(app: AppHandle) -> Self {
        // Chaque émetteur (une commande texte, la boucle micro) a son fil de masquage de
        // la capsule ; la génération est commune, pour qu'un état affiché par l'un annule
        // bien le masquage demandé par l'autre.
        let capsule_cachee_gen = app
            .try_state::<EtatApp>()
            .map(|st| Arc::clone(&st.capsule_gen))
            .unwrap_or_default();
        Self {
            app,
            etat_courant: Arc::new(RwLock::new("en_veille".into())),
            capsule_cachee_gen,
        }
    }

    fn planifier_masquage_auto(&self, delai_ms: u64) {
        let generation = self.capsule_cachee_gen.fetch_add(1, Ordering::Relaxed) + 1;
        log::debug!("masquage programmé dans {delai_ms} ms (génération {generation})");
        let compteur = self.capsule_cachee_gen.clone();
        let app = self.app.clone();
        std::thread::spawn(move || {
            std::thread::sleep(Duration::from_millis(delai_ms));
            let compteur = compteur.load(Ordering::Relaxed);
            if compteur == generation {
                let conf_attendue = app
                    .try_state::<EtatApp>()
                    .and_then(|st| st.etat_courant.read().ok().map(|s| *s == Etat::Confirmation))
                    .unwrap_or(false);
                if conf_attendue {
                    log::debug!("masquage annulé : confirmation en attente (génération {generation})");
                    return;
                }
                log::debug!("masquage exécuté (génération {generation})");
                raccourci::masquer_capsule(&app);
            } else {
                log::debug!("masquage annulé : état plus récent (génération {generation}, compteur {compteur})");
            }
        });
    }
}

impl Emetteur for EmetteurTauri {
    fn emettre(&self, e: Evenement) {
        if let Evenement::Etat { etat } = e {
            let nom_etat = match etat {
                Etat::Repos => "repos",
                Etat::Ecoute => "ecoute",
                Etat::Transcription => "transcription",
                Etat::Reflexion => "reflexion",
                Etat::Confirmation => "confirmation",
                Etat::Execution => "execution",
                Etat::Pause => "pause",
                Etat::Erreur => "erreur",
            };
            if let Ok(mut g) = self.etat_courant.write() {
                *g = nom_etat.to_string();
            }
            log::debug!("état émis : {nom_etat}");
            crate::tray::definir_icone(&self.app, nom_etat);
            if let Some(st) = self.app.try_state::<EtatApp>() {
                if let Ok(mut eg) = st.etat_courant.write() {
                    *eg = etat;
                }
            }
            match etat {
                Etat::Ecoute | Etat::Transcription | Etat::Reflexion | Etat::Execution | Etat::Erreur => {
                    // Annuler un masquage en attente
                    self.capsule_cachee_gen.fetch_add(1, Ordering::Relaxed);
                    raccourci::positionner_capsule(&self.app);
                    raccourci::afficher_capsule_sans_focus(&self.app);
                    if etat == Etat::Erreur {
                        sounds::play(sounds::SoundKind::Reject);
                        self.planifier_masquage_auto(4000);
                    }
                }
                Etat::Repos | Etat::Pause => {
                    self.planifier_masquage_auto(3500);
                }
                Etat::Confirmation => {}
            }
            let _ = self.app.emit(
                "sillage-evenement",
                &Evenement::Etat { etat },
            );
            return;
        }

        if let Evenement::Dire { .. } = e {
            sounds::play(sounds::SoundKind::Done);
        }
        let _ = self.app.emit("sillage-evenement", &e);
    }
}

/// Sauvegarde le segment audio en WAV PCM 16 kHz mono et conserve les 200 derniers fichiers.
#[allow(dead_code)]
pub fn sauvegarder_audio(racine: &Path, pcm: &[f32]) -> String {
    let dossier = racine.join("sillage/donnees/audio");
    if std::fs::create_dir_all(&dossier).is_err() {
        return String::new();
    }
    let nom = format!(
        "{}.wav",
        chrono::Local::now().format("%Y%m%d_%H%M%S_%3f")
    );
    let chemin = dossier.join(&nom);
    let spec = hound::WavSpec {
        channels: 1,
        sample_rate: 16000,
        bits_per_sample: 16,
        sample_format: hound::SampleFormat::Int,
    };
    let Ok(mut wr) = hound::WavWriter::create(&chemin, spec) else {
        return String::new();
    };
    for &s in pcm {
        let v = (s.clamp(-1.0, 1.0) * 32767.0) as i16;
        if wr.write_sample(v).is_err() {
            return String::new();
        }
    }
    if wr.finalize().is_err() {
        return String::new();
    }
    // Purge au-delà de 200 fichiers
    if let Ok(rd) = std::fs::read_dir(&dossier) {
        let mut wavs: Vec<PathBuf> = rd
            .flatten()
            .map(|e| e.path())
            .filter(|p| p.extension().and_then(|x| x.to_str()) == Some("wav"))
            .collect();
        wavs.sort();
        if wavs.len() > 200 {
            let a_retirer = wavs.len() - 200;
            for vieux in wavs.into_iter().take(a_retirer) {
                let _ = std::fs::remove_file(vieux);
            }
        }
    }
    chemin.to_string_lossy().to_string()
}

#[derive(Debug, Clone, Serialize)]
pub struct EtatModele {
    pub id: String,
    pub nom: String,
    pub role: String,
    pub chemin: String,
    pub present: bool,
    pub taille_mo: f64,
}

#[derive(Debug, Clone, Serialize)]
pub struct SanteGpu {
    pub disponible: bool,
    pub nom: String,
    pub vram_utilisee_mo: u32,
    pub vram_totale_mo: u32,
    pub utilisation_pct: u32,
}

pub fn verifier_modeles(cfg: &Config) -> Vec<EtatModele> {
    let verifier_fichier = |id: &str, nom: &str, role: &str, rel: &str| -> EtatModele {
        let p = cfg.chemin(rel);
        let present = p.is_file();
        let taille_mo = std::fs::metadata(&p)
            .map(|m| (m.len() as f64 / (1024.0 * 1024.0) * 10.0).round() / 10.0)
            .unwrap_or(0.0);
        EtatModele {
            id: id.into(),
            nom: nom.into(),
            role: role.into(),
            chemin: p.to_string_lossy().to_string(),
            present,
            taille_mo,
        }
    };

    let verifier_dossier = |id: &str, nom: &str, role: &str, rel: &str| -> EtatModele {
        let p = cfg.chemin(rel);
        let present = p.is_dir();
        let taille_mo = if present {
            std::fs::read_dir(&p)
                .map(|rd| {
                    rd.flatten()
                        .filter_map(|e| std::fs::metadata(e.path()).ok().map(|m| m.len()))
                        .sum::<u64>() as f64
                        / (1024.0 * 1024.0)
                })
                .unwrap_or(0.0)
        } else {
            0.0
        };
        EtatModele {
            id: id.into(),
            nom: nom.into(),
            role: role.into(),
            chemin: p.to_string_lossy().to_string(),
            present,
            taille_mo: (taille_mo * 10.0).round() / 10.0,
        }
    };

    let minilm_chemin = noyau::semantique::trouver_snapshot_minilm()
        .map(|p| p.to_string_lossy().to_string())
        .unwrap_or_else(|| "Cache Hugging Face MiniLM".into());
    let minilm_present = noyau::semantique::trouver_snapshot_minilm().is_some();

    vec![
        verifier_fichier("parakeet_encoder", "Parakeet v3 (encodeur)", "Reconnaissance vocale principale", &cfg.parakeet_encoder),
        verifier_fichier("parakeet_decoder", "Parakeet v3 (décodeur)", "Reconnaissance vocale principale", &cfg.parakeet_decoder),
        verifier_fichier("parakeet_joiner", "Parakeet v3 (jointeur)", "Reconnaissance vocale principale", &cfg.parakeet_joiner),
        verifier_fichier("parakeet_tokens", "Parakeet v3 (vocabulaire)", "Reconnaissance vocale principale", &cfg.parakeet_tokens),
        verifier_dossier("zipformer", "Témoin zipformer-fr", "Contrôle croisé anti-hallucination et aperçu", &cfg.stt_temoin_dir),
        verifier_fichier("silero_vad", "Silero VAD", "Détection de parole", &cfg.vad_model),
        verifier_fichier("qwen3", "Qwen3-1.7B (Q4_K_M)", "Cerveau de compréhension (llama-server)", &cfg.llama_model),
        EtatModele {
            id: "minilm".into(),
            nom: "MiniLM multilingue".into(),
            role: "Recherche sémantique (apps, pages, écran)".into(),
            chemin: minilm_chemin,
            present: minilm_present,
            taille_mo: 448.0,
        },
    ]
}

/// Dernière sonde GPU et sa date : `nvidia-smi` peut bloquer plusieurs secondes quand la
/// carte est très chargée, on ne le relance donc pas plus d'une fois toutes les 5 s.
static SANTE_GPU: Mutex<Option<(Instant, SanteGpu)>> = Mutex::new(None);

/// Délai au-delà duquel la sonde est abandonnée (le dernier résultat connu est renvoyé).
const DELAI_SONDE_GPU: Duration = Duration::from_secs(3);

pub fn lire_sante_gpu() -> SanteGpu {
    let recente = SANTE_GPU
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner)
        .as_ref()
        .filter(|(date, _)| date.elapsed() < Duration::from_secs(5))
        .map(|(_, sante)| sante.clone());
    if let Some(sante) = recente {
        return sante;
    }
    let sante = sonder_gpu();
    *SANTE_GPU.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = Some((Instant::now(), sante.clone()));
    sante
}

fn sonder_gpu() -> SanteGpu {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    let out = std::process::Command::new("nvidia-smi")
        .args([
            "--query-gpu=name,memory.used,memory.total,utilization.gpu",
            "--format=csv,noheader,nounits",
        ])
        .creation_flags(CREATE_NO_WINDOW)
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::null())
        .spawn()
        .and_then(|mut processus| {
            let debut = Instant::now();
            loop {
                match processus.try_wait() {
                    Ok(Some(_)) => {
                        let mut texte = String::new();
                        use std::io::Read;
                        let _ = processus.stdout.take().map(|mut sortie| sortie.read_to_string(&mut texte));
                        return Ok(texte);
                    }
                    Ok(None) if debut.elapsed() < DELAI_SONDE_GPU => std::thread::sleep(Duration::from_millis(50)),
                    _ => {
                        let _ = processus.kill();
                        let _ = processus.wait();
                        return Err(std::io::Error::new(std::io::ErrorKind::TimedOut, "nvidia-smi trop lent"));
                    }
                }
            }
        });
    if let Ok(txt) = out {
        if let Some(ligne) = txt.lines().next() {
            let parts: Vec<&str> = ligne.split(',').map(|s| s.trim()).collect();
            if parts.len() >= 4 {
                return SanteGpu {
                    disponible: true,
                    nom: parts[0].to_string(),
                    vram_utilisee_mo: parts[1].parse().unwrap_or(0),
                    vram_totale_mo: parts[2].parse().unwrap_or(0),
                    utilisation_pct: parts[3].parse().unwrap_or(0),
                };
            }
        }
    }
    SanteGpu {
        disponible: false,
        nom: "Indisponible".into(),
        vram_utilisee_mo: 0,
        vram_totale_mo: 0,
        utilisation_pct: 0,
    }
}

#[allow(dead_code)]
fn _keep_hashmap(_: HashMap<String, String>) {}
