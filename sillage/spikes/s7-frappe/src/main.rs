//! Spike S7 : frappe SendInput UTF-16 dans SA PROPRE fenêtre Win32 (contrôle EDIT)
//! + relecture WM_GETTEXT + port de _mettre_avant vérifié sur deux fenêtres du spike.

use std::ffi::OsStr;
use std::os::windows::ffi::OsStrExt;
use std::time::{Duration, Instant};
use windows::core::PCWSTR;
use windows::Win32::Foundation::{HWND, LPARAM, WPARAM};
use windows::Win32::UI::Input::KeyboardAndMouse::{
    SendInput, SetFocus, INPUT, INPUT_0, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_KEYUP,
    KEYEVENTF_UNICODE, VIRTUAL_KEY,
};
use windows::Win32::System::Threading::AttachThreadInput;
use windows::Win32::UI::WindowsAndMessaging::{
    BringWindowToTop, CreateWindowExW, DispatchMessageW, FindWindowW,
    GetAncestor, GetForegroundWindow, GetMessageW, GetWindow, GetWindowThreadProcessId, IsIconic,
    IsWindow, IsWindowVisible, SendMessageW, SetForegroundWindow, ShowWindow, SwitchToThisWindow,
    TranslateMessage, GA_ROOT, GW_CHILD, MSG, SW_RESTORE, WM_CLOSE, WM_GETTEXT, WM_GETTEXTLENGTH,
    WS_BORDER, WS_CHILD, WS_OVERLAPPEDWINDOW, WS_VISIBLE,
};

fn to_wide(s: &str) -> Vec<u16> {
    OsStr::new(s).encode_wide().chain(std::iter::once(0)).collect()
}

fn racine(hwnd: HWND) -> HWND {
    unsafe {
        let r = GetAncestor(hwnd, GA_ROOT);
        if r.0.is_null() { hwnd } else { r }
    }
}

fn mettre_avant(hwnd: HWND) -> bool {
    unsafe {
        if hwnd.0.is_null() || !IsWindow(hwnd).as_bool() || !IsWindowVisible(hwnd).as_bool() {
            return false;
        }
        if IsIconic(hwnd).as_bool() {
            let _ = ShowWindow(hwnd, SW_RESTORE);
            std::thread::sleep(Duration::from_millis(200));
        }
        let act = GetForegroundWindow();
        if racine(act) != hwnd {
            let mut pid_a = 0u32;
            let mut pid_c = 0u32;
            let tid_a = GetWindowThreadProcessId(act, Some(&mut pid_a));
            let tid_c = GetWindowThreadProcessId(hwnd, Some(&mut pid_c));
            if tid_a != 0 && tid_a != tid_c {
                let _ = AttachThreadInput(tid_a, tid_c, true);
                let _ = SetForegroundWindow(hwnd);
                let _ = BringWindowToTop(hwnd);
                let _ = AttachThreadInput(tid_a, tid_c, false);
            } else {
                let _ = SetForegroundWindow(hwnd);
            }
        }
        let t0 = Instant::now();
        while t0.elapsed() < Duration::from_millis(800) {
            if racine(GetForegroundWindow()) == hwnd { return true; }
            std::thread::sleep(Duration::from_millis(30));
        }
        let _ = SwitchToThisWindow(hwnd, true);
        let t1 = Instant::now();
        while t1.elapsed() < Duration::from_millis(800) {
            if racine(GetForegroundWindow()) == hwnd { return true; }
            std::thread::sleep(Duration::from_millis(30));
        }
        false
    }
}

fn envoyer_texte(texte: &str) -> Result<(), String> {
    let units: Vec<u16> = texte.encode_utf16().collect();
    let mut events = Vec::with_capacity(units.len() * 2);
    for u in units {
        events.push(INPUT {
            r#type: INPUT_KEYBOARD,
            Anonymous: INPUT_0 {
                ki: KEYBDINPUT { wVk: VIRTUAL_KEY(0), wScan: u, dwFlags: KEYEVENTF_UNICODE, time: 0, dwExtraInfo: 0 },
            },
        });
        events.push(INPUT {
            r#type: INPUT_KEYBOARD,
            Anonymous: INPUT_0 {
                ki: KEYBDINPUT { wVk: VIRTUAL_KEY(0), wScan: u, dwFlags: KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, time: 0, dwExtraInfo: 0 },
            },
        });
    }
    let sent = unsafe { SendInput(&events, std::mem::size_of::<INPUT>() as i32) };
    if sent as usize != events.len() {
        return Err(format!("SendInput {sent}/{}", events.len()));
    }
    Ok(())
}

fn lire_edit(edit: HWND) -> String {
    unsafe {
        let len = SendMessageW(edit, WM_GETTEXTLENGTH, WPARAM(0), LPARAM(0)).0 as usize;
        let mut buf = vec![0u16; len + 1];
        SendMessageW(edit, WM_GETTEXT, WPARAM(len + 1), LPARAM(buf.as_mut_ptr() as isize));
        String::from_utf16_lossy(&buf[..len])
    }
}

fn main() {
    let _tid = std::thread::spawn(|| unsafe {
        let cls = to_wide("STATIC");
        let w1 = CreateWindowExW(
            Default::default(), PCWSTR(cls.as_ptr()), PCWSTR(to_wide("Sillage Spike S7 - F1").as_ptr()),
            WS_OVERLAPPEDWINDOW | WS_VISIBLE, 100, 100, 420, 140,
            None, None, None, None,
        ).unwrap();
        let _e1 = CreateWindowExW(
            Default::default(), PCWSTR(to_wide("EDIT").as_ptr()), PCWSTR(to_wide("").as_ptr()),
            WS_CHILD | WS_VISIBLE | WS_BORDER, 10, 10, 380, 40,
            w1, None, None, None,
        ).unwrap();
        let _w2 = CreateWindowExW(
            Default::default(), PCWSTR(cls.as_ptr()), PCWSTR(to_wide("Sillage Spike S7 - F2").as_ptr()),
            WS_OVERLAPPEDWINDOW | WS_VISIBLE, 200, 200, 320, 120,
            None, None, None, None,
        ).unwrap();
        let mut msg = MSG::default();
        while GetMessageW(&mut msg, None, 0, 0).as_bool() {
            let _ = TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    });
    std::thread::sleep(Duration::from_millis(300));
    unsafe {
        let f1 = FindWindowW(PCWSTR(to_wide("STATIC").as_ptr()), PCWSTR(to_wide("Sillage Spike S7 - F1").as_ptr())).unwrap();
        let f2 = FindWindowW(PCWSTR(to_wide("STATIC").as_ptr()), PCWSTR(to_wide("Sillage Spike S7 - F2").as_ptr())).unwrap();
        let e1 = GetWindow(f1, GW_CHILD).unwrap();

        assert!(mettre_avant(f1), "mettre_avant(f1) a échoué");
        // Donner le focus au contrôle EDIT en attachant temporairement la file du thread UI
        let mut pid_ui = 0u32;
        let tid_ui = GetWindowThreadProcessId(e1, Some(&mut pid_ui));
        let mut pid_cur = 0u32;
        let tid_cur = windows::Win32::System::Threading::GetCurrentThreadId();
        let _ = AttachThreadInput(tid_cur, tid_ui, true);
        let prev_focus = SetFocus(e1);
        let _ = AttachThreadInput(tid_cur, tid_ui, false);
        println!("Focus EDIT : prev={:?} cur_fg={:?}", prev_focus, GetForegroundWindow());
        std::thread::sleep(Duration::from_millis(150));
        let texte = "Ceci est un essai é à ç";
        envoyer_texte(texte).expect("SendInput");
        std::thread::sleep(Duration::from_millis(200));
        let relu = lire_edit(e1);
        println!("Texte relu : {relu:?} (attendu {texte:?}) -> {}", if relu == texte { "OK" } else { "DIFF" });

        assert!(mettre_avant(f2), "mettre_avant(f2) a échoué");
        std::thread::sleep(Duration::from_millis(100));
        assert!(racine(GetForegroundWindow()) == f2, "F2 pas au premier plan");

        assert!(mettre_avant(f1), "retour mettre_avant(f1) a échoué");
        std::thread::sleep(Duration::from_millis(100));
        let ok_fg = racine(GetForegroundWindow()) == f1;
        println!("Retour premier plan F1 : {ok_fg}");

        let _ = SendMessageW(f1, WM_CLOSE, WPARAM(0), LPARAM(0));
        let _ = SendMessageW(f2, WM_CLOSE, WPARAM(0), LPARAM(0));
        assert_eq!(relu, texte);
        assert!(ok_fg);
    }
}
