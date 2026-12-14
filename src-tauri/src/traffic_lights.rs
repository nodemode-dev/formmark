use tauri::{Runtime, Window};

#[cfg(target_os = "macos")]
pub const LEFT: f64 = 14.0;
#[cfg(target_os = "macos")]
pub const DROP: f64 = 24.0;

#[tauri::command]
pub fn set_window_title<R: Runtime>(window: Window<R>, title: String) {
    let _ = window.set_title(&title);
}
