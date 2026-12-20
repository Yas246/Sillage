//! Historique persistant SQLite de Sillage (`sillage/donnees/historique.db`) :
//! enregistre chaque commande (dictée, témoin, accord, latences, intention,
//! étapes, statut, chemin wav éventuel) et permet de lister, filtrer, rejouer
//! ou ajouter une entrée au banc audio personnel.

use std::path::{Path, PathBuf};

use chrono::Local;
use rusqlite::{params, Connection};
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EntreeHistorique {
    pub id: i64,
    pub horodatage: String,
    pub dicte: String,
    pub temoin: String,
    pub accord: f32,
    pub duree_stt_s: f32,
    pub duree_cerveau_s: f32,
    pub duree_action_s: f32,
    pub intention: String,
    pub etapes_json: String,
    pub statut: String,
    pub message: String,
    pub chemin_wav: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct NouvelleEntree {
    pub dicte: String,
    pub temoin: String,
    pub accord: f32,
    pub duree_stt_s: f32,
    pub duree_cerveau_s: f32,
    pub duree_action_s: f32,
    pub intention: String,
    pub etapes_json: String,
    pub statut: String,
    pub message: String,
    pub chemin_wav: String,
}

pub fn chemin_bdd(racine: &Path) -> PathBuf {
    racine.join("sillage/donnees/historique.db")
}

pub fn ouvrir_bdd(racine: &Path) -> Result<Connection, String> {
    let p = chemin_bdd(racine);
    if let Some(parent) = p.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("création dossier BDD : {e}"))?;
    }
    let conn = Connection::open(&p).map_err(|e| format!("ouverture SQLite {} : {e}", p.display()))?;
    conn.execute_batch(
        "CREATE TABLE IF NOT EXISTS entrees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            horodatage TEXT NOT NULL,
            dicte TEXT NOT NULL,
            temoin TEXT NOT NULL DEFAULT '',
            accord REAL NOT NULL DEFAULT 0.0,
            duree_stt_s REAL NOT NULL DEFAULT 0.0,
            duree_cerveau_s REAL NOT NULL DEFAULT 0.0,
            duree_action_s REAL NOT NULL DEFAULT 0.0,
            intention TEXT NOT NULL DEFAULT '',
            etapes_json TEXT NOT NULL DEFAULT '[]',
            statut TEXT NOT NULL DEFAULT 'ok',
            message TEXT NOT NULL DEFAULT '',
            chemin_wav TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_entrees_horodatage ON entrees(horodatage DESC);",
    )
    .map_err(|e| format!("initialisation schéma SQLite : {e}"))?;
    Ok(conn)
}

pub fn enregistrer(racine: &Path, entree: &NouvelleEntree) -> Result<i64, String> {
    let conn = ouvrir_bdd(racine)?;
    let ts = Local::now().format("%Y-%m-%d %H:%M:%S").to_string();
    conn.execute(
        "INSERT INTO entrees (
            horodatage, dicte, temoin, accord, duree_stt_s, duree_cerveau_s, duree_action_s,
            intention, etapes_json, statut, message, chemin_wav
        ) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12)",
        params![
            ts,
            entree.dicte,
            entree.temoin,
            entree.accord,
            entree.duree_stt_s,
            entree.duree_cerveau_s,
            entree.duree_action_s,
            entree.intention,
            entree.etapes_json,
            entree.statut,
            entree.message,
            entree.chemin_wav,
        ],
    )
    .map_err(|e| format!("insertion historique : {e}"))?;
    Ok(conn.last_insert_rowid())
}

pub fn lister(racine: &Path, filtre: &str, limite: usize) -> Result<Vec<EntreeHistorique>, String> {
    let conn = ouvrir_bdd(racine)?;
    let lim = limite.clamp(1, 500) as i64;
    let f = filtre.trim();
    let mut resultat = Vec::new();
    if f.is_empty() {
        let mut stmt = conn
            .prepare(
                "SELECT id, horodatage, dicte, temoin, accord, duree_stt_s, duree_cerveau_s,
                        duree_action_s, intention, etapes_json, statut, message, chemin_wav
                 FROM entrees ORDER BY id DESC LIMIT ?1",
            )
            .map_err(|e| e.to_string())?;
        let rows = stmt
            .query_map(params![lim], mapper_ligne)
            .map_err(|e| e.to_string())?;
        for r in rows.flatten() {
            resultat.push(r);
        }
    } else {
        let motif = format!("%{f}%");
        let mut stmt = conn
            .prepare(
                "SELECT id, horodatage, dicte, temoin, accord, duree_stt_s, duree_cerveau_s,
                        duree_action_s, intention, etapes_json, statut, message, chemin_wav
                 FROM entrees
                 WHERE dicte LIKE ?1 OR intention LIKE ?1 OR message LIKE ?1
                 ORDER BY id DESC LIMIT ?2",
            )
            .map_err(|e| e.to_string())?;
        let rows = stmt
            .query_map(params![motif, lim], mapper_ligne)
            .map_err(|e| e.to_string())?;
        for r in rows.flatten() {
            resultat.push(r);
        }
    }
    Ok(resultat)
}

pub fn vider(racine: &Path) -> Result<(), String> {
    let conn = ouvrir_bdd(racine)?;
    conn.execute("DELETE FROM entrees", [])
        .map_err(|e| format!("vidage historique : {e}"))?;
    Ok(())
}

/// Ajoute une entrée de l'historique (avec son fichier WAV associé) au banc personnel.
pub fn ajouter_au_banc(
    racine: &Path,
    id: i64,
    categorie: &str,
    attendu: &str,
) -> Result<PathBuf, String> {
    let conn = ouvrir_bdd(racine)?;
    let entree: EntreeHistorique = conn
        .query_row(
            "SELECT id, horodatage, dicte, temoin, accord, duree_stt_s, duree_cerveau_s,
                    duree_action_s, intention, etapes_json, statut, message, chemin_wav
             FROM entrees WHERE id = ?1",
            params![id],
            mapper_ligne,
        )
        .map_err(|e| format!("entrée {id} introuvable : {e}"))?;

    let dossier = racine.join("sillage/donnees/banc_perso");
    std::fs::create_dir_all(&dossier).map_err(|e| format!("création banc_perso : {e}"))?;
    let wav_dest = if !entree.chemin_wav.is_empty() && Path::new(&entree.chemin_wav).is_file() {
        let nom = Path::new(&entree.chemin_wav)
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("extrait.wav");
        let dst = dossier.join(nom);
        let _ = std::fs::copy(&entree.chemin_wav, &dst);
        dst.to_string_lossy().to_string()
    } else {
        String::new()
    };

    let manifest = dossier.join("banc_perso.jsonl");
    let ligne = serde_json::json!({
        "ajoute_le": Local::now().to_rfc3339(),
        "categorie": categorie,
        "dicte": entree.dicte,
        "attendu": attendu,
        "wav": wav_dest,
    });
    let mut contenu = std::fs::read_to_string(&manifest).unwrap_or_default();
    contenu.push_str(&ligne.to_string());
    contenu.push('\n');
    std::fs::write(&manifest, contenu).map_err(|e| format!("écriture banc_perso : {e}"))?;
    Ok(manifest)
}

fn mapper_ligne(row: &rusqlite::Row<'_>) -> rusqlite::Result<EntreeHistorique> {
    Ok(EntreeHistorique {
        id: row.get(0)?,
        horodatage: row.get(1)?,
        dicte: row.get(2)?,
        temoin: row.get(3)?,
        accord: row.get(4)?,
        duree_stt_s: row.get(5)?,
        duree_cerveau_s: row.get(6)?,
        duree_action_s: row.get(7)?,
        intention: row.get(8)?,
        etapes_json: row.get(9)?,
        statut: row.get(10)?,
        message: row.get(11)?,
        chemin_wav: row.get(12)?,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cycle_historique_sqlite_et_banc() {
        let tmp = std::env::temp_dir().join("sillage_test_hist");
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(&tmp).unwrap();

        let id = enregistrer(
            &tmp,
            &NouvelleEntree {
                dicte: "Monte le volume".into(),
                temoin: "Monte le volume".into(),
                accord: 1.0,
                duree_stt_s: 0.45,
                duree_cerveau_s: 0.62,
                duree_action_s: 0.12,
                intention: "Monter le volume".into(),
                etapes_json: "[]".into(),
                statut: "verifie".into(),
                message: "j'augmente le volume Windows".into(),
                chemin_wav: String::new(),
            },
        )
        .unwrap();
        assert!(id > 0);

        let tout = lister(&tmp, "", 20).unwrap();
        assert_eq!(tout.len(), 1);
        assert_eq!(tout[0].dicte, "Monte le volume");

        let filt = lister(&tmp, "volume", 20).unwrap();
        assert_eq!(filt.len(), 1);

        let manif = ajouter_au_banc(&tmp, id, "media", "media volume_up").unwrap();
        assert!(manif.is_file());
        assert!(std::fs::read_to_string(&manif).unwrap().contains("Monte le volume"));

        vider(&tmp).unwrap();
        assert!(lister(&tmp, "", 20).unwrap().is_empty());
        let _ = std::fs::remove_dir_all(&tmp);
    }
}
