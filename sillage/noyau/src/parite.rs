//! Vérifications de parité contre les golden Python exportés dans `sillage/fixtures/`.

use std::collections::HashMap;
use std::path::Path;
use std::time::Instant;

use serde_json::{json, Value};

use crate::cerveau::ancrage::plan::{ordre_dictee, sens_du_but};
use crate::cerveau::ancrage::reglages::{
    reglage_nomme, reglage_sans_fenetre, sens_du_reglage, verbe_fenetre,
};
use crate::cerveau::ancrage::texte::texte_ancre;
use crate::cerveau::ancrage::verbes::{verbe_dans, verbes_seuls};
use crate::cerveau::ancrage::ancrer;
use crate::cerveau::client::ClientCerveau;
use crate::cerveau::reflexion::reflechir;
use crate::config::Config;
use crate::ecoute::accord::{accord, nombres, sans_nombres};
use crate::ecoute::langue::transcript_anglais;
use crate::ecoute::moteur::MoteurStt;
use crate::texte::{mots, normaliser_touches, plan_onglet, sans_accents, sans_accents_trim};

fn chemin_sillage(cfg: &Config) -> std::path::PathBuf {
    cfg.racine.join("sillage")
}

/// Lecteur léger du catalogue `sillage/ressources/donnees/apps-installees.json`
/// reproduisant exactement `actions.app_installee` (pour les parités Lot 5).
pub fn lire_noms_catalogue(cfg: &Config) -> Vec<String> {
    let p = chemin_sillage(cfg).join("ressources/donnees/apps-installees.json");
    let Ok(txt) = std::fs::read_to_string(p) else {
        return Vec::new();
    };
    let Ok(v) = serde_json::from_str::<Value>(&txt) else {
        return Vec::new();
    };
    v.get("apps")
        .and_then(|a| a.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|x| x.get("nom").and_then(|n| n.as_str()).map(|s| s.to_string()))
                .collect()
        })
        .unwrap_or_default()
}

pub fn app_installee_depuis(noms: &[String], nom: &str) -> Option<String> {
    let cle = sans_accents_trim(nom);
    if cle.chars().count() < 3 || cle.contains(' ') {
        return None;
    }
    let prefixe = format!("{cle} ");
    for a in noms {
        let n = sans_accents_trim(a);
        if n == cle || n.starts_with(&prefixe) {
            return Some(a.clone());
        }
    }
    None
}

fn egalite_json(rust: &Value, py: &Value) -> bool {
    match (rust, py) {
        (Value::Number(a), Value::Number(b)) => {
            if let (Some(fa), Some(fb)) = (a.as_f64(), b.as_f64()) {
                (fa - fb).abs() < 1e-4
            } else {
                a == b
            }
        }
        _ => rust == py,
    }
}

/// Vérifie 100 % des 18 fonctions pures de `fixtures/fonctions.json`.
pub fn verifier_fonctions(cfg: &Config) -> Result<(usize, usize, Vec<String>), String> {
    let p = chemin_sillage(cfg).join("fixtures/fonctions.json");
    let data: Value = serde_json::from_str(
        &std::fs::read_to_string(&p).map_err(|e| format!("lecture {} : {e}", p.display()))?,
    )
    .map_err(|e| e.to_string())?;
    let obj = data.as_object().ok_or("fonctions.json invalide")?;
    let noms_cat = lire_noms_catalogue(cfg);
    let chercheur = |s: &str| app_installee_depuis(&noms_cat, s);

    let mut ok = 0usize;
    let mut total = 0usize;
    let mut erreurs = Vec::new();
    let portees = [
        "stt.sans_accents",
        "stt.sans_nombres",
        "stt._nombres",
        "stt.accord",
        "stt.transcript_anglais",
        "agent.sans_accent",
        "agent._mots",
        "agent._verbes_seuls",
        "agent.verbe_dans",
        "agent.réglage_sans_fenêtre",
        "agent.verbe_fenêtre",
        "agent.réglage_nommé",
        "agent.sens_du_réglage",
        "agent.texte_ancré",
        "agent._sens_du_but",
        "actions.sans_accents",
        "actions.normaliser_touches",
        "actions.plan_onglet",
    ];

    for nom in portees {
        let Some(cas) = obj.get(nom).and_then(|v| v.as_array()) else {
            continue;
        };
        for (i, c) in cas.iter().enumerate() {
            let Some(attendu) = c.get("sortie") else {
                continue;
            };
            let args = c["entree"].as_array().cloned().unwrap_or_default();
            let s0 = || args.first().and_then(|v| v.as_str()).unwrap_or("");
            let s1 = || args.get(1).and_then(|v| v.as_str()).unwrap_or("");
            let s2 = || args.get(2).and_then(|v| v.as_str()).unwrap_or("");
            let obtenu = match nom {
                "stt.sans_accents" | "agent.sans_accent" => Value::String(sans_accents(s0())),
                "actions.sans_accents" => Value::String(sans_accents_trim(s0())),
                "agent._mots" => Value::Array(mots(s0()).into_iter().map(Value::String).collect()),
                "agent._verbes_seuls" => Value::String(verbes_seuls(s0())),
                "agent.verbe_dans" => Value::Bool(verbe_dans(s0(), s1())),
                "agent.réglage_sans_fenêtre" => Value::Bool(reglage_sans_fenetre(s0(), &chercheur)),
                "agent.verbe_fenêtre" => Value::Bool(verbe_fenetre(s0(), s1())),
                "agent.réglage_nommé" => Value::Bool(reglage_nomme(s0(), s1())),
                "agent.sens_du_réglage" => Value::String(sens_du_reglage(s0(), s1(), s2())),
                "agent.texte_ancré" => Value::Bool(texte_ancre(s0(), s1(), 0.6)),
                "agent._sens_du_but" => Value::String(sens_du_but(s0()).to_string()),
                "stt._nombres" => Value::Array(nombres(s0()).into_iter().map(Value::String).collect()),
                "stt.sans_nombres" => Value::String(sans_nombres(s0())),
                "stt.accord" => Value::from(accord(s0(), s1())),
                "stt.transcript_anglais" => Value::Bool(transcript_anglais(s0())),
                "actions.normaliser_touches" => Value::String(normaliser_touches(s0())),
                "actions.plan_onglet" => {
                    let a1 = args.first().and_then(|v| v.as_str());
                    let a2 = args.get(1).and_then(|v| v.as_str());
                    Value::String(plan_onglet(a1, a2).to_string())
                }
                _ => continue,
            };
            total += 1;
            if egalite_json(&obtenu, attendu) {
                ok += 1;
            } else if erreurs.len() < 20 {
                erreurs.push(format!("{nom}[{i}] {:?} : rust={obtenu} != py={attendu}", args));
            }
        }
    }
    Ok((ok, total, erreurs))
}

/// Vérifie `fixtures/ancrage.json` : 64 cas d'ancrage + 8 cas d'ordre.
pub fn verifier_ancrage(cfg: &Config) -> Result<(usize, usize, Vec<String>), String> {
    let p = chemin_sillage(cfg).join("fixtures/ancrage.json");
    let data: Value = serde_json::from_str(
        &std::fs::read_to_string(&p).map_err(|e| format!("lecture {} : {e}", p.display()))?,
    )
    .map_err(|e| e.to_string())?;
    let noms_cat = lire_noms_catalogue(cfg);
    let chercheur = |s: &str| app_installee_depuis(&noms_cat, s);

    let mut ok = 0usize;
    let mut total = 0usize;
    let mut diffs = Vec::new();

    for c in data["cas"].as_array().cloned().unwrap_or_default() {
        total += 1;
        let dicte = c["dicte"].as_str().unwrap_or("");
        let ctx = c["contexte"].as_str().unwrap_or("");
        let tache = c["tache"].as_bool().unwrap_or(false);
        let (sortie, motif) = ancrer(&c["decision"], dicte, ctx, tache, &chercheur);
        if egalite_json_opt(&sortie, &c["sortie"]) && Value::String(motif.clone()) == c["motif"] {
            ok += 1;
        } else {
            diffs.push(format!(
                "ancrage « {} » : rust=({sortie:?}, {motif:?}) != py=({:?}, {:?})",
                c["nom"], c["sortie"], c["motif"]
            ));
        }
    }

    for c in data["ordre"].as_array().cloned().unwrap_or_default() {
        total += 1;
        let dicte = c["dicte"].as_str().unwrap_or("");
        let obt = ordre_dictee(dicte, &c["decision"]);
        let obt_json = Value::Array(obt.into_iter().map(|(a, b)| json!([a, b])).collect());
        if obt_json == c["sortie"] {
            ok += 1;
        } else {
            diffs.push(format!(
                "ordre « {} » : rust={obt_json} != py={}",
                c["nom"], c["sortie"]
            ));
        }
    }
    Ok((ok, total, diffs))
}

fn egalite_json_opt(a: &Option<Value>, b: &Value) -> bool {
    match (a, b) {
        (None, Value::Null) => true,
        (Some(va), vb) if !vb.is_null() => va == vb,
        _ => false,
    }
}

/// Vérifie l'égalité JSON stricte des 448 corps de `fixtures/requetes.json`.
pub fn verifier_requetes(cfg: &Config) -> Result<(usize, usize, Vec<String>), String> {
    let p = chemin_sillage(cfg).join("fixtures/requetes.json");
    let cas: Vec<Value> = serde_json::from_str(
        &std::fs::read_to_string(&p).map_err(|e| format!("lecture {} : {e}", p.display()))?,
    )
    .map_err(|e| e.to_string())?;
    let client = ClientCerveau::depuis_config(cfg)?;
    let mut ok = 0usize;
    let mut diffs = Vec::new();
    for (i, item) in cas.iter().enumerate() {
        let dicte = item["dicte"].as_str().unwrap_or("");
        let ctx = item["contexte"].as_str().unwrap_or("");
        let construit = client.ressources.corps_commande(dicte, ctx);
        if construit == item["corps"] {
            ok += 1;
        } else if diffs.len() < 10 {
            diffs.push(format!("requete[{i}] ({dicte:?}, {ctx:?}) : corps différent"));
        }
    }
    Ok((ok, cas.len(), diffs))
}

/// Vérifie `parite stt` sur les 274 wav du banc audio contre `fixtures/stt_banc.json`.
pub fn verifier_stt(cfg: &Config) -> Result<(usize, usize, f64, Vec<String>), String> {
    let p = chemin_sillage(cfg).join("fixtures/stt_banc.json");
    let golden: Vec<Value> = serde_json::from_str(
        &std::fs::read_to_string(&p).map_err(|e| format!("lecture {} : {e}", p.display()))?,
    )
    .map_err(|e| e.to_string())?;

    let moteur = MoteurStt::depuis_config(cfg)?;
    moteur.prechauffer();

    let banc_dir = cfg.racine.join("tests/banc_audio");
    let mut identiques = 0usize;
    let mut acceptes = 0usize;
    let mut somme_s = 0.0f64;
    let mut diffs = Vec::new();

    for (idx, item) in golden.iter().enumerate() {
        let wav = item["wav"].as_str().unwrap_or("");
        let py_txt = item["texte"].as_str().unwrap_or("");
        let mut reader = hound::WavReader::open(banc_dir.join(wav))
            .map_err(|e| format!("wav {wav} : {e}"))?;
        let spec = reader.spec();
        let mut pcm: Vec<f32> = match spec.sample_format {
            hound::SampleFormat::Float => reader.samples::<f32>().map(|s| s.unwrap()).collect(),
            hound::SampleFormat::Int => reader.samples::<i16>().map(|s| s.unwrap() as f32 / 32768.0).collect(),
        };
        if spec.channels > 1 {
            pcm = pcm.chunks(spec.channels as usize).map(|c| c[0]).collect();
        }
        let t0 = Instant::now();
        let res = moteur.transcrire(&pcm);
        let dt = t0.elapsed().as_secs_f64();
        somme_s += dt;
        if dt > 3.0 || (idx + 1) % 25 == 0 || idx + 1 == golden.len() {
            eprintln!(
                "  stt [{}/{}] {wav} ({:.2}s, moy {:.3}s) : id={identiques} acc={acceptes}",
                idx + 1,
                golden.len(),
                dt,
                somme_s / (idx + 1) as f64
            );
        }

        if res.texte == py_txt {
            identiques += 1;
            acceptes += 1;
        } else {
            let sim = accord(&res.texte, py_txt);
            if sim >= 0.90 {
                acceptes += 1;
            } else if diffs.len() < 20 {
                diffs.push(format!("{wav} : rust={:?} != py={:?} (accord={sim:.2})", res.texte, py_txt));
            }
        }
    }
    Ok((identiques, acceptes, somme_s / golden.len().max(1) as f64, diffs))
}

/// Exécute `test_cerveau` sur tous les cas uniques de `cas_test_cerveau.json` et écrit `sortie`.
pub fn jouer_cerveau(cfg: &Config, cas_path: &Path, sortie_path: &Path) -> Result<(), String> {
    let cas_data: Value = serde_json::from_str(
        &std::fs::read_to_string(cas_path).map_err(|e| e.to_string())?,
    )
    .map_err(|e| e.to_string())?;
    let mut serveur = crate::cerveau::serveur::ServeurLlama::depuis_config(cfg);
    serveur.demarrer()?;
    let mut client = ClientCerveau::depuis_config(cfg)?;
    let ptok = client.prechauffer()?;
    eprintln!("cerveau préchauffé : prompt_tokens={ptok}");

    let noms_cat = lire_noms_catalogue(cfg);
    let chercheur = |s: &str| app_installee_depuis(&noms_cat, s);

    let mut decisions = serde_json::Map::new();
    let cas = cas_data["cas"].as_array().cloned().unwrap_or_default();
    for (idx, item) in cas.iter().enumerate() {
        let cle = item["cle"].as_str().unwrap_or("").to_string();
        let dicte = item["dicte"].as_str().unwrap_or("");
        let ctx = item["contexte"].as_str().unwrap_or("");
        let tache = item["tache"].as_bool().unwrap_or(false);
        let brut = client.decide_strict(dicte, ctx).ok().flatten();
        let brut_str = client.brut.clone();
        let (dec, motif) = reflechir(&mut client, dicte, ctx, tache, brut, &chercheur, |_| {});
        decisions.insert(
            cle,
            json!({
                "brut": brut_str,
                "decision": dec,
                "motif": motif,
            }),
        );
        if (idx + 1) % 25 == 0 || idx + 1 == cas.len() {
            eprintln!("  cerveau : {}/{}", idx + 1, cas.len());
        }
    }

    if let Some(p) = sortie_path.parent() {
        let _ = std::fs::create_dir_all(p);
    }
    let out = json!({ "test": "test_cerveau", "decisions": decisions });
    std::fs::write(sortie_path, serde_json::to_string_pretty(&out).unwrap())
        .map_err(|e| e.to_string())?;
    Ok(())
}

/// Exécute le banc complet (STT Rust sur les wav en cache + cerveau) et écrit `sortie`.
pub fn jouer_banc(cfg: &Config, cas_path: &Path, sortie_path: &Path) -> Result<(), String> {
    let cas_data: Value = serde_json::from_str(
        &std::fs::read_to_string(cas_path).map_err(|e| e.to_string())?,
    )
    .map_err(|e| e.to_string())?;
    let moteur = MoteurStt::depuis_config(cfg)?;
    moteur.prechauffer();
    let mut serveur = crate::cerveau::serveur::ServeurLlama::depuis_config(cfg);
    serveur.demarrer()?;
    let mut client = ClientCerveau::depuis_config(cfg)?;
    let ptok = client.prechauffer()?;
    eprintln!("banc préchauffé : prompt_tokens={ptok}");

    let noms_cat = lire_noms_catalogue(cfg);
    let chercheur = |s: &str| app_installee_depuis(&noms_cat, s);
    let banc_dir = cfg.racine.join("tests/banc_audio");

    let mut stt_map = serde_json::Map::new();
    let mut decisions = serde_json::Map::new();
    let cas = cas_data["cas"].as_array().cloned().unwrap_or_default();
    for (idx, item) in cas.iter().enumerate() {
        let wav = item["wav"].as_str().unwrap_or("");
        let ctx = item["contexte"].as_str().unwrap_or("");
        let attente = item["attente"].as_bool().unwrap_or(false);
        let mut reader = hound::WavReader::open(banc_dir.join(wav))
            .map_err(|e| format!("wav {wav} : {e}"))?;
        let spec = reader.spec();
        let mut pcm: Vec<f32> = match spec.sample_format {
            hound::SampleFormat::Float => reader.samples::<f32>().map(|s| s.unwrap()).collect(),
            hound::SampleFormat::Int => reader.samples::<i16>().map(|s| s.unwrap() as f32 / 32768.0).collect(),
        };
        if spec.channels > 1 {
            pcm = pcm.chunks(spec.channels as usize).map(|c| c[0]).collect();
        }
        let res = moteur.transcrire(&pcm);
        stt_map.insert(
            wav.to_string(),
            json!({
                "texte": res.texte,
                "temoin": res.temoin,
                "accord": res.accord,
                "motif": res.motif,
            }),
        );
        let cle = json!(["banc_key", &res.texte, ctx, attente]).to_string();
        // Format de clé attendu par rejeu.py : json.dumps([transcript, contexte, bool(attente)], ensure_ascii=False)
        // Note : en Python json.dumps ajoute ", " après les virgules !
        let cle_py = format!(
            "[{}, {}, {}]",
            serde_json::to_string(&res.texte).unwrap(),
            serde_json::to_string(ctx).unwrap(),
            if attente { "true" } else { "false" }
        );
        let _ = cle;
        if !decisions.contains_key(&cle_py) {
            let (dec, motif) = reflechir(&mut client, &res.texte, ctx, attente, None, &chercheur, |_| {});
            decisions.insert(
                cle_py,
                json!({
                    "brut": client.brut,
                    "decision": dec,
                    "motif": motif,
                }),
            );
        }
        if (idx + 1) % 25 == 0 || idx + 1 == cas.len() {
            eprintln!("  banc : {}/{}", idx + 1, cas.len());
        }
    }

    if let Some(p) = sortie_path.parent() {
        let _ = std::fs::create_dir_all(p);
    }
    let out = json!({ "test": "banc", "stt": stt_map, "decisions": decisions });
    std::fs::write(sortie_path, serde_json::to_string_pretty(&out).unwrap())
        .map_err(|e| e.to_string())?;
    Ok(())
}

/// Vérifie 100 % de `fixtures/vues.json` (2 snapshots réels : `rendre_vue` + `trier_pertinents`).
pub fn verifier_vues(cfg: &Config) -> Result<(usize, usize, Vec<String>), String> {
    let p = chemin_sillage(cfg).join("fixtures/vues.json");
    let data: Vec<Value> = serde_json::from_str(
        &std::fs::read_to_string(&p).map_err(|e| format!("lecture {} : {e}", p.display()))?,
    )
    .map_err(|e| e.to_string())?;

    let mut ok = 0usize;
    let mut total = 0usize;
    let mut diffs = Vec::new();

    for snap in &data {
        let nom = snap["snapshot"].as_str().unwrap_or("");
        let o = &snap["observation"];
        let obs = crate::windows::uia::Observation {
            hwnd: o["hwnd"].as_i64().unwrap_or(1) as isize,
            app: o["app"].as_str().unwrap_or("").to_string(),
            titre: o["titre"].as_str().unwrap_or("").to_string(),
            elements: o["elements"]
                .as_array()
                .cloned()
                .unwrap_or_default()
                .into_iter()
                .map(|e| {
                    let r = e["rect"].as_array().cloned().unwrap_or_default();
                    crate::windows::uia::ElementObservation {
                        index: e["index"].as_u64().unwrap_or(0) as usize,
                        ctype: e["type"].as_str().unwrap_or("").to_string(),
                        name: e["name"].as_str().unwrap_or("").to_string(),
                        rect: (
                            r.first().and_then(|x| x.as_i64()).unwrap_or(0) as i32,
                            r.get(1).and_then(|x| x.as_i64()).unwrap_or(0) as i32,
                            r.get(2).and_then(|x| x.as_i64()).unwrap_or(0) as i32,
                            r.get(3).and_then(|x| x.as_i64()).unwrap_or(0) as i32,
                        ),
                        uia: None,
                        actif: e["actif"].as_bool().unwrap_or(false),
                        valeur: e["valeur"].as_f64(),
                        texte: e["texte"].as_str().unwrap_or("").to_string(),
                        focus: e["focus"].as_bool().unwrap_or(false),
                        liste_coupee: e["liste_coupee"].as_bool().unwrap_or(false),
                    }
                })
                .collect(),
            duree_s: 0.0,
            erreur: String::new(),
            total: o["total"].as_u64().unwrap_or(0) as usize,
            non_lues: o["non_lues"].as_u64().unwrap_or(0) as usize,
        };

        let _ = crate::windows::vue::mots_cible("VLC media player");
        for v in snap["vues"].as_array().cloned().unwrap_or_default() {
            total += 1;
            let but = v["but"].as_str().unwrap_or("");
            let max_l = v["max_lignes"].as_u64().unwrap_or(26) as usize;
            let attendu = v["texte"].as_str().unwrap_or("");
            let cible = crate::windows::vue::mots_cible(but);
            let obtenu = crate::windows::vue::rendre_vue(
                &obs,
                max_l,
                but,
                &std::collections::HashSet::new(),
                &std::collections::HashSet::new(),
                &cible,
            );
            if obtenu == attendu {
                ok += 1;
            } else {
                diffs.push(format!("vue {nom} but={but:?} : divergence de texte"));
            }
        }

        for tr in snap["trier_pertinents"].as_array().cloned().unwrap_or_default() {
            total += 1;
            let but = tr["but"].as_str().unwrap_or("");
            let att: Vec<usize> = tr["indices"]
                .as_array()
                .cloned()
                .unwrap_or_default()
                .into_iter()
                .filter_map(|x| x.as_u64().map(|n| n as usize))
                .collect();
            let tries = crate::windows::vue::trier_pertinents(
                &obs,
                but,
                26,
                &std::collections::HashSet::new(),
            );
            let obt: Vec<usize> = tries.iter().map(|e| e.index).collect();
            if obt == att {
                ok += 1;
            } else {
                diffs.push(format!("tri {nom} but={but:?} : rust={obt:?} != py={att:?}"));
            }
        }
    }
    Ok((ok, total, diffs))
}

/// Vérifie 100 % de `fixtures/semantique.json` (51 requêtes apps + 30 requêtes pages Paramètres).
pub fn verifier_semantique(cfg: &Config) -> Result<(usize, usize, Vec<String>), String> {
    let p = chemin_sillage(cfg).join("fixtures/semantique.json");
    let data: Value = serde_json::from_str(
        &std::fs::read_to_string(&p).map_err(|e| format!("lecture {} : {e}", p.display()))?,
    )
    .map_err(|e| e.to_string())?;

    let mut ok = 0usize;
    let mut total = 0usize;
    let mut diffs = Vec::new();

    for item in data["apps"].as_array().cloned().unwrap_or_default() {
        total += 1;
        let query = item["query"].as_str().unwrap_or("");
        let top3 = crate::windows::catalogue::recherche_semantique_apps(&cfg.racine, query, 3);
        let att = item["top"].as_array().cloned().unwrap_or_default();
        let mut match_ok = top3.len() == att.len();
        if match_ok {
            for ((_, sc), a) in top3.iter().zip(att.iter()) {
                let att_sc = a["score"].as_f64().unwrap_or(0.0) as f32;
                if (sc - att_sc).abs() > 0.015 {
                    match_ok = false;
                    break;
                }
            }
        }
        if match_ok {
            ok += 1;
        } else {
            let res_str: Vec<String> = top3
                .iter()
                .map(|(a, s)| format!("{}({:.3})", a.nom, s))
                .collect();
            diffs.push(format!("app query={query:?} : rust={res_str:?} != py={att:?}"));
        }
    }

    for item in data["pages"].as_array().cloned().unwrap_or_default() {
        total += 1;
        let query = item["query"].as_str().unwrap_or("");
        let obt = crate::windows::catalogue::page_parametres(&cfg.racine, query);
        let obt_json = match obt {
            Some((n, u)) => json!([n, u]),
            None => Value::Null,
        };
        if obt_json == item["sortie"] {
            ok += 1;
        } else {
            diffs.push(format!(
                "page query={query:?} : rust={obt_json} != py={}",
                item["sortie"]
            ));
        }
    }
    Ok((ok, total, diffs))
}

/// Exécute `test_vues_reelles` côté navigation cerveau et écrit `sortie` pour `rejeu.py juge vues`.
pub fn jouer_vues(cfg: &Config, cas_path: &Path, sortie_path: &Path) -> Result<(), String> {
    let cas_data: Value = serde_json::from_str(
        &std::fs::read_to_string(cas_path).map_err(|e| e.to_string())?,
    )
    .map_err(|e| e.to_string())?;
    let mut serveur = crate::cerveau::serveur::ServeurLlama::depuis_config(cfg);
    serveur.demarrer()?;
    let mut client = ClientCerveau::depuis_config(cfg)?;
        let _ = client.prechauffer()?;

    let mut navigations = serde_json::Map::new();
    let cas = cas_data["cas"].as_array().cloned().unwrap_or_default();
    for (idx, item) in cas.iter().enumerate() {
        let cle = item["cle"].as_str().unwrap_or("").to_string();
        let but = item["but"].as_str().unwrap_or("");
        let fait: Vec<String> = item["fait"]
            .as_array()
            .cloned()
            .unwrap_or_default()
            .into_iter()
            .filter_map(|v| v.as_str().map(|s| s.to_string()))
            .collect();
        let vue = item["vue"].as_str().unwrap_or("");
        let curseur = item["curseur"].as_bool().unwrap_or(false);
        let brut = client.naviguer(but, &fait, vue, curseur).ok().flatten();
        navigations.insert(
            cle,
            json!({
                "brut": client.brut,
                "decision": brut,
            }),
        );
        if (idx + 1) % 10 == 0 || idx + 1 == cas.len() {
            eprintln!("  vues : {}/{}", idx + 1, cas.len());
        }
    }
    if let Some(p) = sortie_path.parent() {
        let _ = std::fs::create_dir_all(p);
    }
    let out = json!({ "test": "vues", "navigations": navigations });
    std::fs::write(sortie_path, serde_json::to_string_pretty(&out).unwrap())
        .map_err(|e| e.to_string())?;
    Ok(())
}

#[allow(dead_code)]
fn _unused_hashmap() -> HashMap<String, String> {
    HashMap::new()
}
