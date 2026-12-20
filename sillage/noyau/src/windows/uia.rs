//! UI Automation (crate `uiautomation` 0.18) : observation BFS plafonnée,
//! garde RAII pour `SPI_SETSCREENREADER`, clic sémantique / souris, réglage de curseur.

use std::collections::{HashSet, VecDeque};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use fancy_regex::Regex;
use serde::{Deserialize, Serialize};
use uiautomation::controls::ControlType;
use uiautomation::patterns::{
    UIInvokePattern, UIRangeValuePattern, UISelectionItemPattern, UITogglePattern, UIValuePattern,
};
use uiautomation::types::{Handle, ToggleState};
use uiautomation::{UIAutomation, UIElement, UITreeWalker};
use windows::Win32::Foundation::{HWND, LPARAM, POINT, RECT};
use windows::Win32::UI::WindowsAndMessaging::{
    GetWindowRect, GetWindowTextW, SystemParametersInfoW, SPI_SETSCREENREADER,
    SYSTEM_PARAMETERS_INFO_UPDATE_FLAGS,
};

use crate::evenements::Confirmateur;
use crate::windows::clavier::{clic_souris, envoyer_touches};
use crate::windows::fenetres::{
    classe_fenetre, est_fenetre, hwnd_from_isize, hwnds_de_process, nom_processus,
    premier_plan_hwnd,
};
use crate::windows::premier_plan::{mettre_avant, ContexteWindows};

pub fn priorite_type(ctype: &str) -> Option<u8> {
    match ctype {
        "TabItem" => Some(0),
        "ListItem" | "TreeItem" | "MenuItem" => Some(1),
        "Button" | "Hyperlink" | "SplitButton" | "AppBarButton" | "AppBarToggleButton" => Some(2),
        "CheckBox" | "RadioButton" | "ComboBox" | "Edit" | "Spinner" | "Slider" => Some(3),
        "DataItem" => Some(4),
        _ => None,
    }
}

pub fn est_selectionnable(ctype: &str) -> bool {
    matches!(ctype, "TabItem" | "ListItem" | "TreeItem" | "MenuItem")
}

pub fn est_brule(nom: &str) -> bool {
    let bas = format!("{} ", nom.to_lowercase().trim());
    const BRULES: &[&str] = &[
        "réduire", "agrandir", "restaurer", "fermer", "minimiser", "maximiser",
        "minimize", "maximize", "close",
    ];
    BRULES.iter().any(|v| bas.starts_with(&format!("{v} ")))
}

pub fn nom_propre(s: &str) -> String {
    s.split_whitespace().collect::<Vec<_>>().join(" ")
}

pub fn porte_mots(nom: &str, mots: &[String]) -> bool {
    if mots.is_empty() {
        return false;
    }
    let presents: HashSet<String> = crate::texte::mots(nom).into_iter().collect();
    mots.iter().all(|m| presents.contains(m))
}

pub fn dans_ligne(nom: &str, ligne: &str) -> String {
    static RE_SEP: std::sync::OnceLock<Regex> = std::sync::OnceLock::new();
    let re = RE_SEP.get_or_init(|| Regex::new(r"[,\n|–]|\x{200e}").unwrap());
    let premier = re
        .split(ligne)
        .next()
        .and_then(|r| r.ok())
        .unwrap_or("")
        .trim();
    let court: String = premier.chars().take(30).collect();
    if court.is_empty() || court.to_lowercase() == nom.to_lowercase() {
        nom.to_string()
    } else {
        format!("{nom} ({court})")
    }
}

pub fn dangereux_nom(nom: &str) -> bool {
    static RE: std::sync::OnceLock<Regex> = std::sync::OnceLock::new();
    let re = RE.get_or_init(|| {
        Regex::new(
            r"(?i)désinstall|desinstall|supprim|delete|remove|uninstall|formater|format\b|effacer|vider|réinitialis|reinitiali|quitter définitif|sign out|déconnecter|retirer|^modifie[rz]$|^modify$|réparer|^repair$",
        )
        .unwrap()
    });
    re.is_match(nom).unwrap_or(false)
}

/// Garde RAII qui lève `SPI_SETSCREENREADER` pour Chromium/CEF et le relâche à la sortie.
struct GardeLecteurEcran(bool);

impl GardeLecteurEcran {
    fn activer(on: bool) -> Self {
        if on {
            lever_lecteur_ecran(true);
            std::thread::sleep(Duration::from_millis(600));
        }
        Self(on)
    }
}

impl Drop for GardeLecteurEcran {
    fn drop(&mut self) {
        if self.0 {
            lever_lecteur_ecran(false);
        }
    }
}

pub fn lever_lecteur_ecran(on: bool) {
    unsafe {
        let _ = SystemParametersInfoW(
            SPI_SETSCREENREADER,
            if on { 1 } else { 0 },
            None,
            SYSTEM_PARAMETERS_INFO_UPDATE_FLAGS(0),
        );
    }
}

/// Élément stocké dans une `Observation` (sérialisable + handle UIA conservé pour clic/réglage).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ElementObservation {
    pub index: usize,
    #[serde(rename = "type")]
    pub ctype: String,
    pub name: String,
    pub rect: (i32, i32, i32, i32),
    #[serde(skip)]
    pub uia: Option<UIElement>,
    pub actif: bool,
    pub valeur: Option<f64>,
    pub texte: String,
    pub focus: bool,
    pub liste_coupee: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Observation {
    pub hwnd: isize,
    pub app: String,
    pub titre: String,
    pub elements: Vec<ElementObservation>,
    pub duree_s: f64,
    pub erreur: String,
    pub total: usize,
    pub non_lues: usize,
}

impl Observation {
    pub fn element(&self, n: usize) -> Option<&ElementObservation> {
        self.elements.iter().find(|e| e.index == n)
    }
}

static CACHE_PROCESSUS: Mutex<Option<HashSet<String>>> = Mutex::new(None);

fn processus_connu(exe: &str) -> bool {
    let mut g = CACHE_PROCESSUS.lock().unwrap();
    let set = g.get_or_insert_with(HashSet::new);
    set.contains(exe)
}

fn enregistrer_processus_connu(exe: &str) {
    let mut g = CACHE_PROCESSUS.lock().unwrap();
    let set = g.get_or_insert_with(HashSet::new);
    set.insert(exe.to_string());
}

fn control_type_str(el: &UIElement) -> String {
    match el.get_control_type() {
        Ok(ControlType::TabItem) => "TabItem".into(),
        Ok(ControlType::ListItem) => "ListItem".into(),
        Ok(ControlType::TreeItem) => "TreeItem".into(),
        Ok(ControlType::MenuItem) => "MenuItem".into(),
        Ok(ControlType::Button) => "Button".into(),
        Ok(ControlType::Hyperlink) => "Hyperlink".into(),
        Ok(ControlType::SplitButton) => "SplitButton".into(),
        Ok(ControlType::CheckBox) => "CheckBox".into(),
        Ok(ControlType::RadioButton) => "RadioButton".into(),
        Ok(ControlType::ComboBox) => "ComboBox".into(),
        Ok(ControlType::Edit) => "Edit".into(),
        Ok(ControlType::Spinner) => "Spinner".into(),
        Ok(ControlType::Slider) => "Slider".into(),
        Ok(ControlType::DataItem) => "DataItem".into(),
        Ok(other) => format!("{other:?}"),
        Err(_) => String::new(),
    }
}

fn enfants_uia(walker: &UITreeWalker, el: &UIElement) -> Vec<UIElement> {
    let mut out = Vec::new();
    if let Ok(child) = walker.get_first_child(el) {
        out.push(child.clone());
        let mut cur = child;
        while let Ok(next) = walker.get_next_sibling(&cur) {
            out.push(next.clone());
            cur = next;
        }
    }
    out
}

fn rect_fenetre(hwnd: isize) -> (i32, i32, i32, i32) {
    let mut r = RECT::default();
    unsafe {
        let _ = GetWindowRect(hwnd_from_isize(hwnd), &mut r);
    }
    (r.left, r.top, r.right, r.bottom)
}

fn rect_element(el: &UIElement) -> Option<(i32, i32, i32, i32)> {
    let r = el.get_bounding_rectangle().ok()?;
    let (l, t, ri, b) = (
        r.get_left(),
        r.get_top(),
        r.get_right(),
        r.get_bottom(),
    );
    if ri - l <= 0 || b - t <= 0 {
        return None;
    }
    Some((l, t, ri, b))
}

/// Balaye la fenêtre (BFS plafonné en nœuds et en temps) depuis `element_from_handle(hwnd)`.
pub fn observer(
    hwnd_in: Option<isize>,
    max_noeuds: usize,
    budget_s: f64,
    max_elements: usize,
    lecteur_ecran: bool,
) -> Observation {
    let t0 = Instant::now();
    let hwnd = hwnd_in.unwrap_or_else(premier_plan_hwnd);
    if hwnd == 0 || !est_fenetre(hwnd) {
        return Observation {
            hwnd: 0,
            app: "?".into(),
            titre: "?".into(),
            elements: Vec::new(),
            duree_s: 0.0,
            erreur: "fenêtre inexistante".into(),
            total: 0,
            non_lues: 0,
        };
    }
    let app = nom_processus(hwnd);
    let titre_brut = unsafe {
        let mut buf = [0u16; 512];
        let n = GetWindowTextW(hwnd_from_isize(hwnd), &mut buf);
        if n > 0 {
            String::from_utf16_lossy(&buf[..n as usize])
        } else {
            String::new()
        }
    };
    let titre = if titre_brut.is_empty() {
        app.clone()
    } else {
        titre_brut
    };

    let classe = classe_fenetre(hwnd);
    let est_chromium = matches!(classe.as_str(), "Chrome_WidgetWin_0" | "Chrome_WidgetWin_1");
    let est_cef = matches!(app.to_lowercase().as_str(), "spotify.exe" | "discord.exe");
    let drapeau = lecteur_ecran && (est_chromium || est_cef || processus_connu(&classe));
    if est_chromium && !processus_connu(&classe) {
        enregistrer_processus_connu(&classe);
    }
    let _garde_sr = GardeLecteurEcran::activer(drapeau);

    let mut obs = Observation {
        hwnd,
        app,
        titre,
        elements: Vec::new(),
        duree_s: 0.0,
        erreur: String::new(),
        total: 0,
        non_lues: 0,
    };

    let auto = match UIAutomation::new() {
        Ok(a) => a,
        Err(e) => {
            obs.erreur = format!("UIAutomation : {e}");
            obs.duree_s = t0.elapsed().as_secs_f64();
            return obs;
        }
    };
    let racine = match auto.element_from_handle(Handle::from(hwnd as isize)) {
        Ok(el) => el,
        Err(e) => {
            obs.erreur = format!("element_from_handle : {e}");
            obs.duree_s = t0.elapsed().as_secs_f64();
            return obs;
        }
    };

    let walker = match auto.get_control_view_walker() {
        Ok(w) => w,
        Err(e) => {
            obs.erreur = format!("control_view_walker : {e}");
            obs.duree_s = t0.elapsed().as_secs_f64();
            return obs;
        }
    };
    let (gauche, haut, droit, bas) = rect_fenetre(hwnd);
    let mut file: VecDeque<(UIElement, usize, String, bool)> = VecDeque::new();
    file.push_back((racine, 0, String::new(), false));
    let mut vus = 0usize;
    let mut bruts: Vec<(UIElement, String, String, bool)> = Vec::new();

    const LIMITE_LISTE: usize = 14;
    const LIMITE_ONGLETS: usize = 40;

    while let Some((cur, _prof, mut ligne, mut dans_liste)) = file.pop_front() {
        if vus >= max_noeuds || t0.elapsed().as_secs_f64() >= budget_s {
            break;
        }
        vus += 1;
        let ctype = control_type_str(&cur);
        let mut nom = nom_propre(&cur.get_name().unwrap_or_default());
        if ctype == "ListItem" {
            ligne = nom.clone();
        } else if !ligne.is_empty() && priorite_type(&ctype).is_some() {
            nom = dans_ligne(&nom, &ligne);
        }
        if priorite_type(&ctype).is_some() && !nom.is_empty() && !est_brule(&nom) {
            bruts.push((cur.clone(), ctype.clone(), nom.clone(), dans_liste));
        }
        // Récupérer les enfants
        let mut enfants = enfants_uia(&walker, &cur);
        if enfants.len() > LIMITE_LISTE {
            let premier_tab = enfants
                .first()
                .map(|e| control_type_str(e) == "TabItem")
                .unwrap_or(false);
            let limite = if premier_tab {
                LIMITE_ONGLETS
            } else {
                LIMITE_LISTE
            };
            obs.non_lues += enfants.len() - limite;
            enfants.truncate(limite);
            dans_liste = true;
        }
        for e in enfants {
            file.push_back((e, 0, ligne.clone(), dans_liste));
        }
    }

    obs.total = bruts.len();
    let mut vus_cles: HashSet<String> = HashSet::new();
    let mut candidats: Vec<(u8, ElementObservation)> = Vec::new();
    let mut n_edits = 0usize;

    for (el, ctype, nom, dans_liste) in bruts {
        let Some(rect) = rect_element(&el) else {
            continue;
        };
        if rect.2 <= gauche || rect.0 >= droit || rect.3 <= haut || rect.1 >= bas {
            continue;
        }
        if ctype == "Edit" {
            n_edits += 1;
            if n_edits > 4 {
                continue;
            }
        }
        let cle = if ctype == "TabItem" {
            format!(
                "{ctype}|{}|({},{},{},{})",
                nom.to_lowercase().chars().take(80).collect::<String>(),
                rect.0,
                rect.1,
                rect.2,
                rect.3
            )
        } else {
            format!(
                "{ctype}|{}",
                nom.to_lowercase().chars().take(80).collect::<String>()
            )
        };
        if !vus_cles.insert(cle) {
            continue;
        }
        let p = priorite_type(&ctype).unwrap_or(9);
        candidats.push((
            p,
            ElementObservation {
                index: 0,
                ctype,
                name: nom,
                rect,
                uia: Some(el),
                actif: false,
                valeur: None,
                texte: String::new(),
                focus: false,
                liste_coupee: dans_liste,
            },
        ));
    }

    candidats.sort_by_key(|c| (c.1.rect.1 / 8, c.1.rect.0));
    if candidats.len() > max_elements {
        let mut garde: Vec<(u8, ElementObservation)> = candidats
            .iter()
            .filter(|c| c.0 == 0)
            .take(max_elements)
            .cloned()
            .collect();
        for p in 1..=4u8 {
            let reste = max_elements.saturating_sub(garde.len());
            if reste == 0 {
                break;
            }
            garde.extend(candidats.iter().filter(|c| c.0 == p).take(reste).cloned());
        }
        garde.sort_by_key(|c| (c.1.rect.1 / 8, c.1.rect.0));
        candidats = garde;
    }

    for (i, (_, e)) in candidats.iter_mut().enumerate() {
        e.index = i + 1;
        if let Some(ref u) = e.uia {
            if est_selectionnable(&e.ctype) {
                e.actif = u
                    .get_pattern::<UISelectionItemPattern>()
                    .and_then(|p| p.is_selected())
                    .unwrap_or(false);
            }
            if e.ctype == "Slider" {
                e.valeur = u
                    .get_pattern::<UIRangeValuePattern>()
                    .and_then(|p| p.get_value())
                    .ok();
            } else if e.ctype == "Edit" {
                if !u.is_password().unwrap_or(false) {
                    if let Ok(val) = u.get_pattern::<UIValuePattern>().and_then(|p| p.get_value()) {
                        e.texte = nom_propre(&val).chars().take(80).collect();
                    }
                }
                e.focus = u.has_keyboard_focus().unwrap_or(false);
            }
        }
    }

    obs.elements = candidats.into_iter().map(|(_, e)| e).collect();
    obs.duree_s = t0.elapsed().as_secs_f64();
    obs
}

/// Clique un élément vu à l'écran (sémantique Invoke/Select/Toggle d'abord, souris en repli).
pub fn cliquer_element(
    ctx: &mut ContexteWindows,
    el: &ElementObservation,
    obs: &Observation,
    force_souris: bool,
    contexte_ligne: &str,
    confirmateur: &dyn Confirmateur,
) -> String {
    if el.ctype == "Slider" {
        return "refusé : un curseur se RÈGLE (regler), un clic au centre changerait sa valeur".into();
    }
    if dangereux_nom(&el.name) {
        let nom50: String = el.name.chars().take(50).collect();
        let quoi = if contexte_ligne.is_empty() {
            format!("clic sur « {nom50} »")
        } else {
            let ctx40: String = contexte_ligne.chars().take(40).collect();
            format!("clic sur « {nom50} » (pour « {ctx40} »)")
        };
        if !confirmateur.confirmer(&quoi, Duration::from_secs(30)) {
            let nom40: String = el.name.chars().take(40).collect();
            return format!("refusé : clic sur « {nom40} », action destructrice à confirmer");
        }
    }
    if obs.hwnd != 0 && est_fenetre(obs.hwnd) {
        unsafe {
            if windows::Win32::UI::WindowsAndMessaging::IsIconic(hwnd_from_isize(obs.hwnd)).as_bool()
            {
                let _ = windows::Win32::UI::WindowsAndMessaging::ShowWindow(
                    hwnd_from_isize(obs.hwnd),
                    windows::Win32::UI::WindowsAndMessaging::SW_RESTORE,
                );
                std::thread::sleep(Duration::from_millis(300));
            }
        }
    }

    let mut fait = String::new();
    if !force_souris {
        if let Some(ref u) = el.uia {
            if u.get_pattern::<UIInvokePattern>()
                .and_then(|p| p.invoke())
                .is_ok()
            {
                fait = "invoke".into();
            } else if u
                .get_pattern::<UISelectionItemPattern>()
                .and_then(|p| p.select())
                .is_ok()
            {
                fait = "select".into();
            } else if u
                .get_pattern::<UITogglePattern>()
                .and_then(|p| p.toggle())
                .is_ok()
            {
                fait = "toggle".into();
            }
        }
    }

    if fait.is_empty() {
        fait = "souris".into();
        if obs.hwnd != 0 && !crate::windows::fenetres::est_devant(obs.hwnd) {
            if !mettre_avant(obs.hwnd, 2.5) {
                let nom40: String = el.name.chars().take(40).collect();
                return format!(
                    "« {nom40} » : la fenêtre refuse de passer au premier plan, clic abandonné"
                );
            }
        }
        let x = (el.rect.0 + el.rect.2) / 2;
        let y = (el.rect.1 + el.rect.3) / 2;
        if x < 0 || y < 0 {
            let nom40: String = el.name.chars().take(40).collect();
            return format!("« {nom40} » est hors écran, clic impossible");
        }
        if let Err(e) = clic_souris(x, y) {
            return format!("clic souris en échec : {e}");
        }
    }

    if obs.hwnd != 0 {
        ctx.cible_clavier = obs.hwnd;
    }
    let nom40: String = el.name.chars().take(40).collect();
    format!("clic ({fait}) sur « {nom40} »")
}

/// Règle un curseur (Slider) à `valeur` (`RangeValuePattern` puis repli flèches).
pub fn regler_element(ctx: &mut ContexteWindows, el: &ElementObservation, obs: &Observation, valeur: f64) -> String {
    let nom40: String = el.name.chars().take(40).collect();
    let Some(ref u) = el.uia else {
        return format!("échec du réglage de « {nom40} » : élément UIA indisponible");
    };
    if let Ok(rv) = u.get_pattern::<UIRangeValuePattern>() {
        if let (Ok(bas), Ok(haut), Ok(actuel)) =
            (rv.get_minimum(), rv.get_maximum(), rv.get_value())
        {
            let cible = valeur.clamp(bas, haut);
            if (actuel >= haut && haut >= cible) || (actuel <= bas && bas <= cible) {
                let bord = if actuel >= haut { "maximum" } else { "minimum" };
                return format!(
                    "déjà à {} : « {nom40} » ({bord})",
                    crate::windows::vue::fmt_g(actuel)
                );
            }
            if rv.set_value(cible).is_ok() {
                std::thread::sleep(Duration::from_millis(150));
                if let Ok(obtenu) = rv.get_value() {
                    if (obtenu - cible).abs() <= 1.0 {
                        return format!(
                            "réglage de « {nom40} » à {}",
                            crate::windows::vue::fmt_g(obtenu)
                        );
                    }
                }
            }
            // Repli flèches
            let _ = u.set_focus();
            if obs.hwnd != 0
                && !crate::windows::fenetres::est_devant(obs.hwnd)
                && !mettre_avant(obs.hwnd, 2.5)
            {
                return format!("impossible de cibler « {nom40} » pour le régler");
            }
            let _ = envoyer_touches("{HOME}");
            let n = cible.max(0.0).round() as usize;
            let fleches = "{RIGHT}".repeat(n.min(100));
            if !fleches.is_empty() {
                let _ = envoyer_touches(&fleches);
            }
            let _ = ctx;
            return format!(
                "réglage de « {nom40} » à {} (flèches)",
                crate::windows::vue::fmt_g(cible)
            );
        }
    }
    format!("échec du réglage de « {nom40} » : curseur non réglable")
}

/// Clique sur le bouton « Jouer/Lecture/Play » du premier résultat dans la fenêtre active.
pub fn cliquer_bouton_lecture(max_visites: usize) -> bool {
    let hwnd = premier_plan_hwnd();
    if hwnd == 0 {
        return false;
    }
    let Ok(auto) = UIAutomation::new() else {
        return false;
    };
    let Ok(racine) = auto.element_from_handle(Handle::from(hwnd as isize)) else {
        return false;
    };
    const BRUIT: &[&str] = &[
        "réduire", "agrandir", "restaurer", "fermer", "minimiser", "maximiser",
        "maximize", "minimize", "close",
    ];
    let Ok(walker) = auto.get_control_view_walker() else {
        return false;
    };
    let mut file: VecDeque<UIElement> = VecDeque::new();
    file.push_back(racine);
    let mut vus = 0usize;
    while let Some(cur) = file.pop_front() {
        if vus >= max_visites {
            break;
        }
        vus += 1;
        if control_type_str(&cur) == "Button" {
            let nom = cur.get_name().unwrap_or_default().trim().to_lowercase();
            if !nom.is_empty()
                && !BRUIT.iter().any(|b| nom == *b)
                && (nom.contains("jouer") || nom.contains("lecture") || nom.contains("play"))
            {
                if let Ok(r) = cur.get_bounding_rectangle() {
                    let (l, t, ri, b) = (r.get_left(), r.get_top(), r.get_right(), r.get_bottom());
                    if l > -100 && t > -100 && ri > l && b > t {
                        if clic_souris((l + ri) / 2, (t + b) / 2).is_ok() {
                            return true;
                        }
                    }
                }
            }
        }
        for e in enfants_uia(&walker, &cur) {
            file.push_back(e);
        }
    }
    false
}

/// Retrouve l'interrupteur « Mode avion » dans `SystemSettings.exe` par son AutomationId stable.
pub fn interrupteur_mode_avion(delai_s: f64) -> Option<(UIElement, bool)> {
    const PREFIXE: &str = "SystemSettings_Radio_IsAirplaneModeEnabl";
    let t0 = Instant::now();
    while t0.elapsed().as_secs_f64() < delai_s {
        for hwnd in hwnds_de_process("SystemSettings.exe") {
            let Ok(auto) = UIAutomation::new() else {
                continue;
            };
            let Ok(racine) = auto.element_from_handle(Handle::from(hwnd as isize)) else {
                continue;
            };
            let Ok(walker) = auto.get_control_view_walker() else {
                continue;
            };
            let mut file: VecDeque<UIElement> = VecDeque::new();
            file.push_back(racine);
            let mut vus = 0usize;
            while let Some(cur) = file.pop_front() {
                if vus > 300 {
                    break;
                }
                vus += 1;
                if cur
                    .get_automation_id()
                    .map(|id| id.starts_with(PREFIXE))
                    .unwrap_or(false)
                {
                    let etat = cur
                        .get_pattern::<UITogglePattern>()
                        .and_then(|p| p.get_toggle_state())
                        .map(|s| s == ToggleState::On)
                        .unwrap_or(false);
                    return Some((cur, etat));
                }
                for e in enfants_uia(&walker, &cur) {
                    file.push_back(e);
                }
            }
        }
        std::thread::sleep(Duration::from_millis(400));
    }
    None
}

#[allow(dead_code)]
fn _keep_point_hwnd_lparam(_: POINT, _: HWND, _: LPARAM) {}
