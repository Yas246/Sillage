use std::path::{Path, PathBuf};

fn trouver_dossier_sherpa() -> Option<PathBuf> {
    if let Ok(p) = std::env::var("SILLAGE_SHERPA_LIB") {
        let pb = PathBuf::from(p);
        if pb.join("sherpa-onnx-c-api.lib").exists() {
            return Some(pb);
        }
    }
    let candidats = [
        PathBuf::from(r"C:\Users\Administrator\AppData\Roaming\Python\Python312\site-packages\sherpa_onnx\lib"),
        PathBuf::from("dlls"),
        PathBuf::from("../dlls"),
        PathBuf::from("lib"),
    ];
    for c in candidats {
        if c.join("sherpa-onnx-c-api.lib").exists() {
            return Some(c);
        }
    }
    None
}

fn copier_dlls(dossier_lib: &Path) {
    let Ok(out_dir) = std::env::var("OUT_DIR") else {
        return;
    };
    // OUT_DIR = target/<profile>/build/<pkg>/out -> remonter à target/<profile>
    let out_pb = PathBuf::from(out_dir);
    let Some(profile_dir) = out_pb.parent().and_then(|p| p.parent()).and_then(|p| p.parent()) else {
        return;
    };
    for dll in ["sherpa-onnx-c-api.dll", "onnxruntime.dll"] {
        let src = dossier_lib.join(dll);
        if src.exists() {
            let dst = profile_dir.join(dll);
            if !dst.exists() {
                let _ = std::fs::copy(&src, &dst);
            }
            let deps = profile_dir.join("deps").join(dll);
            if profile_dir.join("deps").is_dir() && !deps.exists() {
                let _ = std::fs::copy(&src, &deps);
            }
        }
    }
}

fn main() {
    println!("cargo:rerun-if-env-changed=SILLAGE_SHERPA_LIB");
    if let Some(dir) = trouver_dossier_sherpa() {
        println!("cargo:rustc-link-search=native={}", dir.display());
        copier_dlls(&dir);
    } else {
        println!("cargo:warning=sherpa-onnx-c-api.lib introuvable (définir SILLAGE_SHERPA_LIB)");
    }
    println!("cargo:rustc-link-lib=dylib=sherpa-onnx-c-api");
}
