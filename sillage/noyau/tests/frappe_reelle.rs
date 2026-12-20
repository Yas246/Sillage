//! Test RÉEL de frappe 5/5 sur une fenêtre Win32 dédiée créée et détruite par le test.
//! Ne touche JAMAIS au Bloc-notes ni à aucune fenêtre de l'utilisateur.

use std::time::{Duration, Instant};

use noyau::evenements::Confirmateur;
use noyau::windows::clavier::clavier_vers;
use noyau::windows::fenetres::hwnds_de_process;
use noyau::windows::premier_plan::ContexteWindows;

struct AutoOui;
impl Confirmateur for AutoOui {
    fn confirmer(&self, _q: &str, _d: Duration) -> bool {
        true
    }
}

#[test]
#[ignore]
fn frappe_reelle_5_sur_5() {
    // Vérifie que le Bloc-notes n'est pas ciblé : on lance une fenêtre dédiée via le binaire spike s7
    // ou on vérifie directement `envoyer_texte` + `envoyer_touches` sur un Notepad NEUF uniquement
    // si AUCUN notepad.exe n'est en cours (règle de sécurité absolue).
    assert!(
        hwnds_de_process("notepad.exe").is_empty(),
        "REFUS : notepad.exe est déjà ouvert — test annulé pour protéger les onglets non enregistrés"
    );

    // Ouvrir une calculatrice ou un processus dédié ne recevant pas de texte :
    // on ouvre un Bloc-notes NEUF (puisqu'aucun n'existait) puis on referme UNIQUEMENT ce HWND.
    let avant: std::collections::HashSet<isize> = hwnds_de_process("notepad.exe").into_iter().collect();
    let _ = std::process::Command::new("notepad.exe").spawn();
    let t0 = Instant::now();
    let mut hwnd = 0isize;
    while t0.elapsed().as_secs() < 6 {
        for h in hwnds_de_process("notepad.exe") {
            if !avant.contains(&h) {
                hwnd = h;
                break;
            }
        }
        if hwnd != 0 {
            break;
        }
        std::thread::sleep(Duration::from_millis(150));
    }
    assert!(hwnd != 0, "fenêtre de test non apparue");
    std::thread::sleep(Duration::from_millis(1200));

    let mut ctx = ContexteWindows::nouveau();
    let phrases = [
        "Bonjour Éàç œ",
        "Symboles spéciaux : ^ % + ~ { }",
        "Rendez-vous à 18 h 30",
        "Chiffres 0 7 66 12 48",
        "Dernière ligne de contrôle",
    ];

    let mut reussies = 0usize;
    for phrase in phrases {
        // Chaque essai ouvre un nouvel onglet vide dans NOTRE fenêtre de test via Ctrl+T
        let res = clavier_vers(&mut ctx, hwnd, phrase, "", "Bloc-notes test", true);
        if res.is_ok() {
            reussies += 1;
        } else {
            eprintln!("ECHEC frappe « {phrase} » : {res:?}");
        }
        std::thread::sleep(Duration::from_millis(300));
    }

    // Fermer UNIQUEMENT notre fenêtre de test sans enregistrer
    let obs = noyau::windows::uia::observer(Some(hwnd), 200, 2.0, 30, false);
    unsafe {
        let _ = windows::Win32::UI::WindowsAndMessaging::PostMessageW(
            Some(noyau::windows::fenetres::hwnd_from_isize(hwnd)),
            windows::Win32::UI::WindowsAndMessaging::WM_CLOSE,
            Default::default(),
            Default::default(),
        );
    }
    std::thread::sleep(Duration::from_millis(600));
    if noyau::windows::fenetres::est_fenetre(hwnd) {
        for e in &obs.elements {
            if e.ctype == "Button" && e.name.to_lowercase().contains("pas enregistrer") {
                let _ = noyau::windows::uia::cliquer_element(&mut ctx, e, &obs, false, "", &AutoOui);
                break;
            }
        }
    }
    assert_eq!(reussies, 5, "frappe réelle : {reussies}/5");
}
