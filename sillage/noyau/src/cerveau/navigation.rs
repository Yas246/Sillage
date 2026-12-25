//! Boucle de navigation Windows (`observer -> decider -> agir -> verifier`).
//! Port exact de `Agent.boucle_navigation` (`src/agent.py` l. 641-1017).

use std::collections::HashSet;
use std::time::{Duration, Instant};

use serde_json::{json, Value};

use crate::cerveau::ancrage::plan::sens_du_but;
use crate::cerveau::ancrage::texte::texte_ancre;
use crate::cerveau::client::ClientCerveau;
use crate::evenements::Confirmateur;
use crate::texte::mots;
use crate::windows::apps::fenetres_de_app;
use crate::windows::clavier::clavier_vers;
use crate::windows::fenetres::{
    classe_fenetre, est_agrandie, est_blocnotes, est_fenetre, hwnds_de_process, nom_processus,
    operation_fenetre_hwnd, racine as racine_fenetre, titre_fenetre,
};
use crate::windows::garde::{blocnotes_touche_refusee, preparer_blocnotes};
use crate::windows::premier_plan::ContexteWindows;
use crate::windows::uia::{cliquer_element, dangereux_nom, observer, regler_element, Observation};
use crate::windows::vue::{
    cible_active, curseur_affiche, element_choisi, empreinte, fmt_g, meme_nom_elargi, mots_cible,
    porte, rendre_vue, recherche_page, verbe_cherche,
};

fn cle_el(ctype: &str, nom: &str) -> (String, String) {
    (ctype.to_string(), nom.chars().take(60).collect())
}

fn noms_obs(obs: &Observation) -> HashSet<(String, String)> {
    obs.elements
        .iter()
        .map(|e| cle_el(&e.ctype, &e.name))
        .collect()
}

fn est_navigable(ctype: &str) -> bool {
    matches!(
        ctype,
        "ListItem" | "Button" | "Hyperlink" | "TabItem" | "MenuItem" | "TreeItem" | "DataItem"
    )
}

fn est_bascule(ctype: &str) -> bool {
    matches!(ctype, "CheckBox" | "RadioButton" | "MenuItem" | "TreeItem")
}

/// Bouton « Ouvrir navigation » : présent seulement quand le volet de navigation des Paramètres
/// est replié (fenêtre trop étroite), et les noms des sections sont alors absents de l'écran.
fn bouton_volet_replie(obs: &Observation) -> Option<crate::windows::uia::ElementObservation> {
    obs.elements
        .iter()
        .find(|e| {
            let n = e.name.trim().to_lowercase();
            e.ctype == "Button" && (n == "ouvrir navigation" || n == "open navigation")
        })
        .cloned()
}

/// Boucle complète de navigation dans une fenêtre Windows.
#[allow(clippy::too_many_arguments)]
pub fn boucle_navigation(
    client: &mut ClientCerveau,
    ctx: &mut ContexteWindows,
    but: &str,
    mut hwnd: isize,
    app: &str,
    max_etapes: usize,
    delai_max_s: f64,
    confirmateur: &dyn Confirmateur,
    mut journal: impl FnMut(&str),
) -> Value {
    if hwnd == 0 || !est_fenetre(hwnd) {
        return json!({"ok": false, "message": "fenêtre introuvable pour cette navigation", "fait": []});
    }
    let t0 = Instant::now();

    let regarder = |ctx: &ContexteWindows,
                    racine: &std::path::Path,
                    hwnd: &mut isize,
                    avant: Option<&crate::windows::vue::Empreinte>,
                    mut delai: f64,
                    calmer: f64,
                    journal: &mut dyn FnMut(&str)| -> Observation {
        if ctx.age_ouverture_s(*hwnd) < 15.0 {
            delai = delai.max(8.0);
        }
        let debut = Instant::now();
        let mut obs = observer(Some(*hwnd), 900, 3.0, 60, true);
        while debut.elapsed().as_secs_f64() < delai
            && (obs.elements.len() < 5
                || avant.map(|a| empreinte(&obs) == *a).unwrap_or(false))
        {
            std::thread::sleep(Duration::from_millis(150));
            if !app.is_empty() && obs.elements.len() < 5 {
                let hs = fenetres_de_app(ctx, racine, app);
                if let Some(&h0) = hs.first() {
                    if *hwnd != h0 {
                        journal(&format!(
                            "nav : fenêtre retrouvée ({hwnd} -> {h0}) pour « {app} »"
                        ));
                        *hwnd = h0;
                    }
                }
            }
            obs = observer(Some(*hwnd), 900, 3.0, 60, true);
        }
        let fin = Instant::now() + Duration::from_secs_f64(calmer);
        let mut prec = empreinte(&obs);
        while Instant::now() < fin {
            std::thread::sleep(Duration::from_millis(350));
            let neuve = observer(Some(*hwnd), 900, 3.0, 60, true);
            if neuve.elements.len() >= 5 && empreinte(&neuve) == prec {
                break;
            }
            prec = empreinte(&neuve);
            obs = neuve;
        }
        if obs.elements.len() < 5 {
            let h = *hwnd;
            journal(&format!(
                "nav : écran peu lisible | fenêtre {} « {} » « {} » | {} éléments | erreur={:?}",
                h,
                classe_fenetre(h),
                titre_fenetre(h).chars().take(30).collect::<String>(),
                obs.elements.len(),
                obs.erreur
            ));
        }
        obs
    };

    let cible = match client.extraire_cible(but) {
        Ok(c) => c,
        Err(e) => {
            journal(&format!("ERREUR cerveau (cible) : {e}"));
            return json!({
                "ok": false,
                "message": "le cerveau n'a pas répondu, je n'ai rien fait",
                "fait": [],
            });
        }
    };
    journal(&format!(
        "nav cible=« {cible} » ({:.2}s)",
        client.duree_s
    ));

    let mut fait: Vec<String> = Vec::new();
    let mut deja_vus: HashSet<(String, String)> = HashSet::new();
    let mut sans_effet: HashSet<(String, String)> = HashSet::new();
    let mut clics_souris: HashSet<(String, String)> = HashSet::new();
    let mut gestes: HashSet<(String, String)> = HashSet::new();
    let mut cliques: Vec<String> = Vec::new();
    let destructeur = crate::windows::vue::but_destructeur(but);

    let arrete = |fait: &[String]| -> String {
        if fait.is_empty() {
            format!("je me suis arrêté avant de {but} : rien n'a été lancé")
        } else {
            let j: String = fait.join(" ; ").chars().take(160).collect();
            format!(
                "« {but} » : je me suis arrêté, aucune commande destructrice n'a été confirmée (gestes faits : {j})"
            )
        }
    };

    let mut cherches: HashSet<String> = HashSet::new();

    let mut obs = regarder(ctx, &client.cfg.racine, &mut hwnd, None, 4.0, 2.5, &mut journal);
    if obs.elements.is_empty() {
        obs = regarder(ctx, &client.cfg.racine, &mut hwnd, None, 8.0, 2.5, &mut journal);
        if obs.elements.is_empty() {
            journal("nav : écran illisible, je m'arrête sans rien demander au cerveau");
            return json!({
                "ok": false,
                "message": format!("je n'ai pas pu lire la fenêtre pour « {but} » : rien fait"),
                "fait": fait,
            });
        }
    }

    // Écart avec la référence (ECARTS.md) : une fenêtre des Paramètres trop étroite replie le
    // volet de navigation, les sections disparaissent de l'écran et aucun clic ne mène au but.
    // On l'agrandit ; si le volet reste replié (écran étroit, portrait), on l'ouvre.
    let cadre = racine_fenetre(hwnd);
    let parametres = hwnds_de_process("SystemSettings.exe")
        .iter()
        .any(|&h| h == hwnd || racine_fenetre(h) == cadre)
        || nom_processus(hwnd).eq_ignore_ascii_case("SystemSettings.exe");
    if bouton_volet_replie(&obs).is_some() && !parametres {
        journal(&format!(
            "nav : volet replié dans une fenêtre qui n'est pas celle des Paramètres ({hwnd}, « {} »)",
            classe_fenetre(hwnd)
        ));
    }
    if bouton_volet_replie(&obs).is_some() && parametres {
        if !est_agrandie(cadre) {
            journal("nav : volet de navigation replié, fenêtre des Paramètres agrandie");
            operation_fenetre_hwnd(cadre, "maximize");
            let avant = empreinte(&obs);
            obs = regarder(ctx, &client.cfg.racine, &mut hwnd, Some(&avant), 3.0, 2.5, &mut journal);
        }
        if let Some(bouton) = bouton_volet_replie(&obs) {
            journal("nav : volet toujours replié (écran étroit), clic sur « Ouvrir navigation »");
            let avant = empreinte(&obs);
            if cliquer_element(ctx, &bouton, &obs, false, "", confirmateur).starts_with("clic (") {
                obs = regarder(ctx, &client.cfg.racine, &mut hwnd, Some(&avant), 3.0, 2.5, &mut journal);
            }
        }
        if obs.elements.is_empty() {
            return json!({
                "ok": false,
                "message": format!("je n'ai pas pu lire la fenêtre pour « {but} » : rien fait"),
                "fait": fait,
            });
        }
    }

    let mut avant_geste: Option<HashSet<(String, String)>> = None;

    for _ in 0..max_etapes {
        if t0.elapsed().as_secs_f64() > delai_max_s {
            journal("navigation : délai dépassé");
            return json!({"ok": false, "message": "navigation trop longue, je m'arrête", "fait": fait});
        }
        if !cible.is_empty() && cible_active(&cible, &obs, &fait, but) {
            journal(&format!("navigation ok (cible active) : {but}"));
            return json!({"ok": true, "message": format!("{but} : fait"), "fait": fait, "hwnd": hwnd});
        }

        // Recherche dans une liste coupée
        if let Some((champ, texte)) = recherche_page(&obs, &cible, &cherches) {
            let champ_clone = champ.clone();
            let titre_obs = obs.titre.clone();
            journal(&format!(
                "nav : liste coupée et « {texte} » absent des lignes lues -> recherche tapée dans « {} »",
                champ_clone.name
            ));
            deja_vus.insert(cle_el(&champ_clone.ctype, &champ_clone.name));
            if cliquer_element(ctx, &champ_clone, &obs, false, "", confirmateur)
                .starts_with("clic (")
            {
                if clavier_vers(ctx, hwnd, "", "^a", &titre_obs, false).is_ok()
                    && clavier_vers(ctx, hwnd, &texte, "", &titre_obs, false).is_ok()
                {
                    cherches.insert(texte.clone());
                    let cn30: String = champ_clone.name.chars().take(30).collect();
                    fait.push(format!("recherche « {texte} » tapée dans « {cn30} »"));
                    avant_geste = Some(noms_obs(&obs));
                    obs = regarder(ctx, &client.cfg.racine, &mut hwnd, None, 0.8, 3.0, &mut journal);
                    if obs.elements.is_empty() {
                        obs = regarder(ctx, &client.cfg.racine, &mut hwnd, None, 3.0, 2.5, &mut journal);
                        if obs.elements.is_empty() {
                            return json!({
                                "ok": false,
                                "message": "la fenêtre est devenue illisible : je m'arrête",
                                "fait": fait,
                            });
                        }
                    }
                    continue;
                }
            }
        }

        let apparus: HashSet<(String, String)> = match avant_geste {
            None => HashSet::new(),
            Some(ref prev) => noms_obs(&obs).difference(prev).cloned().collect(),
        };
        let vue = rendre_vue(
            &obs,
            client.max_lignes,
            if cible.is_empty() { but } else { &cible },
            &deja_vus,
            &apparus,
            &mots_cible(&cible),
        );
        journal(&format!("nav vue :\n{vue}\nnav (fin de la vue)"));

        let d = match client.naviguer(but, &fait, &vue, curseur_affiche(&obs)) {
            Ok(Some(v)) => v,
            Ok(None) => {
                return json!({"ok": false, "message": "réponse du cerveau illisible, j'arrête", "fait": fait});
            }
            Err(e) => {
                journal(&format!("ERREUR cerveau (navigation) : {e}"));
                return json!({
                    "ok": false,
                    "message": "le cerveau n'a pas pu lire l'écran, je m'arrête (rien d'autre fait)",
                    "fait": fait,
                });
            }
        };
        journal(&format!(
            "nav action brut={:?} ({:.2}s, écran {:.2}s) fait={fait:?}",
            client.brut, client.duree_s, obs.duree_s
        ));

        let decision = d.get("decision").and_then(|v| v.as_str()).unwrap_or("");
        match decision {
            "done" => {
                if destructeur {
                    return json!({"ok": false, "message": arrete(&fait), "fait": fait});
                }
                journal(&format!("navigation ok (done) : {but}"));
                return json!({"ok": true, "message": format!("{but} : fait"), "fait": fait, "hwnd": hwnd});
            }
            "impossible" => {
                let say = d.get("say").and_then(|v| v.as_str()).unwrap_or("");
                let msg = if say.is_empty() {
                    format!("je n'ai pas trouvé comment {but}")
                } else {
                    say.to_string()
                };
                return json!({"ok": false, "message": msg, "fait": fait});
            }
            "wait" => {
                let say = d.get("say").and_then(|v| v.as_str()).unwrap_or("");
                let wait = if say.is_empty() {
                    "une information dictée".to_string()
                } else {
                    say.to_string()
                };
                return json!({"ok": true, "wait": wait, "message": say, "fait": fait});
            }
            "click" => {
                let n = d.get("n").and_then(|v| v.as_u64()).map(|x| x as usize);
                let nom_d = d.get("nom").and_then(|v| v.as_str()).unwrap_or("");
                let Some(el_init) = element_choisi(&obs, n, nom_d).cloned() else {
                    let num = n.map(|x| x.to_string()).unwrap_or_else(|| "?".into());
                    fait.push(format!("le numéro {num} n'existe pas dans la liste"));
                    continue;
                };
                let mut el = el_init;
                let mut cle = cle_el(&el.ctype, &el.name);
                let mc_cible = mots_cible(&cible);

                if sans_effet.contains(&cle) {
                    let nom60: String = if !nom_d.is_empty() { nom_d } else { &el.name }
                        .chars()
                        .take(60)
                        .collect();
                    let candidats: Vec<&crate::windows::uia::ElementObservation> = obs
                        .elements
                        .iter()
                        .filter(|e| {
                            !deja_vus.contains(&cle_el(&e.ctype, &e.name))
                                && est_navigable(&e.ctype)
                                && meme_nom_elargi(&nom60, &e.name)
                        })
                        .collect();
                    let mut autre = candidats
                        .iter()
                        .find(|e| mots(&e.name) == mots(&nom60))
                        .copied()
                        .cloned();
                    let porte_cible =
                        !cible.is_empty() && !destructeur && porte(&el.name, &mc_cible);
                    if autre.is_none() && porte_cible && clics_souris.contains(&cle) {
                        journal(&format!(
                            "nav : « {} » porte la cible et ne réagit à aucun clic -> déjà fait",
                            el.name.chars().take(40).collect::<String>()
                        ));
                        return json!({"ok": true, "message": format!("{but} : déjà fait"), "fait": fait, "hwnd": hwnd});
                    }
                    if autre.is_none() && !porte_cible {
                        autre = candidats.first().copied().cloned();
                    }
                    if let Some(a) = autre {
                        journal(&format!(
                            "nav : « {} » sans effet, essai de l'homonyme {} « {} »",
                            el.name.chars().take(40).collect::<String>(),
                            a.ctype,
                            a.name.chars().take(40).collect::<String>()
                        ));
                        el = a;
                        cle = cle_el(&el.ctype, &el.name);
                    } else if clics_souris.contains(&cle) {
                        return json!({
                            "ok": false,
                            "message": format!(
                                "bloqué sur « {but} » : le clic sur « {} » ne fait rien",
                                el.name.chars().take(40).collect::<String>()
                            ),
                            "fait": fait,
                        });
                    }
                }

                if deja_vus.contains(&cle) && !sans_effet.contains(&cle) {
                    if !cible.is_empty() && !destructeur && porte(&el.name, &mc_cible) {
                        journal(&format!(
                            "nav : « {} » est la cible et elle est cliquée -> terminé",
                            el.name.chars().take(40).collect::<String>()
                        ));
                        return json!({"ok": true, "message": format!("{but} : fait"), "fait": fait, "hwnd": hwnd});
                    }
                    let msg = if destructeur {
                        arrete(&fait)
                    } else {
                        format!("je n'ai pas réussi à {but} (le cerveau recommence le même clic)")
                    };
                    return json!({"ok": false, "message": msg, "fait": fait});
                }

                let souris = sans_effet.contains(&cle);
                let avant = empreinte(&obs);
                avant_geste = Some(noms_obs(&obs));
                let el40: String = el.name.chars().take(40).collect();
                journal(&format!(
                    "nav clic n={} {} « {} »{}",
                    el.index,
                    el.ctype,
                    el.name.chars().take(50).collect::<String>(),
                    if souris { " (souris)" } else { "" }
                ));
                let dangereux = dangereux_nom(&el.name);
                let ctx_ligne = if dangereux {
                    cliques.last().map(|s| s.as_str()).unwrap_or("")
                } else {
                    ""
                };
                let msg = cliquer_element(ctx, &el, &obs, souris, ctx_ligne, confirmateur);
                deja_vus.insert(cle.clone());

                if !msg.starts_with("clic (") {
                    if dangereux {
                        if el.ctype == "MenuItem" {
                            if let Some(dernier) = cliques.last() {
                                let d60: String = dernier.chars().take(60).collect();
                                if let Some(ouvreur) = obs
                                    .elements
                                    .iter()
                                    .find(|e| e.name.chars().take(60).collect::<String>() == d60
                                        && !dangereux_nom(&e.name))
                                {
                                    journal(&format!(
                                        "nav : menu refermé (re-clic sur « {} »)",
                                        ouvreur.name.chars().take(40).collect::<String>()
                                    ));
                                    let _ = cliquer_element(ctx, ouvreur, &obs, false, "", confirmateur);
                                }
                            }
                        }
                        fait.push(format!("refusé : clic sur « {el40} »"));
                    }
                    return json!({"ok": false, "message": msg, "fait": fait});
                }

                if el.ctype == "Edit" {
                    fait.push(format!("clic sur « {el40} »"));
                    cliques.push(el.name.clone());
                    continue;
                }

                if dangereux {
                    let passe = cliques.iter().any(|n| porte(n, &mc_cible))
                        || (cliques.is_empty()
                            && obs
                                .elements
                                .iter()
                                .any(|e| porte(&e.name, &mc_cible) && !e.liste_coupee));
                    if !passe {
                        let der = cliques
                            .last()
                            .map(|s| s.chars().take(40).collect::<String>())
                            .unwrap_or_else(|| "?".into());
                        journal(&format!(
                            "nav : clic destructeur REFUSÉ, le parcours n'a pas passé par « {cible} » (cliqués : {cliques:?})"
                        ));
                        return json!({
                            "ok": false,
                            "message": format!(
                                "je n'ai rien lancé : « {but} » alors que le menu ouvert est celui de « {der} »"
                            ),
                            "fait": fait,
                        });
                    }
                    journal(&format!(
                        "navigation : action destructrice confirmée et faite : « {el40} »"
                    ));
                    fait.push(format!("clic confirmé sur « {el40} »"));
                    return json!({
                        "ok": true,
                        "message": format!("{but} : lancé. Windows peut demander une dernière confirmation dans sa fenêtre."),
                        "fait": fait,
                        "hwnd": hwnd,
                    });
                }

                obs = regarder(ctx, &client.cfg.racine, &mut hwnd, Some(&avant), 4.0, 2.5, &mut journal);
                if souris {
                    clics_souris.insert(cle.clone());
                } else if empreinte(&obs) == avant
                    && !msg.contains("(toggle)")
                    && !est_bascule(&el.ctype)
                {
                    let actuel = obs
                        .elements
                        .iter()
                        .find(|e| cle_el(&e.ctype, &e.name) == cle)
                        .cloned();
                    if let Some(act) = actuel {
                        if ctx.age_ouverture_s(hwnd) < 15.0 {
                            let tard = regarder(ctx, &client.cfg.racine, &mut hwnd, Some(&avant), 4.0, 2.5, &mut journal);
                            if empreinte(&tard) != avant {
                                journal(&format!(
                                    "nav : « {el40} » : le clic sémantique a pris, avec du retard"
                                ));
                                obs = tard;
                                fait.push(format!("clic (retardé) sur « {el40} »"));
                                cliques.push(el.name.clone());
                                continue;
                            }
                        }
                        journal(&format!(
                            "nav : « {el40} » sans effet au clic sémantique, vrai clic souris"
                        ));
                        clics_souris.insert(cle.clone());
                        let msg2 = cliquer_element(ctx, &act, &obs, true, "", confirmateur);
                        if !msg2.starts_with("clic (") {
                            journal(&format!(
                                "nav : pas de premier plan pour « {el40} », second essai du clic sémantique"
                            ));
                            clics_souris.remove(&cle);
                            let msg3 = cliquer_element(ctx, &act, &obs, false, "", confirmateur);
                            if !msg3.starts_with("clic (") {
                                let tard = regarder(ctx, &client.cfg.racine, &mut hwnd, Some(&avant), 3.0, 2.5, &mut journal);
                                if empreinte(&tard) == avant {
                                    return json!({"ok": false, "message": msg3, "fait": fait});
                                }
                                msg3
                            } else {
                                msg3
                            };
                            obs = regarder(ctx, &client.cfg.racine, &mut hwnd, Some(&avant), 3.0, 2.5, &mut journal);
                        } else {
                            obs = regarder(ctx, &client.cfg.racine, &mut hwnd, Some(&avant), 4.0, 2.5, &mut journal);
                        }
                    }
                }

                if empreinte(&obs) == avant {
                    fait.push(format!("clic sur « {el40} » (sans effet)"));
                    sans_effet.insert(cle);
                } else {
                    fait.push(format!("clic sur « {el40} »"));
                    cliques.push(el.name.clone());
                }
            }
            "keys" | "type" => {
                let keys = d.get("keys").and_then(|v| v.as_str()).unwrap_or("");
                let txt = d.get("text").and_then(|v| v.as_str()).unwrap_or("");
                let geste = if decision == "keys" {
                    ("keys".to_string(), keys.to_string())
                } else {
                    ("type".to_string(), txt.to_string())
                };
                if decision == "type" && !texte_ancre(txt, but, 0.6) {
                    let t40: String = txt.chars().take(40).collect();
                    let t30: String = txt.chars().take(30).collect();
                    journal(&format!("nav : frappe refusée, texte absent du but : « {t40} »"));
                    fait.push(format!("frappe refusée : « {t30} » n'est pas dans le but"));
                    continue;
                }
                if gestes.contains(&geste) {
                    if destructeur {
                        return json!({"ok": false, "message": arrete(&fait), "fait": fait});
                    }
                    journal("nav : geste clavier déjà fait, le cerveau le re-demande -> terminé");
                    return json!({"ok": true, "message": format!("{but} : fait"), "fait": fait, "hwnd": hwnd});
                }
                if destructeur {
                    let g30: String = geste.1.chars().take(30).collect();
                    if !confirmateur.confirmer(
                        &format!("{decision} ({g30}) pour « {but} »"),
                        Duration::from_secs(30),
                    ) {
                        return json!({
                            "ok": false,
                            "message": format!("frappe refusée : « {but} » demande une confirmation"),
                            "fait": fait,
                        });
                    }
                }
                avant_geste = Some(noms_obs(&obs));
                let mut onglet_prec: Option<String> = None;
                if decision == "type" && est_blocnotes(hwnd) {
                    match preparer_blocnotes(ctx, hwnd) {
                        Ok(p) => onglet_prec = Some(p),
                        Err(m) => {
                            journal(&format!("nav : {m}"));
                            return json!({"ok": false, "message": m, "fait": fait});
                        }
                    }
                }
                if decision == "keys" {
                    let refus = blocnotes_touche_refusee(ctx, hwnd, keys);
                    if !refus.is_empty() {
                        journal(&format!("nav : {refus}"));
                        return json!({"ok": false, "message": refus, "fait": fait});
                    }
                }
                if let Err(m) = clavier_vers(ctx, hwnd, txt, keys, &obs.titre, false) {
                    return json!({"ok": false, "message": m, "fait": fait});
                }
                if let Some(prec) = onglet_prec {
                    ctx.blocnotes_onglet.insert(hwnd, format!("{prec}{txt}"));
                }
                gestes.insert(geste);
                if decision == "keys" {
                    fait.push(format!("raccourci {keys}"));
                } else {
                    fait.push("texte tapé".to_string());
                }
                obs = regarder(ctx, &client.cfg.racine, &mut hwnd, None, 0.8, 3.0, &mut journal);
            }
            "regler" => {
                let n = d.get("n").and_then(|v| v.as_u64()).map(|x| x as usize);
                let nom_d = d.get("nom").and_then(|v| v.as_str()).unwrap_or("");
                let mut el_opt = element_choisi(&obs, n, nom_d).cloned();
                if let Some(ref e) = el_opt {
                    if e.ctype != "Slider" {
                        el_opt = obs
                            .elements
                            .iter()
                            .find(|e| e.ctype == "Slider" && crate::windows::vue::nom_dans(nom_d, &e.name))
                            .cloned();
                    }
                }
                let Some(el) = el_opt else {
                    if let Some(vise) = n.and_then(|idx| obs.element(idx)) {
                        deja_vus.insert(cle_el(&vise.ctype, &vise.name));
                    }
                    fait.push(format!("aucun curseur ne correspond à « {nom_d} »"));
                    continue;
                };
                let mut valeur = d.get("valeur").and_then(|v| v.as_f64()).unwrap_or(0.0);
                let sens = sens_du_but(but);
                if !sens.is_empty() {
                    if let Some(act) = el.valeur {
                        if (valeur - act).abs() > 1e-6 {
                            let contraire = if sens == "baisser" {
                                valeur > act
                            } else {
                                valeur < act
                            };
                            if contraire {
                                let dir = if sens == "baisser" {
                                    "PLUS PETIT"
                                } else {
                                    "PLUS GRAND"
                                };
                                let indice = format!(
                                    "\n(valeur ACTUELLE de « {} » : {} ; « {sens} » veut dire un nombre {dir} que {})",
                                    el.name,
                                    fmt_g(act),
                                    fmt_g(act)
                                );
                                let d2 = client
                                    .naviguer(but, &fait, &format!("{vue}{indice}"), true)
                                    .ok()
                                    .flatten()
                                    .unwrap_or_else(|| json!({}));
                                let v2 = d2.get("valeur").and_then(|v| v.as_f64());
                                let encore = v2
                                    .map(|x| {
                                        if sens == "baisser" {
                                            x > act
                                        } else {
                                            x < act
                                        }
                                    })
                                    .unwrap_or(true);
                                if d2.get("decision").and_then(|v| v.as_str()) == Some("regler")
                                    && !encore
                                    && v2.is_some()
                                {
                                    valeur = v2.unwrap();
                                } else {
                                    return json!({
                                        "ok": false,
                                        "message": format!(
                                            "je n'ai pas touché à « {} » : {but} alors qu'elle est déjà à {}",
                                            el.name,
                                            fmt_g(act)
                                        ),
                                        "fait": fait,
                                    });
                                }
                            }
                        }
                    }
                }
                journal(&format!(
                    "nav regler n={} « {} » {:?} -> {valeur}",
                    el.index,
                    el.name.chars().take(50).collect::<String>(),
                    el.valeur
                ));
                avant_geste = Some(noms_obs(&obs));
                let msg = regler_element(ctx, &el, &obs, valeur);
                if msg.starts_with("déjà à") {
                    return json!({"ok": true, "message": msg, "fait": fait, "hwnd": hwnd});
                }
                if !msg.starts_with("réglage de") {
                    return json!({"ok": false, "message": msg, "fait": fait});
                }
                fait.push(msg);
                obs = regarder(ctx, &client.cfg.racine, &mut hwnd, None, 0.4, 2.0, &mut journal);
            }
            autre => {
                return json!({
                    "ok": false,
                    "message": format!("décision de navigation inconnue : {autre}"),
                    "fait": fait,
                });
            }
        }
    }

    let _ = verbe_cherche;
    json!({
        "ok": false,
        "message": format!("je me suis arrêté : « {but} » non atteint après {max_etapes} gestes"),
        "fait": fait,
    })
}
