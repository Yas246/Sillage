//! Chargement des prompts, schémas et indices gelés exportés du Python.
//! Aucune règle ni exemple ajouté : égalité JSON stricte avec `fixtures/requetes.json`.

use serde_json::{json, Map, Value};
use std::path::Path;

#[derive(Debug, Clone)]
pub struct RessourcesCerveau {
    pub messages_commande: Vec<Value>,
    pub messages_navigation: Vec<Value>,
    pub messages_cible: Vec<Value>,
    pub schema_commande: Value,
    pub schema_navigation: Value,
    pub schema_navigation_sans_regler: Value,
    pub schema_cible: Value,
    pub indices: Map<String, Value>,
}

impl RessourcesCerveau {
    pub fn charger(dossier: &Path) -> Result<Self, String> {
        let lire = |nom: &str| -> Result<Value, String> {
            let p = dossier.join(nom);
            let txt = std::fs::read_to_string(&p)
                .map_err(|e| format!("lecture {} impossible : {e}", p.display()))?;
            serde_json::from_str(&txt).map_err(|e| format!("JSON {} invalide : {e}", p.display()))
        };

        let pc = lire("prompt_commande.json")?;
        let pn = lire("prompt_navigation.json")?;
        let px = lire("prompt_cible.json")?;
        let sc = lire("schemas.json")?;
        let ix = lire("indices.json")?;

        Ok(Self {
            messages_commande: pc["messages"].as_array().cloned().ok_or("prompt_commande sans messages")?,
            messages_navigation: pn["messages"].as_array().cloned().ok_or("prompt_navigation sans messages")?,
            messages_cible: px["messages"].as_array().cloned().ok_or("prompt_cible sans messages")?,
            schema_commande: sc["commande"].clone(),
            schema_navigation: sc["navigation"].clone(),
            schema_navigation_sans_regler: sc["navigation_sans_regler"].clone(),
            schema_cible: sc["cible"].clone(),
            indices: ix.as_object().cloned().ok_or("indices.json invalide")?,
        })
    }

    pub fn message_commande(dicte: &str, contexte: &str) -> String {
        if contexte.is_empty() {
            format!("DICTÉ : « {dicte} »")
        } else {
            format!("{contexte}\nDICTÉ : « {dicte} »")
        }
    }

    pub fn corps_commande(&self, dicte: &str, contexte: &str) -> Value {
        let mut msgs = self.messages_commande.clone();
        msgs.push(json!({
            "role": "user",
            "content": Self::message_commande(dicte, contexte),
        }));
        json!({
            "messages": msgs,
            "temperature": 0.1,
            "max_tokens": 320,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "reponse",
                    "strict": true,
                    "schema": self.schema_commande,
                }
            }
        })
    }

    pub fn message_navigation(but: &str, fait: &[String], vue: &str, curseur: bool) -> String {
        let tranche = if fait.len() > 6 { &fait[fait.len() - 6..] } else { fait };
        let fait_txt = if tranche.is_empty() {
            "rien".to_string()
        } else {
            tranche.join(" ; ")
        };
        let sans = if curseur {
            ""
        } else {
            "(aucun curseur n'est affiché dans cette fenêtre)\n"
        };
        format!("BUT : {but}\nDÉJÀ FAIT : {fait_txt}\n{sans}{vue}")
    }

    pub fn corps_navigation(&self, but: &str, fait: &[String], vue: &str, curseur: bool) -> Value {
        let mut msgs = self.messages_navigation.clone();
        msgs.push(json!({
            "role": "user",
            "content": Self::message_navigation(but, fait, vue, curseur),
        }));
        let schema = if curseur {
            &self.schema_navigation
        } else {
            &self.schema_navigation_sans_regler
        };
        json!({
            "messages": msgs,
            "temperature": 0.1,
            "max_tokens": 90,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "reponse",
                    "strict": true,
                    "schema": schema,
                }
            }
        })
    }

    pub fn corps_cible(&self, but: &str) -> Value {
        let mut msgs = self.messages_cible.clone();
        msgs.push(json!({
            "role": "user",
            "content": format!("BUT : {but}"),
        }));
        json!({
            "messages": msgs,
            "temperature": 0.0,
            "max_tokens": 30,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "reponse",
                    "strict": true,
                    "schema": self.schema_cible,
                }
            }
        })
    }

    pub fn indice(&self, cle: &str) -> Option<&str> {
        self.indices.get(cle).and_then(|v| v.as_str())
    }

    pub fn indice_refus(&self, motif: &str) -> Option<&str> {
        self.indices
            .get("INDICES_REFUS")
            .and_then(|v| v.as_object())
            .and_then(|m| m.get(motif))
            .and_then(|v| v.as_str())
    }
}
