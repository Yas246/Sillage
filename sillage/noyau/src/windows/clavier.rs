//! Clavier et souris natifs Windows (SendInput UTF-16, raccourcis, clic avec
//! restitution du curseur, vérification de frappe par UIA).

use std::time::{Duration, Instant};

use uiautomation::controls::ControlType;
use uiautomation::patterns::{UITextPattern, UIValuePattern};
use uiautomation::UIAutomation;
use windows::Win32::UI::Input::KeyboardAndMouse::{
    SendInput, INPUT, INPUT_0, INPUT_KEYBOARD, INPUT_MOUSE, KEYBDINPUT, KEYBD_EVENT_FLAGS,
    KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, MOUSEINPUT, MOUSE_EVENT_FLAGS, MOUSEEVENTF_LEFTDOWN,
    MOUSEEVENTF_LEFTUP, VIRTUAL_KEY,
};
use windows::Win32::UI::WindowsAndMessaging::{GetCursorPos, SetCursorPos};

use crate::texte::normaliser_touches;
use crate::windows::fenetres::{fenetre_valide, premier_plan_hwnd, racine};
use crate::windows::premier_plan::{mettre_avant, ContexteWindows};

/// Le contrôle qui a le focus clavier est-il une zone de texte (Edit/Document) ?
pub fn zone_de_texte_focus() -> Option<bool> {
    let auto = UIAutomation::new().ok()?;
    let el = auto.get_focused_element().ok()?;
    let ct = el.get_control_type().ok()?;
    Some(matches!(ct, ControlType::Edit | ControlType::Document))
}

/// Contenu de la zone de texte qui a le focus (None si illisible ou non-Edit/Document, ou mot de passe).
pub fn texte_focus() -> Option<String> {
    let auto = UIAutomation::new().ok()?;
    let el = auto.get_focused_element().ok()?;
    let ct = el.get_control_type().ok()?;
    if !matches!(ct, ControlType::Edit | ControlType::Document) {
        return None;
    }
    if el.is_password().unwrap_or(false) {
        return None;
    }
    if let Ok(tp) = el.get_pattern::<UITextPattern>() {
        if let Ok(range) = tp.get_document_range() {
            if let Ok(txt) = range.get_text(-1) {
                return Some(txt);
            }
        }
    }
    if let Ok(vp) = el.get_pattern::<UIValuePattern>() {
        if let Ok(val) = vp.get_value() {
            return Some(val);
        }
    }
    None
}

/// Envoie un texte en UN SEIL appel `SendInput` (paires KEYDOWN/KEYUP `KEYEVENTF_UNICODE`).
pub fn envoyer_texte(texte: &str) -> Result<(), String> {
    let unites: Vec<u16> = texte.encode_utf16().collect();
    let mut evenements: Vec<INPUT> = Vec::with_capacity(unites.len() * 2);
    for u in unites {
        for drapeau in [KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP] {
            evenements.push(INPUT {
                r#type: INPUT_KEYBOARD,
                Anonymous: INPUT_0 {
                    ki: KEYBDINPUT {
                        wVk: VIRTUAL_KEY(0),
                        wScan: u,
                        dwFlags: drapeau,
                        time: 0,
                        dwExtraInfo: 0,
                    },
                },
            });
        }
    }
    let envoyes = unsafe { SendInput(&evenements, std::mem::size_of::<INPUT>() as i32) };
    if envoyes == evenements.len() as u32 {
        Ok(())
    } else {
        Err(format!(
            "SendInput a inséré {envoyes} événements sur {}",
            evenements.len()
        ))
    }
}

fn envoyer_vk(vk: u16, maintenir: &[u16]) {
    let mut seq: Vec<INPUT> = Vec::with_capacity((maintenir.len() + 1) * 2);
    for &m in maintenir {
        seq.push(vk_input(m, false));
    }
    seq.push(vk_input(vk, false));
    seq.push(vk_input(vk, true));
    for &m in maintenir.iter().rev() {
        seq.push(vk_input(m, true));
    }
    unsafe {
        let _ = SendInput(&seq, std::mem::size_of::<INPUT>() as i32);
    }
}

fn vk_input(vk: u16, up: bool) -> INPUT {
    INPUT {
        r#type: INPUT_KEYBOARD,
        Anonymous: INPUT_0 {
            ki: KEYBDINPUT {
                wVk: VIRTUAL_KEY(vk),
                wScan: 0,
                dwFlags: if up {
                    KEYEVENTF_KEYUP
                } else {
                    KEYBD_EVENT_FLAGS(0)
                },
                time: 0,
                dwExtraInfo: 0,
            },
        },
    }
}

fn nom_touche_vers_vk(nom: &str) -> Option<u16> {
    match nom.trim().to_uppercase().as_str() {
        "ENTER" | "RETURN" => Some(0x0D),
        "TAB" => Some(0x09),
        "ESC" | "ESCAPE" => Some(0x1B),
        "SPACE" => Some(0x20),
        "BS" | "BACKSPACE" => Some(0x08),
        "DEL" | "DELETE" => Some(0x2E),
        "INS" | "INSERT" => Some(0x2D),
        "HOME" => Some(0x24),
        "END" => Some(0x23),
        "PGUP" | "PRIOR" => Some(0x21),
        "PGDN" | "NEXT" => Some(0x22),
        "LEFT" => Some(0x25),
        "UP" => Some(0x26),
        "RIGHT" => Some(0x27),
        "DOWN" => Some(0x28),
        "F1" => Some(0x70),
        "F2" => Some(0x71),
        "F3" => Some(0x72),
        "F4" => Some(0x73),
        "F5" => Some(0x74),
        "F6" => Some(0x75),
        "F7" => Some(0x76),
        "F8" => Some(0x77),
        "F9" => Some(0x78),
        "F10" => Some(0x79),
        "F11" => Some(0x7A),
        "F12" => Some(0x7B),
        "LWIN" | "RWIN" => Some(0x5B),
        _ => None,
    }
}

fn caractere_vers_vk(c: char) -> Option<(u16, bool)> {
    match c {
        'a'..='z' => Some((c.to_ascii_uppercase() as u16, false)),
        'A'..='Z' => Some((c as u16, true)),
        '0'..='9' => Some((c as u16, false)),
        _ => None,
    }
}

/// Interprète la syntaxe pywinauto (`^` Ctrl, `%` Alt, `+` Shift, `#`/`@` Win, `{ENTER}`, `{RIGHT}`, …)
/// et envoie les frappes. Les segments texte bruts (hors touches spéciales) partent en Unicode `SendInput`.
pub fn envoyer_touches(keys: &str) -> Result<(), String> {
    let norm = normaliser_touches(keys);
    let chars: Vec<char> = norm.chars().collect();
    let mut i = 0usize;
    let mut buf_texte = String::new();

    let vider_texte = |buf: &mut String| -> Result<(), String> {
        if !buf.is_empty() {
            envoyer_texte(buf)?;
            buf.clear();
            std::thread::sleep(Duration::from_millis(30));
        }
        Ok(())
    };

    while i < chars.len() {
        let c = chars[i];
        if matches!(c, '^' | '%' | '+' | '#' | '@') {
            vider_texte(&mut buf_texte)?;
            let mut mods: Vec<u16> = Vec::new();
            while i < chars.len() {
                match chars[i] {
                    '^' => {
                        mods.push(0x11); // VK_CONTROL
                        i += 1;
                    }
                    '%' => {
                        mods.push(0x12); // VK_MENU
                        i += 1;
                    }
                    '+' => {
                        mods.push(0x10); // VK_SHIFT
                        i += 1;
                    }
                    '#' | '@' => {
                        mods.push(0x5B); // VK_LWIN
                        i += 1;
                    }
                    _ => break,
                }
            }
            if i >= chars.len() {
                break;
            }
            if chars[i] == '{' {
                i += 1;
                let debut = i;
                while i < chars.len() && chars[i] != '}' {
                    i += 1;
                }
                let nom: String = chars[debut..i].iter().collect();
                if i < chars.len() && chars[i] == '}' {
                    i += 1;
                }
                if let Some(vk) = nom_touche_vers_vk(&nom) {
                    envoyer_vk(vk, &mods);
                } else if let Some(ch) = nom.chars().next() {
                    if let Some((vk, sh)) = caractere_vers_vk(ch) {
                        let mut m2 = mods.clone();
                        if sh && !m2.contains(&0x10) {
                            m2.push(0x10);
                        }
                        envoyer_vk(vk, &m2);
                    }
                }
            } else if let Some((vk, sh)) = caractere_vers_vk(chars[i]) {
                i += 1;
                let mut m2 = mods.clone();
                if sh && !m2.contains(&0x10) {
                    m2.push(0x10);
                }
                envoyer_vk(vk, &m2);
            } else {
                // Modificateur(s) maintenus + caractère Unicode
                for &m in &mods {
                    let inp = vk_input(m, false);
                    unsafe {
                        let _ = SendInput(&[inp], std::mem::size_of::<INPUT>() as i32);
                    }
                }
                envoyer_texte(&chars[i].to_string())?;
                i += 1;
                for &m in mods.iter().rev() {
                    let inp = vk_input(m, true);
                    unsafe {
                        let _ = SendInput(&[inp], std::mem::size_of::<INPUT>() as i32);
                    }
                }
            }
            std::thread::sleep(Duration::from_millis(50));
            continue;
        }
        if c == '{' {
            vider_texte(&mut buf_texte)?;
            i += 1;
            let debut = i;
            while i < chars.len() && chars[i] != '}' {
                i += 1;
            }
            let nom: String = chars[debut..i].iter().collect();
            if i < chars.len() && chars[i] == '}' {
                i += 1;
            }
            if let Some(vk) = nom_touche_vers_vk(&nom) {
                envoyer_vk(vk, &[]);
                std::thread::sleep(Duration::from_millis(50));
            } else if !nom.is_empty() {
                buf_texte.push_str(&nom);
            }
            continue;
        }
        if c == '(' && buf_texte.is_empty() {
            // Groupe (+...) : pas utilisé dans nos commandes, traité comme caractère simple
            buf_texte.push(c);
            i += 1;
            continue;
        }
        buf_texte.push(c);
        i += 1;
    }
    vider_texte(&mut buf_texte)?;
    Ok(())
}

/// Clic souris au point (x, y) puis replace le pointeur où l'utilisateur l'avait laissé.
pub fn clic_souris(x: i32, y: i32) -> Result<(), String> {
    let mut ancien = windows::Win32::Foundation::POINT::default();
    let a_ancien = unsafe { GetCursorPos(&mut ancien).is_ok() };
    unsafe {
        SetCursorPos(x, y).map_err(|e| format!("SetCursorPos : {e}"))?;
        std::thread::sleep(Duration::from_millis(20));
        let down = INPUT {
            r#type: INPUT_MOUSE,
            Anonymous: INPUT_0 {
                mi: MOUSEINPUT {
                    dx: 0,
                    dy: 0,
                    mouseData: 0,
                    dwFlags: MOUSEEVENTF_LEFTDOWN,
                    time: 0,
                    dwExtraInfo: 0,
                },
            },
        };
        let up = INPUT {
            r#type: INPUT_MOUSE,
            Anonymous: INPUT_0 {
                mi: MOUSEINPUT {
                    dx: 0,
                    dy: 0,
                    mouseData: 0,
                    dwFlags: MOUSEEVENTF_LEFTUP,
                    time: 0,
                    dwExtraInfo: 0,
                },
            },
        };
        let _ = SendInput(&[down], std::mem::size_of::<INPUT>() as i32);
        std::thread::sleep(Duration::from_millis(20));
        let _ = SendInput(&[up], std::mem::size_of::<INPUT>() as i32);
        std::thread::sleep(Duration::from_millis(20));
        if a_ancien {
            let _ = SetCursorPos(ancien.x, ancien.y);
        }
    }
    Ok(())
}

/// Attend qu'une fenêtre fraîchement ouverte soit prête à recevoir une frappe (`_attendre_pret`).
pub fn attendre_pret(ctx: &ContexteWindows, hwnd: isize, delai_s: f64) -> f64 {
    let age = ctx.age_ouverture_s(hwnd);
    if age > delai_s {
        std::thread::sleep(Duration::from_millis(150));
        return 0.0;
    }
    let t0 = Instant::now();
    let mut stables = 0u32;
    while t0.elapsed().as_secs_f64() < delai_s {
        let zone = zone_de_texte_focus();
        stables = if matches!(zone, Some(true) | None) {
            stables + 1
        } else {
            0
        };
        if stables >= 4 && ctx.age_ouverture_s(hwnd) >= 4.5 {
            break;
        }
        std::thread::sleep(Duration::from_millis(150));
    }
    std::thread::sleep(Duration::from_millis(600));
    t0.elapsed().as_secs_f64()
}

/// Tape du texte ou envoie des touches dans une fenêtre PRÉCISE, avec vérification
/// du premier plan avant la frappe et relecture UIA après la frappe (`clavier_vers`).
pub fn clavier_vers(
    ctx: &ContexteWindows,
    hwnd: isize,
    texte: &str,
    touches: &str,
    cible_nom: &str,
    entree: bool,
) -> Result<(), String> {
    if hwnd == 0 || !fenetre_valide(hwnd) || hwnd == ctx.console_hwnd {
        let nom = if cible_nom.is_empty() {
            "la fenêtre ciblée"
        } else {
            cible_nom
        };
        return Err(format!(
            "je n'ai pas de fenêtre valide pour taper ({nom}) : rien tapé, ouvre l'app et redis-le"
        ));
    }
    if !mettre_avant(hwnd, 2.5) {
        let nom = if cible_nom.is_empty() {
            hwnd.to_string()
        } else {
            cible_nom.to_string()
        };
        return Err(format!(
            "impossible de mettre « {nom} » au premier plan : rien tapé"
        ));
    }
    let _ = attendre_pret(ctx, hwnd, 8.0);
    if !touches.is_empty() {
        envoyer_touches(touches)?;
    }
    if !texte.is_empty() {
        if racine(premier_plan_hwnd()) != hwnd {
            let nom = if cible_nom.is_empty() {
                hwnd.to_string()
            } else {
                cible_nom.to_string()
            };
            return Err(format!(
                "« {nom} » a perdu le premier plan juste avant la frappe : rien tapé"
            ));
        }
        let avant = texte_focus();
        envoyer_texte(texte)?;
        if let Some(ref av) = avant {
            if !av.contains(texte) {
                std::thread::sleep(Duration::from_millis(300));
                if let Some(ap) = texte_focus() {
                    if !ap.contains(texte) {
                        let t30: String = texte.chars().take(30).collect();
                        let fin: String = ap
                            .chars()
                            .rev()
                            .take(40)
                            .collect::<String>()
                            .chars()
                            .rev()
                            .collect();
                        return Err(format!(
                            "frappe douteuse : « {t30} » n'apparaît pas en entier dans la zone de saisie (lu : « {fin} »)"
                        ));
                    }
                }
            }
        }
    }
    if entree {
        std::thread::sleep(Duration::from_millis(20));
        envoyer_touches("{ENTER}")?;
    }
    Ok(())
}

#[allow(dead_code)]
fn _keep_mouse_flags() -> MOUSE_EVENT_FLAGS {
    MOUSE_EVENT_FLAGS(0)
}
