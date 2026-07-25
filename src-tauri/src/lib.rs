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

// ── Existing commands ────────────────────────────────────────────────────────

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
            let _ = std::process::Command::new("explorer").arg(&url).spawn();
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
            read_license
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
