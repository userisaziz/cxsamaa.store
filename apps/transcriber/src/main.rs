//! samaa-transcriber: run one GGUF speech model on one WAV file, print JSON.
//!
//!     samaa-transcriber --model model.gguf --audio clip.wav \
//!         [--language en] [--timestamps word|segment|none]
//!
//! The engine runs in its own process, so a crash cannot take the API worker down
//! and all of its memory returns to the system when the process exits. Audio must
//! be 16 kHz mono 16-bit WAV; the caller converts anything else first.
//!
//! Output is one JSON object on stdout. A confidence the model does not report is
//! `null`, never zero.

use std::path::PathBuf;
use std::time::Instant;

use serde_json::{json, Value};
use transcribe_cpp::{DiarizeOptions, Model, Role, RunOptions, TimestampKind, VadOptions};

struct Args {
    model: PathBuf,
    audio: PathBuf,
    language: Option<String>,
    timestamps: Option<String>,
    vad: VadOptions,
}

fn parse_args() -> Result<Args, String> {
    let mut model = None;
    let mut audio = None;
    let mut language = None;
    let mut timestamps = None;
    let mut vad = VadOptions::default();
    let mut it = std::env::args().skip(1);
    while let Some(flag) = it.next() {
        let value = it.next().ok_or(format!("{flag} needs a value"))?;
        match flag.as_str() {
            "--model" => model = Some(PathBuf::from(value)),
            "--audio" => audio = Some(PathBuf::from(value)),
            "--language" => language = Some(value),
            "--timestamps" => timestamps = Some(value),
            "--vad-threshold" => vad.threshold = value.parse().map_err(|_| "bad --vad-threshold")?,
            "--vad-min-speech-ms" => vad.min_speech_ms = value.parse().map_err(|_| "bad --vad-min-speech-ms")?,
            "--vad-min-silence-ms" => vad.min_silence_ms = value.parse().map_err(|_| "bad --vad-min-silence-ms")?,
            "--vad-pad-ms" => vad.speech_pad_ms = value.parse().map_err(|_| "bad --vad-pad-ms")?,
            other => return Err(format!("unknown argument {other}")),
        }
    }
    Ok(Args {
        model: model.ok_or("--model is required")?,
        audio: audio.ok_or("--audio is required")?,
        language,
        timestamps,
        vad,
    })
}

fn load_wav(path: &std::path::Path) -> Result<Vec<f32>, String> {
    let mut reader = hound::WavReader::open(path).map_err(|e| format!("open wav: {e}"))?;
    let spec = reader.spec();
    if spec.channels != 1 || spec.sample_rate != 16_000 || spec.bits_per_sample != 16 {
        return Err("audio must be 16 kHz mono 16-bit WAV".into());
    }
    reader
        .samples::<i16>()
        .map(|s| s.map(|v| v as f32 / 32768.0).map_err(|e| e.to_string()))
        .collect()
}

fn ms(v: i64) -> f64 {
    v as f64 / 1000.0
}

fn run() -> Result<Value, String> {
    let args = parse_args()?;
    transcribe_cpp::init_backends_default().map_err(|e| format!("backends: {e}"))?;
    let pcm = load_wav(&args.audio)?;
    let audio_seconds = pcm.len() as f64 / 16_000.0;

    let load_start = Instant::now();
    let model = Model::load(&args.model).map_err(|e| format!("load model: {e}"))?;
    let load_ms = load_start.elapsed().as_secs_f64() * 1000.0;

    // A voice-detection model (for example Silero) returns where speech is.
    if model.roles().contains(Role::Vad) {
        let mut session = model.vad_session().map_err(|e| e.to_string())?;
        let run_start = Instant::now();
        let result = session
            .run(&pcm, &args.vad)
            .map_err(|e| format!("vad: {e}"))?;
        let run_ms = run_start.elapsed().as_secs_f64() * 1000.0;
        let segments: Vec<Value> = result
            .segments
            .iter()
            .map(|s| json!({ "start": s.start_sample as f64 / 16000.0, "end": s.end_sample as f64 / 16000.0 }))
            .collect();
        return Ok(json!({
            "mode": "vad",
            "model_arch": model.arch(),
            "backend": model.backend(),
            "segments": segments,
            "timings": { "audio_seconds": audio_seconds, "load_ms": load_ms, "run_ms": run_ms },
        }));
    }

    // A diarizer model (for example Sortformer) returns who spoke when, not text.
    if model.roles().contains(Role::Diarize) {
        let mut session = model.diarize_session().map_err(|e| e.to_string())?;
        let run_start = Instant::now();
        let turns = session
            .run(&pcm, &DiarizeOptions::default())
            .map_err(|e| format!("diarize: {e}"))?;
        let run_ms = run_start.elapsed().as_secs_f64() * 1000.0;
        let turns: Vec<Value> = turns
            .iter()
            .map(|t| json!({ "start": ms(t.t0_ms), "end": ms(t.t1_ms), "speaker": t.speaker_id }))
            .collect();
        return Ok(json!({
            "mode": "diarize",
            "model_arch": model.arch(),
            "backend": model.backend(),
            "turns": turns,
            "timings": { "audio_seconds": audio_seconds, "load_ms": load_ms, "run_ms": run_ms },
        }));
    }

    let caps = model.capabilities().map_err(|e| e.to_string())?;

    // Ask for word timings when the model has them, otherwise the finest it supports.
    let wanted = match args.timestamps.as_deref() {
        Some("none") => TimestampKind::None,
        Some("segment") if caps.max_timestamp_kind == TimestampKind::None => TimestampKind::None,
        Some("segment") => TimestampKind::Segment,
        _ => caps.max_timestamp_kind,
    };

    let mut session = model.session().map_err(|e| e.to_string())?;
    let run_start = Instant::now();
    let result = session
        .run(
            &pcm,
            &RunOptions {
                timestamps: wanted,
                language: args.language.clone(),
                ..Default::default()
            },
        )
        .map_err(|e| format!("transcribe: {e}"))?;
    let run_ms = run_start.elapsed().as_secs_f64() * 1000.0;

    let segments: Vec<Value> = result
        .segments
        .iter()
        .map(|s| {
            json!({
                "start": ms(s.t0_ms), "end": ms(s.t1_ms), "text": s.text.trim(),
                "speaker": if s.speaker_id > 0 { Some(s.speaker_id) } else { None },
            })
        })
        .collect();

    // Word confidence is the mean of its tokens' hints; a word with none reported stays null.
    let words: Vec<Value> = result
        .words
        .iter()
        .enumerate()
        .map(|(i, w)| {
            let probs: Vec<f32> = result
                .tokens
                .iter()
                .filter(|t| t.word_index == i as i32 && !t.p.is_nan())
                .map(|t| t.p)
                .collect();
            let confidence = if probs.is_empty() {
                Value::Null
            } else {
                json!(probs.iter().sum::<f32>() as f64 / probs.len() as f64)
            };
            json!({ "word": w.text.trim(), "start": ms(w.t0_ms), "end": ms(w.t1_ms), "confidence": confidence })
        })
        .collect();

    Ok(json!({
        "mode": "transcribe",
        "text": result.text.trim(),
        "language": result.language,
        "timestamp_kind": format!("{:?}", result.timestamp_kind).to_lowercase(),
        "model_arch": model.arch(),
        "backend": model.backend(),
        "segments": segments,
        "words": words,
        "timings": {
            "audio_seconds": audio_seconds,
            "load_ms": load_ms,
            "run_ms": run_ms,
            "encode_ms": result.timings.encode_ms,
            "decode_ms": result.timings.decode_ms,
            "rtf": if run_ms > 0.0 { audio_seconds / (run_ms / 1000.0) } else { 0.0 },
        },
    }))
}

fn main() {
    match run() {
        Ok(v) => println!("{v}"),
        Err(e) => {
            println!("{}", json!({ "error": e }));
            std::process::exit(1);
        }
    }
}
