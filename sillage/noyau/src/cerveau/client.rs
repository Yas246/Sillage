//! Client HTTP llama-server (`_chat` + `_lire` strict + `decide`, `naviguer`, `extraire_cible`).

use serde_json::Value;
use std::path::Path;
use std::time::{Duration, Instant};

use crate::cerveau::prompt::RessourcesCerveau;

#[derive(Debug, Clone)]
pub struct ClientCerveau {
    base_url: String,
    pub cfg: crate::config::Config,
    pub ressources: RessourcesCerveau,
    pub max_lignes: usize,
    pub brut: String,
    pub duree_s: f32,
    pub prompt_tokens: i64,
    pub tronque: bool,
}

impl ClientCerveau {
    pub fn nouveau(cfg: &crate::config::Config, dossier_cerveau: &Path) -> Result<Self, String> {
        let ressources = RessourcesCerveau::charger(dossier_cerveau)?;
        Ok(Self {
            base_url: format!("http://127.0.0.1:{}", cfg.llama_port),
            cfg: cfg.clone(),
            ressources,
            max_lignes: cfg.nav_max_lignes,
            brut: String::new(),
            duree_s: 0.0,
            prompt_tokens: 0,
            tronque: false,
        })
    }

    pub fn depuis_config(cfg: &crate::config::Config) -> Result<Self, String> {
        let mut candidats = vec![cfg.racine.join("sillage/ressources/cerveau")];
        if let Ok(exe) = std::env::current_exe() {
            if let Some(dir) = exe.parent() {
                candidats.push(dir.join("ressources/cerveau"));
                candidats.push(dir.join("sillage/ressources/cerveau"));
            }
        }
        let dossier = candidats
            .iter()
            .find(|p| p.join("schemas.json").is_file())
            .cloned()
            .unwrap_or_else(|| cfg.racine.join("sillage/ressources/cerveau"));
        Self::nouveau(cfg, &dossier)
    }

    /// Appel brut `/v1/chat/completions` avec repli `json_object` sur HTTP 400 (piège 1).
    pub fn chat(&mut self, corps: &Value) -> Result<String, String> {
        let url = format!("{}/v1/chat/completions", self.base_url);
        let t0 = Instant::now();
        let rep = match ureq::post(&url)
            .set("Content-Type", "application/json")
            .timeout(Duration::from_secs(120))
            .send_json(corps)
        {
            Ok(r) => Ok(r),
            Err(ureq::Error::Status(400, r)) => {
                let body_err = r.into_string().unwrap_or_default();
                eprintln!("[client] HTTP 400 json_schema -> repli json_object : {body_err}");
                let mut repli = corps.clone();
                repli["response_format"] = serde_json::json!({"type": "json_object"});
                ureq::post(&url)
                    .set("Content-Type", "application/json")
                    .timeout(Duration::from_secs(120))
                    .send_json(&repli)
            }
            Err(e) => Err(e),
        };
        self.duree_s = t0.elapsed().as_secs_f32();
        let r = rep.map_err(|e| format!("llama-server injoignable : {e}"))?;
        let data: Value = r.into_json().map_err(|e| format!("réponse JSON invalide : {e}"))?;
        let choix = &data["choices"][0];
        self.brut = choix["message"]["content"].as_str().unwrap_or("").to_string();
        self.prompt_tokens = data["usage"]["prompt_tokens"].as_i64().unwrap_or(0);
        self.tronque = choix["finish_reason"].as_str() == Some("length");
        Ok(self.brut.clone())
    }

    /// Strict : l'objet JSON complet, ou `None`. Jamais de lecture partielle si tronqué (piège 3).
    pub fn lire(&self, brut: &str) -> Option<Value> {
        if self.tronque {
            return None;
        }
        let obj: Value = serde_json::from_str(brut).ok()?;
        if obj.is_object() { Some(obj) } else { None }
    }

    pub fn decide(&mut self, dicte: &str, contexte: &str) -> Option<Value> {
        let corps = self.ressources.corps_commande(dicte, contexte);
        match self.chat(&corps) {
            Ok(b) => self.lire(&b),
            Err(e) => {
                log::warn!("decide : {e}");
                None
            }
        }
    }

    pub fn decide_strict(&mut self, dicte: &str, contexte: &str) -> Result<Option<Value>, String> {
        let corps = self.ressources.corps_commande(dicte, contexte);
        let b = self.chat(&corps)?;
        Ok(self.lire(&b))
    }

    pub fn prechauffer(&mut self) -> Result<i64, String> {
        let _ = self.decide_strict("préchauffage", "")?;
        if self.prompt_tokens + 900 > 12288 {
            log::warn!(
                "préchauffage : prompt ({} tokens) + 900 risque de dépasser le contexte !",
                self.prompt_tokens
            );
        }
        Ok(self.prompt_tokens)
    }

    pub fn naviguer(&mut self, but: &str, fait: &[String], vue: &str, curseur: bool) -> Result<Option<Value>, String> {
        let corps = self.ressources.corps_navigation(but, fait, vue, curseur);
        let b = self.chat(&corps)?;
        Ok(self.lire(&b))
    }

    pub fn extraire_cible(&mut self, but: &str) -> Result<String, String> {
        let corps = self.ressources.corps_cible(but);
        let b = self.chat(&corps)?;
        Ok(self
            .lire(&b)
            .and_then(|v| v.get("cible").and_then(|c| c.as_str()).map(|s| s.to_string()))
            .unwrap_or_default())
    }
}
