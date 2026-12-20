//! Spike S1 : sherpa-onnx 2.0.4 via API C directe (même DLL que la référence Python).
//! Teste : Parakeet v3 (nemo_transducer offline), témoin zipformer-fr (online),
//! Silero VAD (VoiceActivityDetector), et compare 10 wav du banc à fixtures/stt_banc.json.

use std::ffi::{CStr, CString};
use std::os::raw::{c_char, c_int};
use std::path::Path;
use std::time::Instant;

#[repr(C)]
struct SherpaOnnxOnlineTransducerModelConfig {
    encoder: *const c_char,
    decoder: *const c_char,
    joiner: *const c_char,
}

#[repr(C)]
struct SherpaOnnxOnlineParaformerModelConfig {
    encoder: *const c_char,
    decoder: *const c_char,
}

#[repr(C)]
struct SherpaOnnxOnlineZipformer2CtcModelConfig {
    model: *const c_char,
}

#[repr(C)]
struct SherpaOnnxOnlineNemoCtcModelConfig {
    model: *const c_char,
}

#[repr(C)]
struct SherpaOnnxOnlineToneCtcModelConfig {
    model: *const c_char,
}

#[repr(C)]
struct SherpaOnnxKaldiModelConfig {
    model_dir: *const c_char,
}

#[repr(C)]
struct SherpaOnnxOnlineModelConfig {
    transducer: SherpaOnnxOnlineTransducerModelConfig,
    paraformer: SherpaOnnxOnlineParaformerModelConfig,
    zipformer2_ctc: SherpaOnnxOnlineZipformer2CtcModelConfig,
    tokens: *const c_char,
    num_threads: c_int,
    provider: *const c_char,
    debug: c_int,
    model_type: *const c_char,
    modeling_unit: *const c_char,
    bpe_vocab: *const c_char,
    tokens_buf: *const c_char,
    tokens_buf_size: c_int,
    nemo_ctc: SherpaOnnxOnlineNemoCtcModelConfig,
    t_one_ctc: SherpaOnnxOnlineToneCtcModelConfig,
    kaldi: SherpaOnnxKaldiModelConfig,
}

#[repr(C)]
struct SherpaOnnxFeatureConfig {
    sample_rate: c_int,
    feature_dim: c_int,
}

#[repr(C)]
struct SherpaOnnxOnlineCtcFstDecoderConfig {
    graph: *const c_char,
    max_active: c_int,
}

#[repr(C)]
struct SherpaOnnxHomophoneReplacerConfig {
    dict_dir: *const c_char,
    lexicon: *const c_char,
    rule_fsts: *const c_char,
}

#[repr(C)]
struct SherpaOnnxOnlineRecognizerConfig {
    feat_config: SherpaOnnxFeatureConfig,
    model_config: SherpaOnnxOnlineModelConfig,
    decoding_method: *const c_char,
    max_active_paths: c_int,
    enable_endpoint: c_int,
    rule1_min_trailing_silence: f32,
    rule2_min_trailing_silence: f32,
    rule3_min_utterance_length: f32,
    hotwords_file: *const c_char,
    hotwords_score: f32,
    ctc_fst_decoder_config: SherpaOnnxOnlineCtcFstDecoderConfig,
    rule_fsts: *const c_char,
    rule_fars: *const c_char,
    blank_penalty: f32,
    hotwords_buf: *const c_char,
    hotwords_buf_size: c_int,
    hr: SherpaOnnxHomophoneReplacerConfig,
}

#[repr(C)]
struct SherpaOnnxOnlineRecognizerResult {
    text: *const c_char,
    tokens: *const c_char,
    tokens_arr: *const *const c_char,
    timestamps: *mut f32,
    count: c_int,
    json: *const c_char,
}

#[repr(C)]
struct SherpaOnnxOfflineTransducerModelConfig {
    encoder: *const c_char,
    decoder: *const c_char,
    joiner: *const c_char,
}

#[repr(C)]
struct SherpaOnnxOfflineWhisperModelConfig {
    encoder: *const c_char,
    decoder: *const c_char,
    language: *const c_char,
    task: *const c_char,
    tail_paddings: c_int,
    enable_token_timestamps: c_int,
    enable_segment_timestamps: c_int,
}

#[repr(C)]
struct SherpaOnnxOfflineCanaryModelConfig {
    encoder: *const c_char,
    decoder: *const c_char,
    src_lang: *const c_char,
    tgt_lang: *const c_char,
    use_pnc: c_int,
}

#[repr(C)]
struct SherpaOnnxOfflineCohereTranscribeModelConfig {
    encoder: *const c_char,
    decoder: *const c_char,
    language: *const c_char,
    use_punct: c_int,
    use_itn: c_int,
}

#[repr(C)]
struct SherpaOnnxOfflineFunASRNanoModelConfig {
    encoder_adaptor: *const c_char,
    llm: *const c_char,
    embedding: *const c_char,
    tokenizer: *const c_char,
    system_prompt: *const c_char,
    user_prompt: *const c_char,
    max_new_tokens: c_int,
    temperature: f32,
    top_p: f32,
    seed: c_int,
    language: *const c_char,
    itn: c_int,
    hotwords: *const c_char,
}

#[repr(C)]
struct SherpaOnnxOfflineQwen3ASRModelConfig {
    conv_frontend: *const c_char,
    encoder: *const c_char,
    decoder: *const c_char,
    tokenizer: *const c_char,
    max_total_len: c_int,
    max_new_tokens: c_int,
    temperature: f32,
    top_p: f32,
    seed: c_int,
    hotwords: *const c_char,
}

#[repr(C)]
struct SherpaOnnxOfflineSenseVoiceModelConfig {
    model: *const c_char,
    language: *const c_char,
    use_itn: c_int,
}

#[repr(C)]
struct SherpaOnnxOfflineMoonshineModelConfig {
    preprocessor: *const c_char,
    encoder: *const c_char,
    uncached_decoder: *const c_char,
    cached_decoder: *const c_char,
    merged_decoder: *const c_char,
}

#[repr(C)]
struct SherpaOnnxOfflineModelConfig {
    transducer: SherpaOnnxOfflineTransducerModelConfig,
    paraformer: *const c_char,
    nemo_ctc: *const c_char,
    whisper: SherpaOnnxOfflineWhisperModelConfig,
    tdnn: *const c_char,
    tokens: *const c_char,
    num_threads: c_int,
    debug: c_int,
    provider: *const c_char,
    model_type: *const c_char,
    modeling_unit: *const c_char,
    bpe_vocab: *const c_char,
    telespeech_ctc: *const c_char,
    sense_voice: SherpaOnnxOfflineSenseVoiceModelConfig,
    moonshine: SherpaOnnxOfflineMoonshineModelConfig,
    fire_red_asr: [*const c_char; 2],
    dolphin: *const c_char,
    zipformer_ctc: *const c_char,
    canary: SherpaOnnxOfflineCanaryModelConfig,
    wenet_ctc: *const c_char,
    omnilingual: *const c_char,
    medasr: *const c_char,
    funasr_nano: SherpaOnnxOfflineFunASRNanoModelConfig,
    fire_red_asr_ctc: *const c_char,
    qwen3_asr: SherpaOnnxOfflineQwen3ASRModelConfig,
    cohere_transcribe: SherpaOnnxOfflineCohereTranscribeModelConfig,
    w2v_bert_ctc: *const c_char,
    kaldi: SherpaOnnxKaldiModelConfig,
}

#[repr(C)]
struct SherpaOnnxOfflineLMConfig {
    model: *const c_char,
    scale: f32,
}

#[repr(C)]
struct SherpaOnnxOfflineRecognizerConfig {
    feat_config: SherpaOnnxFeatureConfig,
    model_config: SherpaOnnxOfflineModelConfig,
    lm_config: SherpaOnnxOfflineLMConfig,
    decoding_method: *const c_char,
    max_active_paths: c_int,
    hotwords_file: *const c_char,
    hotwords_score: f32,
    rule_fsts: *const c_char,
    rule_fars: *const c_char,
    blank_penalty: f32,
    hr: SherpaOnnxHomophoneReplacerConfig,
    ctc_fst_decoder_config: SherpaOnnxOnlineCtcFstDecoderConfig,
}

#[repr(C)]
struct SherpaOnnxOfflineRecognizerResult {
    text: *const c_char,
    timestamps: *mut f32,
    count: c_int,
    tokens: *const c_char,
    tokens_arr: *const *const c_char,
    json: *const c_char,
    lang: *const c_char,
    emotion: *const c_char,
    event: *const c_char,
    durations: *mut f32,
    ys_log_probs: *mut f32,
    segment_timestamps: *const f32,
    segment_durations: *const f32,
    segment_texts: *const c_char,
    segment_texts_arr: *const *const c_char,
    segment_count: c_int,
}

#[repr(C)]
struct SherpaOnnxSileroVadModelConfig {
    model: *const c_char,
    threshold: f32,
    min_silence_duration: f32,
    min_speech_duration: f32,
    window_size: c_int,
    max_speech_duration: f32,
}

#[repr(C)]
struct SherpaOnnxVadModelConfig {
    silero_vad: SherpaOnnxSileroVadModelConfig,
    sample_rate: c_int,
    num_threads: c_int,
    provider: *const c_char,
    debug: c_int,
    ten_vad: [*const c_char; 1], // TenVadModelConfig = 1 ptr + 5 scalars = 32 bytes
}
// Correction : TenVadModelConfig = { const char* model; float threshold, min_sil, min_speech; int32_t window; float max_speech; } = 28 octets
#[repr(C)]
struct SherpaOnnxTenVadModelConfig {
    model: *const c_char,
    threshold: f32,
    min_silence_duration: f32,
    min_speech_duration: f32,
    window_size: c_int,
    max_speech_duration: f32,
}

#[repr(C)]
struct SherpaOnnxVadModelConfigExact {
    silero_vad: SherpaOnnxSileroVadModelConfig,
    sample_rate: c_int,
    num_threads: c_int,
    provider: *const c_char,
    debug: c_int,
    ten_vad: SherpaOnnxTenVadModelConfig,
}

#[repr(C)]
struct SherpaOnnxSpeechSegment {
    start: i64,
    samples: *mut f32,
    n: c_int,
}

#[link(name = "sherpa-onnx-c-api")]
unsafe extern "C" {
    fn SherpaOnnxGetVersionStr() -> *const c_char;
    fn SherpaOnnxGetOnnxruntimeVersionStr() -> *const c_char;
    fn SherpaOnnxCreateOfflineRecognizer(cfg: *const SherpaOnnxOfflineRecognizerConfig) -> *const c_void;
    fn SherpaOnnxDestroyOfflineRecognizer(rec: *const c_void);
    fn SherpaOnnxCreateOfflineStream(rec: *const c_void) -> *const c_void;
    fn SherpaOnnxDestroyOfflineStream(stream: *const c_void);
    fn SherpaOnnxAcceptWaveformOffline(stream: *const c_void, sr: c_int, samples: *const f32, n: c_int);
    fn SherpaOnnxDecodeOfflineStream(rec: *const c_void, stream: *const c_void);
    fn SherpaOnnxGetOfflineStreamResult(stream: *const c_void) -> *const SherpaOnnxOfflineRecognizerResult;
    fn SherpaOnnxDestroyOfflineRecognizerResult(res: *const SherpaOnnxOfflineRecognizerResult);

    fn SherpaOnnxCreateOnlineRecognizer(cfg: *const SherpaOnnxOnlineRecognizerConfig) -> *const c_void;
    fn SherpaOnnxDestroyOnlineRecognizer(rec: *const c_void);
    fn SherpaOnnxCreateOnlineStream(rec: *const c_void) -> *const c_void;
    fn SherpaOnnxDestroyOnlineStream(stream: *const c_void);
    fn SherpaOnnxOnlineStreamAcceptWaveform(stream: *const c_void, sr: c_int, samples: *const f32, n: c_int);
    fn SherpaOnnxIsOnlineStreamReady(rec: *const c_void, stream: *const c_void) -> c_int;
    fn SherpaOnnxDecodeOnlineStream(rec: *const c_void, stream: *const c_void);
    fn SherpaOnnxGetOnlineStreamResult(rec: *const c_void, stream: *const c_void) -> *const SherpaOnnxOnlineRecognizerResult;
    fn SherpaOnnxDestroyOnlineRecognizerResult(res: *const SherpaOnnxOnlineRecognizerResult);

    fn SherpaOnnxCreateVoiceActivityDetector(cfg: *const SherpaOnnxVadModelConfigExact, buf_s: f32) -> *const c_void;
    fn SherpaOnnxDestroyVoiceActivityDetector(vad: *const c_void);
    fn SherpaOnnxVoiceActivityDetectorAcceptWaveform(vad: *const c_void, samples: *const f32, n: c_int);
    fn SherpaOnnxVoiceActivityDetectorDetected(vad: *const c_void) -> c_int;
    fn SherpaOnnxVoiceActivityDetectorEmpty(vad: *const c_void) -> c_int;
    fn SherpaOnnxVoiceActivityDetectorFront(vad: *const c_void) -> *const SherpaOnnxSpeechSegment;
    fn SherpaOnnxVoiceActivityDetectorPop(vad: *const c_void);
    fn SherpaOnnxVoiceActivityDetectorFlush(vad: *const c_void);
    fn SherpaOnnxDestroySpeechSegment(seg: *const SherpaOnnxSpeechSegment);
}

use std::ffi::c_void;

fn main() {
    let racine = Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent().unwrap().parent().unwrap().parent().unwrap();
    let modeles = racine.join("models");

    unsafe {
        let ver = CStr::from_ptr(SherpaOnnxGetVersionStr()).to_string_lossy();
        let ort = CStr::from_ptr(SherpaOnnxGetOnnxruntimeVersionStr()).to_string_lossy();
        println!("sherpa-onnx={ver} | onnxruntime={ort}");
    }

    let enc = CString::new(modeles.join("parakeet-encoder.int8.onnx").to_str().unwrap()).unwrap();
    let dec = CString::new(modeles.join("parakeet-decoder.int8.onnx").to_str().unwrap()).unwrap();
    let joi = CString::new(modeles.join("parakeet-joiner.int8.onnx").to_str().unwrap()).unwrap();
    let tok = CString::new(modeles.join("parakeet-tokens.txt").to_str().unwrap()).unwrap();
    let mt = CString::new("nemo_transducer").unwrap();
    let dm = CString::new("greedy_search").unwrap();
    let cpu = CString::new("cpu").unwrap();

    let mut off_cfg: SherpaOnnxOfflineRecognizerConfig = unsafe { std::mem::zeroed() };
    off_cfg.feat_config.sample_rate = 16000;
    off_cfg.feat_config.feature_dim = 80;
    off_cfg.model_config.transducer.encoder = enc.as_ptr();
    off_cfg.model_config.transducer.decoder = dec.as_ptr();
    off_cfg.model_config.transducer.joiner = joi.as_ptr();
    off_cfg.model_config.tokens = tok.as_ptr();
    off_cfg.model_config.num_threads = 4;
    off_cfg.model_config.provider = cpu.as_ptr();
    off_cfg.model_config.model_type = mt.as_ptr();
    off_cfg.decoding_method = dm.as_ptr();

    let off_rec = unsafe { SherpaOnnxCreateOfflineRecognizer(&off_cfg) };
    assert!(!off_rec.is_null(), "Échec création Parakeet OfflineRecognizer");

    let zdir = modeles.join("zipformer-fr");
    let ztok = CString::new(zdir.join("tokens.txt").to_str().unwrap()).unwrap();
    let zenc = CString::new(zdir.join("encoder.onnx").to_str().unwrap()).unwrap();
    let zdec = CString::new(zdir.join("decoder.onnx").to_str().unwrap()).unwrap();
    let zjoi = CString::new(zdir.join("joiner.onnx").to_str().unwrap()).unwrap();
    let mut on_cfg: SherpaOnnxOnlineRecognizerConfig = unsafe { std::mem::zeroed() };
    on_cfg.feat_config.sample_rate = 16000;
    on_cfg.feat_config.feature_dim = 80;
    on_cfg.model_config.transducer.encoder = zenc.as_ptr();
    on_cfg.model_config.transducer.decoder = zdec.as_ptr();
    on_cfg.model_config.transducer.joiner = zjoi.as_ptr();
    on_cfg.model_config.tokens = ztok.as_ptr();
    on_cfg.model_config.num_threads = 2;
    on_cfg.model_config.provider = cpu.as_ptr();
    on_cfg.decoding_method = dm.as_ptr();
    let on_rec = unsafe { SherpaOnnxCreateOnlineRecognizer(&on_cfg) };
    assert!(!on_rec.is_null(), "Échec création zipformer OnlineRecognizer");

    // 3. VAD Silero
    let vad_path = CString::new(modeles.join("silero_vad.onnx").to_str().unwrap()).unwrap();
    let mut vad_cfg: SherpaOnnxVadModelConfigExact = unsafe { std::mem::zeroed() };
    vad_cfg.silero_vad.model = vad_path.as_ptr();
    vad_cfg.silero_vad.threshold = 0.5;
    vad_cfg.silero_vad.min_silence_duration = 0.55;
    vad_cfg.silero_vad.min_speech_duration = 0.25;
    vad_cfg.silero_vad.window_size = 512;
    vad_cfg.silero_vad.max_speech_duration = 15.0;
    vad_cfg.sample_rate = 16000;
    vad_cfg.num_threads = 1;
    vad_cfg.provider = cpu.as_ptr();
    let vad = unsafe { SherpaOnnxCreateVoiceActivityDetector(&vad_cfg, 30.0) };
    assert!(!vad.is_null(), "Échec création Silero VAD");

    // Charger fixtures/stt_banc.json et comparer 10 wav
    let golden: Vec<serde_json::Value> = serde_json::from_str(
        &std::fs::read_to_string(racine.join("sillage/fixtures/stt_banc.json")).unwrap(),
    ).unwrap();
    let banc_dir = racine.join("tests/banc_audio");

    let mut identiques = 0;
    let mut d_ms = Vec::new();
    for item in golden.iter().take(10) {
        let wav_name = item["wav"].as_str().unwrap();
        let attendu_t = item["temoin"].as_str().unwrap();
        let attendu_p = item["texte"].as_str().unwrap();
        let mut reader = hound::WavReader::open(banc_dir.join(wav_name)).unwrap();
        let spec = reader.spec();
        let samples: Vec<f32> = match spec.sample_format {
            hound::SampleFormat::Float => reader.samples::<f32>().map(|s| s.unwrap()).collect(),
            hound::SampleFormat::Int => reader.samples::<i16>().map(|s| s.unwrap() as f32 / 32768.0).collect(),
        };
        let t0 = Instant::now();
        // Témoin online
        let t_txt = unsafe {
            let s = SherpaOnnxCreateOnlineStream(on_rec);
            SherpaOnnxOnlineStreamAcceptWaveform(s, 16000, samples.as_ptr(), samples.len() as c_int);
            let zeros = vec![0.0f32; 16000];
            SherpaOnnxOnlineStreamAcceptWaveform(s, 16000, zeros.as_ptr(), zeros.len() as c_int);
            while SherpaOnnxIsOnlineStreamReady(on_rec, s) != 0 {
                SherpaOnnxDecodeOnlineStream(on_rec, s);
            }
            let res = SherpaOnnxGetOnlineStreamResult(on_rec, s);
            let txt = if res.is_null() || (*res).text.is_null() {
                String::new()
            } else {
                CStr::from_ptr((*res).text).to_string_lossy().trim().to_string()
            };
            if !res.is_null() { SherpaOnnxDestroyOnlineRecognizerResult(res); }
            SherpaOnnxDestroyOnlineStream(s);
            txt
        };
        // Parakeet offline
        let p_txt = unsafe {
            let s = SherpaOnnxCreateOfflineStream(off_rec);
            SherpaOnnxAcceptWaveformOffline(s, 16000, samples.as_ptr(), samples.len() as c_int);
            SherpaOnnxDecodeOfflineStream(off_rec, s);
            let res = SherpaOnnxGetOfflineStreamResult(s);
            let txt = if res.is_null() || (*res).text.is_null() {
                String::new()
            } else {
                CStr::from_ptr((*res).text).to_string_lossy().trim().to_string()
            };
            if !res.is_null() { SherpaOnnxDestroyOfflineRecognizerResult(res); }
            SherpaOnnxDestroyOfflineStream(s);
            txt
        };
        let dt = t0.elapsed().as_millis();
        d_ms.push(dt);
        let ok = t_txt == attendu_t && p_txt == attendu_p;
        if ok { identiques += 1; }
        println!("  [{dt:4} ms] {} | P={p_txt:?} (att {attendu_p:?}) | T={t_txt:?} (att {attendu_t:?})", if ok { "OK  " } else { "DIFF" });
    }
    let moy = d_ms.iter().sum::<u128>() as f64 / d_ms.len() as f64;
    println!("Comparaison 10 wav : {identiques}/10 identiques | moyenne {moy:.0} ms");

    // Test Silero VAD sur 1 s silence + wav[0] + 1 s silence
    let first_wav = golden[0]["wav"].as_str().unwrap();
    let mut reader = hound::WavReader::open(banc_dir.join(first_wav)).unwrap();
    let spec = reader.spec();
    let mut audio: Vec<f32> = vec![0.0; 16000];
    audio.extend(match spec.sample_format {
        hound::SampleFormat::Float => reader.samples::<f32>().map(|s| s.unwrap()).collect::<Vec<f32>>(),
        hound::SampleFormat::Int => reader.samples::<i16>().map(|s| s.unwrap() as f32 / 32768.0).collect::<Vec<f32>>(),
    });
    audio.extend(vec![0.0; 16000]);
    let mut transitions = Vec::new();
    let mut last = -1;
    for (ci, ch) in audio.chunks_exact(512).enumerate() {
        unsafe { SherpaOnnxVoiceActivityDetectorAcceptWaveform(vad, ch.as_ptr(), 512); }
        let det = unsafe { SherpaOnnxVoiceActivityDetectorDetected(vad) };
        if det != last {
            transitions.push((ci, det));
            last = det;
        }
    }
    unsafe { SherpaOnnxVoiceActivityDetectorFlush(vad); }
    let mut segs = 0;
    while unsafe { SherpaOnnxVoiceActivityDetectorEmpty(vad) } == 0 {
        let seg = unsafe { SherpaOnnxVoiceActivityDetectorFront(vad) };
        if !seg.is_null() {
            segs += 1;
            println!("  VAD segment #{segs}: start={} n={} ({:.2}s)", unsafe { (*seg).start }, unsafe { (*seg).n }, unsafe { (*seg).n } as f32 / 16000.0);
            unsafe { SherpaOnnxDestroySpeechSegment(seg); }
        }
        unsafe { SherpaOnnxVoiceActivityDetectorPop(vad); }
    }
    println!("VAD transitions (chunk, detected): {transitions:?} | segments={segs}");

    unsafe {
        SherpaOnnxDestroyVoiceActivityDetector(vad);
        SherpaOnnxDestroyOnlineRecognizer(on_rec);
        SherpaOnnxDestroyOfflineRecognizer(off_rec);
    }
}
