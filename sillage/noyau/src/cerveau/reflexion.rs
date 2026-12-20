//! Réflexion complète : décision, indice « application installée », ancrage,
//! nouvelle réflexion sur refus, complétude et ordre, `non_fait`.
//! Port exact de `reflechir` (`src/agent.py` l. 1691-1787).

use serde_json::{json, Value};

use crate::cerveau::ancrage::plan::ordre_dictee;
use crate::cerveau::ancrage::verbes::couverture;
use crate::cerveau::client::ClientCerveau;

/// Fonction injectée : retourne le nom officiel d'une app installée si elle existe.
pub type ChercheurApp<'a> = &'a dyn Fn(&str) -> Option<String>;

pub fn reflechir(
    client: &mut ClientCerveau,
    dicte: &str,
    contexte: &str,
    tache: bool,
    brut: Option<Value>,
    app_installee: ChercheurApp<'_>,
    mut journal: impl FnMut(&str),
) -> (Option<Value>, String) {
    let mut decision = match brut {
        Some(v) => Some(v),
        None => match client.decide_strict(dicte, contexte) {
            Ok(v) => v,
            Err(e) => {
                journal(&format!("ERREUR cerveau : {e}"));
                return (None, "cerveau injoignable".to_string());
            }
        },
    };

    if let Some(ref d) = decision {
        if d.get("ready").and_then(|v| v.as_bool()).unwrap_or(false)
            && d.get("action").and_then(|v| v.as_str()) == Some("media")
            && d.get("args").and_then(|a| a.get("op")).and_then(|o| o.as_str()) == Some("search")
        {
            let q = d["args"].get("query").and_then(|v| v.as_str()).unwrap_or("");
            if let Some(app) = app_installee(q) {
                let mut indice = format!(
                    "\nINDICE : « {app} » est une application installée sur ce PC : ce n'est pas un titre de musique."
                );
                let fenetre_ouverte = contexte.contains("FENÊTRE de l'utilisateur");
                if fenetre_ouverte {
                    indice.push_str(
                        " Une fenêtre de l'utilisateur est ouverte : « cherche » se fait dans cette fenêtre (navigate, app = null).",
                    );
                }
                journal(&format!(
                    "indice : « {app} » est une application installée (fenêtre ouverte : {fenetre_ouverte}), nouvelle réflexion"
                ));
                decision = client.decide_strict(dicte, &format!("{contexte}{indice}")).ok().flatten();
                if !fenetre_ouverte {
                    if let Some(ref d2) = decision {
                        if d2.get("ready").and_then(|v| v.as_bool()).unwrap_or(false)
                            && d2.get("action").and_then(|v| v.as_str()) == Some("navigate")
                            && d2
                                .get("args")
                                .and_then(|a| a.get("app"))
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .is_empty()
                        {
                            decision = Some(json!({
                                "ready": false,
                                "action": "ask",
                                "say": format!("Tu veux que j'ouvre {app} ?"),
                            }));
                        }
                    }
                }
            }
        }
    }

    if !decision
        .as_ref()
        .and_then(|d| d.get("ready"))
        .and_then(|v| v.as_bool())
        .unwrap_or(false)
    {
        return (decision, String::new());
    }

    let (dec_opt, motif) = crate::cerveau::ancrage::ancrer(
        decision.as_ref().unwrap(),
        dicte,
        contexte,
        tache,
        app_installee,
    );
    decision = dec_opt;

    if decision.is_none() {
        if let Some(indice) = client.ressources.indice_refus(&motif) {
            journal(&format!("ancrage : {motif} -> nouvelle réflexion"));
            let d2_brut = match client.decide_strict(dicte, &format!("{contexte}\n{indice}")) {
                Ok(v) => v,
                Err(e) => {
                    journal(&format!("ERREUR cerveau (refus) : {e}"));
                    None
                }
            };
            if let Some(d2) = d2_brut {
                let (d2_anc, m2) =
                    crate::cerveau::ancrage::ancrer(&d2, dicte, contexte, tache, app_installee);
                if d2_anc.is_some() {
                    decision = d2_anc;
                    let _ = m2;
                }
            }
        }
    }

    let Some(mut dec_final) = decision else {
        return (None, motif);
    };

    let manques = couverture(dicte, &dec_final, app_installee);
    let mut inverses = ordre_dictee(dicte, &dec_final);
    if !manques.is_empty() || !inverses.is_empty() {
        let mut indices = Vec::new();
        if !manques.is_empty() {
            if let Some(tpl) = client.ressources.indice("INDICE_PLAN") {
                indices.push(tpl.replace("{manques}", &manques.join(" », « ")));
            }
        }
        if !inverses.is_empty() {
            if let Some(tpl) = client.ressources.indice("INDICE_ORDRE") {
                indices.push(
                    tpl.replace("{avant}", &inverses[0].0)
                        .replace("{apres}", &inverses[0].1),
                );
            }
        }
        journal(&format!(
            "couverture : manque {manques:?}, ordre inversé {inverses:?} -> nouvelle réflexion"
        ));
        let ctx2 = format!("{contexte}\n{}", indices.join("\n"));
        if let Ok(Some(d2)) = client.decide_strict(dicte, &ctx2) {
            let (d2_anc, m2) =
                crate::cerveau::ancrage::ancrer(&d2, dicte, contexte, tache, app_installee);
            if let Some(d2_ok) = d2_anc {
                let m2_manques = if d2_ok.get("ready").and_then(|v| v.as_bool()).unwrap_or(false) {
                    couverture(dicte, &d2_ok, app_installee)
                } else {
                    Vec::new()
                };
                let i2 = ordre_dictee(dicte, &d2_ok);
                if m2_manques.len() < manques.len()
                    || (m2_manques.len() <= manques.len() && i2.len() < inverses.len())
                {
                    journal(&format!(
                        "couverture : plan révisé ({manques:?} -> {m2_manques:?}, {inverses:?} -> {i2:?})"
                    ));
                    dec_final = d2_ok;
                    let _ = m2;
                    inverses = i2;
                }
            }
        }
    }

    if !inverses.is_empty() && dec_final.get("ready").and_then(|v| v.as_bool()).unwrap_or(false) {
        journal(&format!("couverture : ordre toujours inversé {inverses:?}"));
    }

    if dec_final.get("ready").and_then(|v| v.as_bool()).unwrap_or(false) {
        let reste = couverture(dicte, &dec_final, app_installee);
        if !reste.is_empty() {
            let mut arr = dec_final
                .get("non_fait")
                .and_then(|v| v.as_array())
                .cloned()
                .unwrap_or_default();
            arr.push(Value::String(format!(
                "{} (non compris : reformule)",
                reste.join(", ")
            )));
            dec_final["non_fait"] = Value::Array(arr);
            journal(&format!("couverture : toujours incomplet {reste:?}"));
        }
    }

    (Some(dec_final), motif)
}
