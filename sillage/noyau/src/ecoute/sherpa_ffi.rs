//! Liaisons FFI C directes vers sherpa-onnx 2.0.4 (c-api.h exact).
//! Un seul ONNX Runtime dans le processus (`onnxruntime.dll`).

use std::os::raw::{c_char, c_int, c_void};

#[repr(C)]
pub struct SherpaOnnxOnlineTransducerModelConfig {
    pub encoder: *const c_char,
    pub decoder: *const c_char,
    pub joiner: *const c_char,
}

#[repr(C)]
pub struct SherpaOnnxOnlineParaformerModelConfig {
    pub encoder: *const c_char,
    pub decoder: *const c_char,
}

#[repr(C)]
pub struct SherpaOnnxOnlineZipformer2CtcModelConfig {
    pub model: *const c_char,
}

#[repr(C)]
pub struct SherpaOnnxOnlineNemoCtcModelConfig {
    pub model: *const c_char,
}

#[repr(C)]
pub struct SherpaOnnxOnlineToneCtcModelConfig {
    pub model: *const c_char,
}

#[repr(C)]
pub struct SherpaOnnxKaldiModelConfig {
    pub model_dir: *const c_char,
}

#[repr(C)]
pub struct SherpaOnnxOnlineModelConfig {
    pub transducer: SherpaOnnxOnlineTransducerModelConfig,
    pub paraformer: SherpaOnnxOnlineParaformerModelConfig,
    pub zipformer2_ctc: SherpaOnnxOnlineZipformer2CtcModelConfig,
    pub tokens: *const c_char,
    pub num_threads: c_int,
    pub provider: *const c_char,
    pub debug: c_int,
    pub model_type: *const c_char,
    pub modeling_unit: *const c_char,
    pub bpe_vocab: *const c_char,
    pub tokens_buf: *const c_char,
    pub tokens_buf_size: c_int,
    pub nemo_ctc: SherpaOnnxOnlineNemoCtcModelConfig,
    pub t_one_ctc: SherpaOnnxOnlineToneCtcModelConfig,
    pub kaldi: SherpaOnnxKaldiModelConfig,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxFeatureConfig {
    pub sample_rate: c_int,
    pub feature_dim: c_int,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxOnlineCtcFstDecoderConfig {
    pub graph: *const c_char,
    pub max_active: c_int,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxHomophoneReplacerConfig {
    pub dict_dir: *const c_char,
    pub lexicon: *const c_char,
    pub rule_fsts: *const c_char,
}

#[repr(C)]
pub struct SherpaOnnxOnlineRecognizerConfig {
    pub feat_config: SherpaOnnxFeatureConfig,
    pub model_config: SherpaOnnxOnlineModelConfig,
    pub decoding_method: *const c_char,
    pub max_active_paths: c_int,
    pub enable_endpoint: c_int,
    pub rule1_min_trailing_silence: f32,
    pub rule2_min_trailing_silence: f32,
    pub rule3_min_utterance_length: f32,
    pub hotwords_file: *const c_char,
    pub hotwords_score: f32,
    pub ctc_fst_decoder_config: SherpaOnnxOnlineCtcFstDecoderConfig,
    pub rule_fsts: *const c_char,
    pub rule_fars: *const c_char,
    pub blank_penalty: f32,
    pub hotwords_buf: *const c_char,
    pub hotwords_buf_size: c_int,
    pub hr: SherpaOnnxHomophoneReplacerConfig,
}

#[repr(C)]
pub struct SherpaOnnxOnlineRecognizerResult {
    pub text: *const c_char,
    pub tokens: *const c_char,
    pub tokens_arr: *const *const c_char,
    pub timestamps: *mut f32,
    pub count: c_int,
    pub json: *const c_char,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxOfflineTransducerModelConfig {
    pub encoder: *const c_char,
    pub decoder: *const c_char,
    pub joiner: *const c_char,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxOfflineWhisperModelConfig {
    pub encoder: *const c_char,
    pub decoder: *const c_char,
    pub language: *const c_char,
    pub task: *const c_char,
    pub tail_paddings: c_int,
    pub enable_token_timestamps: c_int,
    pub enable_segment_timestamps: c_int,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxOfflineCanaryModelConfig {
    pub encoder: *const c_char,
    pub decoder: *const c_char,
    pub src_lang: *const c_char,
    pub tgt_lang: *const c_char,
    pub use_pnc: c_int,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxOfflineCohereTranscribeModelConfig {
    pub encoder: *const c_char,
    pub decoder: *const c_char,
    pub language: *const c_char,
    pub use_punct: c_int,
    pub use_itn: c_int,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxOfflineFunASRNanoModelConfig {
    pub encoder_adaptor: *const c_char,
    pub llm: *const c_char,
    pub embedding: *const c_char,
    pub tokenizer: *const c_char,
    pub system_prompt: *const c_char,
    pub user_prompt: *const c_char,
    pub max_new_tokens: c_int,
    pub temperature: f32,
    pub top_p: f32,
    pub seed: c_int,
    pub language: *const c_char,
    pub itn: c_int,
    pub hotwords: *const c_char,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxOfflineQwen3ASRModelConfig {
    pub conv_frontend: *const c_char,
    pub encoder: *const c_char,
    pub decoder: *const c_char,
    pub tokenizer: *const c_char,
    pub max_total_len: c_int,
    pub max_new_tokens: c_int,
    pub temperature: f32,
    pub top_p: f32,
    pub seed: c_int,
    pub hotwords: *const c_char,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxOfflineSenseVoiceModelConfig {
    pub model: *const c_char,
    pub language: *const c_char,
    pub use_itn: c_int,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxOfflineMoonshineModelConfig {
    pub preprocessor: *const c_char,
    pub encoder: *const c_char,
    pub uncached_decoder: *const c_char,
    pub cached_decoder: *const c_char,
    pub merged_decoder: *const c_char,
}

#[repr(C)]
pub struct SherpaOnnxOfflineModelConfig {
    pub transducer: SherpaOnnxOfflineTransducerModelConfig,
    pub paraformer: *const c_char,
    pub nemo_ctc: *const c_char,
    pub whisper: SherpaOnnxOfflineWhisperModelConfig,
    pub tdnn: *const c_char,
    pub tokens: *const c_char,
    pub num_threads: c_int,
    pub debug: c_int,
    pub provider: *const c_char,
    pub model_type: *const c_char,
    pub modeling_unit: *const c_char,
    pub bpe_vocab: *const c_char,
    pub telespeech_ctc: *const c_char,
    pub sense_voice: SherpaOnnxOfflineSenseVoiceModelConfig,
    pub moonshine: SherpaOnnxOfflineMoonshineModelConfig,
    pub fire_red_asr: [*const c_char; 2],
    pub dolphin: *const c_char,
    pub zipformer_ctc: *const c_char,
    pub canary: SherpaOnnxOfflineCanaryModelConfig,
    pub wenet_ctc: *const c_char,
    pub omnilingual: *const c_char,
    pub medasr: *const c_char,
    pub funasr_nano: SherpaOnnxOfflineFunASRNanoModelConfig,
    pub fire_red_asr_ctc: *const c_char,
    pub qwen3_asr: SherpaOnnxOfflineQwen3ASRModelConfig,
    pub cohere_transcribe: SherpaOnnxOfflineCohereTranscribeModelConfig,
    pub w2v_bert_ctc: *const c_char,
    pub kaldi: SherpaOnnxKaldiModelConfig,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxOfflineLMConfig {
    pub model: *const c_char,
    pub scale: f32,
}

#[repr(C)]
pub struct SherpaOnnxOfflineRecognizerConfig {
    pub feat_config: SherpaOnnxFeatureConfig,
    pub model_config: SherpaOnnxOfflineModelConfig,
    pub lm_config: SherpaOnnxOfflineLMConfig,
    pub decoding_method: *const c_char,
    pub max_active_paths: c_int,
    pub hotwords_file: *const c_char,
    pub hotwords_score: f32,
    pub rule_fsts: *const c_char,
    pub rule_fars: *const c_char,
    pub blank_penalty: f32,
    pub hr: SherpaOnnxHomophoneReplacerConfig,
    pub ctc_fst_decoder_config: SherpaOnnxOnlineCtcFstDecoderConfig,
}

#[repr(C)]
pub struct SherpaOnnxOfflineRecognizerResult {
    pub text: *const c_char,
    pub timestamps: *mut f32,
    pub count: c_int,
    pub tokens: *const c_char,
    pub tokens_arr: *const *const c_char,
    pub json: *const c_char,
    pub lang: *const c_char,
    pub emotion: *const c_char,
    pub event: *const c_char,
    pub durations: *mut f32,
    pub ys_log_probs: *mut f32,
    pub segment_timestamps: *const f32,
    pub segment_durations: *const f32,
    pub segment_texts: *const c_char,
    pub segment_texts_arr: *const *const c_char,
    pub segment_count: c_int,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxSileroVadModelConfig {
    pub model: *const c_char,
    pub threshold: f32,
    pub min_silence_duration: f32,
    pub min_speech_duration: f32,
    pub window_size: c_int,
    pub max_speech_duration: f32,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct SherpaOnnxTenVadModelConfig {
    pub model: *const c_char,
    pub threshold: f32,
    pub min_silence_duration: f32,
    pub min_speech_duration: f32,
    pub window_size: c_int,
    pub max_speech_duration: f32,
}

#[repr(C)]
pub struct SherpaOnnxVadModelConfig {
    pub silero_vad: SherpaOnnxSileroVadModelConfig,
    pub sample_rate: c_int,
    pub num_threads: c_int,
    pub provider: *const c_char,
    pub debug: c_int,
    pub ten_vad: SherpaOnnxTenVadModelConfig,
}

#[repr(C)]
pub struct SherpaOnnxSpeechSegment {
    pub start: i64,
    pub samples: *mut f32,
    pub n: c_int,
}

#[link(name = "sherpa-onnx-c-api")]
unsafe extern "C" {
    pub fn SherpaOnnxCreateOfflineRecognizer(cfg: *const SherpaOnnxOfflineRecognizerConfig) -> *const c_void;
    pub fn SherpaOnnxDestroyOfflineRecognizer(rec: *const c_void);
    pub fn SherpaOnnxCreateOfflineStream(rec: *const c_void) -> *const c_void;
    pub fn SherpaOnnxDestroyOfflineStream(stream: *const c_void);
    pub fn SherpaOnnxAcceptWaveformOffline(stream: *const c_void, sr: c_int, samples: *const f32, n: c_int);
    pub fn SherpaOnnxDecodeOfflineStream(rec: *const c_void, stream: *const c_void);
    pub fn SherpaOnnxGetOfflineStreamResult(stream: *const c_void) -> *const SherpaOnnxOfflineRecognizerResult;
    pub fn SherpaOnnxDestroyOfflineRecognizerResult(res: *const SherpaOnnxOfflineRecognizerResult);

    pub fn SherpaOnnxCreateOnlineRecognizer(cfg: *const SherpaOnnxOnlineRecognizerConfig) -> *const c_void;
    pub fn SherpaOnnxDestroyOnlineRecognizer(rec: *const c_void);
    pub fn SherpaOnnxCreateOnlineStream(rec: *const c_void) -> *const c_void;
    pub fn SherpaOnnxDestroyOnlineStream(stream: *const c_void);
    pub fn SherpaOnnxOnlineStreamAcceptWaveform(stream: *const c_void, sr: c_int, samples: *const f32, n: c_int);
    pub fn SherpaOnnxIsOnlineStreamReady(rec: *const c_void, stream: *const c_void) -> c_int;
    pub fn SherpaOnnxDecodeOnlineStream(rec: *const c_void, stream: *const c_void);
    pub fn SherpaOnnxGetOnlineStreamResult(rec: *const c_void, stream: *const c_void) -> *const SherpaOnnxOnlineRecognizerResult;
    pub fn SherpaOnnxDestroyOnlineRecognizerResult(res: *const SherpaOnnxOnlineRecognizerResult);

    pub fn SherpaOnnxCreateVoiceActivityDetector(cfg: *const SherpaOnnxVadModelConfig, buf_s: f32) -> *const c_void;
    pub fn SherpaOnnxDestroyVoiceActivityDetector(vad: *const c_void);
    pub fn SherpaOnnxVoiceActivityDetectorAcceptWaveform(vad: *const c_void, samples: *const f32, n: c_int);
    pub fn SherpaOnnxVoiceActivityDetectorDetected(vad: *const c_void) -> c_int;
    pub fn SherpaOnnxVoiceActivityDetectorEmpty(vad: *const c_void) -> c_int;
    pub fn SherpaOnnxVoiceActivityDetectorPop(vad: *const c_void);
    pub fn SherpaOnnxVoiceActivityDetectorClear(vad: *const c_void);
    pub fn SherpaOnnxVoiceActivityDetectorReset(vad: *const c_void);
}
