//! Spike S2 : UI Automation (BFS 400 visites, lecture curseur Luminosité,
//! interrupteur mode avion par AutomationId en LECTURE SEULE).

use std::collections::VecDeque;
use std::process::Command;
use std::time::{Duration, Instant};
use uiautomation::patterns::{UIRangeValuePattern, UITogglePattern};
use uiautomation::types::Handle;
use uiautomation::UIAutomation;
use windows::Win32::Foundation::{HWND, LPARAM, WPARAM};
use windows::Win32::UI::WindowsAndMessaging::{
    GetForegroundWindow, GetWindowThreadProcessId, PostMessageW, WM_CLOSE,
};

fn ouvrir_uri(uri: &str) {
    let _ = Command::new("cmd").args(["/C", "start", "", uri]).spawn();
}

fn fermer_parametres() {
    unsafe {
        let fg = GetForegroundWindow();
        if fg.0.is_null() { return; }
        let mut pid = 0u32;
        GetWindowThreadProcessId(fg, Some(&mut pid));
        if pid != 0 {
            let _ = PostMessageW(HWND(fg.0), WM_CLOSE, WPARAM(0), LPARAM(0));
        }
    }
}

fn main() {
    println!("Ouverture ms-settings:display…");
    ouvrir_uri("ms-settings:display");
    std::thread::sleep(Duration::from_secs(2));

    let t0 = Instant::now();
    let ui = UIAutomation::new().expect("UIAutomation::new");
    let fg0 = unsafe { GetForegroundWindow() };
    let root = ui.element_from_handle(Handle::from(fg0.0 as isize)).expect("element_from_handle display");
    let walker = ui.get_control_view_walker().expect("walker");

    let mut q = VecDeque::new();
    q.push_back(root);
    let mut visits = 0usize;
    let mut shown = 0usize;
    let mut slider_val: Option<f64> = None;

    while let Some(el) = q.pop_front() {
        if visits >= 400 { break; }
        visits += 1;
        let ctype = el.get_control_type().map(|c| format!("{c:?}")).unwrap_or_default();
        let name = el.get_name().unwrap_or_default();
        let aid = el.get_automation_id().unwrap_or_default();
        let rect = el.get_bounding_rectangle().map(|r| (r.get_left(), r.get_top(), r.get_right(), r.get_bottom())).unwrap_or((0, 0, 0, 0));
        let rv = el.get_pattern::<UIRangeValuePattern>().ok().and_then(|p| p.get_value().ok());
        if shown < 50 {
            println!("  [{visits:3}] {ctype:14} | aid={aid:.40} | nom={name:.45} | rect={rect:?} | rv={rv:?}");
            shown += 1;
        }
        if ctype.contains("Slider") && name.to_lowercase().contains("luminos") {
            slider_val = rv;
        }
        if let Ok(child) = walker.get_first_child(&el) {
            q.push_back(child.clone());
            let mut cur = child;
            while let Ok(next) = walker.get_next_sibling(&cur) {
                q.push_back(next.clone());
                cur = next;
            }
        }
    }
    println!("BFS terminé : {visits} visites en {} ms | slider Luminosité = {slider_val:?}", t0.elapsed().as_millis());

    println!("Ouverture ms-settings:network-airplanemode…");
    ouvrir_uri("ms-settings:network-airplanemode");
    std::thread::sleep(Duration::from_secs(2));
    let t1 = Instant::now();
    let fg = unsafe { GetForegroundWindow() };
    let fg_el = ui.element_from_handle(Handle::from(fg.0 as isize)).expect("element_from_handle");
    let mut q2 = VecDeque::new();
    q2.push_back(fg_el);
    let mut v2 = 0usize;
    let mut toggle_state = None;
    while let Some(el) = q2.pop_front() {
        if v2 >= 400 { break; }
        v2 += 1;
        let aid = el.get_automation_id().unwrap_or_default();
        if aid.starts_with("SystemSettings_Radio_IsAirplaneModeEnabl") {
            let name = el.get_name().unwrap_or_default();
            let ts = el.get_pattern::<UITogglePattern>().ok().and_then(|p| p.get_toggle_state().ok());
            println!("  Interrupteur mode avion trouvé : aid={aid} | nom={name:?} | toggle={ts:?}");
            toggle_state = ts;
            break;
        }
        if let Ok(child) = walker.get_first_child(&el) {
            q2.push_back(child.clone());
            let mut cur = child;
            while let Ok(next) = walker.get_next_sibling(&cur) {
                q2.push_back(next.clone());
                cur = next;
            }
        }
    }
    println!("Recherche mode avion : {v2} visites en {} ms | toggle={toggle_state:?}", t1.elapsed().as_millis());
    fermer_parametres();
    std::thread::sleep(Duration::from_millis(500));
}
