//! Journalisation fichier + console pour Sillage.

use std::io::Write;
use std::sync::atomic::{AtomicU8, Ordering};
use std::sync::{Mutex, OnceLock};

static LEVEL: AtomicU8 = AtomicU8::new(3);
static FILE: OnceLock<Mutex<std::fs::File>> = OnceLock::new();

fn level_num(level: log::Level) -> u8 {
    match level {
        log::Level::Error => 1,
        log::Level::Warn => 2,
        log::Level::Info => 3,
        log::Level::Debug => 4,
        log::Level::Trace => 5,
    }
}

pub fn init(log_path: &std::path::Path, level: log::LevelFilter) {
    // Au-delà de 2 Mo, le journal précédent est gardé à côté (`.1`) et on repart à zéro.
    if matches!(std::fs::metadata(log_path).map(|m| m.len() > 2 * 1024 * 1024), Ok(true)) {
        let _ = std::fs::rename(log_path, log_path.with_extension("log.1"));
    }
    LEVEL.store(
        match level {
            log::LevelFilter::Off => 0,
            log::LevelFilter::Error => 1,
            log::LevelFilter::Warn => 2,
            log::LevelFilter::Info => 3,
            log::LevelFilter::Debug => 4,
            log::LevelFilter::Trace => 5,
        },
        Ordering::Relaxed,
    );
    if let Some(dir) = log_path.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    let level = if std::env::var_os("SILLAGE_DEBUG").is_some() {
        log::LevelFilter::Debug
    } else {
        level
    };
    let file = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(log_path);
    let _ = FILE.set(Mutex::new(file.unwrap_or_else(|_| {
        std::fs::File::create(std::env::temp_dir().join("sillage.log")).unwrap()
    })));
    if level >= log::LevelFilter::Debug {
        LEVEL.store(4, Ordering::Relaxed);
    }
    let _ = log::set_boxed_logger(Box::new(FileLogger));
    log::set_max_level(level);
}

struct FileLogger;

impl log::Log for FileLogger {
    fn enabled(&self, metadata: &log::Metadata) -> bool {
        // le débogage du client HTTP est noyé sous des milliers de lignes par requête
        if metadata.target().starts_with("ureq") {
            return metadata.level() <= log::Level::Warn;
        }
        level_num(metadata.level()) <= LEVEL.load(Ordering::Relaxed)
    }

    fn log(&self, record: &log::Record) {
        if !self.enabled(record.metadata()) {
            return;
        }
        let line = format!("[{}] [{}] {}\n", horodatage(), record.level(), record.args());
        if let Some(f) = FILE.get() {
            if let Ok(mut f) = f.lock() {
                let _ = f.write_all(line.as_bytes());
            }
        }
    }

    fn flush(&self) {
        if let Some(f) = FILE.get() {
            let _ = f.lock().map(|mut f| f.flush());
        }
    }
}

fn horodatage() -> String {
    chrono::Local::now().format("%Y-%m-%d %H:%M:%S").to_string()
}
