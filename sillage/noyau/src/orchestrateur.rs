//! Orchestrateur complet de Sillage : relie écoute (micro/VAD/STT), cerveau,
//! ancrage, réflexion, exécution Windows, navigation UIA, session et événements.
//! Aucune dépendance Tauri : utilisable aussi bien par `sillage-cli` que par l'UI Tauri.

use std::path::Path;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};

use fancy_regex::Regex;
use serde_json::{json, Value};

use crate::audio::micro::{lister_micros, CaptureMicro};
use crate::audio::segmenteur::Segmenter;
use crate::audio::vad::SileroVad;
use crate::cerveau::ancrage::plan::but_destructeur;
use crate::cerveau::ancrage::reglages::REFUS_TEXTE;
use crate::cerveau::client::ClientCerveau;
use crate::cerveau::navigation::boucle_navigation;
use crate::cerveau::reflexion::reflechir;
use crate::cerveau::serveur::ServeurLlama;
use crate::config::Config;
use crate::ecoute::langue::transcript_anglais;
use crate::ecoute::moteur::{FluxTemoin, MoteurStt};
use crate::etat::Etat;
use crate::evenements::{Confirmateur, Emetteur, EtapeVue, Evenement, StatutEtape};
use crate::session::Session;
use crate::texte::{assez_alphanum, mots, sans_accents};
use crate::windows::apps::{app_installee_racine, cible_navigation, executer_etape};
use crate::windows::catalogue::rafraichir_catalogue_si_vieux;
use crate::windows::premier_plan::ContexteWindows;
use crate::windows::uia::{observer, Observation};
use crate::windows::vue::{rendre_vue, sensibilise};

/// Résumé lisible en français d'une étape JSON (`action`, `args`).
pub fn resumer_etape(action: &str, args: &Value) -> String {
    let s = |k: &str| args.get(k).and_then(|v| v.as_str()).unwrap_or("");
    match action {
        "open_app" => format!("Ouvrir {}", s("name")),
        "focus_app" => format!("Aller sur {}", s("name")),
        "window" => {
            let op = match s("op") {
                "maximize" => "Agrandir",
                "minimize" => "Réduire",
                "restore" => "Restaurer",
                "close" => "Fermer",
                other => other,
            };
            let app = s("app");
            if app.is_empty() {
                format!("{op} la fenêtre")
            } else {
                format!("{op} {app}")
            }
        }
        "show_desktop" => "Afficher le bureau".into(),
        "open_url" => format!("Ouvrir {}", s("url")),
        "media" => {
            let op = match s("op") {
                "play" | "pause" | "toggle" => "Lecture / pause",
                "next" => "Piste suivante",
                "prev" => "Piste précédente",
                "volume_up" => "Monter le volume",
                "volume_down" => "Baisser le volume",
                "sound_off" => "Couper le son",
                "sound_on" => "Rétablir le son",
                "search" => "Rechercher dans le lecteur",
                other => other,
            };
            if !s("query").is_empty() {
                format!("{op} : {}", s("query"))
            } else {
                op.to_string()
            }
        }
        "system" => {
            let reg = match s("setting") {
                "brightness" => "Luminosité",
                "dark_mode" => "Mode sombre",
                "wifi" => "Wi-Fi",
                "bluetooth" => "Bluetooth",
                "airplane_mode" => "Mode avion",
                other => other,
            };
            match s("op") {
                "set" => format!("{reg} → {} %", args.get("value").and_then(|v| v.as_f64()).unwrap_or(0.0).round() as i32),
                "up" => format!("Augmenter {reg}"),
                "down" => format!("Baisser {reg}"),
                "on" => format!("Activer {reg}"),
                "off" => format!("Désactiver {reg}"),
                "toggle" => format!("Basculer {reg}"),
                other => format!("{reg} ({other})"),
            }
        }
        "type_text" => {
            let txt: String = s("text").chars().take(40).collect();
            if args.get("enter").and_then(|v| v.as_bool()).unwrap_or(false) {
                format!("Taper « {txt} » + Entrée")
            } else {
                format!("Taper « {txt} »")
            }
        }
        "press_keys" => format!("Touches {}", s("keys")),
        "navigate" => {
            let but: String = s("goal").chars().take(50).collect();
            format!("Naviguer : {but}")
        }
        "uninstall" => format!("Désinstaller {}", s("app")),
        "stop" => "Arrêter Sillage".into(),
        other => other.to_string(),
    }
}

fn meme_etape(a: &Value, b: &Value) -> bool {
    a.get("action") == b.get("action") && a.get("args") == b.get("args")
}

pub struct Orchestrateur {
    pub cfg: Config,
    pub ctx: ContexteWindows,
    pub session: Session,
    pub client: ClientCerveau,
    stt: Option<MoteurStt>,
    serveur: Option<ServeurLlama>,
    /// Attend que le cerveau puisse répondre ; posé par l'application de bureau, dont le
    /// serveur partagé se préchauffe près d'une minute à froid pendant que le micro écoute déjà.
    pub garde_cerveau: Option<Box<dyn Fn() -> Result<(), String> + Send>>,
    emetteur: Arc<dyn Emetteur>,
    confirmateur: Arc<dyn Confirmateur>,
    auto_oui: Arc<AtomicBool>,
    fenetre_forcee: Option<isize>,
    pub stt_only: bool,
    pub dernier_stt_s: f32,
    pub dernier_cerveau_s: f32,
}

impl Orchestrateur {
    pub fn nouveau(
        cfg: Config,
        avec_stt: bool,
        demarrer_serveur: bool,
        emetteur: Arc<dyn Emetteur>,
        confirmateur: Arc<dyn Confirmateur>,
        auto_oui: Arc<AtomicBool>,
        fenetre_forcee: Option<isize>,
    ) -> Result<Self, String> {
        let mut ctx = ContexteWindows::nouveau();
        if let Some(h) = fenetre_forcee {
            if h != 0 {
                ctx.cible_clavier = h;
                ctx.derniere_autre = h;
                ctx.mode_test = false;
            }
        }
        let serveur = if demarrer_serveur {
            let mut srv = ServeurLlama::depuis_config(&cfg);
            srv.demarrer()?;
            Some(srv)
        } else {
            None
        };
        let mut client = ClientCerveau::depuis_config(&cfg)?;
        if demarrer_serveur {
            let _ = client.prechauffer();
        }
        let stt = if avec_stt {
            let m = MoteurStt::depuis_config(&cfg)?;
            m.prechauffer();
            Some(m)
        } else {
            None
        };
        Ok(Self {
            cfg,
            ctx,
            session: Session::nouvelle(),
            client,
            stt,
            serveur,
            garde_cerveau: None,
            emetteur,
            confirmateur,
            auto_oui,
            fenetre_forcee,
            stt_only: false,
            dernier_stt_s: 0.0,
            dernier_cerveau_s: 0.0,
        })
    }

    pub fn prechauffer_fond(&self) {
        let racine = self.cfg.racine.clone();
        std::thread::spawn(move || {
            let _ = crate::semantique::MINILM_GLOBAL.prechauffer();
            rafraichir_catalogue_si_vieux(&racine, 24.0);
        });
    }

    pub fn arreter_serveur(&mut self) {
        if let Some(ref mut s) = self.serveur {
            s.arreter();
        }
    }

    /// Avant chaque appel au cerveau : sans garde (CLI, un serveur par commande) on continue.
    fn attendre_cerveau(&mut self) -> Result<(), String> {
        match self.garde_cerveau.as_ref() {
            Some(garde) => garde(),
            None => Ok(()),
        }
    }

    fn fenetre_active_utilisateur(&mut self) -> isize {
        if let Some(h) = self.fenetre_forcee {
            if h != 0 {
                self.ctx.cible_clavier = h;
                self.ctx.derniere_autre = h;
                return h;
            }
        }
        self.ctx.fenetre_utilisateur()
    }

    /// Traite une transcription fiable : cerveau -> ancrage -> plan -> exécution -> événements.
    /// Retourne `Ok(true)` si l'utilisateur a demandé d'arrêter la session (`stop`).
    pub fn traiter_texte(&mut self, dicte: &str) -> Result<bool, String> {
        let hwnd_user = self.fenetre_active_utilisateur();
        let contexte = self.session.contexte(&self.cfg, hwnd_user);
        let attente = self.session.attente_en_cours();
        let racine = self.cfg.racine.clone();

        self.emetteur.emettre(Evenement::Etat {
            etat: Etat::Reflexion,
        });

        let noms_cat = crate::parite::lire_noms_catalogue(&self.cfg);
        let chercheur = |s: &str| app_installee_racine(&racine, s).or_else(|| crate::parite::app_installee_depuis(&noms_cat, s));

        self.dernier_cerveau_s = 0.0;
        self.attendre_cerveau()?;
        let (decision_opt, motif) = reflechir(
            &mut self.client,
            dicte,
            &contexte,
            attente,
            None,
            &chercheur,
            |m| log::info!("{m}"),
        );
        self.dernier_cerveau_s = self.client.duree_s;

        if motif == "cerveau injoignable" {
            self.emetteur.emettre(Evenement::Erreur {
                message: "cerveau injoignable".into(),
            });
            self.emetteur.emettre(Evenement::Etat {
                etat: Etat::Erreur,
            });
            return Ok(false);
        }

        let Some(decision) = decision_opt else {
            if motif.is_empty() {
                self.emetteur.emettre(Evenement::Dire {
                    texte: "(réponse du cerveau illisible : je ne fais rien)".into(),
                });
            } else {
                log::info!("REFUSÉ : {motif} | dicté=« {dicte} »");
            }
            self.emetteur.emettre(Evenement::Etat {
                etat: Etat::Repos,
            });
            return Ok(false);
        };

        let ready = decision
            .get("ready")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);

        if !ready {
            let action = decision.get("action").and_then(|v| v.as_str()).unwrap_or("");
            let say = decision.get("say").and_then(|v| v.as_str()).unwrap_or("");
            if action == "ask" {
                self.session
                    .poser_question(dicte, say, motif == REFUS_TEXTE);
                if !say.is_empty() {
                    self.emetteur.emettre(Evenement::Dire {
                        texte: say.to_string(),
                    });
                }
            } else {
                self.session.effacer_question();
            }
            self.emetteur.emettre(Evenement::Etat {
                etat: Etat::Repos,
            });
            return Ok(false);
        }

        // Anti-écho sur la dictée
        if self.session.est_echo(dicte, self.cfg.anti_echo_s) {
            self.emetteur.emettre(Evenement::Dire {
                texte: "anti-répétition : même dictée ignorée".into(),
            });
            self.emetteur.emettre(Evenement::Etat {
                etat: Etat::Repos,
            });
            return Ok(false);
        }
        self.session.effacer_question();

        // Question à poser après les étapes gardées (ex. cible destructive absente)
        let mut a_poser = decision
            .get("question")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_string();
        if a_poser.is_empty() && but_destructeur(&sans_accents(dicte)) && self.session.tache.is_none()
        {
            let noms_gen = crate::windows::vue::generiques();
            let mots_d = mots(dicte);
            let nommee = mots_d
                .iter()
                .filter(|w| w.chars().count() >= 3 && !noms_gen.contains(w.as_str()))
                .any(|w| chercheur(w).is_some())
                || dicte.to_lowercase().contains("-le")
                || dicte.to_lowercase().contains("-la")
                || dicte.to_lowercase().contains("-les")
                || dicte.to_lowercase().contains("-l'");
            if !nommee {
                a_poser = "Quelle application veux-tu désinstaller ?".to_string();
            }
        }

        let say = decision
            .get("say")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_string();
        if !say.is_empty() {
            self.emetteur.emettre(Evenement::Dire {
                texte: say.clone(),
            });
        }

        let action_princ = decision
            .get("action")
            .and_then(|v| v.as_str())
            .unwrap_or("stop")
            .to_string();
        let args_princ = decision
            .get("args")
            .cloned()
            .unwrap_or_else(|| json!({}));

        if action_princ == "stop" {
            if !self.auto_oui.load(Ordering::Relaxed)
                && !self
                    .confirmateur
                    .confirmer("arrêter Sillage ?", Duration::from_secs(15))
            {
                self.emetteur.emettre(Evenement::Etat {
                    etat: Etat::Repos,
                });
                return Ok(false);
            }
            self.emetteur.emettre(Evenement::Etat {
                etat: Etat::Repos,
            });
            return Ok(true);
        }

        let mut etapes_brutes: Vec<Value> = vec![json!({"action": action_princ, "args": args_princ})];
        if let Some(plan) = decision.get("plan").and_then(|v| v.as_array()) {
            etapes_brutes.extend(plan.iter().take(4).cloned());
        }
        let mut propres: Vec<Value> = Vec::new();
        for e in etapes_brutes {
            if propres.last().map(|p| meme_etape(p, &e)).unwrap_or(false) {
                continue;
            }
            propres.push(e);
        }

        let vues_plan: Vec<EtapeVue> = propres
            .iter()
            .map(|e| {
                let act = e.get("action").and_then(|v| v.as_str()).unwrap_or("");
                let args = e.get("args").unwrap_or(&Value::Null);
                EtapeVue {
                    action: act.to_string(),
                    resume: resumer_etape(act, args),
                    statut: StatutEtape::EnAttente,
                }
            })
            .collect();
        if let Some(prem) = vues_plan.first() {
            self.emetteur.emettre(Evenement::Intention {
                resume: prem.resume.clone(),
            });
        }
        self.emetteur.emettre(Evenement::Plan {
            etapes: vues_plan,
        });

        // Confirmation si commande sensible (sauf --yes)
        if sensibilise(dicte)
            && !self.auto_oui.load(Ordering::Relaxed)
            && !self
                .confirmateur
                .confirmer(&format!("confirmer : {dicte} ?"), Duration::from_secs(20))
        {
            self.emetteur.emettre(Evenement::Dire {
                texte: "annulé".into(),
            });
            self.emetteur.emettre(Evenement::Etat {
                etat: Etat::Repos,
            });
            return Ok(false);
        }

        self.emetteur.emettre(Evenement::Etat {
            etat: Etat::Execution,
        });
        let t_act = Instant::now();
        let mut fait: Vec<String> = Vec::new();
        let mut attend: Option<String> = decision
            .get("wait")
            .and_then(|v| v.as_str())
            .filter(|s| !s.is_empty())
            .map(|s| s.to_string());

        for (i, etape) in propres.iter().enumerate() {
            self.emetteur.emettre(Evenement::StatutEtape {
                index: i,
                statut: StatutEtape::EnCours,
                message: String::new(),
            });
            let r = self.executer_une_etape(etape, dicte);
            let ok = r.get("ok").and_then(|v| v.as_bool()).unwrap_or(false);
            let msg = r
                .get("message")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string();
            fait.push(msg.clone());
            self.emetteur.emettre(Evenement::StatutEtape {
                index: i,
                statut: if ok {
                    StatutEtape::Verifie
                } else {
                    StatutEtape::Echec
                },
                message: msg.clone(),
            });
            if let Some(w) = r.get("wait").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
                attend = Some(w.to_string());
            }
            if !ok {
                let act = etape.get("action").and_then(|v| v.as_str()).unwrap_or("");
                let secours = r.get("secours").and_then(|v| v.as_bool()).unwrap_or(false);
                if act == "uninstall" && secours {
                    let app = etape
                        .get("args")
                        .and_then(|a| a.get("app"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("");
                    let s1 = json!({"action": "open_app", "args": {"name": "paramètres"}});
                    let s2 = json!({"action": "navigate", "args": {"goal": format!("désinstaller {app}"), "app": "paramètres"}});
                    let mut ok_sec = true;
                    for s in [s1, s2] {
                        let r2 = self.executer_une_etape(&s, dicte);
                        let m2 = r2.get("message").and_then(|v| v.as_str()).unwrap_or("").to_string();
                        fait.push(m2);
                        if !r2.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
                            ok_sec = false;
                            break;
                        }
                    }
                    if ok_sec {
                        continue;
                    }
                }
                break;
            }
            std::thread::sleep(Duration::from_millis(300));
        }
        let action_s = t_act.elapsed().as_secs_f32();

        if let Some(nf) = decision.get("non_fait").and_then(|v| v.as_array()) {
            for m in nf {
                if let Some(txt) = m.as_str() {
                    self.emetteur.emettre(Evenement::Dire {
                        texte: format!("non fait : {txt}"),
                    });
                }
            }
        }

        if let Some(w) = attend {
            self.session.definir_tache(dicte, fait.clone(), &w);
        } else {
            self.session.effacer_tache();
            if !a_poser.is_empty() {
                self.session.poser_question(dicte, &a_poser, false);
                self.emetteur.emettre(Evenement::Dire { texte: a_poser });
            }
        }

        self.emetteur.emettre(Evenement::Mesures {
            stt_s: self.dernier_stt_s,
            decision_s: self.dernier_cerveau_s,
            action_s,
        });
        let _ = crate::historique::enregistrer(
            &self.cfg.racine,
            &crate::historique::NouvelleEntree {
                dicte: dicte.to_string(),
                temoin: String::new(),
                accord: if self.dernier_stt_s > 0.0 { 1.0 } else { 0.0 },
                duree_stt_s: self.dernier_stt_s,
                duree_cerveau_s: self.dernier_cerveau_s,
                duree_action_s: action_s,
                intention: propres
                    .first()
                    .map(|e| {
                        resumer_etape(
                            e.get("action").and_then(|v| v.as_str()).unwrap_or(""),
                            e.get("args").unwrap_or(&Value::Null),
                        )
                    })
                    .unwrap_or_default(),
                etapes_json: serde_json::to_string(&propres).unwrap_or_else(|_| "[]".into()),
                statut: if fait.iter().any(|m| m.contains("échec") || m.contains("impossible")) {
                    "echec".into()
                } else {
                    "verifie".into()
                },
                message: fait.join(" ; "),
                chemin_wav: String::new(),
            },
        );
        self.emetteur.emettre(Evenement::Etat {
            etat: Etat::Repos,
        });
        Ok(false)
    }

    fn executer_une_etape(&mut self, etape: &Value, dicte: &str) -> Value {
        let act = etape.get("action").and_then(|v| v.as_str()).unwrap_or("");
        let args = etape.get("args").cloned().unwrap_or_else(|| json!({}));
        if let Err(err) = crate::session::Etape::depuis_json(act, &args) {
            return json!({"ok": false, "message": err});
        }
        if act == "navigate" {
            let but = args.get("goal").and_then(|v| v.as_str()).unwrap_or("").trim();
            if but.is_empty() {
                return json!({"ok": false, "message": "objectif de navigation vide"});
            }
            let app = args.get("app").and_then(|v| v.as_str()).unwrap_or("");
            let racine = self.cfg.racine.clone();
            if let Err(e) = self.attendre_cerveau() {
                return json!({"ok": false, "message": e});
            }
            match cible_navigation(&mut self.ctx, &racine, app) {
                Err(e) => json!({"ok": false, "message": e}),
                Ok(hwnd) => boucle_navigation(
                    &mut self.client,
                    &mut self.ctx,
                    but,
                    hwnd,
                    app,
                    6,
                    45.0,
                    self.confirmateur.as_ref(),
                    |m| {
                        log::info!("{m}");
                        if std::env::var("SILLAGE_DEBUG").is_ok() {
                            eprintln!("[nav] {m}");
                        }
                    },
                ),
            }
        } else {
            executer_etape(
                &mut self.ctx,
                &self.cfg.racine,
                etape,
                dicte,
                self.confirmateur.as_ref(),
            )
        }
    }

    /// Transcrit un segment PCM 16 kHz mono (contrôle croisé), émet `Transcription`,
    /// filtre bruit/anglais, puis appelle `traiter_texte` (sauf `stt_only`).
    pub fn traiter_segment(&mut self, pcm: &[f32], stt_seul: bool) -> Result<Option<String>, String> {
        self.emetteur.emettre(Evenement::Etat {
            etat: Etat::Transcription,
        });
        let Some(ref stt) = self.stt else {
            return Err("moteur STT non initialisé".into());
        };
        let res = stt.transcrire(pcm);
        self.dernier_stt_s = res.duree_s;
        let entendu = if !res.texte.is_empty() {
            res.texte.clone()
        } else if !res.temoin.is_empty() {
            res.temoin.clone()
        } else {
            res.parakeet.clone()
        };
        self.emetteur.emettre(Evenement::Transcription {
            texte: res.texte.clone(),
            temoin: res.temoin.clone(),
            accord: res.accord,
            motif: res.motif.clone(),
            duree_s: res.duree_s,
        });
        if res.texte.is_empty() {
            self.emetteur.emettre(Evenement::Etat {
                etat: Etat::Repos,
            });
            return Ok(None);
        }
        if stt_seul {
            self.emetteur.emettre(Evenement::Etat {
                etat: Etat::Repos,
            });
            return Ok(Some(res.texte));
        }
        if !assez_alphanum(&res.texte) || transcript_anglais(&res.texte) {
            log::info!("segment ignoré (trop court ou anglais) : « {} »", res.texte);
            self.emetteur.emettre(Evenement::Etat {
                etat: Etat::Repos,
            });
            return Ok(None);
        }
        let _ = entendu;
        let _ = self.traiter_texte(&res.texte)?;
        Ok(Some(res.texte))
    }

    /// Boucle d'écoute microphone en direct (avec niveau audio + aperçu streaming du témoin).
    /// Le micro ne s'ouvre que lorsque `en_ecoute` est demandé (raccourci maintenu, mode
    /// continu) et se libère au relâchement, le segment en cours étant terminé.
    pub fn boucle_micro(
        &mut self,
        stt_seul: bool,
        en_ecoute: Arc<AtomicBool>,
        arret: Arc<AtomicBool>,
    ) -> Result<(), String> {
        if self.stt.is_none() {
            let m = MoteurStt::depuis_config(&self.cfg)?;
            m.prechauffer();
            self.stt = Some(m);
        }
        let vad_path = self.cfg.chemin(&self.cfg.vad_model);
        let mut vad = SileroVad::nouveau(&vad_path, self.cfg.vad_threshold, self.cfg.vad_release)?;
        let mut seg = Segmenter::depuis_config(&self.cfg);
        let mut flux_apercu: Option<FluxTemoin> = None;
        let mut micro: Option<(CaptureMicro, std::sync::mpsc::Receiver<Vec<f32>>)> = None;

        while !arret.load(Ordering::Relaxed) {
            if self.session.en_pause {
                std::thread::sleep(Duration::from_millis(50));
                continue;
            }
            self.ctx.suivre_premier_plan();
            if en_ecoute.load(Ordering::Relaxed) && micro.is_none() {
                let (ch_tx, ch_rx) = std::sync::mpsc::sync_channel::<Vec<f32>>(128);
                let em = Arc::clone(&self.emetteur);
                match CaptureMicro::demarrer(&self.cfg.micro_nom, em, move |chunk| {
                    let _ = ch_tx.try_send(chunk.to_vec());
                }) {
                    Ok(cap) => {
                        log::info!("micro ouvert");
                        flux_apercu = self.stt.as_ref().and_then(|s| s.flux_apercu());
                        micro = Some((cap, ch_rx));
                    }
                    Err(e) => {
                        log::error!("microphone : {e}");
                        self.emetteur.emettre(Evenement::Erreur { message: e });
                        en_ecoute.store(false, Ordering::Relaxed);
                    }
                }
            }
            let Some((_cap, recepteur)) = micro.as_mut() else {
                std::thread::sleep(Duration::from_millis(50));
                continue;
            };
            let chunk = recepteur.recv_timeout(Duration::from_millis(50)).ok();
            if !en_ecoute.load(Ordering::Relaxed) {
                // relâchement : on termine le segment en cours, puis on libère le micro
                match seg.close() {
                    Some(reste) if !reste.is_empty() => {
                        let _ = self.traiter_segment(&reste, stt_seul);
                    }
                    _ => self.emetteur.emettre(Evenement::Etat { etat: Etat::Repos }),
                }
                vad.reset();
                flux_apercu = None;
                if let Some((cap, _)) = micro.take() {
                    cap.arreter();
                    log::info!("micro libéré");
                }
                continue;
            }
            let Some(chunk) = chunk else {
                continue;
            };
            if let Some(ref mut ft) = flux_apercu {
                if let Some(txt) = ft.pousser(&chunk) {
                    self.emetteur.emettre(Evenement::Apercu { texte: txt });
                }
            }
            let p = vad.evaluer(&chunk);
            if let (Some(buf), _) = seg.feed(&chunk, p) {
                flux_apercu = self.stt.as_ref().and_then(|s| s.flux_apercu());
                let _ = self.traiter_segment(&buf, stt_seul);
            }
        }
        if let Some(reste) = seg.close() {
            let _ = self.traiter_segment(&reste, stt_seul);
        }
        if let Some((cap, _)) = micro.take() {
            cap.arreter();
            log::info!("micro libéré");
        }
        Ok(())
    }

    pub fn lister_micros_disponibles() -> Vec<String> {
        lister_micros()
    }

    pub fn observer_ecran(&self) -> String {
        let hwnd = self.fenetre_forcee.unwrap_or_else(|| self.ctx.fenetre_utilisateur());
        let obs: Observation = observer(Some(hwnd), 900, 3.0, self.cfg.max_uia_nodes.max(60), true);
        rendre_vue(
            &obs,
            self.cfg.nav_max_lignes,
            "",
            &std::collections::HashSet::new(),
            &std::collections::HashSet::new(),
            &[],
        )
    }
}

#[allow(dead_code)]
fn _keep_regex_path(_: &Regex, _: &Path) {}
