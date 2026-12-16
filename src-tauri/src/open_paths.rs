use std::path::{Path, PathBuf};
use std::sync::Mutex;

use tauri::{AppHandle, Emitter, Manager, Runtime};

const SUFFIXES: &[&str] = &["fmark", "ufo", "designspace", "glyphs", "glyphspackage", "vfj", "otf", "ttf", "woff", "woff2"];

#[derive(Default)]
pub struct Pending(pub Mutex<Vec<String>>);

fn openable(path: &Path) -> bool {
    path.extension()
        .and_then(|e| e.to_str())
        .map(|e| SUFFIXES.contains(&e.to_ascii_lowercase().as_str()))
        .unwrap_or(false)
        && path.exists()
}

pub fn from_args(args: &[String], cwd: &str) -> Vec<String> {
    let base = if cwd.is_empty() { std::env::current_dir().unwrap_or_default() } else { PathBuf::from(cwd) };
    args.iter()
        .skip(1)
        .filter(|a| !a.starts_with('-'))
        .map(|a| {
            let p = PathBuf::from(a);
            if p.is_absolute() { p } else { base.join(p) }
        })
        .filter(|p| openable(p))
        .map(|p| p.to_string_lossy().into_owned())
        .collect()
}

pub fn from_files(files: Vec<PathBuf>) -> Vec<String> {
    files.into_iter().filter(|p| openable(p)).map(|p| p.to_string_lossy().into_owned()).collect()
}

pub fn remember<R: Runtime>(app: &AppHandle<R>, paths: Vec<String>) {
    if paths.is_empty() {
        return;
    }
    if let Some(state) = app.try_state::<Pending>() {
        if let Ok(mut list) = state.inner().0.lock() {
            list.extend(paths);
        }
    }
    let _ = app.emit("formmark-open-paths", ());
}

#[tauri::command]
pub fn take_open_paths(state: tauri::State<'_, Pending>) -> Vec<String> {
    state.inner().0.lock().map(|mut list| std::mem::take(&mut *list)).unwrap_or_default()
}
