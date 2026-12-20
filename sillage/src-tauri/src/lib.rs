//! Assemblage Tauri 2 de Sillage : fenêtre principale Mica, capsule sans focus,
//! tray, instance unique, raccourci global, orchestrateur et commandes IPC.

mod logging;
mod pont;
mod raccourci;
mod reglages;
mod sounds;
mod tray;

use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, AtomicU32, AtomicU64, Ordering};
use std::sync::{Arc, Mutex, RwLock};
use std::time::{Duration, Instant};

use noyau::audio::micro::{lister_micros as lister_micros_noyau, CaptureMicro};
use noyau::cerveau::serveur::ServeurLlama;
use noyau::config::Config;
use noyau::etat::Etat;
use noyau::evenements::{Confirmateur, Emetteur};
use noyau::orchestrateur::Orchestrateur;
use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, Theme};
use tauri_plugin_autostart::ManagerExt;

use pont::{ConfirmateurTauri, EmetteurTauri, EtatModele, SanteGpu};
use reglages::ReglagesInterface;

pub struct EtatApp {
    pub dossier: PathBuf,
    pub racine_projet: PathBuf,
    pub config: RwLock<Config>,
    pub reglages: RwLock<ReglagesInterface>,
    pub en_pause: AtomicBool,
    pub en_ecoute: Arc<AtomicBool>,
    pub micro_demarre: AtomicBool,
    pub arret_micro: RwLock<Option<Arc<AtomicBool>>>,
    pub capsule_visible: AtomicBool,
    pub etat_courant: RwLock<Etat>,
    pub confirmateur: Arc<ConfirmateurTauri>,
    /// Serveur cérébral partagé par toutes les commandes (voir `serveur_pret`).
    pub serveur: Mutex<Option<ServeurLlama>>,
    /// Processus llama-server lancé par l'application (0 : aucun). Connu dès son lancement,
    /// pour que la fermeture puisse l'arrêter sans attendre le verrou ci-dessus.
    pub pid_serveur: Arc<AtomicU32>,
    /// Tokens du prompt mesurés au préchauffage (affiché par « Préchauffer / Mesurer »).
    pub tokens_prompt: std::sync::atomic::AtomicI64,
    /// Génération commune des masquages de la capsule (voir `EmetteurTauri`).
    pub capsule_gen: Arc<AtomicU64>,
}

/// Garde posée sur chaque orchestrateur : le cerveau est partagé par toute l'application,
/// et la première commande attend la fin de son préchauffage à froid.
fn garde_cerveau(app: &AppHandle) -> Box<dyn Fn() -> Result<(), String> + Send> {
    let app = app.clone();
    Box::new(move || serveur_pret(&app.state::<EtatApp>()).map(|_| ()))
}

/// Le serveur cérébral vit autant que l'application : lancé et préchauffé une fois,
/// réutilisé par toutes les commandes, arrêté à la fermeture.
/// Retour : (secondes de démarrage, tokens du prompt).
fn serveur_pret(state: &EtatApp) -> Result<(f64, i64), String> {
    let mut g = state
        .serveur
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner);
    let cfg = state
        .config
        .read()
        .unwrap_or_else(std::sync::PoisonError::into_inner)
        .clone();
    if g.as_ref().map(|s| s.est_pret()).unwrap_or(false) {
        return Ok((
            0.0,
            state
                .tokens_prompt
                .load(std::sync::atomic::Ordering::Relaxed),
        ));
    }
    let t0 = Instant::now();
    let mut srv = ServeurLlama::depuis_config(&cfg);
    // Le pid est publié dès le lancement du processus : la fermeture le lit sans passer par
    // le verrou, que le préchauffage à froid tient ensuite près d'une minute.
    state.pid_serveur.store(0, Ordering::SeqCst);
    let ancien_pid = g.as_ref().and_then(|s| s.pid()).unwrap_or(0);
    {
        let pid = Arc::clone(&state.pid_serveur);
        srv.apres_lancement = Some(Box::new(move |p| pid.store(p, Ordering::SeqCst)));
    }
    if let Err(e) = srv.demarrer() {
        // échec : l'ancien serveur, s'il est encore dans `g`, reste le nôtre
        state.pid_serveur.store(ancien_pid, Ordering::SeqCst);
        return Err(e);
    }
    let suite = noyau::cerveau::client::ClientCerveau::depuis_config(&cfg)
        .and_then(|mut client| client.prechauffer());
    match suite {
        Ok(tokens) => {
            state
                .tokens_prompt
                .store(tokens, std::sync::atomic::Ordering::Relaxed);
            *g = Some(srv);
            Ok((t0.elapsed().as_secs_f64(), tokens))
        }
        Err(e) => {
            // `srv` est abandonné en fin de fonction et arrêté par son Drop
            state.pid_serveur.store(ancien_pid, Ordering::SeqCst);
            Err(e)
        }
    }
}

fn trouver_racine_projet() -> PathBuf {
    let mut candidats: Vec<PathBuf> = Vec::new();
    if let Ok(p) = std::env::var("SILLAGE_RACINE") {
        candidats.push(PathBuf::from(p));
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            candidats.push(dir.to_path_buf());
            if let Some(p1) = dir.parent() {
                candidats.push(p1.to_path_buf());
                if let Some(p2) = p1.parent() {
                    candidats.push(p2.to_path_buf());
                    if let Some(p3) = p2.parent() {
                        candidats.push(p3.to_path_buf());
                    }
                }
            }
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        candidats.push(cwd.clone());
        if let Some(p) = cwd.parent() {
            candidats.push(p.to_path_buf());
        }
    }
    for c in candidats {
        if c.join("models").is_dir()
            && (c.join("sillage").is_dir() || c.join("src").is_dir())
        {
            return c;
        }
    }
    std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."))
}

fn enregistrer_config(state: &EtatApp, cfg: &Config) -> Result<(), String> {
    let json = serde_json::to_string_pretty(cfg).map_err(|e| e.to_string())?;
    let path = state.racine_projet.join("sillage/config.json");
    if let Some(parent) = path.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    if std::fs::write(&path, &json).is_ok() {
        return Ok(());
    }
    let _ = std::fs::create_dir_all(&state.dossier);
    let repli = state.dossier.join("config.json");
    std::fs::write(&repli, &json).map_err(|e| format!("écriture config.json : {e}"))
}

fn dossier_donnees(app: &AppHandle) -> PathBuf {
    app.path()
        .app_data_dir()
        .unwrap_or_else(|_| PathBuf::from(".").join("sillage-data"))
}

fn appliquer_theme_fenetres(app: &AppHandle, theme: &str) {
    let t = match theme {
        "light" => Some(Theme::Light),
        "dark" => Some(Theme::Dark),
        _ => None,
    };
    for label in ["main", "capsule"] {
        if let Some(w) = app.get_webview_window(label) {
            let _ = w.set_theme(t);
        }
    }
}

#[derive(Debug, Clone, Serialize)]
struct VueReglages {
    interface: ReglagesInterface,
    micro_nom: String,
    vad_threshold: f32,
    vad_release: f32,
    vad_silence_s: f32,
    stt_accord_min: f32,
    llama_ctx: u32,
    llama_port: u16,
    nav_max_lignes: usize,
    anti_echo_s: f32,
    tache_timeout_s: u64,
}

#[derive(Debug, Clone, serde::Deserialize)]
struct MajReglages {
    interface: ReglagesInterface,
    micro_nom: String,
    vad_threshold: f32,
    vad_release: f32,
    vad_silence_s: f32,
    stt_accord_min: f32,
    llama_ctx: u32,
    nav_max_lignes: usize,
    anti_echo_s: f32,
    tache_timeout_s: u64,
}

fn vue_reglages(cfg: &Config, reglages: &ReglagesInterface) -> VueReglages {
    VueReglages {
        // réglages d'interface EFFECTIFS : c'est eux qui sont appliqués (raccourci enregistré,
        // thème des fenêtres, y compris celui demandé pour les revues)
        interface: reglages.clone(),
        micro_nom: cfg.micro_nom.clone(),
        vad_threshold: cfg.vad_threshold,
        vad_release: cfg.vad_release,
        vad_silence_s: cfg.vad_silence_s,
        stt_accord_min: cfg.stt_accord_min,
        llama_ctx: cfg.llama_ctx,
        llama_port: cfg.llama_port,
        nav_max_lignes: cfg.nav_max_lignes,
        anti_echo_s: cfg.anti_echo_s,
        tache_timeout_s: cfg.tache_timeout_s,
    }
}

#[tauri::command]
fn get_settings(state: tauri::State<'_, EtatApp>) -> VueReglages {
    let cfg = state
        .config
        .read()
        .unwrap_or_else(std::sync::PoisonError::into_inner);
    let reglages = state
        .reglages
        .read()
        .unwrap_or_else(std::sync::PoisonError::into_inner);
    vue_reglages(&cfg, &reglages)
}

#[tauri::command(async)]
fn save_settings(
    app: AppHandle,
    state: tauri::State<'_, EtatApp>,
    maj: MajReglages,
) -> Result<(), String> {
    let raccourci_change = {
        let mut cfg = state
            .config
            .write()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        let old_sc = cfg.interface.raccourci.clone();
        cfg.interface.theme = noyau::config::Theme::depuis_str(&maj.interface.theme);
        cfg.interface.accent = maj.interface.accent.clone();
        cfg.interface.raccourci = maj.interface.raccourci.clone();
        cfg.interface.mode_raccourci = if maj.interface.mode_raccourci == "bascule" {
            noyau::config::ModeRaccourci::Bascule
        } else {
            noyau::config::ModeRaccourci::Maintenir
        };
        cfg.interface.demarrage_auto = maj.interface.demarrage_auto;
        cfg.interface.sons_actifs = maj.interface.sons_actifs;
        cfg.interface.volume_sons = maj.interface.volume_sons;
        cfg.interface.delai_confirmation_s = maj.interface.delai_confirmation_s;
        cfg.micro_nom = maj.micro_nom;
        cfg.vad_threshold = maj.vad_threshold;
        cfg.vad_release = maj.vad_release;
        cfg.vad_silence_s = maj.vad_silence_s;
        cfg.stt_accord_min = maj.stt_accord_min;
        cfg.llama_ctx = maj.llama_ctx;
        cfg.nav_max_lignes = maj.nav_max_lignes;
        cfg.anti_echo_s = maj.anti_echo_s;
        cfg.tache_timeout_s = maj.tache_timeout_s;

        enregistrer_config(&state, &cfg)?;

        let mut r = state
            .reglages
            .write()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        *r = maj.interface.clone();
        let _ = reglages::enregistrer(&state.dossier, &r);

        let autostart = app.autolaunch();
        if r.demarrage_auto {
            let _ = autostart.enable();
        } else {
            let _ = autostart.disable();
        }

        sounds::configure(r.sons_actifs, r.volume_sons);
        appliquer_theme_fenetres(
            &app,
            match cfg.interface.theme {
                noyau::config::Theme::Light => "light",
                noyau::config::Theme::Dark => "dark",
                noyau::config::Theme::System => "system",
            },
        );
        let _ = app.emit(
            "theme-changed",
            serde_json::json!({ "theme": r.theme, "accent": r.accent }),
        );
        old_sc != r.raccourci
    };

    if raccourci_change {
        let sc = state
            .reglages
            .read()
            .unwrap()
            .raccourci
            .clone();
        if let Err(e) = raccourci::enregistrer(&app, &sc) {
            log::warn!("changement raccourci : {e}");
        }
    }
    Ok(())
}

#[tauri::command]
fn set_appearance(
    app: AppHandle,
    state: tauri::State<'_, EtatApp>,
    theme: String,
    accent: String,
) -> Result<(), String> {
    {
        let mut r = state
            .reglages
            .write()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        r.theme = theme.clone();
        r.accent = accent.clone();
        reglages::enregistrer(&state.dossier, &r)?;
    }
    {
        let mut cfg = state
            .config
            .write()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        cfg.interface.theme = noyau::config::Theme::depuis_str(&theme);
        cfg.interface.accent = accent.clone();
    }
    appliquer_theme_fenetres(&app, &theme);
    let _ = app.emit(
        "theme-changed",
        serde_json::json!({ "theme": theme, "accent": accent }),
    );
    Ok(())
}

#[tauri::command]
fn set_window_theme(app: AppHandle, theme: String) {
    appliquer_theme_fenetres(&app, &theme);
}

#[derive(Serialize)]
struct StatutMoteurs {
    etat: String,
    en_ecoute: bool,
    en_pause: bool,
    llama_pret: bool,
    /// Un serveur répond, mais son démarrage ou son préchauffage n'est pas terminé.
    prechauffe: bool,
    llama_ms: u32,
    port: u16,
    micro: String,
    gpu: SanteGpu,
    modeles_manquants: usize,
}

#[tauri::command(async)]
fn get_statut_moteurs(state: tauri::State<'_, EtatApp>) -> StatutMoteurs {
    let cfg = state
        .config
        .read()
        .unwrap()
        .clone();
    let t0 = Instant::now();
    let llama_pret = ureq::get(&format!("http://127.0.0.1:{}/health", cfg.llama_port))
        .timeout(Duration::from_millis(600))
        .call()
        .map(|r| r.status() == 200)
        .unwrap_or(false);
    let llama_ms = t0.elapsed().as_millis() as u32;
    // Verrou indisponible = un autre fil démarre ou préchauffe le serveur partagé.
    // Lu sans attendre : cette commande est appelée chaque seconde par l'interface.
    let prechauffe = matches!(
        state.serveur.try_lock(),
        Err(std::sync::TryLockError::WouldBlock)
    );
    let etat = match *state.etat_courant.read().unwrap() {
                Etat::Repos => "repos",
        Etat::Ecoute => "ecoute",
        Etat::Transcription => "transcription",
        Etat::Reflexion => "reflexion",
        Etat::Confirmation => "confirmation",
        Etat::Execution => "execution",
        Etat::Pause => "pause",
        Etat::Erreur => "erreur",
    }
    .to_string();
    let manquants = pont::verifier_modeles(&cfg)
        .into_iter()
        .filter(|m| !m.present)
        .count();
    StatutMoteurs {
        etat,
        en_ecoute: state.en_ecoute.load(Ordering::Relaxed),
        en_pause: state.en_pause.load(Ordering::Relaxed),
        llama_pret,
        prechauffe: llama_pret && prechauffe,
        llama_ms,
        port: cfg.llama_port,
        micro: cfg.micro_nom,
        gpu: pont::lire_sante_gpu(),
        modeles_manquants: manquants,
    }
}

#[tauri::command(async)]
fn lister_micros() -> Vec<String> {
    lister_micros_noyau()
}

#[derive(Serialize)]
struct ResultatTestMicro {
    ok: bool,
    message: String,
    niveau_max: f32,
    rms_moyen: f32,
    chunks: usize,
}

#[tauri::command(async)]
fn tester_micro(nom: String, duree_ms: u64) -> ResultatTestMicro {
    struct EmetteurMuet;
    impl Emetteur for EmetteurMuet {
        fn emettre(&self, _e: noyau::evenements::Evenement) {}
    }
    let max_rms = Arc::new(std::sync::Mutex::new((0.0f32, 0.0f32, 0usize)));
    let acc = max_rms.clone();
    let em: Arc<dyn Emetteur> = Arc::new(EmetteurMuet);
    match CaptureMicro::demarrer(&nom, em, move |ch| {
        let rms = (ch.iter().map(|&x| x * x).sum::<f32>() / ch.len().max(1) as f32).sqrt();
        let mut g = acc.lock().unwrap();
        g.0 = g.0.max(rms);
        g.1 += rms;
        g.2 += 1;
    }) {
        Ok(cap) => {
            std::thread::sleep(Duration::from_millis(duree_ms.clamp(400, 5000)));
            cap.arreter();
            let (mx, sum, n) = *max_rms.lock().unwrap();
            let moy = if n > 0 { sum / n as f32 } else { 0.0 };
            let ok = n > 0 && mx > 0.0005;
            let msg = if n == 0 {
                "Aucun paquet audio reçu du microphone".into()
            } else if mx < 0.001 {
                format!("Signal très faible ({n} blocs, max {:.4}) : vérifie si le micro n'est pas coupé", mx)
            } else {
                format!("Micro opérationnel ({n} blocs reçus, crête {:.1} %)", (mx * 100.0).min(100.0))
            };
            ResultatTestMicro {
                ok,
                message: msg,
                niveau_max: mx,
                rms_moyen: moy,
                chunks: n,
            }
        }
        Err(e) => ResultatTestMicro {
            ok: false,
            message: format!("Micro indisponible : {e}"),
            niveau_max: 0.0,
            rms_moyen: 0.0,
            chunks: 0,
        },
    }
}

pub(crate) fn lancer_traitement_texte(app: AppHandle, texte: String) {
    std::thread::spawn(move || {
        let state = app.state::<EtatApp>();
        let cfg = state
            .config
            .read()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
            .clone();
        let emetteur: Arc<dyn Emetteur> = Arc::new(EmetteurTauri::nouveau(app.clone()));
        let confirmateur: Arc<dyn Confirmateur> = state.confirmateur.clone();
        let auto_oui = Arc::new(AtomicBool::new(false));
        let resultat = Orchestrateur::nouveau(
            cfg,
            false,
            false,
            emetteur,
            confirmateur,
            auto_oui,
            None,
        )
        .and_then(|mut orch| {
            orch.garde_cerveau = Some(garde_cerveau(&app));
            orch.traiter_texte(&texte)
        });
        if let Err(e) = resultat {
            log::error!("commande : {e}");
            let _ = app.emit(
                "sillage-evenement",
                &noyau::evenements::Evenement::Erreur { message: e },
            );
        }
    });
}

#[tauri::command]
fn envoyer_texte_test(app: AppHandle, texte: String) -> Result<(), String> {
    if texte.trim().is_empty() {
        return Err("commande vide".into());
    }
    lancer_traitement_texte(app, texte);
    Ok(())
}

pub(crate) fn demarrer_ecoute_interne(app: &AppHandle) {
    let state = app.state::<EtatApp>();
    if state
        .micro_demarre
        .compare_exchange(false, true, Ordering::SeqCst, Ordering::SeqCst)
        .is_err()
    {
        return;
    }
    let app_clone = app.clone();
    let cfg = state.config.read().unwrap().clone();
    let en_ecoute = state.en_ecoute.clone();
    let arret = Arc::new(AtomicBool::new(false));
    *state.arret_micro.write().unwrap() = Some(arret.clone());
    let emetteur: Arc<dyn Emetteur> = Arc::new(EmetteurTauri::nouveau(app.clone()));
    let confirmateur: Arc<dyn Confirmateur> = state.confirmateur.clone();
    let auto_oui = Arc::new(AtomicBool::new(false));
    std::thread::spawn(move || {
        // La reconnaissance se charge sans attendre le cerveau : le micro s'ouvre dès l'appui,
        // même pendant le préchauffage à froid du serveur ; seule la décision attendra.
        let resultat =
            Orchestrateur::nouveau(cfg, true, false, emetteur, confirmateur, auto_oui, None)
                .map(|mut orch| {
                    orch.garde_cerveau = Some(garde_cerveau(&app_clone));
                    orch
                });
        match resultat {
            Ok(mut orch) => {
                if let Err(e) = orch.boucle_micro(false, en_ecoute, arret) {
                    log::error!("boucle_micro : {e}");
                }
            }
            Err(e) => log::error!("démarrage écoute : {e}"),
        }
        let st = app_clone.state::<EtatApp>();
        st.micro_demarre.store(false, Ordering::SeqCst);
        *st.arret_micro.write().unwrap() = None;
    });
}

#[tauri::command]
fn demarrer_ecoute(app: AppHandle, state: tauri::State<'_, EtatApp>) -> Result<(), String> {
    if state.en_ecoute.swap(true, Ordering::SeqCst) {
        return Ok(());
    }
    demarrer_ecoute_interne(&app);
    Ok(())
}

#[tauri::command]
fn arreter_ecoute(app: AppHandle, state: tauri::State<'_, EtatApp>) {
    state.en_ecoute.store(false, Ordering::SeqCst);
    state.capsule_visible.store(false, Ordering::Relaxed);
    let _ = app.emit("arreter-segment", ());
}

#[tauri::command]
fn repondre_confirmation(
    state: tauri::State<'_, EtatApp>,
    id: u64,
    accepte: bool,
) -> bool {
    state.confirmateur.repondre(id, accepte)
}

#[tauri::command]
fn set_en_pause(app: AppHandle, state: tauri::State<'_, EtatApp>, pause: bool) {
    state.en_pause.store(pause, Ordering::Relaxed);
    if pause {
        state.en_ecoute.store(false, Ordering::SeqCst);
        raccourci::masquer_capsule(&app);
        sounds::play(sounds::SoundKind::Pause);
    } else {
        sounds::play(sounds::SoundKind::Resume);
    }
    let _ = app.emit(
        "sillage-evenement",
        &noyau::evenements::Evenement::Etat {
            etat: if pause { Etat::Pause } else { Etat::Repos },
        },
    );
}

/// La carte annonce sa hauteur : la fenêtre de la capsule l'épouse exactement.
#[tauri::command]
fn ajuster_capsule(app: AppHandle, hauteur: f64) {
    raccourci::ajuster_capsule(&app, hauteur);
}

#[tauri::command]
fn afficher_capsule_test(app: AppHandle, visible: bool) {
    if visible {
        raccourci::positionner_capsule(&app);
        let _ = app.emit(
            "sillage-evenement",
            &noyau::evenements::Evenement::Etat {
                etat: Etat::Ecoute,
            },
        );
        raccourci::afficher_capsule_sans_focus(&app);
    } else {
        raccourci::masquer_capsule(&app);
    }
}

#[tauri::command(async)]
fn historique_lister(
    state: tauri::State<'_, EtatApp>,
    filtre: String,
    limite: usize,
) -> Result<Vec<noyau::historique::EntreeHistorique>, String> {
    noyau::historique::lister(&state.racine_projet, &filtre, limite)
}

#[tauri::command]
fn historique_rejouer(app: AppHandle, state: tauri::State<'_, EtatApp>, id: i64) -> Result<(), String> {
    let liste = noyau::historique::lister(&state.racine_projet, "", 500)?;
    let entree = liste
        .into_iter()
        .find(|e| e.id == id)
        .ok_or_else(|| format!("entrée {id} introuvable"))?;
    lancer_traitement_texte(app, entree.dicte);
    Ok(())
}

#[tauri::command(async)]
fn historique_ajouter_banc(
    state: tauri::State<'_, EtatApp>,
    id: i64,
    categorie: String,
    attendu: String,
) -> Result<String, String> {
    let p = noyau::historique::ajouter_au_banc(&state.racine_projet, id, &categorie, &attendu)?;
    Ok(p.to_string_lossy().to_string())
}

#[tauri::command(async)]
fn historique_vider(state: tauri::State<'_, EtatApp>) -> Result<(), String> {
    noyau::historique::vider(&state.racine_projet)
}

#[tauri::command(async)]
fn verifier_modeles_cmd(state: tauri::State<'_, EtatApp>) -> Vec<EtatModele> {
    let cfg = state.config.read().unwrap().clone();
    pont::verifier_modeles(&cfg)
}

#[tauri::command]
fn lister_modeles_gguf(state: tauri::State<'_, EtatApp>) -> Vec<String> {
    let dir = state.racine_projet.join("models");
    let mut out = Vec::new();
    if let Ok(rd) = std::fs::read_dir(dir) {
        for e in rd.flatten() {
            let p = e.path();
            if p.extension()
                .and_then(|x| x.to_str())
                .map(|x| x.eq_ignore_ascii_case("gguf"))
                .unwrap_or(false)
            {
                if let Some(n) = p.file_name().and_then(|x| x.to_str()) {
                    out.push(format!("models\\{n}"));
                }
            }
        }
    }
    out.sort();
    out
}

#[tauri::command(async)]
fn choisir_modele_gguf(state: tauri::State<'_, EtatApp>, chemin_relatif: String) -> Result<(), String> {
    let mut cfg = state.config.write().unwrap();
    cfg.llama_model = chemin_relatif;
    enregistrer_config(&state, &cfg)
}

#[tauri::command(async)]
fn redemarrer_serveur(state: tauri::State<'_, EtatApp>) -> Result<String, String> {
    // Modèle ou contexte changé : le serveur de l'application repart à zéro
    {
        let mut g = state
            .serveur
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        if let Some(mut ancien) = g.take() {
            ancien.arreter();
        }
        state.pid_serveur.store(0, Ordering::SeqCst);
    }
    let (_secondes, tokens) = serveur_pret(&state)?;
    let port = state
        .config
        .read()
        .unwrap_or_else(std::sync::PoisonError::into_inner)
        .llama_port;
    Ok(format!(
        "Serveur prêt (port {port}) en {_secondes:.1} s · prompt {tokens} tokens"
    ))
}

#[tauri::command(async)]
fn lancer_parite_interne(state: tauri::State<'_, EtatApp>, suite: String) -> Result<String, String> {
    let cfg = state.config.read().unwrap().clone();
    match suite.as_str() {
        "fonctions" => {
            let (ok, tot, _) = noyau::parite::verifier_fonctions(&cfg)?;
            Ok(format!("parite fonctions : {ok}/{tot}"))
        }
        "ancrage" => {
            let (ok, tot, _) = noyau::parite::verifier_ancrage(&cfg)?;
            Ok(format!("parite ancrage : {ok}/{tot}"))
        }
        "requetes" => {
            let (ok, tot, _) = noyau::parite::verifier_requetes(&cfg)?;
            Ok(format!("parite requetes : {ok}/{tot}"))
        }
        "vues" => {
            let (ok, tot, _) = noyau::parite::verifier_vues(&cfg)?;
            Ok(format!("parite vues : {ok}/{tot}"))
        }
        "semantique" => {
            let (ok, tot, _) = noyau::parite::verifier_semantique(&cfg)?;
            Ok(format!("parite semantique : {ok}/{tot}"))
        }
        autre => Err(format!("suite de parité inconnue : {autre}")),
    }
}

#[derive(Serialize)]
struct ContexteVisible {
    fenetre: String,
    processus: String,
    contexte: String,
}

#[tauri::command(async)]
fn lire_contexte_actif(state: tauri::State<'_, EtatApp>) -> ContexteVisible {
    let cfg = state.config.read().unwrap().clone();
    let hwnd = noyau::windows::fenetres::premier_plan_hwnd();
    let proc = noyau::windows::fenetres::nom_processus(hwnd);
    let titre = noyau::windows::fenetres::titre_fenetre(hwnd);
    let mut sess = noyau::session::Session::nouvelle();
    let ctx = sess.contexte(&cfg, hwnd);
    ContexteVisible {
        fenetre: titre,
        processus: proc,
        contexte: ctx,
    }
}

#[tauri::command(async)]
fn lire_journal(state: tauri::State<'_, EtatApp>, lignes: usize) -> Vec<String> {
    let p = state.dossier.join("sillage.log");
    let Ok(txt) = std::fs::read_to_string(p) else {
        return Vec::new();
    };
    let toutes: Vec<&str> = txt.lines().collect();
    let debut = toutes.len().saturating_sub(lignes.clamp(10, 500));
    toutes[debut..].iter().map(|s| s.to_string()).collect()
}

#[tauri::command]
fn ouvrir_dossier_logs(app: AppHandle, state: tauri::State<'_, EtatApp>) {
    let _ = &app;
    let _ = std::process::Command::new("explorer.exe")
        .arg(state.dossier.to_string_lossy().to_string())
        .spawn();
}

#[tauri::command]
fn tester_son() {
    sounds::play(sounds::SoundKind::Done);
}

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_autostart::init(
            tauri_plugin_autostart::MacosLauncher::LaunchAgent,
            None,
        ))
        .plugin(tauri_plugin_single_instance::init(|app, argv, _cwd| {
            // Un second lancement parle à l'instance déjà ouverte :
            //   --texte « … »  la commande part dans le cerveau (comme le formulaire Accueil)
            //   --page nom     ouvre une page de la fenêtre principale (revues et captures)
            //   --quitter      ferme proprement l'application
            log::debug!("second lancement reçu : {argv:?}");
            let apres = |marque: &str| {
                argv.iter()
                    .position(|a| a == marque)
                    .and_then(|i| argv.get(i + 1))
                    .cloned()
            };
            if let Some(texte) = apres("--texte") {
                lancer_traitement_texte(app.clone(), texte);
                return;
            }
            if argv.iter().any(|a| a == "--quitter") {
                log::info!("fermeture demandée");
                app.exit(0);
                return;
            }
            if let Some(w) = app.get_webview_window("main") {
                let _ = w.show();
                if let Some(page) = apres("--page") {
                    let _ = app.emit("ouvrir-page", page);
                } else {
                    let _ = w.set_focus();
                }
            }
        }))
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(|app, shortcut, event| {
                    raccourci::gerer_evenement(app, shortcut, event);
                })
                .build(),
        )
        .setup(|app| {
            let dossier = dossier_donnees(app.handle());
            logging::init(&dossier.join("sillage.log"), log::LevelFilter::Info);
            let racine = trouver_racine_projet();
            let cfg_path = if racine.join("sillage/config.json").is_file() {
                racine.join("sillage/config.json")
            } else {
                dossier.join("config.json")
            };
            let mut cfg = Config::charger(&cfg_path)
                .or_else(|_| Config::charger_defaut())
                .unwrap_or_else(|e| {
                    log::warn!("config.json repli défaut : {e}");
                    serde_json::from_str::<Config>("{}").expect("config par défaut")
                });
            cfg.racine = racine.clone();
            let mut reg = reglages::charger(&dossier);
            // Revues et captures : un thème demandé par l'environnement s'applique
            // le temps de la session, sans jamais être mémorisé.
            if let Ok(aperu) = std::env::var("SILLAGE_THEME") {
                if matches!(aperu.as_str(), "light" | "dark") {
                    reg.theme = aperu;
                }
            }
            sounds::configure(reg.sons_actifs, reg.volume_sons);
            let sc = reg.raccourci.clone();
            let theme = reg.theme.clone();
            let confirmateur = Arc::new(ConfirmateurTauri::nouveau(
                app.handle().clone(),
                reg.delai_confirmation_s,
            ));
            app.manage(EtatApp {
                dossier,
                racine_projet: racine,
                config: RwLock::new(cfg),
                reglages: RwLock::new(reg),
                en_pause: AtomicBool::new(false),
                en_ecoute: Arc::new(AtomicBool::new(false)),
                micro_demarre: AtomicBool::new(false),
                arret_micro: RwLock::new(None),
                capsule_visible: AtomicBool::new(false),
                etat_courant: RwLock::new(Etat::Repos),
                confirmateur,
                serveur: Mutex::new(None),
                pid_serveur: Arc::new(AtomicU32::new(0)),
                tokens_prompt: std::sync::atomic::AtomicI64::new(0),
                capsule_gen: Arc::new(AtomicU64::new(0)),
            });
            appliquer_theme_fenetres(app.handle(), &theme);
            tray::installer(app.handle())?;
            if let Err(e) = raccourci::enregistrer(app.handle(), &sc) {
                log::warn!("raccourci global : {e}");
            }
            // Moteurs chargés dès le lancement, chacun dans son fil : la reconnaissance
            // (micro fermé, ouvert à l'appui sur le raccourci) et le cerveau, dont le
            // démarrage puis le préchauffage à froid dure environ une minute sur cette carte.
            {
                let handle = app.handle().clone();
                std::thread::spawn(move || demarrer_ecoute_interne(&handle));
            }
            {
                let handle = app.handle().clone();
                std::thread::spawn(move || {
                    let t0 = Instant::now();
                    match serveur_pret(&handle.state::<EtatApp>()) {
                        Ok((secondes, tokens)) => {
                            log::info!("cerveau prêt : {secondes:.1} s, prompt {tokens} tokens");
                        }
                        Err(e) => log::error!("cerveau indisponible au lancement ({:.1} s) : {e}", t0.elapsed().as_secs_f64()),
                    }
                });
            }
            Ok(())
        })
        .on_window_event(|window, event| {
            if window.label() == "main" {
                if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                    api.prevent_close();
                    let _ = window.hide();
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            get_settings,
            save_settings,
            set_appearance,
            set_window_theme,
            get_statut_moteurs,
            lister_micros,
            tester_micro,
            envoyer_texte_test,
            demarrer_ecoute,
            arreter_ecoute,
            repondre_confirmation,
            set_en_pause,
            afficher_capsule_test,
            ajuster_capsule,
            historique_lister,
            historique_rejouer,
            historique_ajouter_banc,
            historique_vider,
            verifier_modeles_cmd,
            lister_modeles_gguf,
            choisir_modele_gguf,
            redemarrer_serveur,
            lancer_parite_interne,
            lire_contexte_actif,
            lire_journal,
            ouvrir_dossier_logs,
            tester_son,
        ])
        .build(tauri::generate_context!())
        .expect("erreur au lancement de Sillage")
        .run(|handle, event| {
            // Fermeture : le serveur cérébral lancé par l'application s'arrête avec elle.
            // Par pid et sans attendre : le verrou du serveur peut être tenu encore une
            // minute par le préchauffage à froid, et llama-server meurt seul en une fraction
            // de seconde. Un serveur lancé par un autre programme n'est jamais touché.
            if let tauri::RunEvent::Exit = event {
                log::info!("fermeture en cours");
                if let Some(state) = handle.try_state::<EtatApp>() {
                    let pid = state.pid_serveur.swap(0, Ordering::SeqCst);
                    if pid != 0 {
                        if noyau::cerveau::serveur::tuer_pid(pid) {
                            log::info!("fermeture : serveur cérébral {pid} arrêté");
                        } else {
                            log::info!("fermeture : serveur cérébral {pid} déjà arrêté");
                        }
                    }
                }
            }
        });
}
