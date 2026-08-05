// Copyright (c) 2026 青山公仔
// 轻壳 (Tauri Shell) is licensed under Mulan PSL v2.
// You can use this software according to the terms and conditions of the Mulan PSL v2.
// You may obtain a copy of Mulan PSL v2 at:
//          http://license.coscl.org.cn/MulanPSL2
// THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND,
// EITHER EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT,
// MERCHANTABILITY OR FIT FOR A PARTICULAR PURPOSE.
// See the Mulan PSL v2 for more details.

use base64::Engine as _;
use serde::{Deserialize, Serialize};
use std::path::PathBuf;
use tauri::Manager;

// ── User Settings Persistence ────────────────────────────────────────────────

// Struct-level `serde(default)` fills each missing field from `Default::default()`,
// so the hand-written impl below is the single source of truth for defaults
// (covers both partial JSON from older versions and full fallback on read failure).
#[derive(Serialize, Deserialize, Clone)]
#[serde(default)]
struct UserSettings {
    layer_musicbox: bool,
    layer_piano: bool,
    layer_guitar: bool,
    layer_accomp: bool,
    show_harbor_labels: bool,
}

impl Default for UserSettings {
    fn default() -> Self {
        Self {
            layer_musicbox: true,
            layer_piano: true,
            layer_guitar: true,
            layer_accomp: true,
            show_harbor_labels: true,
        }
    }
}

fn settings_path(app: &tauri::AppHandle) -> Result<PathBuf, String> {
    let dir = app.path().app_config_dir().map_err(|e| e.to_string())?;
    Ok(dir.join("settings.json"))
}

#[tauri::command]
fn load_settings(app: tauri::AppHandle) -> UserSettings {
    // Best-effort: any failure (no config dir, missing file, bad JSON) falls
    // back to defaults, consistent with the .ok() chain below.
    let Ok(path) = settings_path(&app) else {
        return UserSettings::default();
    };
    std::fs::read_to_string(&path)
        .ok()
        .and_then(|contents| serde_json::from_str(&contents).ok())
        .unwrap_or_default()
}

#[tauri::command]
fn save_settings(app: tauri::AppHandle, settings: UserSettings) -> Result<(), String> {
    let path = settings_path(&app)?;
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    }
    let json = serde_json::to_string_pretty(&settings).map_err(|e| e.to_string())?;
    let tmp = path.with_extension("json.tmp");
    std::fs::write(&tmp, json.as_bytes()).map_err(|e| e.to_string())?;
    std::fs::rename(&tmp, &path).map_err(|e| e.to_string())?;
    Ok(())
}

// ── Song Data Loading ────────────────────────────────────────────────────────

#[derive(Serialize, Deserialize, Clone)]
#[serde(rename_all = "camelCase")]
struct SynthConfig {
    #[serde(rename = "type")]
    synth_type: String,
    sample_urls: std::collections::HashMap<String, String>,
    attack: f64,
    release: f64,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    volume_db: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    solo_volume_db: Option<f64>,
}

#[derive(Serialize, Deserialize, Clone)]
#[serde(rename_all = "camelCase")]
struct MelodyMeta {
    title: String,
    bpm: f64,
    time_signature: String,
    ppq: u32,
    duration_seconds: f64,
    track_source: String,
    synth: SynthConfig,
    piano_synth: SynthConfig,
    guitar_synth: SynthConfig,
    accomp_synth: SynthConfig,
}

#[derive(Serialize, Deserialize, Clone)]
struct Note {
    pitch: u8,
    name: String,
    time: f64,
    duration: f64,
    velocity: f64,
}

#[derive(Serialize, Deserialize, Clone)]
struct MelodyData {
    meta: MelodyMeta,
    notes: Vec<Note>,
    #[serde(default)]
    accompaniment: Vec<Note>,
}

#[derive(Serialize, Deserialize, Clone)]
struct LyricChar {
    t: f64,
    text: String,
}

#[derive(Serialize, Deserialize, Clone)]
struct LyricLine {
    start: f64,
    end: f64,
    #[serde(default)]
    interlude: bool,
    chars: Vec<LyricChar>,
}

#[derive(Serialize, Deserialize, Clone)]
struct LyricsMeta {
    title: String,
    artist: String,
    album: String,
}

#[derive(Serialize, Deserialize, Clone)]
struct LyricsData {
    meta: LyricsMeta,
    lines: Vec<LyricLine>,
}

// ── Arrangement (music structure) ────────────────────────────────────────────

#[derive(Serialize, Clone)]
struct ArrangementSection {
    start: f64,
    instruments: Vec<&'static str>,
}

#[derive(Serialize, Clone)]
#[serde(rename_all = "camelCase")]
struct ArrangementBundle {
    sections: Vec<ArrangementSection>,
    instrumental_sections: Vec<[f64; 2]>,
}

fn build_arrangement() -> ArrangementBundle {
    ArrangementBundle {
        sections: vec![
            ArrangementSection { start: 0.0,       instruments: vec!["musicbox"] },
            ArrangementSection { start: 14.4,      instruments: vec!["piano"] },
            ArrangementSection { start: 43.5,      instruments: vec!["piano", "guitar"] },
            ArrangementSection { start: 73.0,      instruments: vec!["musicbox", "guitar"] },
            ArrangementSection { start: 105.9,     instruments: vec!["musicbox"] },
            ArrangementSection { start: 116.0,     instruments: vec!["piano"] },
            ArrangementSection { start: 147.331,   instruments: vec!["musicbox", "piano"] },
            ArrangementSection { start: 180.1,     instruments: vec!["musicbox"] },
            ArrangementSection { start: 203.0,     instruments: vec!["piano"] },
            ArrangementSection { start: 235.5,     instruments: vec!["musicbox", "piano", "guitar"] },
            ArrangementSection { start: 269.7,     instruments: vec!["musicbox"] },
        ],
        instrumental_sections: vec![
            [0.0, 16.4],
            [104.7, 118.3],
            [180.0, 205.1],
            [269.6, 285.0],
        ],
    }
}

// ── Song Bundle ──────────────────────────────────────────────────────────────

#[derive(Serialize, Clone)]
#[serde(rename_all = "camelCase")]
struct SongBundle {
    melody: MelodyData,
    accompaniment: Vec<Note>,
    lyrics: LyricsData,
    total_duration: f64,
    arrangement: ArrangementBundle,
}

// The song data JSONs are compiled into the binary (same pattern as the WAV
// samples and license files below): on Android the bundled resources live
// inside the APK assets where `std::fs` cannot reach them, and embedding keeps
// every platform on one code path with no runtime lookup to fail.
static MELODY_JSON: &str = include_str!("../../src/data/melody.json");
static ACCOMPANIMENT_JSON: &str = include_str!("../../src/data/accompaniment.json");
static LYRICS_JSON: &str = include_str!("../../src/data/lyrics.json");

#[tauri::command]
fn load_song_data() -> Result<SongBundle, String> {
    // 1. melody.json (required)
    let melody: MelodyData = serde_json::from_str(MELODY_JSON)
        .map_err(|e| format!("melody.json 解析失败: {}", e))?;

    // 2. accompaniment (optional separate file, or embedded in melody)
    let accompaniment = if melody.accompaniment.is_empty() {
        serde_json::from_str(ACCOMPANIMENT_JSON).unwrap_or_default()
    } else {
        melody.accompaniment.clone()
    };

    // 3. lyrics.json (required)
    let lyrics: LyricsData = serde_json::from_str(LYRICS_JSON)
        .map_err(|e| format!("lyrics.json 解析失败: {}", e))?;

    // 4. Pre-compute duration
    let total_duration = melody.meta.duration_seconds;

    let arrangement = build_arrangement();

    Ok(SongBundle { melody, accompaniment, lyrics, total_duration, arrangement })
}

// ── Existing commands ────────────────────────────────────────────────────────

/// Friendly label for the platform this build was compiled for. `OS`/`ARCH`
/// are compile-time constants, so they reflect the actual target of the bundle.
fn platform_label() -> String {
    match (std::env::consts::OS, std::env::consts::ARCH) {
        ("windows", "x86_64") => "Win X64".to_string(),
        ("windows", "aarch64") => "Win ARM".to_string(),
        ("macos", "aarch64") => "Mac ARM".to_string(),
        ("macos", "x86_64") => "Mac X64".to_string(),
        ("linux", "x86_64") => "Linux X64".to_string(),
        ("linux", "aarch64") => "Linux ARM".to_string(),
        ("android", "aarch64") => "Android ARM".to_string(),
        ("android", "x86_64") => "Android X64".to_string(),
        (os, arch) => format!("{} {}", os, arch),
    }
}

#[tauri::command]
fn get_version() -> String {
    format!("{} for {}", env!("CARGO_PKG_VERSION"), platform_label())
}

/// Hand an external http/https link off to the system default handler
/// (browser on desktop, Intent on Android) via the opener plugin.
#[tauri::command]
fn open_external(app: tauri::AppHandle, url: String) -> Result<(), String> {
    if url.starts_with("http://") || url.starts_with("https://") {
        use tauri_plugin_opener::OpenerExt;
        app.opener().open_url(url, None::<&str>).map_err(|e| e.to_string())?;
    }
    Ok(())
}

/// Read a bundled text file (license / dev log) by name (compiled into the binary via include_str!).
#[tauri::command]
fn read_license(name: String) -> Result<String, String> {
    match name.as_str() {
        "LICENSE" => Ok(include_str!("../../LICENSE").to_string()),
        "THIRD-PARTY-LICENSES" => Ok(include_str!("../../THIRD-PARTY-LICENSES").to_string()),
        "开发日志.txt" => Ok(include_str!("../../开发日志.txt").to_string()),
        _ => Err("未知内置文本文件".into()),
    }
}

// ── Audio Sample Preprocessing ───────────────────────────────────────────────
//
// The WAV samples are compiled into the binary (like the license files) so the
// preprocessing pipeline has guaranteed filesystem-free access. `load_samples`
// trims trailing silence, peak-normalizes, resamples to the WebView's
// AudioContext rate, and returns ready-to-use 16-bit PCM (base64) so the front
// end can build Tone.Sampler buffers without an HTTP fetch or WAV decode.

static SAMPLE_BYTES: &[(&str, &[u8])] = &[
    ("music-box-C3.wav", include_bytes!("../../src/assets/samples/music-box-C3.wav")),
    ("music-box-D#3.wav", include_bytes!("../../src/assets/samples/music-box-D#3.wav")),
    ("music-box-F#3.wav", include_bytes!("../../src/assets/samples/music-box-F#3.wav")),
    ("music-box-A3.wav", include_bytes!("../../src/assets/samples/music-box-A3.wav")),
    ("music-box-C4.wav", include_bytes!("../../src/assets/samples/music-box-C4.wav")),
    ("music-box-D#4.wav", include_bytes!("../../src/assets/samples/music-box-D#4.wav")),
    ("music-box-F#4.wav", include_bytes!("../../src/assets/samples/music-box-F#4.wav")),
    ("music-box-A4.wav", include_bytes!("../../src/assets/samples/music-box-A4.wav")),
    ("music-box-C5.wav", include_bytes!("../../src/assets/samples/music-box-C5.wav")),
    ("music-box-D#5.wav", include_bytes!("../../src/assets/samples/music-box-D#5.wav")),
    ("music-box-F#5.wav", include_bytes!("../../src/assets/samples/music-box-F#5.wav")),
    ("music-box-A5.wav", include_bytes!("../../src/assets/samples/music-box-A5.wav")),
    ("music-box-C6.wav", include_bytes!("../../src/assets/samples/music-box-C6.wav")),
    ("piano-C3.wav", include_bytes!("../../src/assets/samples/piano-C3.wav")),
    ("piano-D#3.wav", include_bytes!("../../src/assets/samples/piano-D#3.wav")),
    ("piano-F#3.wav", include_bytes!("../../src/assets/samples/piano-F#3.wav")),
    ("piano-A3.wav", include_bytes!("../../src/assets/samples/piano-A3.wav")),
    ("piano-C4.wav", include_bytes!("../../src/assets/samples/piano-C4.wav")),
    ("piano-D#4.wav", include_bytes!("../../src/assets/samples/piano-D#4.wav")),
    ("piano-F#4.wav", include_bytes!("../../src/assets/samples/piano-F#4.wav")),
    ("piano-A4.wav", include_bytes!("../../src/assets/samples/piano-A4.wav")),
    ("piano-C5.wav", include_bytes!("../../src/assets/samples/piano-C5.wav")),
    ("piano-D#5.wav", include_bytes!("../../src/assets/samples/piano-D#5.wav")),
    ("piano-F#5.wav", include_bytes!("../../src/assets/samples/piano-F#5.wav")),
    ("piano-A5.wav", include_bytes!("../../src/assets/samples/piano-A5.wav")),
    ("piano-C6.wav", include_bytes!("../../src/assets/samples/piano-C6.wav")),
    ("piano-D#6.wav", include_bytes!("../../src/assets/samples/piano-D#6.wav")),
    ("piano-F#6.wav", include_bytes!("../../src/assets/samples/piano-F#6.wav")),
    ("piano-A6.wav", include_bytes!("../../src/assets/samples/piano-A6.wav")),
    ("piano-C7.wav", include_bytes!("../../src/assets/samples/piano-C7.wav")),
    ("guitar-C3.wav", include_bytes!("../../src/assets/samples/guitar-C3.wav")),
    ("guitar-D#3.wav", include_bytes!("../../src/assets/samples/guitar-D#3.wav")),
    ("guitar-F#3.wav", include_bytes!("../../src/assets/samples/guitar-F#3.wav")),
    ("guitar-A3.wav", include_bytes!("../../src/assets/samples/guitar-A3.wav")),
    ("guitar-C4.wav", include_bytes!("../../src/assets/samples/guitar-C4.wav")),
    ("guitar-D#4.wav", include_bytes!("../../src/assets/samples/guitar-D#4.wav")),
    ("guitar-F#4.wav", include_bytes!("../../src/assets/samples/guitar-F#4.wav")),
    ("guitar-A4.wav", include_bytes!("../../src/assets/samples/guitar-A4.wav")),
    ("guitar-C5.wav", include_bytes!("../../src/assets/samples/guitar-C5.wav")),
    ("guitar-D#5.wav", include_bytes!("../../src/assets/samples/guitar-D#5.wav")),
    ("guitar-F#5.wav", include_bytes!("../../src/assets/samples/guitar-F#5.wav")),
    ("guitar-A5.wav", include_bytes!("../../src/assets/samples/guitar-A5.wav")),
    ("guitar-C6.wav", include_bytes!("../../src/assets/samples/guitar-C6.wav")),
];

#[derive(Serialize, Clone)]
#[serde(rename_all = "camelCase")]
struct SampleData {
    sample_rate: u32,
    frames: u32,
    pcm_base64: String,
}

#[derive(Serialize, Clone)]
#[serde(rename_all = "camelCase")]
struct SamplePayload {
    instruments: std::collections::HashMap<String, std::collections::HashMap<String, SampleData>>,
}

/// Collapse interleaved multi-channel frames down to a mono buffer.
fn downmix(interleaved: &[f32], channels: usize) -> Vec<f32> {
    if channels <= 1 {
        return interleaved.to_vec();
    }
    interleaved
        .chunks(channels)
        .map(|c| c.iter().sum::<f32>() / channels as f32)
        .collect()
}

/// Drop the near-silent tail (below -60 dBFS) and apply a short fade-out so the
/// truncation cannot introduce a click.
fn trim_trailing_silence(buf: &mut Vec<f32>, sample_rate: u32) {
    const THRESH: f32 = 0.001; // ~-60 dBFS
    match buf.iter().rposition(|&s| s.abs() > THRESH) {
        Some(idx) => {
            let fade = (sample_rate as f32 * 0.02) as usize; // 20 ms
            let end = (idx + 1 + fade).min(buf.len());
            buf.truncate(end);
            let n = buf.len();
            let fstart = n.saturating_sub(fade);
            let flen = n - fstart;
            if flen > 0 {
                for (k, s) in buf[fstart..].iter_mut().enumerate() {
                    *s *= 1.0 - k as f32 / flen as f32;
                }
            }
        }
        None => buf.clear(),
    }
}

/// Scale the buffer so its peak sits at `target_peak` (linear amplitude).
fn peak_normalize(buf: &mut [f32], target_peak: f32) {
    let peak = buf.iter().fold(0.0f32, |m, &s| m.max(s.abs()));
    if peak > 1e-6 {
        let gain = target_peak / peak;
        for s in buf.iter_mut() {
            *s *= gain;
        }
    }
}

/// Catmull-Rom (cubic Hermite) resampling to an arbitrary target rate.
fn resample_cubic(input: &[f32], src_rate: u32, dst_rate: u32) -> Vec<f32> {
    if input.is_empty() || src_rate == dst_rate {
        return input.to_vec();
    }
    let ratio = src_rate as f64 / dst_rate as f64;
    let out_len = ((input.len() as f64) / ratio).round() as usize;
    let n = input.len() as isize;
    let get = |i: isize| -> f32 { input[i.clamp(0, n - 1) as usize] };
    let mut out = Vec::with_capacity(out_len);
    for i in 0..out_len {
        let pos = i as f64 * ratio;
        let idx = pos.floor() as isize;
        let frac = (pos - idx as f64) as f32;
        let p0 = get(idx - 1);
        let p1 = get(idx);
        let p2 = get(idx + 1);
        let p3 = get(idx + 2);
        let a = -0.5 * p0 + 1.5 * p1 - 1.5 * p2 + 0.5 * p3;
        let b = p0 - 2.5 * p1 + 2.0 * p2 - 0.5 * p3;
        let c = -0.5 * p0 + 0.5 * p2;
        out.push(((a * frac + b) * frac + c) * frac + p1);
    }
    out
}

/// Full pipeline for one embedded WAV: decode -> trim -> normalize -> resample
/// -> quantize to 16-bit PCM (base64).
fn process_sample(wav_bytes: &[u8], target_rate: u32) -> Result<SampleData, String> {
    let mut reader = hound::WavReader::new(std::io::Cursor::new(wav_bytes))
        .map_err(|e| format!("WAV 解析失败: {}", e))?;
    let spec = reader.spec();
    let channels = (spec.channels as usize).max(1);
    let src_rate = spec.sample_rate;

    let interleaved: Vec<f32> = match spec.sample_format {
        hound::SampleFormat::Int => {
            let scale = (1i64 << (spec.bits_per_sample - 1)) as f32;
            reader
                .samples::<i32>()
                .map(|s| s.map(|v| v as f32 / scale).unwrap_or(0.0))
                .collect()
        }
        hound::SampleFormat::Float => reader
            .samples::<f32>()
            .map(|s| s.unwrap_or(0.0))
            .collect(),
    };

    let mut mono = downmix(&interleaved, channels);
    trim_trailing_silence(&mut mono, src_rate);
    peak_normalize(&mut mono, 0.891_251); // -1 dBFS
    let resampled = resample_cubic(&mono, src_rate, target_rate);
    if resampled.is_empty() {
        return Err("样本为空（全静音）".into());
    }

    let mut pcm = Vec::with_capacity(resampled.len() * 2);
    for &s in &resampled {
        let v = (s.clamp(-1.0, 1.0) * 32767.0).round() as i16;
        pcm.extend_from_slice(&v.to_le_bytes());
    }

    Ok(SampleData {
        sample_rate: target_rate,
        frames: resampled.len() as u32,
        pcm_base64: base64::engine::general_purpose::STANDARD.encode(&pcm),
    })
}

#[tauri::command]
fn load_samples(target_sample_rate: u32) -> Result<SamplePayload, String> {
    let melody: MelodyData = serde_json::from_str(MELODY_JSON)
        .map_err(|e| format!("melody.json 解析失败: {}", e))?;

    let groups: [(&str, &SynthConfig); 4] = [
        ("musicbox", &melody.meta.synth),
        ("piano", &melody.meta.piano_synth),
        ("guitar", &melody.meta.guitar_synth),
        ("accomp", &melody.meta.accomp_synth),
    ];

    let mut instruments = std::collections::HashMap::new();
    for (inst, cfg) in groups {
        let mut notes = std::collections::HashMap::new();
        for (note, url) in &cfg.sample_urls {
            let filename = url.rsplit('/').next().unwrap_or(url.as_str());
            // Isolate per-note failures: a missing/undecodable sample skips only
            // that note (the Sampler pitch-shifts from the remaining notes), and
            // an empty instrument is muted on the JS side (no synthesis fallback)
            // — one bad path never drops the real timbres of other instruments.
            let Some(bytes) = SAMPLE_BYTES
                .iter()
                .find(|(name, _)| *name == filename)
                .map(|(_, b)| *b)
            else {
                eprintln!("load_samples: 跳过未内嵌采样 {}", filename);
                continue;
            };
            match process_sample(bytes, target_sample_rate) {
                Ok(data) => {
                    notes.insert(note.clone(), data);
                }
                Err(e) => eprintln!("load_samples: 跳过采样 {} ({})", filename, e),
            }
        }
        instruments.insert(inst.to_string(), notes);
    }
    Ok(SamplePayload { instruments })
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .invoke_handler(tauri::generate_handler![
            open_external,
            load_settings,
            save_settings,
            read_license,
            load_song_data,
            load_samples,
            get_version
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
