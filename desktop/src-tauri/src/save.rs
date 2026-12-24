//! Files leave the program only through the save dialog of Windows: the user picks the place.

use std::path::Path;

use percent_encoding::percent_decode;
use tauri::AppHandle;
use tauri::ipc::{InvokeBody, Request};
use tauri_plugin_dialog::DialogExt;

/// Body: the content of the file. Header `x-file-name`: the suggested name, percent-encoded.
/// Returns the full path, or nothing when the user cancels.
#[tauri::command(async)]
pub fn save_file(app: AppHandle, request: Request<'_>) -> Result<Option<String>, String> {
    let InvokeBody::Raw(content) = request.body() else {
        return Err("The file has no content.".into());
    };
    let name = request
        .headers()
        .get("x-file-name")
        .map(|v| v.as_bytes())
        .unwrap_or_default();
    let name = percent_decode(name).decode_utf8_lossy().into_owned();
    let mut dialog = app.dialog().file().set_file_name(&name);
    if let Some(ending) = Path::new(&name).extension().and_then(|e| e.to_str()) {
        dialog = dialog.add_filter(format!("{} file", ending.to_uppercase()), &[ending]);
    }
    let Some(chosen) = dialog.blocking_save_file() else {
        return Ok(None);
    };
    let path = chosen.into_path().map_err(|e| e.to_string())?;
    std::fs::write(&path, content).map_err(|e| format!("Cannot write {}: {e}", path.display()))?;
    Ok(Some(path.display().to_string()))
}
