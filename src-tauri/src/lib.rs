// Copyright (c) 2026 青山公仔
// 轻壳 (Tauri Shell) is licensed under Mulan PSL v2.
// You can use this software according to the terms and conditions of the Mulan PSL v2.
// You may obtain a copy of Mulan PSL v2 at:
//          http://license.coscl.org.cn/MulanPSL2
// THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND,
// EITHER EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT,
// MERCHANTABILITY OR FIT FOR A PARTICULAR PURPOSE.
// See the Mulan PSL v2 for more details.

use serde::{Deserialize, Serialize};
use std::path::PathBuf;
use tauri::Manager;

// ── User Settings Persistence ────────────────────────────────────────────────

#[derive(Serialize, Deserialize, Clone)]
struct UserSettings {
    #[serde(default = "default_true")]
    layer_musicbox: bool,
    #[serde(default = "default_true")]
    layer_piano: bool,
    #[serde(default = "default_true")]
    layer_guitar: bool,
    #[serde(default = "default_true")]
    layer_accomp: bool,
    #[serde(default = "default_true")]
    show_harbor_labels: bool,
}

fn default_true() -> bool {
    true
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

fn settings_path(app: &tauri::AppHandle) -> PathBuf {
    app.path().app_config_dir().unwrap().join("settings.json")
}

#[tauri::command]
fn load_settings(app: tauri::AppHandle) -> UserSettings {
    let path = settings_path(&app);
    std::fs::read_to_string(&path)
        .ok()
        .and_then(|contents| serde_json::from_str(&contents).ok())
        .unwrap_or_default()
}

#[tauri::command]
fn save_settings(app: tauri::AppHandle, settings: UserSettings) -> Result<(), String> {
    let path = settings_path(&app);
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

#[tauri::command]
fn load_song_data(app: tauri::AppHandle) -> Result<SongBundle, String> {
    // Locate the data directory: production (bundled resources) or dev (source tree)
    let data_dir = {
        let resource = app.path().resource_dir().map_err(|e| e.to_string())?;
        let prod_candidate = resource.join("src/data/melody.json");
        if prod_candidate.exists() {
            resource.join("src/data")
        } else {
            // Dev mode: CARGO_MANIFEST_DIR is src-tauri/, go up to project root
            let dev = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../src/data");
            if dev.join("melody.json").exists() {
                dev
            } else {
                return Err("无法定位歌曲数据目录".into());
            }
        }
    };

    // 1. melody.json (required)
    let melody_path = data_dir.join("melody.json");
    let melody_str = std::fs::read_to_string(&melody_path)
        .map_err(|e| format!("melody.json 读取失败: {}", e))?;
    let melody: MelodyData = serde_json::from_str(&melody_str)
        .map_err(|e| format!("melody.json 解析失败: {}", e))?;

    // 2. accompaniment (optional separate file, or embedded in melody)
    let accompaniment = if melody.accompaniment.is_empty() {
        let accomp_path = data_dir.join("accompaniment.json");
        match std::fs::read_to_string(&accomp_path) {
            Ok(s) => serde_json::from_str(&s).unwrap_or_default(),
            Err(_) => Vec::new(),
        }
    } else {
        melody.accompaniment.clone()
    };

    // 3. lyrics.json (required)
    let lyrics_path = data_dir.join("lyrics.json");
    let lyrics_str = std::fs::read_to_string(&lyrics_path)
        .map_err(|e| format!("lyrics.json 读取失败: {}", e))?;
    let lyrics: LyricsData = serde_json::from_str(&lyrics_str)
        .map_err(|e| format!("lyrics.json 解析失败: {}", e))?;

    // 4. Pre-compute duration
    let total_duration = melody.meta.duration_seconds;

    let arrangement = build_arrangement();

    Ok(SongBundle { melody, accompaniment, lyrics, total_duration, arrangement })
}

// ── Existing commands ────────────────────────────────────────────────────────

#[tauri::command]
fn get_version() -> String {
    format!("v{}", env!("CARGO_PKG_VERSION"))
}

#[tauri::command]
fn get_file_size(path: String) -> u64 {
    std::fs::metadata(&path).map(|m| m.len()).unwrap_or(0)
}

/// Hand an external http/https link off to the OS default browser.
#[tauri::command]
fn open_external(url: String) {
    if url.starts_with("http://") || url.starts_with("https://") {
        #[cfg(target_os = "windows")]
        {
            use std::os::windows::process::CommandExt;
            // Use `cmd /c start "" "url"` instead of explorer.exe because
            // explorer misinterprets '?' in query strings as a path wildcard.
            let _ = std::process::Command::new("cmd")
                .args(["/c", "start", "", &url])
                .creation_flags(0x08000000) // CREATE_NO_WINDOW
                .spawn();
        }
    }
}

/// Read a bundled license file by name (compiled into the binary via include_str!).
#[tauri::command]
fn read_license(name: String) -> Result<String, String> {
    match name.as_str() {
        "LICENSE" => Ok(include_str!("../../LICENSE").to_string()),
        "THIRD-PARTY-LICENSES" => Ok(include_str!("../../THIRD-PARTY-LICENSES").to_string()),
        _ => Err("未知许可证文件".into()),
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            get_file_size,
            open_external,
            load_settings,
            save_settings,
            read_license,
            load_song_data,
            get_version
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
