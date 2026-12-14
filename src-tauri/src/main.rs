#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::sync::Mutex;

use tauri::{Manager, RunEvent, WebviewUrl, WebviewWindowBuilder, WindowEvent};
use tauri_plugin_dialog::DialogExt;
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

#[cfg(target_os = "linux")]
mod desktop_entry;
mod open_paths;
mod packaged;
mod reveal;
#[cfg(target_os = "linux")]
mod system_wayland;
mod traffic_lights;
mod ui_scale;
#[cfg(windows)]
mod win_job;
mod window_state;

struct Backend(Mutex<Option<CommandChild>>);

const FALLBACK_SIZE: (f64, f64) = (1200.0, 800.0);
const MIN_SIZE: (f64, f64) = (720.0, 480.0);
const SCREEN_FRACTION: f64 = 0.8;
const ENGINE_START_LIMIT: u64 = 90;
#[cfg(target_os = "linux")]
const DESKTOP: desktop_entry::Spec = desktop_entry::Spec {
    id: "ai.nodemode.formmark",
    name: "FormMark",
    comment: "The icon and font studio: draw icons and glyphs on one grid, keep a searchable library, build icon sets, icon fonts and OpenType fonts.",
    categories: "Graphics;VectorGraphics;Development;",
};

#[cfg(target_os = "linux")]
#[tauri::command]
fn desktop_entry_status(app: tauri::AppHandle, state: tauri::State<'_, desktop_entry::DesktopEntry>) -> desktop_entry::Status {
    desktop_entry::status(&app, &state, &DESKTOP)
}

#[cfg(target_os = "linux")]
#[tauri::command]
fn desktop_entry_set(app: tauri::AppHandle, on: bool) -> Result<desktop_entry::Outcome, String> {
    desktop_entry::set_enabled(&app, &DESKTOP, on)
}

#[cfg(not(target_os = "linux"))]
#[tauri::command]
fn desktop_entry_status() -> serde_json::Value {
    serde_json::json!({ "outcome": "none", "appimage": false, "enabled": false, "path": "" })
}

#[cfg(not(target_os = "linux"))]
#[tauri::command]
fn desktop_entry_set(on: bool) -> serde_json::Value {
    let _ = on;
    serde_json::json!({ "outcome": "none", "appimage": false, "enabled": false, "path": "" })
}

fn kill_backend(handle: &tauri::AppHandle) {
    let state = handle.state::<Backend>();
    let child = state.0.lock().ok().and_then(|mut slot| slot.take());
    if let Some(child) = child {
        #[cfg(unix)]
        {
            let pid = child.pid().to_string();
            let signal = |sig: &str| {
                std::process::Command::new("kill")
                    .args([sig, pid.as_str()])
                    .stdout(std::process::Stdio::null())
                    .stderr(std::process::Stdio::null())
                    .status()
                    .is_ok_and(|s| s.success())
            };
            if signal("-TERM") {
                for _ in 0..30 {
                    std::thread::sleep(std::time::Duration::from_millis(50));
                    if !signal("-0") {
                        return;
                    }
                }
            }
        }
        #[cfg(windows)]
        win_job::end();
        let _ = child.kill();
    }
}

fn renderer_choice(handle: &tauri::AppHandle, choice: window_state::Choice) {
    match choice {
        window_state::Choice::Restart => {
            kill_backend(handle);
            handle.restart();
        }
        window_state::Choice::Quit => handle.exit(0),
    }
}

fn stays_home(target: &tauri::Url, home: &str) -> bool {
    match target.scheme() {
        "data" | "about" => true,
        _ => target.origin().ascii_serialization() == home,
    }
}

fn fail(handle: &tauri::AppHandle, message: &str) {
    if let Some(splash) = handle.get_webview_window("splash") {
        let _ = splash.hide();
    }
    handle.dialog().message(message).title("FormMark").blocking_show();
    kill_backend(handle);
    handle.exit(1);
}

fn show_main_window(handle: &tauri::AppHandle) {
    if let Some(window) = handle.get_webview_window("main") {
        let _ = window.unminimize();
        let _ = window.show();
        let _ = window.set_focus();
    }
}

#[cfg(windows)]
fn portable_web_view_data() {
    let Ok(exe) = std::env::current_exe() else { return };
    let Some(dir) = exe.parent() else { return };
    if dir.join("portable").is_file() || dir.join("portable.txt").is_file() {
        std::env::set_var("WEBVIEW2_USER_DATA_FOLDER", dir.join("FormMarkData").join("WebView2"));
    }
}

fn user_data_dir_arg(args: &[String]) -> Option<String> {
    args.iter()
        .enumerate()
        .find_map(|(i, a)| {
            a.strip_prefix("--user-data-dir=")
                .map(str::to_string)
                .or_else(|| (a == "--user-data-dir").then(|| args.get(i + 1).cloned()).flatten())
        })
        .filter(|dir| !dir.is_empty())
}

#[cfg(target_os = "linux")]
fn data_folder() -> std::path::PathBuf {
    use std::path::PathBuf;
    let args: Vec<String> = std::env::args().collect();
    let var = |name: &str| std::env::var(name).ok().filter(|v| !v.is_empty());
    let home = || var("HOME").map(PathBuf::from).unwrap_or_default();
    let explicit = user_data_dir_arg(&args).or_else(|| var("FORMMARK_DATA_DIR"));
    let beside = std::env::current_exe().ok().and_then(|exe| exe.parent().map(PathBuf::from)).unwrap_or_default();
    let portable = args.iter().any(|a| a == "--portable")
        || var("FORMMARK_PORTABLE").as_deref() == Some("1")
        || ["portable", "portable.txt"].iter().any(|name| beside.join(name).is_file());
    let folder = if let Some(dir) = explicit {
        match dir.strip_prefix("~/") {
            Some(rest) => home().join(rest),
            None => PathBuf::from(dir),
        }
    } else if portable {
        beside.join("FormMarkData")
    } else {
        match var("XDG_DATA_HOME").map(PathBuf::from).filter(|p| p.is_absolute()) {
            Some(base) => base.join("FormMark"),
            None => home().join(".local").join("share").join("FormMark"),
        }
    };
    let absolute = if folder.is_absolute() { folder } else { std::env::current_dir().unwrap_or_default().join(folder) };
    std::fs::canonicalize(&absolute).unwrap_or(absolute)
}

fn single_instance() -> tauri::plugin::TauriPlugin<tauri::Wry> {
    let plugin = tauri_plugin_single_instance::Builder::<tauri::Wry>::new().callback(|app, args, cwd| {
        show_main_window(app);
        open_paths::remember(app, open_paths::from_args(&args, &cwd));
    });
    #[cfg(target_os = "linux")]
    let plugin = {
        let hash = data_folder().to_string_lossy().bytes().fold(0xcbf29ce484222325u64, |h, b| (h ^ u64::from(b)).wrapping_mul(0x100000001b3));
        plugin.dbus_id(format!("ai.nodemode.formmark.d{hash:016x}"))
    };
    plugin.build()
}

fn open_main(handle: &tauri::AppHandle, port: u16, key: Option<String>) {
    let url = format!("http://127.0.0.1:{port}");
    let place = window_state::load(handle);
    let (width, height) = if place.width > 0.0 {
        (place.width, place.height)
    } else {
        handle
            .primary_monitor()
            .ok()
            .flatten()
            .map(|monitor| {
                let logical = monitor.size().to_logical::<f64>(monitor.scale_factor());
                (logical.width * SCREEN_FRACTION, logical.height * SCREEN_FRACTION)
            })
            .unwrap_or(FALLBACK_SIZE)
    };
    let builder = WebviewWindowBuilder::new(handle, "main", WebviewUrl::External(url.parse().unwrap()))
        .title("FormMark")
        .visible(reveal::BUILD_VISIBLE)
        .background_color(reveal::BACKGROUND)
        .inner_size(width, height)
        .min_inner_size(MIN_SIZE.0, MIN_SIZE.1)
        .disable_drag_drop_handler()
        .initialization_script(match &key {
            Some(value) => format!("if (window.location.origin === {url:?}) {{ window.__FORMMARK_TOKEN = {value:?}; }}"),
            None => String::new(),
        })
        .on_navigation({
            let handle = handle.clone();
            let home = url.clone();
            move |target| match window_state::shell_choice(target) {
                Some(choice) => {
                    renderer_choice(&handle, choice);
                    false
                }
                None => stays_home(target, &home),
            }
        });
    let builder = if place.width > 0.0 { builder.position(place.x, place.y) } else { builder.center() };
    #[cfg(target_os = "macos")]
    let builder = builder.title_bar_style(tauri::TitleBarStyle::Overlay).hidden_title(true);
    let builder = builder.on_page_load(|window, payload| {
        ui_scale::apply(window.as_ref());
        if matches!(payload.event(), tauri::webview::PageLoadEvent::Finished) {
            traffic_lights::place(&window.as_ref().window());
        }
    });
    match builder.build() {
        Ok(window) => {
            reveal::conceal(&window);
            traffic_lights::place(&window.as_ref().window());
            window_state::restore(&window, &place);
        }
        Err(_) => fail(handle, "The FormMark window could not be opened. Please relaunch the app."),
    }
}

fn main() {
    reveal::mark_launch();
    #[cfg(target_os = "linux")]
    system_wayland::use_system_wayland();
    #[cfg(windows)]
    portable_web_view_data();
    let builder = tauri::Builder::default();
    #[cfg(target_os = "macos")]
    let builder = builder.on_web_content_process_terminate(window_state::on_renderer_stopped);
    let app = builder.plugin(single_instance()).manage(window_state::Memory::default()).manage(open_paths::Pending::default());
    #[cfg(target_os = "linux")]
    let app = app.manage(desktop_entry::DesktopEntry::default());
    let app = app
        .on_window_event(|window, event| {
            window_state::track(window, event);
            if window.label() == "main"
                && matches!(event, WindowEvent::Resized(_) | WindowEvent::Focused(_) | WindowEvent::ThemeChanged(_) | WindowEvent::ScaleFactorChanged { .. })
            {
                traffic_lights::place(window);
            }
        })
        .invoke_handler(tauri::generate_handler![traffic_lights::set_window_title, reveal::app_ready, desktop_entry_status, desktop_entry_set, ui_scale::ui_scale_get, ui_scale::ui_scale_set, open_paths::take_open_paths])
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_dialog::init())
        .manage(Backend(Mutex::new(None)))
        .setup(|app| {
            let handle = app.handle().clone();
            reveal::round_splash(&handle);
            #[cfg(target_os = "linux")]
            desktop_entry::sync(&handle, &DESKTOP);
            let launch_args: Vec<String> = std::env::args().collect();
            open_paths::remember(&handle, open_paths::from_args(&launch_args, ""));
            let engine = match (packaged::engine_folder(), packaged::dev_backend()) {
                (Some(program), _) => app.shell().command(program),
                (None, Some((python, script))) => app.shell().command(python).args([script]),
                (None, None) => {
                    fail(&handle, "The FormMark engine is missing. Reinstall the app.");
                    return Ok(());
                }
            };
            let mut engine = engine
                .env("FORMMARK_PORT", "0")
                .env("FORMMARK_DESKTOP", "1")
                .env("FORMMARK_WINDOW_KEY_STDOUT", "1")
                .env("FORMMARK_SHELL_PID", std::process::id().to_string());
            if let Some(dir) = user_data_dir_arg(&launch_args) {
                engine = engine.env("FORMMARK_DATA_DIR", dir);
            }
            if launch_args.iter().any(|a| a == "--portable") {
                engine = engine.env("FORMMARK_PORTABLE", "1");
            }
            let (mut rx, child) = match engine.spawn() {
                Ok(pair) => pair,
                Err(_) => {
                    fail(&handle, "The FormMark engine failed to start. Please relaunch the app.");
                    return Ok(());
                }
            };
            #[cfg(windows)]
            win_job::hold(child.pid());
            *app.state::<Backend>().0.lock().unwrap() = Some(child);

            let decided = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
            {
                let decided = decided.clone();
                let handle = handle.clone();
                std::thread::spawn(move || {
                    std::thread::sleep(std::time::Duration::from_secs(ENGINE_START_LIMIT));
                    if !decided.swap(true, std::sync::atomic::Ordering::SeqCst) {
                        fail(&handle, &format!("The FormMark engine gave no answer within {ENGINE_START_LIMIT} seconds. Close any other FormMark and start it again; if this happens each time, reinstall it."));
                    }
                });
            }
            tauri::async_runtime::spawn(async move {
                let pattern = regex::Regex::new(r"http://127\.0\.0\.1:(\d+)").unwrap();
                let key_pattern = regex::Regex::new(r"formmark-window-key: ([A-Za-z0-9_-]{32,})").unwrap();
                let refusal = regex::Regex::new(r"formmark-start-error: ([^\r\n]+)").unwrap();
                let mut port: Option<u16> = None;
                let mut key: Option<String> = None;
                let mut said: Option<String> = None;
                let mut exit: Option<i32> = None;
                while let Some(event) = rx.recv().await {
                    let text = match event {
                        CommandEvent::Stdout(bytes) | CommandEvent::Stderr(bytes) => String::from_utf8_lossy(&bytes).into_owned(),
                        CommandEvent::Terminated(end) => {
                            exit = end.code;
                            break;
                        }
                        _ => continue,
                    };
                    if key.is_none() {
                        key = key_pattern.captures(&text).map(|c| c[1].to_string());
                    }
                    if said.is_none() {
                        said = refusal.captures(&text).map(|c| c[1].trim().to_string());
                    }
                    if let Some(found) = pattern.captures(&text).and_then(|c| c[1].parse::<u16>().ok()) {
                        port = Some(found);
                        break;
                    }
                }
                if decided.swap(true, std::sync::atomic::Ordering::SeqCst) {
                    return;
                }
                match (port, said, exit) {
                    (Some(port), _, _) => open_main(&handle, port, key),
                    (None, Some(reason), _) => fail(&handle, &reason),
                    (None, None, Some(code)) => fail(&handle, &format!("The FormMark engine stopped before it was ready (exit code {code}). Start FormMark again; if this happens each time, reinstall it.")),
                    (None, None, None) => fail(&handle, "The FormMark engine stopped before it was ready. Start FormMark again; if this happens each time, reinstall it."),
                }
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building the FormMark app");

    app.run(|handle, event| {
        #[cfg(any(target_os = "macos", target_os = "ios"))]
        if let RunEvent::Opened { urls } = &event {
            let files: Vec<std::path::PathBuf> = urls.iter().filter_map(|u| u.to_file_path().ok()).collect();
            open_paths::remember(handle, open_paths::from_files(files));
        }
        if let RunEvent::Exit = event {
            window_state::flush(handle);
            kill_backend(handle);
        }
    });
}
