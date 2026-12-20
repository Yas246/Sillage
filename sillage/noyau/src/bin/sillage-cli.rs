//! Point d'entrée en ligne de commande de Sillage (`sillage-cli`).
//! Permet d'exécuter le pipeline complet (`texte`, `wav`, `ecoute`, `stt-seul`, `ecran`)
//! ainsi que toutes les vérifications de parité contre la référence Python.

use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::Duration;

use clap::{Parser, Subcommand};
use noyau::config::Config;
use noyau::evenements::{Confirmateur, Emetteur, Evenement};
use noyau::orchestrateur::Orchestrateur;
use noyau::parite;

#[derive(Parser, Debug)]
#[command(name = "sillage-cli", about = "Agent vocal local Windows en français (interface CLI)")]
struct Cli {
    /// Émettre chaque événement sur une ligne JSON (stdout).
    #[arg(long, global = true)]
    json: bool,

    /// Accepter automatiquement les confirmations.
    #[arg(long, global = true)]
    yes: bool,

    /// Identifiant de fenêtre cible (HWND décimal).
    #[arg(long, global = true)]
    fenetre: Option<isize>,

    #[command(subcommand)]
    commande: Commandes,
}

#[derive(Subcommand, Debug)]
enum Commandes {
    /// Traiter une ou plusieurs commandes texte.
    Texte {
        #[arg(required = true)]
        commandes: Vec<String>,
    },
    /// Traiter un ou plusieurs fichiers WAV.
    Wav {
        #[arg(required = true)]
        fichiers: Vec<PathBuf>,
    },
    /// Écouter le microphone (mode continu / Entrée).
    Ecoute,
    /// Tester uniquement la reconnaissance vocale au micro.
    SttSeul,
    /// Afficher la vue de la fenêtre au premier plan (ou --fenetre).
    Ecran,
    /// Vérifications de parité contre les fixtures Python.
    Parite {
        #[command(subcommand)]
        suite: SuitesParite,
    },
}

#[derive(Subcommand, Debug)]
enum SuitesParite {
    Fonctions,
    Ancrage,
    Requetes,
    Vues,
    VuesLlm {
        #[arg(long)]
        cas: PathBuf,
        #[arg(long)]
        sortie: PathBuf,
    },
    Stt,
    Semantique,
    Cerveau {
        #[arg(long)]
        cas: PathBuf,
        #[arg(long)]
        sortie: PathBuf,
    },
    Banc {
        #[arg(long)]
        cas: PathBuf,
        #[arg(long)]
        sortie: PathBuf,
    },
}

struct EmetteurCli {
    json: bool,
}

impl Emetteur for EmetteurCli {
    fn emettre(&self, e: Evenement) {
        if self.json {
            if let Ok(ligne) = serde_json::to_string(&e) {
                let mut out = io::stdout().lock();
                let _ = writeln!(out, "{ligne}");
            }
        } else {
            match e {
                Evenement::Dire { texte } => println!("  ◆ {texte}"),
                Evenement::Erreur { message } => eprintln!("  [erreur] {message}"),
                Evenement::Transcription {
                    texte,
                    temoin,
                    accord,
                    duree_s,
                    motif,
                } => {
                    if texte.is_empty() {
                        let apercu: String = if !temoin.is_empty() {
                            temoin.chars().take(70).collect()
                        } else {
                            motif
                        };
                        println!("  [STT {duree_s:.1}s ✗] écarté ({accord:.2}) : « {apercu} »");
                    } else {
                        println!("  [STT {duree_s:.1}s ✓{accord:.2}] « {texte} »");
                    }
                }
                Evenement::Intention { resume } => println!("  → intention : {resume}"),
                Evenement::StatutEtape {
                    index,
                    statut,
                    message,
                } => {
                    if matches!(
                        statut,
                        noyau::evenements::StatutEtape::Verifie | noyau::evenements::StatutEtape::Echec
                    ) && !message.is_empty()
                    {
                        println!("  [{}/{}] → {message}", index + 1, index + 1);
                    }
                }
                _ => {}
            }
        }
    }
}

struct ConfirmateurCli {
    auto_oui: Arc<AtomicBool>,
}

impl Confirmateur for ConfirmateurCli {
    fn confirmer(&self, question: &str, _delai: Duration) -> bool {
        if self.auto_oui.load(Ordering::Relaxed) {
            return true;
        }
        eprint!("  ⚠ confirmation pour « {question} » ? [oui/N] ");
        let _ = io::stderr().flush();
        let mut rep = String::new();
        if io::stdin().read_line(&mut rep).is_err() {
            return false;
        }
        matches!(rep.trim().to_lowercase().as_str(), "oui" | "yes" | "o" | "y")
    }
}

fn console_hwnd_courante() -> isize {
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetConsoleWindow() -> *mut core::ffi::c_void;
    }
    unsafe { noyau::windows::fenetres::isize_from_hwnd(windows::Win32::Foundation::HWND(GetConsoleWindow())) }
}

fn charger_config() -> Result<Config, String> {
    Config::charger_defaut().map_err(|e| e.to_string())
}

fn main() -> ExitCode {
    let cli = Cli::parse();
    let auto_oui = Arc::new(AtomicBool::new(cli.yes));
    let emetteur: Arc<dyn Emetteur> = Arc::new(EmetteurCli { json: cli.json });
    let confirmateur: Arc<dyn Confirmateur> = Arc::new(ConfirmateurCli {
        auto_oui: auto_oui.clone(),
    });

    match cli.commande {
        Commandes::Parite { suite } => {
            let cfg = match charger_config() {
                Ok(c) => c,
                Err(e) => {
                    eprintln!("erreur config : {e}");
                    return ExitCode::from(1);
                }
            };
            match suite {
                SuitesParite::Fonctions => match parite::verifier_fonctions(&cfg) {
                    Ok((ok, total, errs)) => {
                        println!("parite fonctions : {ok}/{total}");
                        for e in &errs {
                            eprintln!("  DIFF : {e}");
                        }
                        if ok == total { ExitCode::SUCCESS } else { ExitCode::from(1) }
                    }
                    Err(e) => {
                        eprintln!("erreur : {e}");
                        ExitCode::from(1)
                    }
                },
                SuitesParite::Stt => match parite::verifier_stt(&cfg) {
                    Ok((ident, acc, moy_s, diffs)) => {
                        println!("parite stt : {ident}/274 identiques ({acc}/274 accord>=0.90) | moyenne {moy_s:.3}s");
                        for d in &diffs {
                            eprintln!("  DIFF : {d}");
                        }
                        if ident * 100 >= 274 * 98 && acc == 274 {
                            ExitCode::SUCCESS
                        } else {
                            ExitCode::from(1)
                        }
                    }
                    Err(e) => {
                        eprintln!("erreur : {e}");
                        ExitCode::from(1)
                    }
                },
                SuitesParite::Ancrage => match parite::verifier_ancrage(&cfg) {
                    Ok((ok, total, errs)) => {
                        println!("parite ancrage : {ok}/{total}");
                        for e in &errs {
                            eprintln!("  DIFF : {e}");
                        }
                        if ok == total { ExitCode::SUCCESS } else { ExitCode::from(1) }
                    }
                    Err(e) => {
                        eprintln!("erreur : {e}");
                        ExitCode::from(1)
                    }
                },
                SuitesParite::Requetes => match parite::verifier_requetes(&cfg) {
                    Ok((ok, total, errs)) => {
                        println!("parite requetes : {ok}/{total}");
                        for e in &errs {
                            eprintln!("  DIFF : {e}");
                        }
                        if ok == total { ExitCode::SUCCESS } else { ExitCode::from(1) }
                    }
                    Err(e) => {
                        eprintln!("erreur : {e}");
                        ExitCode::from(1)
                    }
                },
                SuitesParite::Vues => match parite::verifier_vues(&cfg) {
                    Ok((ok, total, errs)) => {
                        println!("parite vues : {ok}/{total}");
                        for e in &errs {
                            eprintln!("  DIFF : {e}");
                        }
                        if ok == total { ExitCode::SUCCESS } else { ExitCode::from(1) }
                    }
                    Err(e) => {
                        eprintln!("erreur : {e}");
                        ExitCode::from(1)
                    }
                },
                SuitesParite::Semantique => match parite::verifier_semantique(&cfg) {
                    Ok((ok, total, errs)) => {
                        println!("parite semantique : {ok}/{total}");
                        for e in &errs {
                            eprintln!("  DIFF : {e}");
                        }
                        if ok == total { ExitCode::SUCCESS } else { ExitCode::from(1) }
                    }
                    Err(e) => {
                        eprintln!("erreur : {e}");
                        ExitCode::from(1)
                    }
                },
                SuitesParite::Cerveau { cas, sortie } => match parite::jouer_cerveau(&cfg, &cas, &sortie) {
                    Ok(()) => ExitCode::SUCCESS,
                    Err(e) => {
                        eprintln!("erreur : {e}");
                        ExitCode::from(1)
                    }
                },
                SuitesParite::VuesLlm { cas, sortie } => match parite::jouer_vues(&cfg, &cas, &sortie) {
                    Ok(()) => ExitCode::SUCCESS,
                    Err(e) => {
                        eprintln!("erreur : {e}");
                        ExitCode::from(1)
                    }
                },
                SuitesParite::Banc { cas, sortie } => match parite::jouer_banc(&cfg, &cas, &sortie) {
                    Ok(()) => ExitCode::SUCCESS,
                    Err(e) => {
                        eprintln!("erreur : {e}");
                        ExitCode::from(1)
                    }
                },
            }
        }
        Commandes::Texte { commandes } => {
            let cfg = match charger_config() {
                Ok(c) => c,
                Err(e) => {
                    eprintln!("erreur config : {e}");
                    return ExitCode::from(1);
                }
            };
            let mut orch = match Orchestrateur::nouveau(
                cfg,
                false,
                true,
                emetteur,
                confirmateur,
                auto_oui,
                cli.fenetre,
            ) {
                Ok(o) => o,
                Err(e) => {
                    eprintln!("erreur démarrage : {e}");
                    return ExitCode::from(1);
                }
            };
            orch.ctx.console_hwnd = console_hwnd_courante();
            for cmd in commandes {
                if let Err(e) = orch.traiter_texte(&cmd) {
                    eprintln!("erreur : {e}");
                }
            }
            orch.arreter_serveur();
            ExitCode::SUCCESS
        }
        Commandes::Wav { fichiers } => {
            let cfg = match charger_config() {
                Ok(c) => c,
                Err(e) => {
                    eprintln!("erreur config : {e}");
                    return ExitCode::from(1);
                }
            };
            let mut orch = match Orchestrateur::nouveau(
                cfg,
                true,
                true,
                emetteur,
                confirmateur,
                auto_oui,
                cli.fenetre,
            ) {
                Ok(o) => o,
                Err(e) => {
                    eprintln!("erreur démarrage : {e}");
                    return ExitCode::from(1);
                }
            };
            orch.ctx.console_hwnd = console_hwnd_courante();
            for f in fichiers {
                match lire_wav(&f) {
                    Ok(pcm) => {
                        if let Err(e) = orch.traiter_segment(&pcm, false) {
                            eprintln!("erreur wav {} : {e}", f.display());
                        }
                    }
                    Err(e) => {
                        eprintln!("erreur wav {} : {e}", f.display());
                        return ExitCode::from(1);
                    }
                }
            }
            orch.arreter_serveur();
            ExitCode::SUCCESS
        }
        Commandes::Ecran => {
            let cfg = match charger_config() {
                Ok(c) => c,
                Err(e) => {
                    eprintln!("erreur config : {e}");
                    return ExitCode::from(1);
                }
            };
            let hwnd = cli.fenetre.unwrap_or_else(noyau::windows::fenetres::premier_plan_hwnd);
            let obs = noyau::windows::uia::observer(Some(hwnd), 900, 3.0, cfg.max_uia_nodes.max(60), true);
            println!(
                "{}",
                noyau::windows::vue::rendre_vue(
                    &obs,
                    cfg.nav_max_lignes,
                    "",
                    &std::collections::HashSet::new(),
                    &std::collections::HashSet::new(),
                    &[]
                )
            );
            ExitCode::SUCCESS
        }
        Commandes::Ecoute | Commandes::SttSeul => {
            let cfg = match charger_config() {
                Ok(c) => c,
                Err(e) => {
                    eprintln!("erreur config : {e}");
                    return ExitCode::from(1);
                }
            };
            let stt_seul = matches!(cli.commande, Commandes::SttSeul);
            let mut orch = match Orchestrateur::nouveau(
                cfg,
                true,
                !stt_seul,
                emetteur,
                confirmateur,
                auto_oui,
                cli.fenetre,
            ) {
                Ok(o) => o,
                Err(e) => {
                    eprintln!("erreur démarrage : {e}");
                    return ExitCode::from(1);
                }
            };
            let en_ecoute = Arc::new(AtomicBool::new(true));
            let arret = Arc::new(AtomicBool::new(false));
            println!("Écoute en cours… (Ctrl+C pour quitter)");
            if let Err(e) = orch.boucle_micro(stt_seul, en_ecoute, arret) {
                eprintln!("erreur écoute : {e}");
                return ExitCode::from(1);
            }
            orch.arreter_serveur();
            ExitCode::SUCCESS
        }
    }
}

fn lire_wav(path: &Path) -> Result<Vec<f32>, String> {
    let mut reader = hound::WavReader::open(path).map_err(|e| e.to_string())?;
    let spec = reader.spec();
    let mut pcm: Vec<f32> = match spec.sample_format {
        hound::SampleFormat::Float => reader
            .samples::<f32>()
            .map(|s| s.unwrap())
            .collect(),
        hound::SampleFormat::Int => reader
            .samples::<i16>()
            .map(|s| s.unwrap() as f32 / 32768.0)
            .collect(),
    };
    if spec.channels > 1 {
        let ch = spec.channels as usize;
        pcm = pcm
            .chunks(ch)
            .map(|c| c.iter().sum::<f32>() / ch as f32)
            .collect();
    }
    // Rééchantillonnage linéaire simple si sr != 16000 (les bancs sont tous en 16 kHz)
    if spec.sample_rate != 16000 && spec.sample_rate > 0 {
        let ratio = spec.sample_rate as f64 / 16000.0;
        let n_out = ((pcm.len() as f64) / ratio).floor() as usize;
        let mut out = Vec::with_capacity(n_out);
        for i in 0..n_out {
            let pos = i as f64 * ratio;
            let idx = pos.floor() as usize;
            let frac = (pos - idx as f64) as f32;
            let a = pcm.get(idx).copied().unwrap_or(0.0);
            let b = pcm.get(idx + 1).copied().unwrap_or(a);
            out.push(a + (b - a) * frac);
        }
        pcm = out;
    }
    Ok(pcm)
}
