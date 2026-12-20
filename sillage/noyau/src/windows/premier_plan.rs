//! Suivi du premier plan, mise au premier plan vérifiée et contexte Windows
//! mutable (remplace les variables globales de `screen.py` et `actions.py`).

use std::collections::HashMap;
use std::time::{Duration, Instant};

use windows::Win32::System::Threading::AttachThreadInput;
use windows::Win32::UI::Input::KeyboardAndMouse::{keybd_event, KEYEVENTF_KEYUP, VK_MENU};
use windows::Win32::UI::WindowsAndMessaging::{
    BringWindowToTop, GetWindowThreadProcessId, IsWindowVisible, SetForegroundWindow, ShowWindow,
    SW_RESTORE,
};

use crate::windows::fenetres::{
    est_devant, est_fenetre, fenetre_valide, hwnd_from_isize, operation_fenetre_hwnd,
    premier_plan_hwnd, racine, titre_fenetre,
};

#[derive(Debug, Default)]
pub struct ContexteWindows {
    pub console_hwnd: isize,
    pub derniere_autre: isize,
    pub cible_clavier: isize,
    pub ouvertures: HashMap<isize, Instant>,
    pub blocnotes_onglet: HashMap<isize, String>,
    pub derniere_recherche: String,
    pub mode_test: bool,
}

impl ContexteWindows {
    pub fn nouveau() -> Self {
        Self::default()
    }

    pub fn marquer_ouverture(&mut self, hwnd: isize) {
        if hwnd != 0 {
            self.ouvertures.insert(hwnd, Instant::now());
        }
    }

    pub fn age_ouverture_s(&self, hwnd: isize) -> f64 {
        self.ouvertures
            .get(&hwnd)
            .map(|t| t.elapsed().as_secs_f64())
            .unwrap_or(f64::INFINITY)
    }

    /// À appeler régulièrement : mémorise la dernière fenêtre de travail de l'utilisateur.
    pub fn suivre_premier_plan(&mut self) {
        let fg = premier_plan_hwnd();
        if fg != 0
            && fg != self.console_hwnd
            && unsafe { IsWindowVisible(hwnd_from_isize(fg)).as_bool() }
            && !titre_fenetre(fg).is_empty()
        {
            self.derniere_autre = fg;
        }
    }

    /// La fenêtre que l'utilisateur visait en dictant (0 si inconnue).
    pub fn fenetre_utilisateur(&self) -> isize {
        let fg = premier_plan_hwnd();
        if self.console_hwnd != 0 && fg == self.console_hwnd {
            if self.derniere_autre != 0 && est_fenetre(self.derniere_autre) {
                self.derniere_autre
            } else {
                0
            }
        } else {
            fg
        }
    }

    /// Fenêtre visée par le clavier (dernière action si valide, sinon fenêtre utilisateur hors mode test).
    pub fn cible_clavier(&self) -> isize {
        if fenetre_valide(self.cible_clavier) && self.cible_clavier != self.console_hwnd {
            return self.cible_clavier;
        }
        if self.mode_test {
            0
        } else {
            self.fenetre_utilisateur()
        }
    }
}

/// Met la fenêtre au premier plan et LE VÉRIFIE (`_mettre_avant` de `actions.py`).
pub fn mettre_avant(hwnd: isize, delai_s: f64) -> bool {
    if !fenetre_valide(hwnd) {
        return false;
    }
    unsafe {
        if windows::Win32::UI::WindowsAndMessaging::IsIconic(hwnd_from_isize(hwnd)).as_bool() {
            let _ = ShowWindow(hwnd_from_isize(hwnd), SW_RESTORE);
            std::thread::sleep(Duration::from_millis(250));
        }
        let h = hwnd_from_isize(hwnd);
        let actuelle = premier_plan_hwnd();
        if racine(actuelle) != hwnd {
            // Lier les threads d'interface (AttachThreadInput) pour contourner la protection anti-vol de focus
            let tid_fg = GetWindowThreadProcessId(hwnd_from_isize(actuelle), None);
            let tid_h = GetWindowThreadProcessId(h, None);
            if tid_fg != 0 && tid_h != 0 && tid_fg != tid_h {
                let _ = AttachThreadInput(tid_fg, tid_h, true);
                let _ = SetForegroundWindow(h);
                let _ = BringWindowToTop(h);
                let _ = AttachThreadInput(tid_fg, tid_h, false);
            } else {
                let _ = SetForegroundWindow(h);
            }
        }
        let t0 = Instant::now();
        while t0.elapsed().as_secs_f64() < delai_s {
            let fg = premier_plan_hwnd();
            if fg != 0 && racine(fg) == hwnd {
                return true;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        // Pression sur Alt autorise le changement de premier plan
        keybd_event(VK_MENU.0 as u8, 0, Default::default(), 0);
        keybd_event(VK_MENU.0 as u8, 0, KEYEVENTF_KEYUP, 0);
        let _ = SetForegroundWindow(h);
        let _ = BringWindowToTop(h);
        let t1 = Instant::now();
        while t1.elapsed().as_secs_f64() < 0.8 {
            let fg = premier_plan_hwnd();
            if fg != 0 && racine(fg) == hwnd {
                return true;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        // Dernier recours : SwitchToThisWindow (Alt+Tab)
        windows::Win32::UI::WindowsAndMessaging::SwitchToThisWindow(h, true);
        let t2 = Instant::now();
        while t2.elapsed().as_secs_f64() < 1.0 {
            let fg = premier_plan_hwnd();
            if fg != 0 && racine(fg) == hwnd {
                return true;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
    }
    false
}

pub fn gerer_fenetre(ctx: &mut ContexteWindows, op: &str, hwnd: isize) -> String {
    let op = op.trim().to_lowercase();
    if hwnd == 0 || !est_fenetre(hwnd) {
        return "aucune fenêtre trouvée".to_string();
    }
    let _ = (ctx, est_devant(hwnd));
    operation_fenetre_hwnd(hwnd, &op)
}
