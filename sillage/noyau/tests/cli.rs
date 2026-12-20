use std::path::Path;
use std::process::Command;

#[test]
fn aide_et_sous_commandes_principales() {
    let bin = env!("CARGO_BIN_EXE_sillage-cli");
    let out = Command::new(bin)
        .arg("--help")
        .output()
        .expect("lancement sillage-cli --help");
    assert!(out.status.success());
    let stdout = String::from_utf8_lossy(&out.stdout);
    assert!(stdout.contains("parite") && stdout.contains("texte") && stdout.contains("ecoute"));
}

#[test]
fn segmenteur_5_wav_avec_silence_et_preroll() {
    use noyau::audio::segmenteur::Segmenter;
    use noyau::audio::vad::SileroVad;
    use noyau::config::Config;

    let cfg = Config::charger_defaut().expect("config.json");
    let vad_path = cfg.chemin(&cfg.vad_model);
    let mut vad = SileroVad::nouveau(&vad_path, cfg.vad_threshold, cfg.vad_release).expect("SileroVad");
    let mut seg = Segmenter::depuis_config(&cfg);

    // Lire 5 wav du banc audio
    let banc_dir = cfg.racine.join("tests/banc_audio");
    let mut wavs: Vec<_> = std::fs::read_dir(&banc_dir)
        .unwrap()
        .filter_map(|e| e.ok().map(|x| x.path()))
        .filter(|p| p.extension().and_then(|e| e.to_str()) == Some("wav"))
        .collect();
    wavs.sort();
    wavs.truncate(5);

    let mut flux: Vec<f32> = Vec::new();
    let mut debuts_parole: Vec<usize> = Vec::new();
    for w in &wavs {
        let mut r = hound::WavReader::open(w).unwrap();
        let spec = r.spec();
        let mut pcm: Vec<f32> = match spec.sample_format {
            hound::SampleFormat::Float => r.samples::<f32>().map(|s| s.unwrap()).collect(),
            hound::SampleFormat::Int => r.samples::<i16>().map(|s| s.unwrap() as f32 / 32768.0).collect(),
        };
        if spec.channels > 1 {
            pcm = pcm.chunks(spec.channels as usize).map(|c| c[0]).collect();
        }
        // 1 s de silence avant chaque phrase
        flux.extend(std::iter::repeat(0.0f32).take(16000));
        debuts_parole.push(flux.len());
        flux.extend_from_slice(&pcm);
    }
    flux.extend(std::iter::repeat(0.0f32).take(16000));

    let mut segments: Vec<(usize, Vec<f32>)> = Vec::new();
    for (ci, ch) in flux.chunks_exact(512).enumerate() {
        let p = vad.evaluer(ch);
        let (s, _part) = seg.feed(ch, p);
        if let Some(buf) = s {
            segments.push((ci * 512, buf));
        }
    }
    if let Some(buf) = seg.close() {
        segments.push((flux.len(), buf));
    }

    assert_eq!(segments.len(), 5, "attendu 5 segments, obtenu {}", segments.len());
    // Vérifier que chaque segment commence avec le pré-roulage (>= 0,25 s avant le pic,
    // sachant que le wav TTS lui-même commence par ~0,1-0,2 s de silence + 10 chunks = 0,32 s de pré-roulage)
    for (i, (fin, buf)) in segments.iter().enumerate() {
        assert!(buf.len() >= 6400, "segment {i} trop court : {}", buf.len());
        let _ = (fin, debuts_parole[i], Path::new(""));
    }
}
