//! Spike S6 : pilotage de llama-server.exe depuis Rust, santé /health, POST du
//! premier corps de fixtures/requetes.json, vérification tokens/finish_reason,
//! réutilisation si déjà lancé sur 8317.

use std::fs::OpenOptions;
use std::path::Path;
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

fn sain(port: u16) -> bool {
    ureq::get(&format!("http://127.0.0.1:{port}/health"))
        .timeout(Duration::from_secs(2))
        .call()
        .map(|r| r.status() == 200)
        .unwrap_or(false)
}

fn main() {
    let racine = Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent().unwrap().parent().unwrap().parent().unwrap();
    let exe = Path::new(r"C:\Users\Administrator\Downloads\llama-server\llama-server.exe");
    let model = racine.join("models/Qwen3-1.7B-Q4_K_M.gguf");
    let port = 8317u16;

    let mut child: Option<Child> = None;
    if sain(port) {
        println!("llama-server déjà actif sur le port {port} (réutilisé)");
    } else {
        let log_dir = racine.join("logs");
        let _ = std::fs::create_dir_all(&log_dir);
        let log_out = OpenOptions::new().create(true).append(true).open(log_dir.join("llama-server-sillage.log")).unwrap();
        let log_err = log_out.try_clone().unwrap();
        const CREATE_NO_WINDOW: u32 = 0x08000000;
        use std::os::windows::process::CommandExt;
        let t0 = Instant::now();
        child = Some(
            Command::new(exe)
                .args([
                    "-m", model.to_str().unwrap(),
                    "--host", "127.0.0.1",
                    "--port", &port.to_string(),
                    "-c", "12288",
                    "-ngl", "99",
                    "-np", "1",
                    "--cache-reuse", "256",
                    "--jinja",
                    "--reasoning-budget", "0",
                ])
                .creation_flags(CREATE_NO_WINDOW)
                .stdout(Stdio::from(log_out))
                .stderr(Stdio::from(log_err))
                .spawn()
                .expect("spawn llama-server"),
        );
        loop {
            if sain(port) {
                println!("llama-server prêt en {:.1}s", t0.elapsed().as_secs_f32());
                break;
            }
            if let Some(ref mut c) = child {
                if let Ok(Some(st)) = c.try_wait() {
                    panic!("llama-server mort prématurément : {st}");
                }
            }
            if t0.elapsed() > Duration::from_secs(180) {
                panic!("timeout llama-server");
            }
            std::thread::sleep(Duration::from_millis(500));
        }
    }

    // Poster le PREMIER corps de fixtures/requetes.json
    let reqs_txt = std::fs::read_to_string(racine.join("sillage/fixtures/requetes.json")).unwrap();
    let reqs: Vec<serde_json::Value> = serde_json::from_str(&reqs_txt).unwrap();
    let corps = &reqs[0]["corps"];

    let t1 = Instant::now();
    let resp = ureq::post(&format!("http://127.0.0.1:{port}/v1/chat/completions"))
        .timeout(Duration::from_secs(120))
        .send_json(corps)
        .expect("POST /v1/chat/completions");
    let data: serde_json::Value = resp.into_json().unwrap();
    let dt1 = t1.elapsed().as_secs_f32();
    let content = data["choices"][0]["message"]["content"].as_str().unwrap_or("");
    let finish = data["choices"][0]["finish_reason"].as_str().unwrap_or("");
    let ptok = data["usage"]["prompt_tokens"].as_i64().unwrap_or(-1);
    println!("1er appel ({dt1:.2}s) : prompt_tokens={ptok} | finish={finish} | content={content}");

    // 2e appel (préfixe en cache KV)
    let t2 = Instant::now();
    let resp2 = ureq::post(&format!("http://127.0.0.1:{port}/v1/chat/completions"))
        .timeout(Duration::from_secs(120))
        .send_json(&reqs[1]["corps"])
        .expect("POST 2");
    let data2: serde_json::Value = resp2.into_json().unwrap();
    let dt2 = t2.elapsed().as_secs_f32();
    let c2 = data2["choices"][0]["message"]["content"].as_str().unwrap_or("");
    println!("2e appel cache chaud ({dt2:.2}s) : content={c2}");

    if let Some(mut c) = child {
        let _ = c.kill();
        let _ = c.wait();
        println!("llama-server arrêté proprement.");
    }
}
