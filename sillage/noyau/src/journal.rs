//! Journal permanent horodaté (`logs/sillage-AAAAMMJJ-HHMMSS.log`).

use chrono::Local;
use std::fs::{File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

pub struct Journal {
    chemin: PathBuf,
    fichier: Mutex<File>,
}

impl Journal {
    pub fn ouvrir(dossier: &Path) -> std::io::Result<Self> {
        std::fs::create_dir_all(dossier)?;
        let nom = format!("sillage-{}.log", Local::now().format("%Y%m%d-%H%M%S"));
        let chemin = dossier.join(nom);
        let fichier = OpenOptions::new().create(true).append(true).open(&chemin)?;
        Ok(Self {
            chemin,
            fichier: Mutex::new(fichier),
        })
    }

    pub fn chemin(&self) -> &Path {
        &self.chemin
    }

    pub fn ecrire(&self, msg: &str) {
        let ligne = format!("[{}] {}\n", Local::now().format("%H:%M:%S%.3f"), msg);
        if let Ok(mut f) = self.fichier.lock() {
            let _ = f.write_all(ligne.as_bytes());
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ouvre_et_ecrit_journal() {
        let dir = std::env::temp_dir().join("sillage_test_journal");
        let _ = std::fs::remove_dir_all(&dir);
        let j = Journal::ouvrir(&dir).unwrap();
        j.ecrire("bonjour");
        let txt = std::fs::read_to_string(j.chemin()).unwrap();
        assert!(txt.contains("bonjour"));
        let _ = std::fs::remove_dir_all(&dir);
    }
}
