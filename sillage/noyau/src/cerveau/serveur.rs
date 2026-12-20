//! Cycle de vie de llama-server (processus séparé, zéro CUDA dans l'exe).
//! Port exact de `LlamaServer` (`src/agent.py` l. 1805-1884).

use std::fs::OpenOptions;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

use crate::config::Config;

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

pub struct ServeurLlama {
    exe: PathBuf,
    model: PathBuf,
    port: u16,
    ctx: u32,
    ngl: u32,
    args_extra: Vec<String>,
    dossier_logs: PathBuf,
    proc: Option<Child>,
    /// Appelé dès que le processus est lancé, avant même qu'il réponde : une fermeture
    /// d'application survenue pendant le démarrage doit pouvoir l'arrêter.
    pub apres_lancement: Option<Box<dyn FnOnce(u32) + Send>>,
}

impl ServeurLlama {
    pub fn depuis_config(cfg: &Config) -> Self {
        Self {
            exe: cfg.chemin(&cfg.llama_server_exe),
            model: cfg.chemin(&cfg.llama_model),
            port: cfg.llama_port,
            ctx: cfg.llama_ctx,
            ngl: cfg.llama_ngl,
            args_extra: cfg.llama_args_extra.clone(),
            dossier_logs: cfg.racine.join("logs"),
            proc: None,
            apres_lancement: None,
        }
    }

    pub fn base_url(&self) -> String {
        format!("http://127.0.0.1:{}", self.port)
    }

    pub fn est_pret(&self) -> bool {
        ureq::get(&format!("{}/health", self.base_url()))
            .timeout(Duration::from_secs(2))
            .call()
            .map(|r| r.status() == 200)
            .unwrap_or(false)
    }

    pub fn demarrer(&mut self) -> Result<(), String> {
        if self.est_pret() {
            self.verifier_contexte();
            return Ok(());
        }
        if !self.exe.is_file() {
            return Err(format!("llama-server introuvable : {}", self.exe.display()));
        }
        if !self.model.is_file() {
            return Err(format!("GGUF introuvable : {}", self.model.display()));
        }

        let mut args: Vec<String> = vec![
            "-m".into(),
            self.model.to_string_lossy().into_owned(),
            "--host".into(),
            "127.0.0.1".into(),
            "--port".into(),
            self.port.to_string(),
            "-c".into(),
            self.ctx.to_string(),
            "-ngl".into(),
            self.ngl.to_string(),
            "-np".into(),
            "1".into(),
            "--cache-reuse".into(),
            "256".into(),
            "--jinja".into(),
            "--reasoning-budget".into(),
            "0".into(),
        ];
        args.extend(self.args_extra.iter().cloned());

        let dir_logs = if self.dossier_logs.parent().is_some() {
            self.dossier_logs.clone()
        } else {
            PathBuf::from("logs")
        };
        let _ = std::fs::create_dir_all(&dir_logs);
        let log_out = OpenOptions::new()
            .create(true)
            .append(true)
            .open(dir_logs.join("llama-server-sillage.log"))
            .map_err(|e| format!("ouverture log llama-server : {e}"))?;
        let log_err = log_out.try_clone().map_err(|e| e.to_string())?;

        let mut cmd = Command::new(&self.exe);
        cmd.args(&args)
            .stdout(Stdio::from(log_out))
            .stderr(Stdio::from(log_err));
        #[cfg(windows)]
        cmd.creation_flags(CREATE_NO_WINDOW);

        self.proc = Some(cmd.spawn().map_err(|e| format!("lancement llama-server : {e}"))?);
        if let Some(avis) = self.apres_lancement.take() {
            avis(self.pid().unwrap_or(0));
        }

        let t0 = Instant::now();
        while t0.elapsed() < Duration::from_secs(180) {
            if self.est_pret() {
                return Ok(());
            }
            if let Some(ref mut c) = self.proc {
                if let Ok(Some(st)) = c.try_wait() {
                    return Err(format!("llama-server s'est arrêté immédiatement ({st})"));
                }
            }
            std::thread::sleep(Duration::from_millis(500));
        }
        Err("llama-server ne répond pas après 180 s".into())
    }

    pub fn verifier_contexte(&self) -> Option<u64> {
        let r = ureq::get(&format!("{}/props", self.base_url()))
            .timeout(Duration::from_secs(5))
            .call()
            .ok()?;
        let corps: serde_json::Value = r.into_json().ok()?;
        let n_ctx = corps
            .get("default_generation_settings")
            .and_then(|g| g.get("n_ctx"))
            .or_else(|| corps.get("n_ctx"));
        let val = match n_ctx {
            Some(serde_json::Value::Number(n)) => n.as_u64(),
            Some(serde_json::Value::Array(a)) => a.first().and_then(|v| v.as_u64()),
            _ => None,
        };
        if let Some(v) = val {
            if v != self.ctx as u64 {
                log::warn!(
                    "llama-server déjà lancé avec un contexte de {v} tokens, la config en demande {}",
                    self.ctx
                );
            }
        }
        val
    }

    pub fn arreter(&mut self) {
        if let Some(mut c) = self.proc.take() {
            let _ = c.kill();
            let _ = c.wait();
        }
    }

    /// Identifiant du llama-server lancé ici ; `None` s'il s'agit d'un serveur déjà lancé
    /// par un autre programme, que Sillage ne doit pas arrêter.
    pub fn pid(&self) -> Option<u32> {
        self.proc.as_ref().map(|c| c.id())
    }
}

/// Termine un llama-server par son identifiant et rend la main sans attendre sa fin.
/// À froid le préchauffage occupe le serveur près d'une minute ; une fermeture ne doit
/// jamais en dépendre (la référence fait de même : `terminate()` sans `wait()`).
/// Retour : `false` si le processus n'existe plus ou n'a pas pu être ouvert.
pub fn tuer_pid(pid: u32) -> bool {
    use windows::Win32::Foundation::CloseHandle;
    use windows::Win32::System::Threading::{OpenProcess, TerminateProcess, PROCESS_TERMINATE};
    unsafe {
        let Ok(handle) = OpenProcess(PROCESS_TERMINATE, false, pid) else {
            return false;
        };
        let ok = TerminateProcess(handle, 1).is_ok();
        let _ = CloseHandle(handle);
        ok
    }
}

#[cfg(all(test, windows))]
mod tests {
    use super::{tuer_pid, CREATE_NO_WINDOW};
    use std::time::{Duration, Instant};

    #[test]
    fn tuer_pid_termine_un_processus_sans_l_attendre() {
        use std::os::windows::process::CommandExt;
        let mut enfant = std::process::Command::new("cmd.exe")
            .args(["/C", "ping -n 60 127.0.0.1 > nul"])
            .creation_flags(CREATE_NO_WINDOW)
            .spawn()
            .expect("lancement cmd.exe");
        let pid = enfant.id();
        assert!(tuer_pid(pid));
        let t0 = Instant::now();
        let statut = enfant.wait().expect("attente du processus tué");
        assert!(!statut.success());
        assert!(t0.elapsed() < Duration::from_secs(5), "{:?}", t0.elapsed());
        assert!(!tuer_pid(pid));
    }
}

impl Drop for ServeurLlama {
    fn drop(&mut self) {
        self.arreter();
    }
}
