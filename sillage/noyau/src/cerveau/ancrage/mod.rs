//! Point d'entrée de l'ancrage (`ancrer`). Port exact de `src/agent.py` (l. 1555-1688).

pub mod plan;
pub mod reglages;
pub mod texte;
pub mod verbes;

use regex::Regex;
use serde_json::{json, Value};
use std::sync::OnceLock;

use crate::cerveau::ancrage::plan::{
    but_destructeur, mots_cible, objectif_ancre, page_parametres, reglage_systeme,
};
use crate::cerveau::ancrage::reglages::{
    contradiction, motif_reglage, nom_reglage, reglage_nomme, MOTIF_DESTRUCTEUR, MOTIF_NOTER,
    REFUS_TEXTE,
};
use crate::cerveau::ancrage::texte::{est_parametres, sans_clauses, texte_ancre, NOMS_PARAMETRES};
use crate::cerveau::ancrage::verbes::{mentionne, verbe_dans, MOTS_GRAMMAIRE};
use crate::texte::{mots, sans_accents};

pub fn est_destructeur(s: &str) -> bool {
    but_destructeur(s)
}

pub fn ancrer(
    decision: &Value,
    dicte: &str,
    contexte: &str,
    tache_en_cours: bool,
    app_installee: &dyn Fn(&str) -> Option<String>,
) -> (Option<Value>, String) {
    static RE_PRONOM: OnceLock<Regex> = OnceLock::new();
    let re_pronom = RE_PRONOM.get_or_init(|| Regex::new(r"-(le|la|les|l')").unwrap());

    if !decision
        .get("ready")
        .and_then(|v| v.as_bool())
        .unwrap_or(false)
    {
        return (Some(decision.clone()), String::new());
    }

    let mut dec = decision.clone();
    let action = dec.get("action").and_then(|v| v.as_str()).unwrap_or("").to_string();
    let args = dec.get("args").cloned().unwrap_or_else(|| json!({}));

    let mut etapes_orig: Vec<Value> = vec![json!({"action": action, "args": args})];
    if let Some(plan) = dec.get("plan").and_then(|v| v.as_array()) {
        etapes_orig.extend(plan.iter().cloned());
    }

    if !tache_en_cours
        && (action == "type_text"
            || (action == "media" && args.get("op").and_then(|v| v.as_str()) == Some("search")))
    {
        let verbe = args.get("verbe").and_then(|v| v.as_str()).unwrap_or("");
        if !verbe_dans(verbe, dicte) {
            return (
                None,
                format!("aucun mot d'ordre « {verbe} » dans la dictée pour {action}"),
            );
        }
    }

    if !tache_en_cours
        && action == "type_text"
        && !texte_ancre(args.get("text").and_then(|v| v.as_str()).unwrap_or(""), dicte, 0.6)
    {
        return (
            Some(json!({"ready": false, "action": "ask", "say": "Quel texte veux-tu taper ?"})),
            REFUS_TEXTE.to_string(),
        );
    }

    if !tache_en_cours {
        if let Some(contraire) = contradiction(&action, &args, dicte, app_installee) {
            return (None, contraire.0);
        }
    }

    if !tache_en_cours
        && action == "system"
        && !reglage_nomme(args.get("setting").and_then(|v| v.as_str()).unwrap_or(""), dicte)
    {
        return (
            Some(json!({"ready": false, "action": "ask", "say": "Tu veux régler quoi exactement ?"})),
            "réglage non nommé".to_string(),
        );
    }

    let sa_dicte = sans_accents(dicte).to_lowercase();
    if !tache_en_cours
        && action == "uninstall"
        && !mentionne(args.get("app").and_then(|v| v.as_str()).unwrap_or(""), &mots(dicte))
        && !re_pronom.is_match(&sa_dicte)
    {
        return (
            Some(json!({"ready": false, "action": "ask", "say": "Quelle application veux-tu désinstaller ?"})),
            "app non nommée pour uninstall".to_string(),
        );
    }

    let mots_dicte_ctx: Vec<String> = [mots(dicte), mots(contexte)].concat();
    if matches!(action.as_str(), "open_app" | "focus_app")
        && !mentionne(args.get("name").and_then(|v| v.as_str()).unwrap_or(""), &mots(dicte))
        && !est_parametres(args.get("name").and_then(|v| v.as_str()).unwrap_or(""), dicte)
    {
        let q = if action == "open_app" { "Ouvrir quoi ?" } else { "Quelle application ?" };
        return (
            Some(json!({"ready": false, "action": "ask", "say": q})),
            format!("app non nommée pour {action}"),
        );
    }

    let mut gardees: Vec<Value> = Vec::new();
    let mut question = String::new();
    let mut non_faits: Vec<String> = Vec::new();
    let mut ecartes: Vec<String> = Vec::new();
    let mut retraits = String::new();

    let ajouter_retrait = |retraits: &mut String, motif: &str| {
        if !motif.is_empty() {
            if !retraits.is_empty() {
                retraits.push('|');
            }
            retraits.push_str(motif);
        }
    };

    let n_etapes = etapes_orig.len();
    for i in 0..n_etapes {
        let mut e = etapes_orig[i].clone();
        let e_act = e.get("action").and_then(|v| v.as_str()).unwrap_or("").to_string();
        let e_args = e.get("args").cloned().unwrap_or_else(|| json!({}));

        if e_act == "navigate" && !tache_en_cours {
            let objectif = e_args.get("goal").and_then(|v| v.as_str()).unwrap_or("").to_string();
            if but_destructeur(&objectif) {
                let vises = mots_cible(&objectif);
                if !vises.is_empty() && !mentionne(&vises.join(" "), &mots(dicte)) {
                    question = if objectif.to_lowercase().contains("désinstall") {
                        "Quelle application veux-tu désinstaller ?".to_string()
                    } else {
                        format!("Pour « {objectif} » : quel élément, exactement ?")
                    };
                    ajouter_retrait(&mut retraits, MOTIF_DESTRUCTEUR);
                    break;
                }
            }
            if i > 0 {
                let suivants: Vec<String> = etapes_orig[i + 1..]
                    .iter()
                    .map(|x| {
                        x.get("args")
                            .and_then(|a| a.get("goal"))
                            .and_then(|g| g.as_str())
                            .unwrap_or("")
                            .to_string()
                    })
                    .collect();
                if !objectif_ancre(&objectif, dicte, &suivants) {
                    let motifs: Vec<String> = mots(&objectif)
                        .into_iter()
                        .filter(|m| !MOTS_GRAMMAIRE.contains(&m.as_str()))
                        .collect();
                    ajouter_retrait(&mut retraits, &motifs.join("|"));
                    ecartes.push(format!("aller dans « {objectif} » (absent de la dictée)"));
                    continue;
                }
            }
        }

        if i > 0 && !tache_en_cours {
            if e_act == "uninstall"
                && !mentionne(e_args.get("app").and_then(|v| v.as_str()).unwrap_or(""), &mots(dicte))
                && !re_pronom.is_match(&sa_dicte)
            {
                question = "Quelle application veux-tu désinstaller ?".to_string();
                ajouter_retrait(&mut retraits, MOTIF_DESTRUCTEUR);
                break;
            }
            if e_act == "system"
                && !reglage_nomme(e_args.get("setting").and_then(|v| v.as_str()).unwrap_or(""), dicte)
            {
                let cle = e_args
                    .get("setting")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_lowercase();
                let m = motif_reglage(&cle).unwrap_or("");
                let nr = {
                    let s = nom_reglage(&cle);
                    if s.is_empty() { cle.as_str() } else { s }
                };
                ajouter_retrait(&mut retraits, m);
                ecartes.push(format!("{nr} (réglage non nommé dans la dictée)"));
                continue;
            }
            if e_act == "type_text" {
                let verbe = e_args.get("verbe").and_then(|v| v.as_str()).unwrap_or("");
                if !verbe_dans(verbe, dicte) {
                    let txt: String = e_args
                        .get("text")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .chars()
                        .take(30)
                        .collect();
                    ajouter_retrait(&mut retraits, MOTIF_NOTER);
                    ecartes.push(format!("taper « {txt} » (aucun mot d'ordre dans la dictée)"));
                    continue;
                }
                let txt = e_args.get("text").and_then(|v| v.as_str()).unwrap_or("");
                if !texte_ancre(txt, dicte, 0.6) {
                    let has_wait = dec
                        .get("wait")
                        .and_then(|v| v.as_str())
                        .map(|s| !s.is_empty())
                        .unwrap_or(false);
                    if !has_wait {
                        dec["wait"] = Value::String("le texte à taper".into());
                    }
                    non_faits.push("je n'ai rien tapé : dicte le texte".into());
                    ajouter_retrait(&mut retraits, MOTIF_NOTER);
                    continue;
                }
            }
            if let Some(contraire) = contradiction(&e_act, &e_args, dicte, app_installee) {
                ajouter_retrait(&mut retraits, &contraire.2);
                ecartes.push(contraire.1);
                continue;
            }
        }
        e["action"] = Value::String(e_act);
        if e.get("args").is_none() {
            e["args"] = e_args;
        }
        gardees.push(e);
    }

    if !question.is_empty() && gardees.is_empty() {
        return (
            Some(json!({"ready": false, "action": "ask", "say": question})),
            format!("cible non nommée : {question}"),
        );
    }

    let mut acquises: Vec<String> = Vec::new();
    if let Some(first) = gardees.first() {
        if matches!(action.as_str(), "open_app" | "focus_app") {
            acquises.extend(mots(first["args"].get("name").and_then(|v| v.as_str()).unwrap_or("")));
        }
    }

    for (idx, e) in gardees.iter_mut().enumerate() {
        let e_act = e.get("action").and_then(|v| v.as_str()).unwrap_or("").to_string();
        if !matches!(e_act.as_str(), "navigate" | "window") {
            continue;
        }
        let mut a = e.get("args").cloned().unwrap_or_else(|| json!({}));
        let app = a.get("app").and_then(|v| v.as_str()).unwrap_or("").trim().to_string();
        if !app.is_empty() {
            let mut ref_mots = mots_dicte_ctx.clone();
            ref_mots.extend(acquises.iter().cloned());
            if !mentionne(&app, &ref_mots) {
                let but = sans_accents(a.get("goal").and_then(|v| v.as_str()).unwrap_or(""));
                let justifies = NOMS_PARAMETRES.contains(&sans_accents(&app).trim())
                    && (reglage_systeme(&but)
                        || reglage_systeme(&sans_accents(dicte))
                        || page_parametres(&but)
                        || est_parametres(&app, dicte));
                if !justifies {
                    a["app"] = Value::Null;
                }
            }
        }
        if idx == 0 {
            acquises.extend(mots(app.as_str()));
        }
        e["args"] = a;
    }

    if let Some(first) = gardees.first() {
        dec["args"] = first["args"].clone();
    }
    if dec.get("plan").map(|v| v.is_array()).unwrap_or(false) {
        dec["plan"] = Value::Array(gardees.into_iter().skip(1).collect());
    }
    dec["non_fait"] = json!(non_faits);
    dec["écartés"] = json!(ecartes);
    if !retraits.is_empty() {
        let dire = dec.get("say").and_then(|v| v.as_str()).unwrap_or("");
        dec["say"] = Value::String(sans_clauses(dire, &retraits));
    }
    dec["question"] = Value::String(question);
    (Some(dec), String::new())
}
