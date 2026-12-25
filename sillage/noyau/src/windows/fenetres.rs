//! Manipulation et énumération des fenêtres Windows natives (Win32).

use std::path::Path;

use windows::Win32::Foundation::{BOOL, CloseHandle, HWND, LPARAM, MAX_PATH};
use windows::Win32::System::Threading::{
    OpenProcess, QueryFullProcessImageNameW, PROCESS_NAME_WIN32,
    PROCESS_QUERY_LIMITED_INFORMATION,
};
use windows::Win32::UI::WindowsAndMessaging::{
    EnumChildWindows, EnumWindows, GetAncestor, GetClassNameW, GetForegroundWindow, GetWindow,
    GetWindowTextW, GetWindowThreadProcessId, IsWindow, IsWindowVisible, PostMessageW, ShowWindow,
    GA_ROOT, GW_OWNER, SW_MAXIMIZE, SW_MINIMIZE, SW_RESTORE, WM_CLOSE,
};

pub fn hwnd_from_isize(h: isize) -> HWND {
    HWND(h as *mut core::ffi::c_void)
}

pub fn isize_from_hwnd(h: HWND) -> isize {
    h.0 as isize
}

pub fn fenetre_valide(hwnd: isize) -> bool {
    if hwnd == 0 {
        return false;
    }
    unsafe {
        let h = hwnd_from_isize(hwnd);
        IsWindow(Some(h)).as_bool() && IsWindowVisible(h).as_bool()
    }
}

pub fn est_fenetre(hwnd: isize) -> bool {
    hwnd != 0 && unsafe { IsWindow(Some(hwnd_from_isize(hwnd))).as_bool() }
}

pub fn racine(hwnd: isize) -> isize {
    if hwnd == 0 {
        return 0;
    }
    unsafe {
        let r = GetAncestor(hwnd_from_isize(hwnd), GA_ROOT);
        if r.0.is_null() {
            hwnd
        } else {
            isize_from_hwnd(r)
        }
    }
}

pub fn classe_fenetre(hwnd: isize) -> String {
    if hwnd == 0 {
        return String::new();
    }
    unsafe {
        let mut buf = [0u16; 256];
        let n = GetClassNameW(hwnd_from_isize(hwnd), &mut buf);
        if n <= 0 {
            String::new()
        } else {
            String::from_utf16_lossy(&buf[..n as usize])
        }
    }
}

pub fn titre_fenetre(hwnd: isize) -> String {
    if hwnd == 0 {
        return String::new();
    }
    unsafe {
        let mut buf = [0u16; 512];
        let n = GetWindowTextW(hwnd_from_isize(hwnd), &mut buf);
        if n <= 0 {
            String::new()
        } else {
            String::from_utf16_lossy(&buf[..n as usize])
        }
    }
}

pub fn titre_court(hwnd: isize) -> String {
    if hwnd == 0 {
        return "?".to_string();
    }
    titre_fenetre(hwnd).chars().take(40).collect()
}

pub fn nom_processus(hwnd: isize) -> String {
    if hwnd == 0 {
        return "?".to_string();
    }
    unsafe {
        let mut pid = 0u32;
        GetWindowThreadProcessId(hwnd_from_isize(hwnd), Some(&mut pid));
        if pid == 0 {
            return "?".to_string();
        }
        let Ok(handle) = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid) else {
            return "?".to_string();
        };
        let mut buf = [0u16; MAX_PATH as usize * 2];
        let mut len = buf.len() as u32;
        let res = QueryFullProcessImageNameW(
            handle,
            PROCESS_NAME_WIN32,
            windows::core::PWSTR(buf.as_mut_ptr()),
            &mut len,
        );
        let _ = CloseHandle(handle);
        if res.is_ok() && len > 0 {
            let path = String::from_utf16_lossy(&buf[..len as usize]);
            Path::new(&path)
                .file_name()
                .and_then(|s| s.to_str())
                .unwrap_or("?")
                .to_string()
        } else {
            "?".to_string()
        }
    }
}

pub fn pid_processus(hwnd: isize) -> u32 {
    if hwnd == 0 {
        return 0;
    }
    unsafe {
        let mut pid = 0u32;
        GetWindowThreadProcessId(hwnd_from_isize(hwnd), Some(&mut pid));
        pid
    }
}

pub fn premier_plan_hwnd() -> isize {
    isize_from_hwnd(unsafe { GetForegroundWindow() })
}

pub fn est_blocnotes(hwnd: isize) -> bool {
    nom_processus(hwnd).eq_ignore_ascii_case("notepad.exe")
}

pub fn est_devant(hwnd: isize) -> bool {
    if hwnd == 0 {
        return false;
    }
    let actuelle = premier_plan_hwnd();
    if actuelle == 0 {
        return false;
    }
    if racine(actuelle) == hwnd {
        return true;
    }
    let cls = classe_fenetre(hwnd);
    cls != "ApplicationFrameWindow"
        && pid_processus(actuelle) == pid_processus(hwnd)
        && classe_fenetre(actuelle) == cls
}

unsafe extern "system" fn enum_enfants_proc(child: HWND, lparam: LPARAM) -> BOOL {
    unsafe {
        let vec = &mut *(lparam.0 as *mut Vec<isize>);
        vec.push(isize_from_hwnd(child));
    }
    BOOL(1)
}

fn enfants_de(hwnd: isize) -> Vec<isize> {
    let mut out: Vec<isize> = Vec::new();
    unsafe {
        let _ = EnumChildWindows(
            Some(hwnd_from_isize(hwnd)),
            Some(enum_enfants_proc),
            LPARAM(&mut out as *mut _ as isize),
        );
    }
    out
}

/// Fenêtres visibles de ce processus (casse ignorée, support ApplicationFrameWindow).
pub fn hwnds_de_process(exe: &str) -> Vec<isize> {
    let cible = exe.trim().to_lowercase();
    if cible.is_empty() {
        return Vec::new();
    }
    struct Ctx {
        cible: String,
        trouvees: Vec<isize>,
    }
    unsafe extern "system" fn cb(h: HWND, lparam: LPARAM) -> BOOL {
        unsafe {
            let ctx = &mut *(lparam.0 as *mut Ctx);
            let hi = isize_from_hwnd(h);
            if IsWindowVisible(h).as_bool() && !titre_fenetre(hi).is_empty() {
                let mut appartient = nom_processus(hi).to_lowercase() == ctx.cible;
                if !appartient && classe_fenetre(hi) == "ApplicationFrameWindow" {
                    appartient = enfants_de(hi)
                        .into_iter()
                        .any(|c| nom_processus(c).to_lowercase() == ctx.cible);
                }
                if appartient {
                    ctx.trouvees.push(hi);
                }
            }
        }
        BOOL(1)
    }
    let mut ctx = Ctx {
        cible,
        trouvees: Vec::new(),
    };
    unsafe {
        let _ = EnumWindows(Some(cb), LPARAM(&mut ctx as *mut _ as isize));
    }
    ctx.trouvees
}

/// Une seule fenêtre par arbre, le cadre `ApplicationFrameWindow` d'abord.
pub fn principales(hs: &[isize]) -> Vec<isize> {
    let mut racines = Vec::new();
    for &h in hs {
        let r = racine(h);
        if !racines.contains(&r) {
            racines.push(r);
        }
    }
    let mut cadres = Vec::new();
    let mut autres = Vec::new();
    for h in racines {
        if classe_fenetre(h) == "ApplicationFrameWindow" {
            cadres.push(h);
        } else {
            autres.push(h);
        }
    }
    cadres.extend(autres);
    cadres
}

/// Boîte de dialogue modale `#32770` appartenant à `hwnd` (ex. « Enregistrer ? » du Bloc-notes).
pub fn boite_enregistrement(hwnd: isize) -> bool {
    struct Ctx {
        owner: isize,
        trouve: bool,
    }
    unsafe extern "system" fn cb(h: HWND, lparam: LPARAM) -> BOOL {
        unsafe {
            let ctx = &mut *(lparam.0 as *mut Ctx);
            let hi = isize_from_hwnd(h);
            if let Ok(owner) = GetWindow(h, GW_OWNER) {
                if isize_from_hwnd(owner) == ctx.owner
                    && classe_fenetre(hi) == "#32770"
                    && IsWindowVisible(h).as_bool()
                {
                    ctx.trouve = true;
                }
            }
        }
        BOOL(1)
    }
    let mut ctx = Ctx {
        owner: hwnd,
        trouve: false,
    };
    unsafe {
        let _ = EnumWindows(Some(cb), LPARAM(&mut ctx as *mut _ as isize));
    }
    ctx.trouve
}

/// Ferme une fenêtre par `WM_CLOSE`, attend 0,6 s, détecte la boîte d'enregistrement du Bloc-notes.
pub fn fermer_fenetre(hwnd: isize) -> String {
    if hwnd == 0 || !est_fenetre(hwnd) {
        return "aucune fenêtre trouvée".to_string();
    }
    if unsafe { PostMessageW(Some(hwnd_from_isize(hwnd)), WM_CLOSE, Default::default(), Default::default()) }
        .is_err()
    {
        return "fermeture en échec".to_string();
    }
    std::thread::sleep(std::time::Duration::from_millis(600));
    if est_fenetre(hwnd) {
        if est_blocnotes(hwnd) && boite_enregistrement(hwnd) {
            return "le Bloc-notes demande d'enregistrer avant de fermer : je n'ai rien fermé ni enregistré".to_string();
        }
        return "la fenêtre refuse la fermeture (processus administrateur ?)".to_string();
    }
    "fenêtre fermée".to_string()
}

/// Fenêtre agrandie (plein écran de travail) ?
pub fn est_agrandie(hwnd: isize) -> bool {
    hwnd != 0
        && unsafe { windows::Win32::UI::WindowsAndMessaging::IsZoomed(hwnd_from_isize(hwnd)).as_bool() }
}

pub fn restaurer_si_icone(hwnd: isize) -> bool {
    unsafe {
        if windows::Win32::UI::WindowsAndMessaging::IsIconic(hwnd_from_isize(hwnd)).as_bool() {
            let _ = ShowWindow(hwnd_from_isize(hwnd), SW_RESTORE);
            std::thread::sleep(std::time::Duration::from_millis(300));
            return true;
        }
        false
    }
}

pub fn operation_fenetre_hwnd(hwnd: isize, op: &str) -> String {
    match op {
        "close" => fermer_fenetre(hwnd),
        "maximize" => {
            let _ = unsafe { ShowWindow(hwnd_from_isize(hwnd), SW_MAXIMIZE) };
            "fenêtre agrandie".to_string()
        }
        "minimize" => {
            let _ = unsafe { ShowWindow(hwnd_from_isize(hwnd), SW_MINIMIZE) };
            "fenêtre réduite".to_string()
        }
        "restore" => {
            let _ = unsafe { ShowWindow(hwnd_from_isize(hwnd), SW_RESTORE) };
            "fenêtre restaurée".to_string()
        }
        _ => format!("opération de fenêtre inconnue : {op}"),
    }
}
