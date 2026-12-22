const APP_COMMANDS: &[&str] = &["app_ready", "set_window_title", "desktop_entry_status", "desktop_entry_set", "ui_scale_get", "ui_scale_set", "take_open_paths", "titlebar_get", "titlebar_set", "window_store_set"];

fn main() {
    tauri_build::try_build(
        tauri_build::Attributes::new().app_manifest(tauri_build::AppManifest::new().commands(APP_COMMANDS)),
    )
    .expect("failed to run the Tauri build step");
}
