//! Commandes média : volume système global, vraie sourdine (niveau conservé),
//! pilotage clavier de Spotify (avec mise au premier plan vérifiée).

use std::time::{Duration, Instant};

use windows::Win32::UI::Input::KeyboardAndMouse::{
    keybd_event, KEYEVENTF_KEYUP, VK_VOLUME_DOWN, VK_VOLUME_UP,
};

use crate::windows::clavier::envoyer_touches;
use crate::windows::fenetres::{
    est_devant, est_fenetre, nom_processus, premier_plan_hwnd,
};
use crate::windows::premier_plan::{mettre_avant, ContexteWindows};
use crate::windows::systeme::son::mettre_en_sourdine;
use crate::windows::uia::{cliquer_bouton_lecture, lever_lecteur_ecran};

fn est_app_volume_systeme(app: &str) -> bool {
    matches!(
        app.trim().to_lowercase().as_str(),
        "windows" | "systeme" | "système" | "pc" | "ordinateur" | "global"
    )
}

fn touches_volume_systeme(augmenter: bool, n: i32) {
    let vk = if augmenter { VK_VOLUME_UP } else { VK_VOLUME_DOWN };
    for _ in 0..n.max(1) {
        unsafe {
            keybd_event(vk.0 as u8, 0, Default::default(), 0);
            keybd_event(vk.0 as u8, 0, KEYEVENTF_KEYUP, 0);
        }
        std::thread::sleep(Duration::from_millis(80));
    }
}

fn sourdine(muet: bool) -> String {
    match mettre_en_sourdine(muet) {
        Err(e) => format!(
            "impossible de {} le son : {e}",
            if muet { "couper" } else { "rétablir" }
        ),
        Ok((deja, etat, _)) => {
            if etat != muet {
                format!(
                    "la sourdine n'a pas pu être {}",
                    if muet { "mise" } else { "retirée" }
                )
            } else if deja {
                if muet {
                    "le son est déjà coupé".to_string()
                } else {
                    "le son n'était pas coupé".to_string()
                }
            } else if muet {
                "je coupe le son (sourdine)".to_string()
            } else {
                "je remets le son".to_string()
            }
        }
    }
}

fn app_deja_au_premier_plan(nom_app: &str, exe_cible: &str) -> bool {
    if exe_cible.is_empty() {
        return false;
    }
    let hwnd = premier_plan_hwnd();
    if hwnd == 0 {
        return false;
    }
    nom_processus(hwnd).eq_ignore_ascii_case(exe_cible) && !nom_app.is_empty()
}

/// Exécute une commande média (`op`, `query`, `app`, `steps`).
/// `fn_spotify_hwnd` trouve ou ouvre Spotify et retourne `(hwnd, exe_cible)`.
pub fn executer_media(
    ctx: &mut ContexteWindows,
    op: &str,
    query: &str,
    app: &str,
    steps: i32,
    fn_trouver_spotify: impl FnOnce(&str) -> Option<(isize, String)>,
) -> String {
    let op = op.trim().to_lowercase();
    let app_norm = {
        let a = app.trim().to_lowercase();
        if a.is_empty() {
            "spotify".to_string()
        } else {
            a
        }
    };

    if op == "volume_up" && est_app_volume_systeme(&app_norm) {
        touches_volume_systeme(true, steps.max(1));
        return "j'augmente le volume Windows".into();
    }
    if op == "volume_down" && est_app_volume_systeme(&app_norm) {
        touches_volume_systeme(false, steps.max(1));
        return "je baisse le volume Windows".into();
    }
    if op == "sound_off" && est_app_volume_systeme(&app_norm) {
        return sourdine(true);
    }
    if op == "sound_on" && est_app_volume_systeme(&app_norm) {
        return sourdine(false);
    }

    if !matches!(app_norm.as_str(), "spotify" | "") {
        return format!(
            "je ne sais piloter que Spotify au clavier (demandé : {app_norm}) : rien envoyé"
        );
    }

    let hwnd_cible: isize;
    let mut exe_spotify = "Spotify.exe".to_string();
    if !app_deja_au_premier_plan("spotify", &exe_spotify) {
        if let Some((h, exe)) = fn_trouver_spotify("spotify") {
            hwnd_cible = h;
            if !exe.is_empty() {
                exe_spotify = exe;
            }
            let _ = mettre_avant(hwnd_cible, 2.5);
            std::thread::sleep(Duration::from_millis(250));
        } else {
            return "spotify n'est pas au premier plan : je n'envoie pas de touches à l'aveugle"
                .into();
        }
    } else {
        hwnd_cible = premier_plan_hwnd();
    }

    let verifier_et_envoyer = |seq: &str| -> Result<(), String> {
        if hwnd_cible != 0
            && (!est_fenetre(hwnd_cible) || !est_devant(hwnd_cible))
            && nom_processus(premier_plan_hwnd()) != exe_spotify
        {
            return Err("le focus a changé pendant la commande, frappe interrompue".into());
        }
        envoyer_touches(seq)
    };

    match op.as_str() {
        "search" => {
            let mut q = query.trim().to_string();
            if q.is_empty() {
                return "recherche vide".into();
            }
            if matches!(
                q.to_lowercase().as_str(),
                "cette chanson" | "cette musique" | "la chanson" | "ça" | "ca"
            ) && !ctx.derniere_recherche.is_empty()
            {
                q = ctx.derniere_recherche.clone();
            }
            if let Err(e) = verifier_et_envoyer("^k") {
                return format!("commande interrompue : {e}");
            }
            std::thread::sleep(Duration::from_millis(300));
            if let Err(e) = verifier_et_envoyer(&q) {
                return format!("commande interrompue : {e}");
            }
            std::thread::sleep(Duration::from_millis(700));
            if let Err(e) = verifier_et_envoyer("{ENTER}") {
                return format!("commande interrompue : {e}");
            }
            std::thread::sleep(Duration::from_millis(1200));
            lever_lecteur_ecran(true);
            std::thread::sleep(Duration::from_millis(800));
            let clic_ok = cliquer_bouton_lecture(300);
            lever_lecteur_ecran(false);
            if !clic_ok {
                if let Err(e) = verifier_et_envoyer("{ENTER}") {
                    return format!("commande interrompue : {e}");
                }
            }
            ctx.derniere_recherche = q.clone();
            format!("je cherche et lance « {q} » dans {app_norm}")
        }
        "play" | "pause" | "toggle" => {
            if let Err(e) = verifier_et_envoyer("{ESC}") {
                return format!("commande interrompue : {e}");
            }
            std::thread::sleep(Duration::from_millis(200));
            if let Err(e) = verifier_et_envoyer("{SPACE}") {
                return format!("commande interrompue : {e}");
            }
            "lecture / pause".into()
        }
        "next" => match verifier_et_envoyer("^{RIGHT}") {
            Ok(()) => "piste suivante".into(),
            Err(e) => format!("commande interrompue : {e}"),
        },
        "prev" => match verifier_et_envoyer("^{LEFT}") {
            Ok(()) => "piste précédente".into(),
            Err(e) => format!("commande interrompue : {e}"),
        },
        "volume_up" => {
            for _ in 0..steps.max(1) {
                if let Err(e) = verifier_et_envoyer("^{UP}") {
                    return format!("commande interrompue : {e}");
                }
                std::thread::sleep(Duration::from_millis(120));
            }
            "j'augmente le volume".into()
        }
        "volume_down" => {
            for _ in 0..steps.max(1) {
                if let Err(e) = verifier_et_envoyer("^{DOWN}") {
                    return format!("commande interrompue : {e}");
                }
                std::thread::sleep(Duration::from_millis(120));
            }
            "je baisse le volume".into()
        }
        "sound_off" => {
            for _ in 0..20 {
                if let Err(e) = verifier_et_envoyer("^{DOWN}") {
                    return format!("commande interrompue : {e}");
                }
                std::thread::sleep(Duration::from_millis(80));
            }
            "volume au minimum".into()
        }
        _ => format!("commande média inconnue : {op}"),
    }
}

#[allow(dead_code)]
fn _keep_instant() -> Instant {
    Instant::now()
}
