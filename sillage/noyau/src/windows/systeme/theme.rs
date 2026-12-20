//! Mode sombre / clair des applications Windows via registre + diffusion WM_SETTINGCHANGE.

use winreg::enums::HKEY_CURRENT_USER;
use winreg::RegKey;
use windows::core::PCWSTR;
use windows::Win32::Foundation::{HWND, LPARAM, WPARAM};
use windows::Win32::UI::WindowsAndMessaging::{
    SendMessageTimeoutW, HWND_BROADCAST, SMTO_ABORTIFHUNG, WM_SETTINGCHANGE,
};

const CLE_THEME: &str = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize";

pub fn theme_sombre_actif() -> bool {
    let Ok(hkcu) = RegKey::predef(HKEY_CURRENT_USER).open_subkey(CLE_THEME) else {
        return false;
    };
    match hkcu.get_value::<u32, _>("AppsUseLightTheme") {
        Ok(v) => v == 0,
        Err(_) => false,
    }
}

fn diffuser_changement_theme() {
    let wide: Vec<u16> = "ImmersiveColorSet\0".encode_utf16().collect();
    let mut res: usize = 0;
    unsafe {
        let _ = SendMessageTimeoutW(
            HWND_BROADCAST,
            WM_SETTINGCHANGE,
            WPARAM(0),
            LPARAM(wide.as_ptr() as isize),
            SMTO_ABORTIFHUNG,
            3000,
            Some(&mut res),
        );
    }
    let _ = HWND::default();
    let _ = PCWSTR::null();
}

pub fn poser_theme(sombre: bool) -> bool {
    let Ok(hkcu) = RegKey::predef(HKEY_CURRENT_USER).create_subkey(CLE_THEME) else {
        return false;
    };
    let val: u32 = if sombre { 0 } else { 1 };
    if hkcu.0.set_value("AppsUseLightTheme", &val).is_err() {
        return false;
    }
    if hkcu.0.set_value("SystemUsesLightTheme", &val).is_err() {
        return false;
    }
    diffuser_changement_theme();
    true
}
