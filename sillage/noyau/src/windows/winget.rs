//! Désinstallation d'applications via `winget` : résolution sans ambiguïté,
//! confirmation obligatoire avec l'identifiant exact, puis vérification.

use std::process::Command;
use std::sync::OnceLock;
use std::time::Duration;

use fancy_regex::Regex;

use crate::evenements::Confirmateur;

fn run_winget(args: &[&str], timeout_s: u64) -> Result<(i32, String), String> {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;

    let mut child = Command::new("winget")
        .args(args)
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped())
        .creation_flags(CREATE_NO_WINDOW)
        .spawn()
        .map_err(|e| format!("lancement winget impossible : {e}"))?;

    let t0 = std::time::Instant::now();
    loop {
        if let Ok(Some(status)) = child.try_wait() {
            let out = child.wait_with_output().map_err(|e| e.to_string())?;
            let mut txt = String::from_utf8_lossy(&out.stdout).to_string();
            txt.push_str(&String::from_utf8_lossy(&out.stderr));
            return Ok((status.code().unwrap_or(-1), txt));
        }
        if t0.elapsed().as_secs() >= timeout_s {
            let _ = child.kill();
            return Err(format!("winget a dépassé le délai ({timeout_s} s)"));
        }
        std::thread::sleep(Duration::from_millis(150));
    }
}

/// Parse les lignes de données de `winget list` -> Vec<(nom, identifiant)>.
/// Port exact de `actions._lignes_winget`.
pub fn lignes_winget(sortie: &str) -> Vec<(String, String)> {
    static RE_VER: OnceLock<Regex> = OnceLock::new();
    static RE_ID: OnceLock<Regex> = OnceLock::new();
    let re_ver = RE_VER.get_or_init(|| Regex::new(r"^\d+([.\-]\d+)*$").unwrap());
    let re_id = RE_ID.get_or_init(|| Regex::new(r"^[A-Za-z0-9][A-Za-z0-9._\-]{2,}$").unwrap());

    let mut lignes = Vec::new();
    for ligne in sortie.lines() {
        let tokens: Vec<&str> = ligne.split_whitespace().collect();
        if tokens.len() < 3 {
            continue;
        }
        let last = tokens[tokens.len() - 1].to_lowercase();
        if last != "winget" && last != "msstore" {
            continue;
        }
        let mut i = (tokens.len() as isize) - 2;
        let mut versions = 0usize;
        while i >= 1
            && (re_ver.is_match(tokens[i as usize]).unwrap_or(false)
                || tokens[i as usize].eq_ignore_ascii_case("unknown")
                || tokens[i as usize].eq_ignore_ascii_case("inconnu"))
        {
            versions += 1;
            i -= 1;
        }
        if versions == 0 || i < 1 {
            continue;
        }
        let identifiant = tokens[i as usize];
        if !re_id.is_match(identifiant).unwrap_or(false) {
            continue;
        }
        if matches!(
            identifiant.to_lowercase().as_str(),
            "nom" | "id" | "version" | "disponible" | "source"
        ) {
            continue;
        }
        let nom = tokens[..i as usize].join(" ").trim().to_string();
        if !nom.is_empty() {
            lignes.push((nom, identifiant.to_string()));
        }
    }
    lignes
}

pub fn id_winget(nom_app: &str) -> Result<String, String> {
    let (_, sortie) = run_winget(&["list", "--name", nom_app, "--accept-source-agreements"], 60)?;
    let trouves = lignes_winget(&sortie);
    if trouves.is_empty() {
        return Ok(String::new());
    }
    let exacts: Vec<&String> = trouves
        .iter()
        .filter(|(n, _)| n.trim().eq_ignore_ascii_case(nom_app.trim()))
        .map(|(_, i)| i)
        .collect();
    if exacts.len() == 1 {
        return Ok(exacts[0].clone());
    }
    if trouves.len() == 1 {
        Ok(trouves[0].1.clone())
    } else {
        Ok("ambigu".to_string())
    }
}

pub fn id_present(identifiant: &str) -> bool {
    match run_winget(&["list", "--id", identifiant, "--accept-source-agreements"], 60) {
        Ok((_, sortie)) => lignes_winget(&sortie).iter().any(|(_, i)| i == identifiant),
        Err(_) => false,
    }
}

/// Résout l'ID winget, demande confirmation explicite, désinstalle et vérifie.
/// Retour `(ok, message, secours_parametres)`.
pub fn desinstaller(nom_app: &str, confirmateur: &dyn Confirmateur) -> (bool, String, bool) {
    let cle = nom_app.trim();
    if cle.is_empty() {
        return (
            false,
            "aucune application nommée : rien désinstallé".into(),
            false,
        );
    }
    let identifiant = match id_winget(cle) {
        Ok(id) => id,
        Err(e) => return (false, format!("winget indisponible : {e}"), false),
    };
    if identifiant == "ambigu" {
        return (
            false,
            format!("plusieurs applications portent « {cle} » dans winget : rien désinstallé, précise laquelle"),
            false,
        );
    }
    if identifiant.is_empty() {
        return (
            false,
            format!("winget ne connaît pas d'application installée « {cle} »"),
            true,
        );
    }
    if !confirmateur.confirmer(
        &format!("désinstaller « {identifiant} » (winget) ?"),
        Duration::from_secs(60),
    ) {
        return (
            false,
            format!("refusé : la désinstallation de {identifiant} demande une confirmation tapée"),
            false,
        );
    }
    let (code, sortie) = match run_winget(
        &[
            "uninstall",
            "--id",
            &identifiant,
            "--disable-interactivity",
            "--accept-source-agreements",
        ],
        600,
    ) {
        Ok(v) => v,
        Err(e) => return (false, e, false),
    };
    if code != 0 {
        let ext: String = sortie.trim().chars().take(140).collect();
        return (
            false,
            format!("winget a échoué sur {identifiant} : {ext} (rien d'autre tenté)"),
            false,
        );
    }
    if id_present(&identifiant) {
        return (
            false,
            format!("{identifiant} figure encore dans la liste de winget après la désinstallation"),
            false,
        );
    }
    (true, format!("désinstallée : {identifiant} (winget)"), false)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parse_sortie_winget_francais_avec_disponible_et_troncature() {
        let sortie = "\
Nom                                      ID                                Version     Disponible  Source
----------------------------------------------------------------------------------------------------------------
VLC media player                         VideoLAN.VLC                      3.0.24                  winget
7-Zip 26.00 (x64)…                       7zip.7zip                         26.00       26.01       winget
WhatsApp                                 9NKSQGP7F2NH                      Unknown                 msstore
Spotify                                  Spotify.Spotify                   1.2.50.407              winget
En-tête sans source                      Version                           1.0
";
        let lignes = lignes_winget(sortie);
        assert_eq!(lignes.len(), 4);
        assert_eq!(lignes[0], ("VLC media player".into(), "VideoLAN.VLC".into()));
        assert_eq!(lignes[1], ("7-Zip 26.00 (x64)…".into(), "7zip.7zip".into()));
        assert_eq!(lignes[2], ("WhatsApp".into(), "9NKSQGP7F2NH".into()));
        assert_eq!(lignes[3], ("Spotify".into(), "Spotify.Spotify".into()));
    }
}
