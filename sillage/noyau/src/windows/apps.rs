//! Résolution et lancement d'applications (`APPS`, alias, pages Paramètres,
//! recherche sémantique >= 0,72, fuzzy >= 0,75), fenêtres d'app, bureau, `executer`.

use std::collections::HashMap;
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::OnceLock;
use std::time::{Duration, Instant};

use fancy_regex::Regex;
use serde_json::Value;

use crate::evenements::Confirmateur;
use crate::texte::sans_accents_trim;
use crate::windows::catalogue::{
    app_installee, chercher_catalogue, page_parametres, recherche_semantique_apps,
};
use crate::windows::clavier::{clavier_vers, envoyer_touches};
use crate::windows::fenetres::{
    est_blocnotes, hwnds_de_process, nom_processus, principales, titre_court, titre_fenetre,
};
use crate::windows::garde::{blocnotes_touche_refusee, preparer_blocnotes};
use crate::windows::media::executer_media;
use crate::windows::premier_plan::{mettre_avant, ContexteWindows};
use crate::windows::systeme::regler_systeme;
use crate::windows::vue::sensibilise;
use crate::windows::winget::desinstaller;

const CREATE_NO_WINDOW: u32 = 0x0800_0000;

fn table_apps() -> &'static HashMap<&'static str, &'static str> {
    static MAP: OnceLock<HashMap<&'static str, &'static str>> = OnceLock::new();
    MAP.get_or_init(|| {
        let user = std::env::var("USERPROFILE").unwrap_or_else(|_| r"C:\Users\Administrator".into());
        // Table statique pour les chemins système + résolution dynamique pour Spotify/Discord
        let mut m: HashMap<&'static str, &'static str> = HashMap::new();
        m.insert("vlc", r"C:\Program Files\VideoLAN\VLC\vlc.exe");
        m.insert("obs", r"C:\Program Files\obs-studio\bin\64bit\obs64.exe");
        m.insert("chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe");
        m.insert("brave", r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe");
        m.insert("zen", r"C:\Program Files\Zen Browser\zen.exe");
        m.insert("whatsapp", r"shell:AppsFolder\5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App");
        m.insert("libreoffice", r"C:\Program Files\LibreOffice\program\soffice.exe");
        m.insert("audacity", r"C:\Program Files\Audacity\Audacity.exe");
        m.insert("gestionnaire des taches", r"C:\Windows\System32\taskmgr.exe");
        m.insert("gestionnaire", r"C:\Windows\System32\taskmgr.exe");
        m.insert("task manager", r"C:\Windows\System32\taskmgr.exe");
        m.insert("taches", r"C:\Windows\System32\taskmgr.exe");
        m.insert("parametres", "ms-settings:");
        m.insert("parametres windows", "ms-settings:");
        m.insert("reglages", "ms-settings:");
        m.insert("settings", "ms-settings:");
        m.insert("bloc-notes", "notepad.exe");
        m.insert("notepad", "notepad.exe");
        m.insert("peinture", "mspaint.exe");
        m.insert("paint", "mspaint.exe");
        m.insert("calculatrice", "calc.exe");
        m.insert("calculette", "calc.exe");
        m.insert("calculator", "calc.exe");
        m.insert("explorateur", "explorer.exe");
        m.insert("explorer", "explorer.exe");
        m.insert("fichiers", "explorer.exe");
        m.insert("invite", "cmd.exe");
        m.insert("terminal", "cmd.exe");
        m.insert("cmd", "cmd.exe");
        m.insert("edge", "msedge");
        m.insert("bord", "msedge");
        m.insert("word", "winword");
        m.insert("excel", "excel");
        // Spotify & Discord : dossiers du compte courant (écart : la référence les codait en dur)
        let appdata = std::env::var("APPDATA").unwrap_or_else(|_| format!(r"{user}\AppData\Roaming"));
        let local = std::env::var("LOCALAPPDATA").unwrap_or_else(|_| format!(r"{user}\AppData\Local"));
        m.insert("spotify", Box::leak(format!(r"{appdata}\Spotify\Spotify.exe").into_boxed_str()));
        m.insert("discord", Box::leak(format!(r"{local}\Discord\Discord.exe").into_boxed_str()));
        m
    })
}

fn dossier_alias() -> PathBuf {
    let local = std::env::var("LOCALAPPDATA").unwrap_or_default();
    PathBuf::from(local).join(r"Microsoft\WindowsApps")
}

/// Les entrées et sorties standard de Sillage cessent d'être héritables. Sans cela, une
/// application lancée et restée ouverte (Spotify, Edge…) garde une copie du tube de sortie de
/// `sillage-cli`, et le programme qui lit cette sortie attend sa fin tant que l'application
/// tourne. La référence lance par `os.startfile` ou `Popen` (aucun héritage). Rust duplique
/// lui-même les descripteurs qu'il transmet volontairement à un enfant : les autres lancements
/// (llama-server, tasklist, winget) n'en sont pas affectés.
fn sorties_standard_non_heritables() {
    use std::os::windows::io::AsRawHandle;
    use windows::Win32::Foundation::{SetHandleInformation, HANDLE, HANDLE_FLAGS, HANDLE_FLAG_INHERIT};
    let standard = [
        std::io::stdin().as_raw_handle(),
        std::io::stdout().as_raw_handle(),
        std::io::stderr().as_raw_handle(),
    ];
    for h in standard {
        if !h.is_null() {
            let _ = unsafe { SetHandleInformation(HANDLE(h), HANDLE_FLAG_INHERIT.0, HANDLE_FLAGS(0)) };
        }
    }
}

/// `cmd /c start "" cible`, sans fenêtre et sans rien transmettre de Sillage à l'application.
pub(crate) fn lancer_par_start(cible: &str) -> std::io::Result<std::process::Child> {
    use std::process::Stdio;
    sorties_standard_non_heritables();
    Command::new("cmd")
        .args(["/c", "start", "", cible])
        .creation_flags(CREATE_NO_WINDOW)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
}

fn ouvrir_chemin_windows(cible: &str) -> Result<(), String> {
    lancer_par_start(cible).map(|_| ()).map_err(|e| e.to_string())
}

fn nom_exe_attendu(cible: &str) -> String {
    if cible.is_empty() || cible.to_lowercase().starts_with("shell:") {
        return String::new();
    }
    Path::new(cible)
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("")
        .to_string()
}

/// Processus qui porte vraiment la fenêtre d'une cible de lancement. Écart avec la référence,
/// qui attendait une fenêtre du nom lancé : sans extension (« msedge »), aucun processus ne
/// s'appelle ainsi ; et depuis Windows 11, `calc.exe` lance `CalculatorApp.exe` puis se ferme.
fn exe_reel(exe: &str) -> String {
    let e = exe.trim();
    if e.is_empty() || (e.contains(':') && !Path::new(e).is_absolute()) {
        return e.to_string();
    }
    let avec = if Path::new(e).extension().is_none() {
        format!("{e}.exe")
    } else {
        e.to_string()
    };
    match avec.to_lowercase().as_str() {
        "calc.exe" => "CalculatorApp.exe".to_string(),
        _ => avec,
    }
}

fn attendre_fenetre(exe: &str, ancien_fg: isize, delai_s: f64) -> isize {
    let t0 = Instant::now();
    while t0.elapsed().as_secs_f64() < delai_s {
        let hs: Vec<isize> = if !exe.is_empty() {
            hwnds_de_process(exe)
        } else {
            let fg = crate::windows::fenetres::premier_plan_hwnd();
            if fg != 0
                && fg != ancien_fg
                && crate::windows::fenetres::fenetre_valide(fg)
                && !titre_fenetre(fg).is_empty()
            {
                vec![fg]
            } else {
                Vec::new()
            }
        };
        if !hs.is_empty() {
            std::thread::sleep(Duration::from_millis(500));
            return *hs.last().unwrap();
        }
        std::thread::sleep(Duration::from_millis(150));
    }
    0
}

/// Un processus de ce nom tourne-t-il (avec ou sans fenêtre) ?
fn processus_present(exe: &str) -> bool {
    let Ok(sortie) = Command::new("tasklist")
        .args(["/FI", &format!("IMAGENAME eq {exe}"), "/NH", "/FO", "CSV"])
        .creation_flags(CREATE_NO_WINDOW)
        .output()
    else {
        return true; // dans le doute, le message prudent d'avant
    };
    String::from_utf8_lossy(&sortie.stdout)
        .to_lowercase()
        .contains(&format!("\"{}\"", exe.to_lowercase()))
}

fn demarrer(ctx: &mut ContexteWindows, cible: &str, exe: &str, nom_affiche: &str) -> Value {
    let reel = exe_reel(exe);
    let exe = reel.as_str();
    let ancien = crate::windows::fenetres::premier_plan_hwnd();
    let mut dernier_err = String::new();
    for essai in 1..=2 {
        match ouvrir_chemin_windows(cible) {
            Ok(()) => {
                dernier_err.clear();
                break;
            }
            Err(e) => {
                dernier_err = e;
                if essai == 1 {
                    std::thread::sleep(Duration::from_millis(800));
                }
            }
        }
    }
    if !dernier_err.is_empty() {
        return serde_json::json!({
            "ok": false,
            "message": format!("je n'ai pas réussi à lancer {nom_affiche} ({dernier_err})"),
            "exe": "",
            "hwnd": 0,
        });
    }
    let hwnd = attendre_fenetre(exe, ancien, 5.0);
    if !exe.is_empty() && hwnd == 0 {
        // Écart : aucun processus de l'application ne tourne -> elle ne s'est pas lancée du
        // tout (mesuré : `calc.exe` sans la Calculatrice du Store ne fait rien), ne pas
        // prétendre le contraire.
        let message = if processus_present(exe) {
            format!("« {nom_affiche} » a été lancée mais sa fenêtre n'est pas apparue")
        } else {
            format!("« {nom_affiche} » ne s'est pas ouverte : l'application n'est sans doute pas installée sur ce PC")
        };
        return serde_json::json!({
            "ok": false,
            "message": message,
            "exe": exe,
            "hwnd": 0,
        });
    }
    ctx.marquer_ouverture(hwnd);
    serde_json::json!({
        "ok": true,
        "message": format!("j'ouvre {nom_affiche}"),
        "exe": exe,
        "hwnd": hwnd,
    })
}

/// Port exact de `actions.ouvrir_app_detail(nom)`.
pub fn ouvrir_app_detail(ctx: &mut ContexteWindows, racine: &Path, nom: &str) -> Value {
    let nom = nom.trim().to_lowercase();
    let cle = sans_accents_trim(&nom);
    if cle.is_empty() {
        return serde_json::json!({
            "ok": false,
            "message": "aucune application demandée",
            "exe": "",
            "hwnd": 0,
        });
    }
    let apps = table_apps();
    if let Some(&cible) = apps.get(cle.as_str()) {
        if cible == "ms-settings:" {
            return demarrer(ctx, cible, "SystemSettings.exe", "les Paramètres");
        }
        if Path::new(cible).is_absolute() {
            // Écart : chemin de la table absent sur cette machine (autre dossier
            // d'installation, version du Store) -> la suite de la cascade le cherche
            // (alias, catalogue sémantique) au lieu d'abandonner.
            if Path::new(cible).is_file() {
                return demarrer(ctx, cible, &nom_exe_attendu(cible), &nom);
            }
        } else {
            let alias = dossier_alias().join(cible);
            if alias.is_file() {
                return demarrer(ctx, &alias.to_string_lossy(), cible, &nom);
            }
            return demarrer(ctx, cible, cible, &nom);
        }
    }
    if nom.starts_with("http") || nom.starts_with("www") {
        let url = if nom.starts_with("http") {
            nom.clone()
        } else {
            format!("https://{nom}")
        };
        return demarrer(ctx, &url, "", &nom);
    }
    let alias_exe = dossier_alias().join(format!("{nom}.exe"));
    if alias_exe.is_file() {
        return demarrer(ctx, &alias_exe.to_string_lossy(), &format!("{nom}.exe"), &nom);
    }
    if let Some((pnom, puri)) = page_parametres(racine, &nom) {
        return demarrer(
            ctx,
            &puri,
            "SystemSettings.exe",
            &format!("les Paramètres ({pnom})"),
        );
    }
    let resultats = recherche_semantique_apps(racine, &nom, 3);
    let (trouvee, score) = match resultats.first() {
        Some((a, s)) => (Some(a.clone()), *s),
        None => (None, 0.0),
    };
    if let Some(ref app) = trouvee {
        if score >= 0.72 {
            if !app.exe.is_empty() {
                return demarrer(ctx, &app.exe, &nom_exe_attendu(&app.exe), &app.nom);
            }
            if !app.appid.is_empty() {
                return demarrer(ctx, &format!("shell:AppsFolder\\{}", app.appid), "", &app.nom);
            }
            return serde_json::json!({
                "ok": false,
                "message": format!("« {} » est installée mais sans exécutable identifiable", app.nom),
                "exe": "",
                "hwnd": 0,
            });
        }
    }
    // Fuzzy sur la table APPS (>= 0,75)
    let mut meilleur: Option<(&str, f32)> = None;
    for &k in apps.keys() {
        let r = rapidfuzz::fuzz::ratio(cle.chars(), sans_accents_trim(k).chars()) as f32;
        if meilleur.map(|(_, s)| r > s).unwrap_or(true) {
            meilleur = Some((k, r));
        }
    }
    if let Some((k, s)) = meilleur {
        if s >= 0.75 {
            return ouvrir_app_detail(ctx, racine, k);
        }
    }
    if let Some(ref app) = trouvee {
        if score >= 0.55 {
            return serde_json::json!({
                "ok": false,
                "exe": "",
                "hwnd": 0,
                "message": format!("tu veux dire « {} » ? Redise-le ou précise, je ne lance pas en dessous de 72 % de confiance", app.nom),
            });
        }
    }
    let indice = match trouvee {
        Some(app) if !app.nom.is_empty() => format!(" (tu pensais à « {} » ?)", app.nom),
        _ => String::new(),
    };
    serde_json::json!({
        "ok": false,
        "message": format!("je ne connais pas l'app « {nom} »{indice}"),
        "exe": "",
        "hwnd": 0,
    })
}

/// Port exact de `actions._entree_catalogue` (seuil haut 0,80).
pub fn entree_catalogue(racine: &Path, nom_app: &str) -> Option<crate::windows::catalogue::EntreeApp> {
    let cle = sans_accents_trim(nom_app);
    if cle.is_empty() {
        return None;
    }
    let exact = chercher_catalogue(racine, nom_app);
    if let Some(ref ex) = exact {
        if sans_accents_trim(&ex.nom) == cle {
            return exact;
        }
    }
    let res = recherche_semantique_apps(racine, nom_app, 1);
    if let Some((app, score)) = res.first() {
        if *score >= 0.80 {
            return Some(app.clone());
        }
    }
    None
}

/// Port exact de `actions._exe_de_app`.
pub fn exe_de_app(racine: &Path, nom_app: &str) -> String {
    let cle = sans_accents_trim(nom_app);
    if let Some(&cible) = table_apps().get(cle.as_str()) {
        if cible == "ms-settings:" {
            return "SystemSettings.exe".into();
        }
        if Path::new(cible).is_absolute() {
            return nom_exe_attendu(cible);
        }
        return exe_reel(cible);
    }
    if let Some(entree) = entree_catalogue(racine, nom_app) {
        if !entree.exe.is_empty() {
            return nom_exe_attendu(&entree.exe);
        }
    }
    String::new()
}

/// Fenêtres visibles d'une app par son nom (`actions.fenetres_de_app`).
pub fn fenetres_de_app(ctx: &ContexteWindows, racine: &Path, nom: &str) -> Vec<isize> {
    let exe = exe_de_app(racine, nom);
    let hs = if !exe.is_empty() {
        hwnds_de_process(&exe)
    } else {
        Vec::new()
    };
    if !hs.is_empty() {
        return principales(&hs);
    }
    let cle = sans_accents_trim(nom);
    if cle.chars().count() >= 3 {
        struct Ctx {
            console: isize,
            cle: String,
            titres: Vec<isize>,
        }
        unsafe extern "system" fn cb(
            h: windows::Win32::Foundation::HWND,
            lp: windows::Win32::Foundation::LPARAM,
        ) -> windows::Win32::Foundation::BOOL {
            unsafe {
                let c = &mut *(lp.0 as *mut Ctx);
                let hi = crate::windows::fenetres::isize_from_hwnd(h);
                if hi != c.console
                    && windows::Win32::UI::WindowsAndMessaging::IsWindowVisible(h).as_bool()
                    && sans_accents_trim(&titre_fenetre(hi)).contains(&c.cle)
                {
                    c.titres.push(hi);
                }
            }
            windows::Win32::Foundation::BOOL(1)
        }
        let mut c = Ctx {
            console: ctx.console_hwnd,
            cle,
            titres: Vec::new(),
        };
        unsafe {
            let _ = windows::Win32::UI::WindowsAndMessaging::EnumWindows(
                Some(cb),
                windows::Win32::Foundation::LPARAM(&mut c as *mut _ as isize),
            );
        }
        return c.titres;
    }
    Vec::new()
}

pub fn app_installee_racine(racine: &Path, nom: &str) -> Option<String> {
    app_installee(racine, nom)
}

pub fn focus_app(ctx: &mut ContexteWindows, racine: &Path, nom: &str) -> Value {
    let nom_bas = nom.trim().to_lowercase();
    let hs = fenetres_de_app(ctx, racine, &nom_bas);
    if let Some(&h) = hs.first() {
        if mettre_avant(h, 2.5) {
            ctx.cible_clavier = h;
            return serde_json::json!({
                "ok": true,
                "message": format!("{nom_bas} est au premier plan"),
                "hwnd": h,
            });
        }
    }
    let r = ouvrir_app_detail(ctx, racine, &nom_bas);
    if let Some(h) = r.get("hwnd").and_then(|v| v.as_i64()) {
        ctx.cible_clavier = h as isize;
    }
    r
}

pub fn cible_navigation(ctx: &mut ContexteWindows, racine: &Path, app: &str) -> Result<isize, String> {
    let app = app.trim();
    if !app.is_empty() {
        let hs = fenetres_de_app(ctx, racine, app);
        if let Some(&h) = hs.first() {
            return Ok(h);
        }
        if !exe_de_app(racine, app).is_empty() {
            let r = ouvrir_app_detail(ctx, racine, app);
            let h = r.get("hwnd").and_then(|v| v.as_i64()).unwrap_or(0) as isize;
            if h != 0 {
                return Ok(h);
            }
            return Err(r
                .get("message")
                .and_then(|v| v.as_str())
                .unwrap_or("impossible d'ouvrir l'application")
                .to_string());
        }
    }
    if crate::windows::fenetres::fenetre_valide(ctx.cible_clavier)
        && ctx.cible_clavier != ctx.console_hwnd
    {
        return Ok(ctx.cible_clavier);
    }
    if ctx.mode_test {
        return Err("aucune fenêtre visée pour naviguer (mode test : nomme l'app)".into());
    }
    Ok(ctx.fenetre_utilisateur())
}

pub fn montrer_bureau() -> String {
    let _ = envoyer_touches("#d");
    "bureau".into()
}

/// Exécute une étape JSON (`actions.executer`).
pub fn executer_etape(
    ctx: &mut ContexteWindows,
    racine: &Path,
    decision: &Value,
    commandes_dictees: &str,
    confirmateur: &dyn Confirmateur,
) -> Value {
    let action = decision
        .get("action")
        .and_then(|v| v.as_str())
        .unwrap_or("stop");
    let args = decision
        .get("args")
        .cloned()
        .unwrap_or_else(|| serde_json::json!({}));
    let a_confirmer = sensibilise(commandes_dictees);

    match action {
        "open_app" => {
            let nom = args.get("name").and_then(|v| v.as_str()).unwrap_or("");
            let r = ouvrir_app_detail(ctx, racine, nom);
            ctx.cible_clavier = r.get("hwnd").and_then(|v| v.as_i64()).unwrap_or(0) as isize;
            serde_json::json!({
                "ok": r["ok"],
                "message": r["message"],
                "a_confirmer": false,
                "hwnd": r["hwnd"],
            })
        }
        "focus_app" => {
            let nom = args.get("name").and_then(|v| v.as_str()).unwrap_or("");
            let r = focus_app(ctx, racine, nom);
            serde_json::json!({
                "ok": r["ok"],
                "message": r["message"],
                "a_confirmer": false,
                "hwnd": r["hwnd"],
            })
        }
        "window" => {
            let op = args.get("op").and_then(|v| v.as_str()).unwrap_or("");
            let app = args.get("app").and_then(|v| v.as_str()).unwrap_or("");
            let hwnd = if !app.is_empty() {
                let mut hs = fenetres_de_app(ctx, racine, app);
                if hs.is_empty() {
                    if op == "close" {
                        return serde_json::json!({
                            "ok": true,
                            "message": format!("« {app} » n'est pas lancée"),
                            "a_confirmer": a_confirmer,
                            "hwnd": 0,
                        });
                    }
                    let h = ouvrir_app_detail(ctx, racine, app)
                        .get("hwnd")
                        .and_then(|v| v.as_i64())
                        .unwrap_or(0) as isize;
                    if h != 0 {
                        hs.push(h);
                    }
                }
                hs.first().copied().unwrap_or(0)
            } else {
                ctx.fenetre_utilisateur()
            };
            let msg = crate::windows::premier_plan::gerer_fenetre(ctx, op, hwnd);
            serde_json::json!({
                "ok": true,
                "message": msg,
                "a_confirmer": a_confirmer,
                "hwnd": hwnd,
            })
        }
        "show_desktop" => serde_json::json!({
            "ok": true,
            "message": montrer_bureau(),
            "a_confirmer": a_confirmer,
            "hwnd": 0,
        }),
        "media" => {
            let op = args.get("op").and_then(|v| v.as_str()).unwrap_or("");
            let query = args.get("query").and_then(|v| v.as_str()).unwrap_or("");
            let app = args.get("app").and_then(|v| v.as_str()).unwrap_or("spotify");
            let steps = args.get("steps").and_then(|v| v.as_i64()).unwrap_or(3) as i32;
            // Préparer la fenêtre Spotify avant d'emprunter `ctx` mutablement dans `executer_media`
            let besoin_spotify = matches!(
                app.trim().to_lowercase().as_str(),
                "spotify" | ""
            ) && !est_app_volume_sys(app) && !matches!(op, "volume_up" | "volume_down" | "sound_off" | "sound_on") || (!est_app_volume_sys(app) && matches!(app.trim().to_lowercase().as_str(), "spotify" | ""));
            let spotify_info: Option<(isize, String)> = if besoin_spotify {
                let hs = fenetres_de_app(ctx, racine, "spotify");
                if let Some(&h) = hs.first() {
                    Some((h, nom_processus(h)))
                } else {
                    let r = ouvrir_app_detail(ctx, racine, "spotify");
                    let h = r.get("hwnd").and_then(|v| v.as_i64()).unwrap_or(0) as isize;
                    if h != 0 {
                        std::thread::sleep(Duration::from_millis(1000));
                        Some((h, nom_processus(h)))
                    } else {
                        None
                    }
                }
            } else {
                None
            };
            let msg = executer_media(ctx, op, query, app, steps, |_| spotify_info);
            serde_json::json!({
                "ok": true,
                "message": msg,
                "a_confirmer": a_confirmer,
                "hwnd": 0,
            })
        }
        "system" => {
            let setting = args.get("setting").and_then(|v| v.as_str()).unwrap_or("");
            let op = args.get("op").and_then(|v| v.as_str()).unwrap_or("");
            let valeur = args.get("value").and_then(|v| v.as_f64());
            let steps = args.get("steps").and_then(|v| v.as_i64()).unwrap_or(1) as i32;
            let (ok, msg) = regler_systeme(setting, op, valeur, steps);
            serde_json::json!({
                "ok": ok,
                "message": msg,
                "a_confirmer": a_confirmer,
                "hwnd": 0,
            })
        }
        "open_url" => {
            let raw = args.get("url").and_then(|v| v.as_str()).unwrap_or("");
            let url = if raw.starts_with("http") {
                raw.to_string()
            } else {
                format!("https://{raw}")
            };
            let _ = ouvrir_chemin_windows(&url);
            serde_json::json!({
                "ok": true,
                "message": format!("j'ouvre {url}"),
                "a_confirmer": a_confirmer,
                "hwnd": 0,
            })
        }
        "type_text" => {
            let hwnd = ctx.cible_clavier();
            let texte = args.get("text").and_then(|v| v.as_str()).unwrap_or("");
            let entree = args.get("enter").and_then(|v| v.as_bool()).unwrap_or(false);
            let mut onglet_prec: Option<String> = None;
            if est_blocnotes(hwnd) {
                match preparer_blocnotes(ctx, hwnd) {
                    Ok(prec) => onglet_prec = Some(prec),
                    Err(msg) => {
                        return serde_json::json!({
                            "ok": false,
                            "message": msg,
                            "a_confirmer": a_confirmer,
                            "hwnd": hwnd,
                        });
                    }
                }
            }
            match clavier_vers(ctx, hwnd, texte, "", "", entree) {
                Ok(()) => {
                    if let Some(prec) = onglet_prec {
                        let mut total = format!("{prec}{texte}");
                        if entree {
                            total.push('\n');
                        }
                        ctx.blocnotes_onglet.insert(hwnd, total);
                    }
                    serde_json::json!({
                        "ok": true,
                        "message": format!(
                            "texte tapé dans « {} »{}",
                            titre_court(hwnd),
                            if entree { " et Entrée" } else { "" }
                        ),
                        "a_confirmer": a_confirmer,
                        "hwnd": hwnd,
                    })
                }
                Err(err) => serde_json::json!({
                    "ok": false,
                    "message": err,
                    "a_confirmer": a_confirmer,
                    "hwnd": hwnd,
                }),
            }
        }
        "press_keys" => {
            let hwnd = ctx.cible_clavier();
            let keys = args.get("keys").and_then(|v| v.as_str()).unwrap_or("");
            let refus = blocnotes_touche_refusee(ctx, hwnd, keys);
            if !refus.is_empty() {
                return serde_json::json!({
                    "ok": false,
                    "message": refus,
                    "a_confirmer": a_confirmer,
                    "hwnd": hwnd,
                });
            }
            match clavier_vers(ctx, hwnd, "", keys, "", false) {
                Ok(()) => serde_json::json!({
                    "ok": true,
                    "message": format!("touches {keys} envoyées à « {} »", titre_court(hwnd)),
                    "a_confirmer": a_confirmer,
                    "hwnd": hwnd,
                }),
                Err(err) => serde_json::json!({
                    "ok": false,
                    "message": err,
                    "a_confirmer": a_confirmer,
                    "hwnd": hwnd,
                }),
            }
        }
        "uninstall" => {
            let app = args.get("app").and_then(|v| v.as_str()).unwrap_or("");
            let (ok, message, secours) = desinstaller(app, confirmateur);
            serde_json::json!({
                "ok": ok,
                "message": message,
                "a_confirmer": a_confirmer,
                "hwnd": 0,
                "secours": secours,
            })
        }
        "stop" => serde_json::json!({
            "ok": true,
            "message": decision.get("say").and_then(|v| v.as_str()).unwrap_or(""),
            "a_confirmer": false,
            "hwnd": 0,
            "stop": true,
        }),
        _ => serde_json::json!({
            "ok": false,
            "message": format!("action inconnue : {action}"),
            "a_confirmer": a_confirmer,
            "hwnd": 0,
        }),
    }
}

fn est_app_volume_sys(app: &str) -> bool {
    matches!(
        app.trim().to_lowercase().as_str(),
        "windows" | "systeme" | "système" | "pc" | "ordinateur" | "global"
    )
}

#[allow(dead_code)]
fn _keep_regex(_: &Regex) {}
