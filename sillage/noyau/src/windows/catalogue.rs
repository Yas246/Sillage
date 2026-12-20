//! Catalogue vivant des applications installées (`apps-installees.json`) et
//! des pages des Paramètres Windows (`pages-parametres.json`), avec recherche
//! sémantique MiniLM et régénération 100 % Rust du catalogue.

use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::SystemTime;

use fancy_regex::Regex;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::semantique::{
    charger_cache_vecteurs, lire_cache_vecteurs, nom_app_retenu, produit_scalaire,
    sauver_cache_vecteurs, score_app_hybride, MINILM_GLOBAL,
};
use crate::texte::sans_accents_trim;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EntreeApp {
    #[serde(default)]
    pub nom: String,
    #[serde(default)]
    pub exe: String,
    #[serde(default)]
    pub appid: String,
    #[serde(default)]
    pub source: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PageParametre {
    #[serde(default)]
    pub nom: String,
    #[serde(default)]
    pub uri: String,
    #[serde(default)]
    pub alias: Vec<String>,
}

struct CacheApps {
    mtime: Option<SystemTime>,
    toutes: Vec<EntreeApp>,
    // Sous-ensemble filtré exactement comme `appsearch._charger` (avec exe ou appid, noms uniques <= 60)
    apps_vec: Vec<EntreeApp>,
    noms_vec: Vec<String>,
    vecteurs: Option<Vec<Vec<f32>>>,
}

impl CacheApps {
    const fn vide() -> Self {
        Self {
            mtime: None,
            toutes: Vec::new(),
            apps_vec: Vec::new(),
            noms_vec: Vec::new(),
            vecteurs: None,
        }
    }
}

struct CachePages {
    pages: Vec<PageParametre>,
    cles: Vec<String>,
    paires: Vec<(String, String)>,
    vecteurs: Option<Vec<Vec<f32>>>,
}

impl CachePages {
    const fn vide() -> Self {
        Self {
            pages: Vec::new(),
            cles: Vec::new(),
            paires: Vec::new(),
            vecteurs: None,
        }
    }
}

static APPS_ETAT: Mutex<CacheApps> = Mutex::new(CacheApps::vide());
static PAGES_ETAT: Mutex<CachePages> = Mutex::new(CachePages::vide());

pub fn dossier_donnees_defaut(racine: &Path) -> PathBuf {
    let local = racine.join("sillage/ressources/donnees");
    if local.join("apps-installees.json").is_file() {
        return local;
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            for cand in [
                dir.join("ressources/donnees"),
                dir.join("sillage/ressources/donnees"),
            ] {
                if cand.join("apps-installees.json").is_file() {
                    return cand;
                }
            }
        }
    }
    local
}

pub fn chemin_catalogue_defaut(racine: &Path) -> PathBuf {
    let local = dossier_donnees_defaut(racine).join("apps-installees.json");
    if local.is_file() {
        local
    } else {
        racine.join("docs/apps-installees.json")
    }
}

pub fn chemin_pages_defaut(racine: &Path) -> PathBuf {
    let local = dossier_donnees_defaut(racine).join("pages-parametres.json");
    if local.is_file() {
        local
    } else {
        racine.join("docs/pages-parametres.json")
    }
}

/// Cache périmé (catalogue régénéré : des noms sont nouveaux) : on garde les vecteurs
/// des noms connus, on encode uniquement les nouveaux, puis on réécrit le cache.
fn completer_vecteurs(cache_bin: &Path, noms: &[String]) -> Option<Vec<Vec<f32>>> {
    let anciens: std::collections::HashMap<String, Vec<f32>> = lire_cache_vecteurs(cache_bin)
        .map(|(c, v)| c.into_iter().zip(v).collect())
        .unwrap_or_default();
    let manquants: Vec<String> = noms
        .iter()
        .filter(|n| !anciens.contains_key(*n))
        .cloned()
        .collect();
    let neufs = if manquants.is_empty() {
        Vec::new()
    } else {
        match MINILM_GLOBAL.encoder(&manquants) {
            Ok(v) => v,
            Err(e) => {
                log::warn!("vecteurs MiniLM indisponibles pour {} noms : {e}", manquants.len());
                return None;
            }
        }
    };
    let mut i_manquant = 0usize;
    let tous: Vec<Vec<f32>> = noms
        .iter()
        .map(|n| match anciens.get(n) {
            Some(v) => v.clone(),
            None => {
                let v = neufs[i_manquant].clone();
                i_manquant += 1;
                v
            }
        })
        .collect();
    if let Err(e) = sauver_cache_vecteurs(cache_bin, noms, &tous) {
        log::warn!("cache des vecteurs non réécrit : {e}");
    }
    Some(tous)
}

fn assurer_apps(racine: &Path) {
    let chemin = chemin_catalogue_defaut(racine);
    let Ok(meta) = std::fs::metadata(&chemin) else {
        return;
    };
    let mtime = meta.modified().ok();
    let mut etat = APPS_ETAT.lock().unwrap();
    if etat.mtime.is_some() && etat.mtime == mtime {
        return;
    }
    let Ok(txt) = std::fs::read_to_string(&chemin) else {
        return;
    };
    let Ok(v) = serde_json::from_str::<Value>(&txt) else {
        return;
    };
    let mut toutes = Vec::new();
    let mut apps_vec = Vec::new();
    let mut noms_vec = Vec::new();
    let mut vus = std::collections::HashSet::new();
    if let Some(arr) = v.get("apps").and_then(|x| x.as_array()) {
        for item in arr {
            let entree = EntreeApp {
                nom: item.get("nom").and_then(|x| x.as_str()).unwrap_or("").to_string(),
                exe: item.get("exe").and_then(|x| x.as_str()).unwrap_or("").to_string(),
                appid: item.get("appid").and_then(|x| x.as_str()).unwrap_or("").to_string(),
                source: item.get("source").and_then(|x| x.as_str()).unwrap_or("").to_string(),
            };
            if (!entree.exe.is_empty() || !entree.appid.is_empty()) && vus.len() < 100_000 {
                if let Some(cle) = nom_app_retenu(&entree.nom) {
                    if vus.insert(cle.clone()) {
                        apps_vec.push(entree.clone());
                        noms_vec.push(cle);
                    }
                }
            }
            toutes.push(entree);
        }
    }
    let cache_bin = dossier_donnees_defaut(racine).join("apps-embeddings.bin");
    let vecteurs = match charger_cache_vecteurs(&cache_bin, &noms_vec) {
        Some(v) => Some(v),
        None if noms_vec.is_empty() => Some(Vec::new()),
        None => completer_vecteurs(&cache_bin, &noms_vec),
    };
    etat.mtime = mtime;
    etat.toutes = toutes;
    etat.apps_vec = apps_vec;
    etat.noms_vec = noms_vec;
    etat.vecteurs = vecteurs;
}

/// Retourne toutes les apps du catalogue (pour `app_installee`, `_chercher_catalogue`).
pub fn charger_catalogue(racine: &Path) -> Vec<EntreeApp> {
    assurer_apps(racine);
    APPS_ETAT.lock().unwrap().toutes.clone()
}

/// Port exact de `actions.app_installee` : nom officiel de l'app si `nom`
/// (un seul mot >= 3 lettres) correspond au nom exact ou au premier mot.
pub fn app_installee(racine: &Path, nom: &str) -> Option<String> {
    assurer_apps(racine);
    let cle = sans_accents_trim(nom);
    if cle.chars().count() < 3 || cle.contains(' ') {
        return None;
    }
    let prefixe = format!("{cle} ");
    let etat = APPS_ETAT.lock().unwrap();
    for a in &etat.toutes {
        let n = sans_accents_trim(&a.nom);
        if n == cle || n.starts_with(&prefixe) {
            return Some(a.nom.clone());
        }
    }
    None
}

/// Port exact de `actions._chercher_catalogue` (exact puis contient puis longueur la plus proche).
pub fn chercher_catalogue(racine: &Path, nom: &str) -> Option<EntreeApp> {
    assurer_apps(racine);
    let cle = sans_accents_trim(nom);
    if cle.chars().count() < 3 {
        return None;
    }
    let etat = APPS_ETAT.lock().unwrap();
    let mut matches: Vec<&EntreeApp> = Vec::new();
    for a in &etat.toutes {
        let n = sans_accents_trim(&a.nom);
        if n == cle {
            return Some(a.clone());
        }
        if !n.is_empty() && (cle.contains(&n) || n.contains(&cle)) {
            matches.push(a);
        }
    }
    if matches.len() == 1 {
        return Some(matches[0].clone());
    }
    if !matches.is_empty() {
        matches.sort_by_key(|a| {
            let l = sans_accents_trim(&a.nom).chars().count();
            l.abs_diff(cle.chars().count())
        });
        return Some(matches[0].clone());
    }
    None
}

/// Port exact de `appsearch.recherche(query, topk=3)`.
pub fn recherche_semantique_apps(
    racine: &Path,
    query: &str,
    topk: usize,
) -> Vec<(EntreeApp, f32)> {
    assurer_apps(racine);
    let cle = sans_accents_trim(query);
    if cle.is_empty() {
        return Vec::new();
    }

    // Charger ou calculer les vecteurs du catalogue (hors verrou pendant l'inférence MiniLM)
    let (apps_vec, noms_vec, vecs_opt) = {
        let etat = APPS_ETAT.lock().unwrap();
        if etat.apps_vec.is_empty() {
            return Vec::new();
        }
        (
            etat.apps_vec.clone(),
            etat.noms_vec.clone(),
            etat.vecteurs.clone(),
        )
    };

    let (vecteurs, qv_opt) = match MINILM_GLOBAL.encoder(&[cle.clone()]) {
        Ok(mut qvs) if !qvs.is_empty() => {
            let qv = qvs.remove(0);
            let vecs = match vecs_opt {
                Some(v) => v,
                None => match MINILM_GLOBAL.encoder(&noms_vec) {
                    Ok(v) => {
                        let cache_bin =
                            racine.join("sillage/ressources/donnees/apps-embeddings.bin");
                        let _ = sauver_cache_vecteurs(&cache_bin, &noms_vec, &v);
                        let mut etat = APPS_ETAT.lock().unwrap();
                        if etat.noms_vec == noms_vec {
                            etat.vecteurs = Some(v.clone());
                        }
                        v
                    }
                    Err(_) => Vec::new(),
                },
            };
            (vecs, Some(qv))
        }
        _ => (Vec::new(), None),
    };

    let mut resultats: Vec<(EntreeApp, f32)> = Vec::with_capacity(apps_vec.len());
    for (i, a) in apps_vec.into_iter().enumerate() {
        let nom = &noms_vec[i];
        let cos = match (&qv_opt, vecteurs.get(i)) {
            (Some(qv), Some(v)) => Some(produit_scalaire(qv, v)),
            _ => None,
        };
        let score = score_app_hybride(&cle, nom, cos);
        resultats.push((a, score));
    }
    resultats.sort_by(|a, b| b.1.total_cmp(&a.1));
    resultats.truncate(topk);
    resultats
}

fn nettoyer_requete_page(nom: &str) -> String {
    static RE_ELISION: std::sync::OnceLock<Regex> = std::sync::OnceLock::new();
    let re_elision = RE_ELISION.get_or_init(|| Regex::new(r"\b([ldnjs])\s*'").unwrap());
    let mut mot = sans_accents_trim(nom).replace('\u{2019}', "'");
    mot = re_elision.replace_all(&mot, "").replace('\'', "").trim().to_string();

    fn jetons(t: &str) -> String {
        t.split_whitespace()
            .filter(|x| {
                !matches!(
                    *x,
                    "de" | "du" | "des" | "le" | "la" | "les" | "et" | "mon" | "ma" | "mes" | "ton"
                )
            })
            .collect::<Vec<_>>()
            .join(" ")
    }

    mot = jetons(&mot);
    for vrac in [
        "ouvre ",
        "ouvrir ",
        "va dans ",
        "aller dans ",
        "parametres ",
        "reglages ",
        "reglage ",
        "parametre ",
        "page ",
        "windows ",
    ] {
        if let Some(reste) = mot.strip_prefix(vrac) {
            mot = jetons(reste.trim());
        }
    }
    mot
}

fn assurer_pages(racine: &Path) {
    let mut etat = PAGES_ETAT.lock().unwrap();
    if !etat.pages.is_empty() {
        return;
    }
    let chemin = chemin_pages_defaut(racine);
    let Ok(txt) = std::fs::read_to_string(&chemin) else {
        return;
    };
    let Ok(v) = serde_json::from_str::<Value>(&txt) else {
        return;
    };
    let Some(arr) = v.get("pages").and_then(|x| x.as_array()) else {
        return;
    };
    let mut pages = Vec::new();
    let mut cles = Vec::new();
    let mut paires = Vec::new();
    for item in arr {
        let p = PageParametre {
            nom: item.get("nom").and_then(|x| x.as_str()).unwrap_or("").to_string(),
            uri: item.get("uri").and_then(|x| x.as_str()).unwrap_or("").to_string(),
            alias: item
                .get("alias")
                .and_then(|x| x.as_array())
                .map(|a| {
                    a.iter()
                        .filter_map(|s| s.as_str().map(|x| x.to_string()))
                        .collect()
                })
                .unwrap_or_default(),
        };
        if p.nom.is_empty() || p.uri.is_empty() {
            continue;
        }
        for c in std::iter::once(&p.nom).chain(p.alias.iter()) {
            cles.push(c.clone());
            paires.push((p.nom.clone(), p.uri.clone()));
        }
        pages.push(p);
    }
    let cache_bin = dossier_donnees_defaut(racine).join("pages-embeddings.bin");
    etat.vecteurs = charger_cache_vecteurs(&cache_bin, &cles);
    etat.pages = pages;
    etat.cles = cles;
    etat.paires = paires;
}

/// Port exact de `actions._page_paramètres(nom)`.
pub fn page_parametres(racine: &Path, nom: &str) -> Option<(String, String)> {
    assurer_pages(racine);
    let mot = nettoyer_requete_page(nom);
    if mot.is_empty() {
        return None;
    }
    let (pages, cles, paires, vecs_opt) = {
        let etat = PAGES_ETAT.lock().unwrap();
        if etat.pages.is_empty() {
            return None;
        }
        (
            etat.pages.clone(),
            etat.cles.clone(),
            etat.paires.clone(),
            etat.vecteurs.clone(),
        )
    };

    for p in &pages {
        for c in std::iter::once(&p.nom).chain(p.alias.iter()) {
            if sans_accents_trim(c).trim() == mot {
                return Some((p.nom.clone(), p.uri.clone()));
            }
        }
    }

    let (vecs, xv) = match MINILM_GLOBAL.encoder(&[mot.clone()]) {
        Ok(mut v) if !v.is_empty() => {
            let q = v.remove(0);
            let y = match vecs_opt {
                Some(existing) => existing,
                None => {
                    let cles_norm: Vec<String> = cles.iter().map(|c| sans_accents_trim(c)).collect();
                    match MINILM_GLOBAL.encoder(&cles_norm) {
                        Ok(enc) => {
                            let cache_bin =
                                racine.join("sillage/ressources/donnees/pages-embeddings.bin");
                            let _ = sauver_cache_vecteurs(&cache_bin, &cles, &enc);
                            let mut etat = PAGES_ETAT.lock().unwrap();
                            if etat.cles == cles {
                                etat.vecteurs = Some(enc.clone());
                            }
                            enc
                        }
                        Err(_) => return None,
                    }
                }
            };
            (y, q)
        }
        _ => return None,
    };

    let mut best_i = 0usize;
    let mut best_s = f32::NEG_INFINITY;
    for (i, row) in vecs.iter().enumerate() {
        let s = produit_scalaire(row, &xv);
        if s > best_s {
            best_s = s;
            best_i = i;
        }
    }
    if best_s < 0.72 {
        return None;
    }
    let mots_query: Vec<&str> = mot.split_whitespace().filter(|t| t.chars().count() >= 3).collect();
    let cle_match = sans_accents_trim(&cles[best_i]);
    if !mots_query.is_empty() && !mots_query.iter().any(|t| cle_match.contains(t)) {
        return None;
    }
    Some(paires[best_i].clone())
}

/// Régénère `apps-installees.json` en pur Rust (registre Uninstall + Menu Démarrer + Store)
/// si le fichier a plus de `max_heures`.
pub fn rafraichir_catalogue_si_vieux(racine: &Path, max_heures: f64) {
    let chemin = chemin_catalogue_defaut(racine);
    let age_h = std::fs::metadata(&chemin)
        .and_then(|m| m.modified())
        .ok()
        .and_then(|t| SystemTime::now().duration_since(t).ok())
        .map(|d| d.as_secs_f64() / 3600.0)
        .unwrap_or(999.0);
    if age_h <= max_heures {
        return;
    }
    let dest = chemin.clone();
    std::thread::spawn(move || {
        if let Ok(json) = generer_catalogue_apps() {
            let _ = std::fs::write(&dest, serde_json::to_string_pretty(&json).unwrap_or_default());
        }
    });
}

fn collecter_lnk_rec(dir: &Path, out: &mut Vec<PathBuf>) {
    let Ok(rd) = std::fs::read_dir(dir) else {
        return;
    };
    for e in rd.flatten() {
        let p = e.path();
        if p.is_dir() {
            collecter_lnk_rec(&p, out);
        } else if p
            .extension()
            .and_then(|x| x.to_str())
            .map(|x| x.eq_ignore_ascii_case("lnk"))
            .unwrap_or(false)
        {
            out.push(p);
        }
    }
}

fn resoudre_lnk_exe(
    shell: &windows::Win32::UI::Shell::IShellLinkW,
    chemin: &Path,
) -> Option<String> {
    use std::os::windows::ffi::OsStrExt;
    use windows::core::Interface;
    use windows::Win32::System::Com::{IPersistFile, STGM_READ};
    use windows::Win32::UI::Shell::SLGP_RAWPATH;

    let persist: IPersistFile = shell.cast().ok()?;
    let wide: Vec<u16> = chemin
        .as_os_str()
        .encode_wide()
        .chain(std::iter::once(0))
        .collect();
    unsafe {
        persist.Load(windows::core::PCWSTR(wide.as_ptr()), STGM_READ).ok()?;
        let mut buf = [0u16; 1024];
        shell
            .GetPath(&mut buf, std::ptr::null_mut(), SLGP_RAWPATH.0 as u32)
            .ok()?;
        let len = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
        if len == 0 {
            return None;
        }
        let s = String::from_utf16_lossy(&buf[..len]);
        if s.to_lowercase().ends_with(".exe") && !s.to_lowercase().contains("installer") {
            Some(s)
        } else {
            None
        }
    }
}

fn apps_menu_demarrer() -> Vec<EntreeApp> {
    use windows::Win32::System::Com::{
        CoCreateInstance, CoInitializeEx, CoUninitialize, CLSCTX_INPROC_SERVER,
        COINIT_APARTMENTTHREADED,
    };
    use windows::Win32::UI::Shell::{IShellLinkW, ShellLink};

    let mut dossiers = Vec::new();
    if let Ok(pd) = std::env::var("PROGRAMDATA") {
        dossiers.push(PathBuf::from(pd).join(r"Microsoft\Windows\Start Menu\Programs"));
    } else {
        dossiers.push(PathBuf::from(r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs"));
    }
    if let Ok(ad) = std::env::var("APPDATA") {
        dossiers.push(PathBuf::from(ad).join(r"Microsoft\Windows\Start Menu\Programs"));
    }

    let mut lnks = Vec::new();
    for d in &dossiers {
        if d.is_dir() {
            collecter_lnk_rec(d, &mut lnks);
        }
    }
    if lnks.is_empty() {
        return Vec::new();
    }

    let com_ok = unsafe { CoInitializeEx(None, COINIT_APARTMENTTHREADED).is_ok() };
    let mut trouvees = Vec::new();
    let shell: Option<IShellLinkW> =
        unsafe { CoCreateInstance(&ShellLink, None, CLSCTX_INPROC_SERVER).ok() };
    if let Some(shell) = shell {
        let mut vus = std::collections::HashSet::new();
        for lnk in lnks {
            let Some(stem) = lnk.file_stem().and_then(|s| s.to_str()) else {
                continue;
            };
            let low = stem.to_lowercase();
            if vus.contains(&low)
                || low.starts_with("désinstaller")
                || low.starts_with("uninstall")
                || low.starts_with("help")
                || low.starts_with("aide")
            {
                continue;
            }
            if let Some(exe) = resoudre_lnk_exe(&shell, &lnk) {
                vus.insert(low);
                trouvees.push(EntreeApp {
                    source: "menu".into(),
                    nom: stem.to_string(),
                    exe,
                    appid: String::new(),
                });
            }
        }
    }
    if com_ok {
        unsafe { CoUninitialize() };
    }
    trouvees
}

/// Collecte les applications installées (registre Uninstall + raccourcis .lnk du Menu
/// Démarrer + apps Store de Get-StartApps), mêmes sources et mêmes priorités que la référence.
pub fn generer_catalogue_apps() -> Result<Value, String> {
    use winreg::enums::{HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE};
    use winreg::RegKey;

    let mut toutes: Vec<EntreeApp> = Vec::new();

    // 1. Registre Windows (HKLM 64, HKLM 32, HKCU)
    let racines = [
        (HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    ];
    for (hive, sub) in racines {
        let Ok(base) = RegKey::predef(hive).open_subkey(sub) else {
            continue;
        };
        for name in base.enum_keys().flatten() {
            let Ok(sk) = base.open_subkey(&name) else {
                continue;
            };
            let Ok(nom) = sk.get_value::<String, _>("DisplayName") else {
                continue;
            };
            let mut exe = String::new();
            if let Ok(icon) = sk.get_value::<String, _>("DisplayIcon") {
                let p = icon.split(',').next().unwrap_or("").trim().trim_matches('"');
                if p.to_lowercase().ends_with(".exe") && Path::new(p).is_file() {
                    exe = p.to_string();
                }
            }
            if exe.is_empty() {
                if let Ok(loc) = sk.get_value::<String, _>("InstallLocation") {
                    if let Ok(rd) = std::fs::read_dir(&loc) {
                        let mut candidats: Vec<(u64, PathBuf)> = rd
                            .flatten()
                            .map(|e| e.path())
                            .filter(|p| {
                                p.extension()
                                    .and_then(|x| x.to_str())
                                    .map(|x| x.eq_ignore_ascii_case("exe"))
                                    .unwrap_or(false)
                            })
                            .map(|p| {
                                let sz = std::fs::metadata(&p).map(|m| m.len()).unwrap_or(0);
                                (sz, p)
                            })
                            .collect();
                        candidats.sort_by(|a, b| b.0.cmp(&a.0));
                        if let Some((_, p)) = candidats.into_iter().next() {
                            exe = p.to_string_lossy().to_string();
                        }
                    }
                }
            }
            toutes.push(EntreeApp {
                source: "registre".into(),
                nom,
                exe,
                appid: String::new(),
            });
        }
    }

    // 1b. Raccourcis .lnk du Menu Démarrer (COM IShellLinkW natif)
    toutes.extend(apps_menu_demarrer());

    // 2. Apps Store via Get-StartApps
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        if let Ok(out) = std::process::Command::new("powershell.exe")
            .args(["-NoProfile", "-NonInteractive", "-Command", "Get-StartApps | ConvertTo-Json"])
            .creation_flags(CREATE_NO_WINDOW)
            .output()
        {
        if let Ok(txt) = String::from_utf8(out.stdout) {
            if let Ok(val) = serde_json::from_str::<Value>(&txt) {
                let arr = match val {
                    Value::Array(a) => a,
                    Value::Object(_) => vec![val],
                    _ => Vec::new(),
                };
                for item in arr {
                    let appid = item.get("AppID").and_then(|x| x.as_str()).unwrap_or("");
                    let nom = item.get("Name").and_then(|x| x.as_str()).unwrap_or("");
                    if !appid.is_empty()
                        && !nom.is_empty()
                        && !appid.to_lowercase().starts_with("microsoft.autogenerated")
                        && appid.contains('!')
                    {
                        toutes.push(EntreeApp {
                            source: "store".into(),
                            nom: nom.to_string(),
                            exe: String::new(),
                            appid: appid.to_string(),
                        });
                    }
                }
            }
        }
        }
    }

    // Dédoublonnage par nom normalisé, priorité menu > store > registre, ordre d'apparition
    // conservé puis tri stable par priorité (port exact de `generateur_catalogue_apps.main`).
    let mut ordre: Vec<(u8, EntreeApp)> = Vec::new();
    let mut position: std::collections::HashMap<String, usize> = std::collections::HashMap::new();
    for a in toutes {
        let cle = sans_accents_trim(&a.nom);
        if cle.chars().count() < 2 {
            continue;
        }
        let rang: u8 = match a.source.as_str() {
            "menu" => 0,
            "store" => 1,
            _ => 2,
        };
        match position.get(&cle) {
            None => {
                position.insert(cle, ordre.len());
                ordre.push((rang, a));
            }
            Some(&i) => {
                if rang < ordre[i].0 {
                    ordre[i] = (rang, a);
                }
            }
        }
    }
    ordre.sort_by_key(|(rang, _)| *rang);
    let apps: Vec<Value> = ordre
        .into_iter()
        .map(|(_, a)| {
            if a.source == "store" {
                serde_json::json!({"source": a.source, "nom": a.nom, "appid": a.appid})
            } else {
                serde_json::json!({"source": a.source, "nom": a.nom, "exe": a.exe})
            }
        })
        .collect();

    Ok(serde_json::json!({
        "genere_le": chrono::Local::now().format("%Y-%m-%d %H:%M").to_string(),
        "apps": apps,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn generer_catalogue_apps_couvre_95_pourcent() {
        let racine = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .unwrap()
            .parent()
            .unwrap()
            .to_path_buf();
        let ref_path = chemin_catalogue_defaut(&racine);
        let ref_val: Value =
            serde_json::from_str(&std::fs::read_to_string(&ref_path).unwrap()).unwrap();
        let ref_cles: std::collections::HashSet<String> = ref_val["apps"]
            .as_array()
            .unwrap()
            .iter()
            .filter_map(|a| a["nom"].as_str())
            .map(sans_accents_trim)
            .filter(|s| s.chars().count() >= 2)
            .collect();

        let catalogue = generer_catalogue_apps().expect("generer_catalogue_apps");
        let gen_cles: std::collections::HashSet<String> = catalogue["apps"]
            .as_array()
            .unwrap()
            .iter()
            .filter_map(|a| a["nom"].as_str())
            .map(sans_accents_trim)
            .collect();

        let communs = ref_cles.intersection(&gen_cles).count();
        let pct = (communs as f64) * 100.0 / (ref_cles.len().max(1) as f64);
        eprintln!(
            "catalogue Rust : {} entrees (ref {}), communs {} ({:.1} %)",
            gen_cles.len(),
            ref_cles.len(),
            communs,
            pct
        );
        assert!(
            pct >= 95.0,
            "couverture catalogue insuffisante : {communs}/{} ({pct:.1} %)",
            ref_cles.len()
        );
    }
}
