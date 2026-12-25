---
name: android-providers-menus
description: Covers FormMark for Android (the Kotlin and Chaquopy shell, setup/build_android, ttfautohint for arm64, what the engine cannot do there, the form factors, the Termux bridge and engine provider), the language model providers, their keys and the Assistant, the agent dock's programs, and the titlebar and menus on each system. Use before changing any of them.
---

# Android, providers and menus

Read `laws-and-logs` first. The reasons for everything here are in the HASHOUT logs of `android/`, `backend/`, `frontend/`, `setup/` and `src-tauri/`, entries marked 0.17.0.

## Android

- `android/` is FormPDF's shell with FormMark's names: `applicationId` `ai.nodemode.formmark`, minSdk 34, targetSdk 35, arm64-v8a. `Engine.kt` unwraps the key store's data key and starts `backend/formmark_android.py` with Chaquopy; `MainActivity.kt` shows the engine's page in a WebView and injects `window.__FORMMARK_TOKEN` and `window.__FORM_PLATFORM__` at document start for the engine's origin only.
- `SecretKey.kt`, `EngineProvider.kt` and `Termux.kt` are the family's shared files. Copy a new version unchanged except the package line; never edit them here. A `SecretKeyError` stops the engine's start and its message is shown as it is. Call `EngineProvider.clear()` whenever the engine stops, fails to start or ends.
- Build with `setup/build_android [VERSION]`: the window, `setup/android_wheels.py` (pydantic-core for `aarch64-linux-android`), `setup/android_binaries.py` (ttfautohint from formai-binaries, checked against `backend/app/data/ttfautohint-licence.json`), the staged engine, window and demos, the notices, Gradle. Output: `release-dist/formmark-[version]-android-arm64.apk`. The record names `ttfautohint-1.8.4`, published for all five triples; if a record names a release with no Android archive, the build stops unless `FORMAI_ANDROID_ALLOW_MISSING_BINARIES=1`.
- `backend/requirements_android.txt` is installed with `--no-deps` and must list every package the engine imports there, and the `chaquopy-*` packages with the native libraries those load (`chaquopy-libjpeg` for Pillow, `chaquopy-libffi` for cffi). The build ends with `setup/android_check.py`, which reads every library in the APK and stops when one it needs is missing: add the package, or, when FormMark never loads that module, a line with the reason in `UNUSED`. Chaquopy's Pillow has no WebP; `raster.save_webp` uses Android's encoder. A program Android must run ships as `jniLibs/arm64-v8a/lib[name].so` and is started from `nativeLibraryDir`; nothing downloaded at run time can be executed.
- skia-pathops, pyclipper, cffsubr, afdko, openstep-plist and unicodedata2 are not on Android. Code that needs one checks first (`paths.available()`, `hinting._has_afdko()`) and says so through `config.not_on_android(what, instead)`; never let an import of one of them run at module load.
- The window: `data-platform="android"` and `data-form` (desktop, tablet, phone) are set by the boot script in `index.html`; style them only in `frontend/src/styles/android.css`. The full menu row shows on every form factor and scrolls sideways when narrow (no More menu on Android). The dock shows the Assistant and Termux agents only.
- Files from other apps arrive in the data folder's `Inbox` (`content:` only, with a size cap) and open through `window.formmarkOpenFiles`.
- Files leave through Android's sheets and in no other way. No storage permission is declared: never add `MANAGE_EXTERNAL_STORAGE` or READ and WRITE_EXTERNAL_STORAGE. A project is saved as one packed `.fmark` document (`project.pack`, then the bridge's `write` and `link`), and the engine keeps a working folder for it under `Projects/`. Reach the bridge only through `bridge`, `ask` and `answer` in `frontend/src/io/device.ts`.
- A new export: answer `files` (and `folder`), and the window offers Save, Share and Save All by itself. A new command parameter that names a file or folder needs a line in `frontend/src/ui/param-places.ts`. Never show, ask for or announce a path on Android (`setPath`, `pathOf`, `placeText`), and claim a save only after the shell's answer.
- The engine keeps its port (`window-port.txt`) and a copy of the window's settings (`backend/app/services/window_store.py`), because the WebView keeps settings per port. Anything new kept in localStorage comes along; a name with token, secret, password or key in it does not.
- Android's keyboard is a resize of the height. Close a popup on a change of width only (`whenNarrowed` in `frontend/src/ui/typing.ts`). A hit distance on the canvas goes through `Editor.reach(mouse, finger)`.

## Providers and the Assistant

- Stored under `providers` and `assistant` in the engine's `settings.json`, read and written only by `backend/app/routers/assistant.py` behind the window key. No engine command exposes them, so agents cannot read keys or change providers.
- Presets come from `backend/app/services/providers.py` `PRESETS`; OpenCode is `https://opencode.ai/inference/openai/v1` (a stored `https://opencode.ai/zen/v1` still works), with the endpoint chosen per model by `wire()`.
- Keys live in the family's shared key store, `backend/app/form_secrets.py`, copied unchanged: the system keychain first, an AES-GCM sealed file only where none answers, its key never beside it, and on Android a Keystore-wrapped data key. Never edit the copy. Never log a key, never put one in a project, a URL or a child's environment.
- The Assistant (`frontend/src/ui/assistant.ts`) gives the model three tools: `list_commands`, `run_command` (an engine command, run in the engine) and `run_window_command` (a window command, run in the window). Commands that write files or open, close or replace the project are not offered (`assistant.offered`).

## The agent dock

- The shared dock module in `frontend/src/dock/` and the shared finder `backend/app/services/agent_lookup.py` are hash-checked by `./formmark agents check`; never edit them. Add a program in `backend/app/services/agent_extra.py`, which registers it at run time for the engine, `setup/agents.py` and `setup/agent_launch.py`.
- Labels: Claude Code, Codex, OpenCode, Grok Build, Cursor, Antigravity, Ollama. Grok Bot never appears.

## Titlebar and menus

- One command list: window commands in `frontend/src/ui/commands.ts` and engine commands from the catalogue, both placed in menus by `MENUS` in `frontend/src/ui/menubar.ts`. The in-window menu bar, the macOS menu bar (`native-menu.ts`), shortcuts, Search Commands and the Assistant all read it.
- Linux and Windows: the main window is undecorated and the top bar is the titlebar (`frontend/src/ui/titlebar.ts`, `src-tauri/src/titlebar.rs`). Linux has "Use the desktop's titlebar" in Preferences, General, read by the shell before it builds the window.
- macOS: menus only in the global menu bar, never in the window, even when building it fails. The boot script sets `has-native-menus` before the first paint.
