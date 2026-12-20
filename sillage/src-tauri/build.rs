use std::path::{Path, PathBuf};

fn trouver_sherpa_lib() -> Option<PathBuf> {
    if let Ok(p) = std::env::var("SILLAGE_SHERPA_LIB") {
        let pb = PathBuf::from(p);
        if pb.join("sherpa-onnx-c-api.dll").is_file() {
            return Some(pb);
        }
    }
    let candidats = [
        PathBuf::from(r"C:\Users\Administrator\AppData\Roaming\Python\Python312\site-packages\sherpa_onnx\lib"),
        PathBuf::from("dlls"),
        PathBuf::from("../dlls"),
    ];
    candidats
        .into_iter()
        .find(|c| c.join("sherpa-onnx-c-api.dll").is_file())
}

fn copier_dlls(src_dir: &Path) {
    let Ok(out_dir) = std::env::var("OUT_DIR") else {
        return;
    };
    let out_pb = PathBuf::from(out_dir);
    let Some(profile_dir) = out_pb.parent().and_then(|p| p.parent()).and_then(|p| p.parent()) else {
        return;
    };
    for dll in ["sherpa-onnx-c-api.dll", "onnxruntime.dll"] {
        let src = src_dir.join(dll);
        if src.is_file() {
            let dst = profile_dir.join(dll);
            if !dst.is_file() {
                let _ = std::fs::copy(&src, &dst);
            }
        }
    }
}

fn main() {
    println!("cargo:rerun-if-env-changed=SILLAGE_SHERPA_LIB");
    if let Some(dir) = trouver_sherpa_lib() {
        copier_dlls(&dir);
    }
    tauri_build::build()
}
