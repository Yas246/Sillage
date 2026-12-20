//! État de conversation de Sillage (`Session`, `TacheEnCours`, `QuestionEnAttente`,
//! conversion typée `Value -> Etape`, construction du contexte, anti-écho, coupe-circuit).
//! Port exact de la gestion de session de `src/main.py` (l. 93-215).

use std::time::{Duration, Instant};

use serde_json::Value;

use crate::config::Config;
use crate::windows::fenetres::{est_fenetre, nom_processus, titre_fenetre};

/// Représentation typée d'une étape exécutable (validée avant passage aux actions).
#[derive(Debug, Clone, PartialEq)]
pub enum Etape {
    OpenApp { name: String },
    FocusApp { name: String },
    Navigate { goal: String, app: String },
    Window { op: String, app: String },
    Media {
        op: String,
        query: String,
        app: String,
        steps: i32,
    },
    System {
        setting: String,
        op: String,
        value: Option<f64>,
        steps: i32,
    },
    Uninstall { app: String },
    ShowDesktop,
    OpenUrl { url: String },
    TypeText {
        text: String,
        enter: bool,
        verbe: String,
    },
    PressKeys { keys: String },
    Stop,
}

impl Etape {
    /// Convertit une étape JSON issue du cerveau en `Etape` typée, avec refus explicite si mal formée.
    pub fn depuis_json(action: &str, args: &Value) -> Result<Self, String> {
        let s = |k: &str| {
            args.get(k)
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .trim()
                .to_string()
        };
        match action {
            "open_app" => {
                let name = s("name");
                if name.is_empty() {
                    return Err("étape open_app sans champ 'name'".into());
                }
                Ok(Etape::OpenApp { name })
            }
            "focus_app" => {
                let name = s("name");
                if name.is_empty() {
                    return Err("étape focus_app sans champ 'name'".into());
                }
                Ok(Etape::FocusApp { name })
            }
            "navigate" => {
                let goal = s("goal");
                if goal.is_empty() {
                    return Err("étape navigate sans champ 'goal'".into());
                }
                Ok(Etape::Navigate { goal, app: s("app") })
            }
            "window" => {
                let op = s("op");
                if !matches!(op.as_str(), "maximize" | "minimize" | "restore" | "close") {
                    return Err(format!("opération window invalide : « {op} »"));
                }
                Ok(Etape::Window { op, app: s("app") })
            }
            "media" => {
                let op = s("op");
                if !matches!(
                    op.as_str(),
                    "play" | "pause" | "toggle" | "next" | "prev" | "volume_up" | "volume_down"
                        | "sound_off" | "sound_on" | "search"
                ) {
                    return Err(format!("opération media invalide : « {op} »"));
                }
                let app = {
                    let a = s("app");
                    if a.is_empty() { "spotify".into() } else { a }
                };
                let steps = args.get("steps").and_then(|v| v.as_i64()).unwrap_or(3) as i32;
                Ok(Etape::Media {
                    op,
                    query: s("query"),
                    app,
                    steps,
                })
            }
            "system" => {
                let setting = s("setting");
                let op = s("op");
                if !matches!(
                    setting.as_str(),
                    "brightness" | "dark_mode" | "wifi" | "bluetooth" | "airplane_mode"
                ) {
                    return Err(format!("réglage system invalide : « {setting} »"));
                }
                let value = args.get("value").and_then(|v| v.as_f64());
                let steps = args.get("steps").and_then(|v| v.as_i64()).unwrap_or(1) as i32;
                Ok(Etape::System {
                    setting,
                    op,
                    value,
                    steps,
                })
            }
            "uninstall" => Ok(Etape::Uninstall { app: s("app") }),
            "show_desktop" => Ok(Etape::ShowDesktop),
            "open_url" => {
                let url = s("url");
                if url.is_empty() {
                    return Err("étape open_url sans champ 'url'".into());
                }
                Ok(Etape::OpenUrl { url })
            }
            "type_text" => Ok(Etape::TypeText {
                text: s("text"),
                enter: args.get("enter").and_then(|v| v.as_bool()).unwrap_or(false),
                verbe: s("verbe"),
            }),
            "press_keys" => {
                let keys = s("keys");
                if keys.is_empty() {
                    return Err("étape press_keys sans champ 'keys'".into());
                }
                Ok(Etape::PressKeys { keys })
            }
            "stop" => Ok(Etape::Stop),
            autre => Err(format!("action inconnue : « {autre} »")),
        }
    }
}

#[derive(Debug, Clone)]
pub struct TacheEnCours {
    pub but: String,
    pub fait: Vec<String>,
    pub attend: String,
    pub t: Instant,
}

#[derive(Debug, Clone)]
pub struct QuestionEnAttente {
    pub dicte: String,
    pub question: String,
    pub t: Instant,
    /// Vrai si le cerveau attend un texte à taper (« Quel texte veux-tu taper ? »).
    pub texte: bool,
}

#[derive(Debug, Default)]
pub struct Session {
    pub tache: Option<TacheEnCours>,
    pub question: Option<QuestionEnAttente>,
    pub derniere_dictee: Option<String>,
    pub dernier_t: Option<Instant>,
    pub transcript_recent: Vec<String>,
    pub refus_identiques: u32,
    pub en_pause: bool,
}

impl Session {
    pub fn nouvelle() -> Self {
        Self::default()
    }

    /// Construit le bloc contexte envoyé au cerveau (tâche en cours, question récente, fenêtre utilisateur).
    pub fn contexte(&mut self, cfg: &Config, hwnd_utilisateur: isize) -> String {
        let mut lignes: Vec<String> = Vec::new();
        let timeout_tache = Duration::from_secs(cfg.tache_timeout_s);

        if let Some(ref t) = self.tache {
            if t.t.elapsed() > timeout_tache {
                self.tache = None;
            }
        }
        if let Some(ref q) = self.question {
            if q.t.elapsed() > Duration::from_secs(30) {
                self.question = None;
            }
        }

        if let Some(ref t) = self.tache {
            let fait = if t.fait.is_empty() {
                "rien".to_string()
            } else {
                let debut = t.fait.len().saturating_sub(3);
                t.fait[debut..].join(" ; ")
            };
            lignes.push(format!(
                "TÂCHE EN COURS : {}. Déjà fait : {fait}. Il manque : {}.",
                t.but, t.attend
            ));
        } else if let Some(ref q) = self.question {
            lignes.push(format!(
                "COMMANDE INCOMPLÈTE « {} » : tu as demandé « {} »",
                q.dicte, q.question
            ));
        }

        if hwnd_utilisateur != 0 && est_fenetre(hwnd_utilisateur) {
            let nom = nom_processus(hwnd_utilisateur);
            let titre: String = titre_fenetre(hwnd_utilisateur).chars().take(60).collect();
            if !titre.starts_with("Agent vocal") && !titre.starts_with("Sillage") {
                lignes.push(format!("FENÊTRE de l'utilisateur : {nom} « {titre} »"));
            }
        }

        lignes.join("\n")
    }

    pub fn vider_transcript(&mut self) {
        self.transcript_recent.clear();
        self.refus_identiques = 0;
    }

    pub fn noter_transcript(&mut self, phrase: &str) {
        if !phrase.trim().is_empty() {
            self.transcript_recent.push(phrase.trim().to_string());
            if self.transcript_recent.len() > 2 {
                let exces = self.transcript_recent.len() - 2;
                self.transcript_recent.drain(..exces);
            }
        }
    }

    /// Coupe-circuit : 3 refus consécutifs identiques déclenchent une réinitialisation de sécurité.
    pub fn noter_refus(&mut self, _motif: &str) -> bool {
        self.refus_identiques += 1;
        if self.refus_identiques >= 3 {
            self.refus_identiques = 0;
            self.transcript_recent.clear();
            return true;
        }
        false
    }

    pub fn noter_succes(&mut self) {
        self.refus_identiques = 0;
    }

    /// Vrai si la dictée répond à une tâche en attente ou à « Quel texte veux-tu taper ? ».
    pub fn attente_en_cours(&self) -> bool {
        self.tache.is_some()
            || self
                .question
                .as_ref()
                .map(|q| q.texte)
                .unwrap_or(false)
    }

    /// Anti-écho : retourne `true` si la même dictée normalisée a déjà été reçue
    /// il y a moins de `fenetre_s` secondes.
    pub fn est_echo(&mut self, dicte: &str, fenetre_s: f32) -> bool {
        let cle = dicte
            .to_lowercase()
            .split_whitespace()
            .collect::<Vec<_>>()
            .join(" ");
        let maintenant = Instant::now();
        if fenetre_s > 0.0 {
            if let (Some(prec), Some(t)) = (&self.derniere_dictee, self.dernier_t) {
                if prec == &cle && maintenant.duration_since(t).as_secs_f32() < fenetre_s {
                    return true;
                }
            }
        }
        self.derniere_dictee = Some(cle);
        self.dernier_t = Some(maintenant);
        false
    }

    pub fn poser_question(&mut self, dicte: &str, question: &str, attente_texte: bool) {
        self.question = Some(QuestionEnAttente {
            dicte: dicte.to_string(),
            question: question.to_string(),
            t: Instant::now(),
            texte: attente_texte,
        });
    }

    pub fn effacer_question(&mut self) {
        self.question = None;
    }

    pub fn definir_tache(&mut self, but: &str, fait: Vec<String>, attend: &str) {
        self.tache = Some(TacheEnCours {
            but: but.to_string(),
            fait,
            attend: attend.to_string(),
            t: Instant::now(),
        });
    }

    pub fn effacer_tache(&mut self) {
        self.tache = None;
    }

    pub fn reinitialiser(&mut self) {
        self.tache = None;
        self.question = None;
        self.derniere_dictee = None;
        self.dernier_t = None;
        self.transcript_recent.clear();
        self.refus_identiques = 0;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn conversion_etape_valide_et_invalide() {
        let e = Etape::depuis_json("system", &json!({"setting": "brightness", "op": "set", "value": 40})).unwrap();
        assert_eq!(
            e,
            Etape::System {
                setting: "brightness".into(),
                op: "set".into(),
                value: Some(40.0),
                steps: 1,
            }
        );
        assert!(Etape::depuis_json("open_app", &json!({})).is_err());
        assert!(Etape::depuis_json("window", &json!({"op": "explode"})).is_err());
        assert!(Etape::depuis_json("inconnue", &json!({})).is_err());
    }

    #[test]
    fn anti_echo_et_coupe_circuit() {
        let mut s = Session::nouvelle();
        assert!(!s.est_echo("Ouvre Spotify", 3.0));
        assert!(s.est_echo("  ouvre   spotify ", 3.0));
        assert!(!s.est_echo("Monte le son", 3.0));

        assert!(!s.noter_refus("fenêtre"));
        assert!(!s.noter_refus("fenêtre"));
        assert!(s.noter_refus("fenêtre"));
        assert_eq!(s.refus_identiques, 0);
    }

    #[test]
    fn contexte_inclut_question_et_tache() {
        let cfg = Config::charger_defaut().expect("config.json");
        let mut s = Session::nouvelle();
        s.poser_question("note ce numéro", "Quel texte veux-tu taper ?", true);
        assert!(s.attente_en_cours());
        let ctx = s.contexte(&cfg, 0);
        assert!(ctx.contains("COMMANDE INCOMPLÈTE"));
        s.definir_tache("note ce numéro", vec!["ouvrir bloc-notes".into()], "le numéro");
        let ctx2 = s.contexte(&cfg, 0);
        assert!(ctx2.contains("TÂCHE EN COURS") && ctx2.contains("Il manque : le numéro"));
    }
}
