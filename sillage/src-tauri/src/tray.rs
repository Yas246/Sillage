//! Icône de zone de notification (tray) et son menu.

use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Emitter, Manager};

pub fn installer(app: &AppHandle) -> tauri::Result<()> {
    let ouvrir = MenuItem::with_id(app, "ouvrir", "Ouvrir", true, None::<&str>)?;
    let pause = MenuItem::with_id(app, "pause", "Pause / Reprendre", true, None::<&str>)?;
    let sep = PredefinedMenuItem::separator(app)?;
    let quitter = MenuItem::with_id(app, "quitter", "Quitter", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&ouvrir, &pause, &sep, &quitter])?;

    let mut builder = TrayIconBuilder::with_id("main")
        .menu(&menu)
        .tooltip(noyau::marque::NOM)
        .on_menu_event(|app, ev| match ev.id.as_ref() {
            "ouvrir" => {
                if let Some(w) = app.get_webview_window("main") {
                    let _ = w.show();
                    let _ = w.set_focus();
                }
            }
            "pause" => {
                let _ = app.emit("tray-pause-toggle", ());
            }
            "quitter" => {
                app.exit(0);
            }
            _ => {}
        });

    if let Ok(img) = tauri::image::Image::from_bytes(include_bytes!("../icons/tray-normal.png")) {
        builder = builder.icon(img);
    }
    builder.build(app)?;
    Ok(())
}

#[allow(dead_code)]
pub fn definir_icone(app: &AppHandle, etat: &str) {
    let bytes: &'static [u8] = match etat {
        "ecoute" => include_bytes!("../icons/tray-rec.png"),
        "pause" => include_bytes!("../icons/tray-pause.png"),
        _ => include_bytes!("../icons/tray-normal.png"),
    };
    if let (Some(tray), Ok(img)) = (app.tray_by_id("main"), tauri::image::Image::from_bytes(bytes)) {
        let _ = tray.set_icon(Some(img));
    }
}
