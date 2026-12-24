# Android

FormMark for Android (new in v0.17.0) is the same window and engine as the desktop app in one APK, on Android 14 (API 34) or later, arm64 only. Chaquopy runs the Python engine in the app on `127.0.0.1`, and an Android WebView shows the window. The shell is FormPDF's Kotlin and Chaquopy shell (AGP 8.13.2, Kotlin 2.2.21, Chaquopy 17.2.0). It is experimental: formcompiler builds it as an experimental extra, and this repository records no check on a device.

## Layout

| Path | What lives there |
| --- | --- |
| `android/app/src/main/java/ai/nodemode/formmark/MainActivity.kt` | The WebView, the window key and `window.__FORM_PLATFORM__` at document start, fonts and SVGs opened or shared from other apps, the file chooser, saving a file (ACTION_CREATE_DOCUMENT) or a whole build folder (a folder picker, ACTION_OPEN_DOCUMENT_TREE), sharing, and the Termux calls |
| `android/app/src/main/java/ai/nodemode/formmark/Engine.kt` | Starts `backend/formmark_android.py` under Chaquopy and publishes the engine to `EngineProvider` |
| `android/app/src/main/java/ai/nodemode/formmark/Files.kt` | The app's folders, copying files and folders in and out, and which document each saved project belongs to |
| `android/app/src/main/java/ai/nodemode/formmark/SecretKey.kt`, `android/app/src/main/java/ai/nodemode/formmark/Termux.kt`, `android/app/src/main/java/ai/nodemode/formmark/EngineProvider.kt` | The family's shared files, unchanged except the package line |
| `android/app/src/main/AndroidManifest.xml` | VIEW and SEND for OTF, TTF, WOFF, WOFF2 and SVG, VIEW for `.fmark`, Termux's run-command permission; no storage permission |
| `backend/formmark_android.py`, `backend/requirements_android.txt` | The engine's Android entry and its packages |
| `setup/build_android`, `setup/android_wheels.py`, `setup/android_binaries.py`, `setup/notices_android.py`, `setup/android_check.py` | The build, pydantic-core for Android, ttfautohint from formai-binaries into jniLibs, the notices, the check of the APK's libraries |
| `frontend/src/io/device.ts` | The bridge to the shell: one call, one token, one answer |
| `frontend/src/ui/android.ts` | The window's side: saving and opening projects, `saveToDevice`, `saveFolderToDevice`, `shareFromDevice`, shared fonts and SVGs, the form factor |
| `frontend/src/ui/ready-files.ts`, `frontend/src/ui/param-places.ts` | The list of finished files with Save, Share and Save All; what each file or folder field of a command is on Android |
| `frontend/src/ui/termux.ts` | The dock's Termux tab |
| `android/README.md`, `android/HASHOUT_LOG.md` | The Android notes and decisions |

## How it is built

```sh
setup/build_android
```

It writes release-dist/formmark-VERSION-android-arm64.apk. It needs Java 17, the Android SDK (`ANDROID_SDK_ROOT`), Node 22, Python 3.13 as `python3.13` and Rust with the `aarch64-linux-android` target; it installs NDK 28.2.13676358 unless `NDK_HOME` names one. The steps: the window, pydantic-core for Android, ttfautohint from formai-binaries' `aarch64-linux-android` release, the engine, window and demo projects staged for Chaquopy, the notices, Gradle, then `setup/android_check.py`, which stops the build when a library in the APK needs one that neither the APK nor Android has. If formai-binaries has no Android ttfautohint yet the build stops and says so; `FORMAI_ANDROID_ALLOW_MISSING_BINARIES=1` builds without it. The APK is signed with the family's release key when `FORMAI_ANDROID_KEYSTORE`, `FORMAI_ANDROID_KEYSTORE_PASSWORD`, `FORMAI_ANDROID_KEY_ALIAS` and `FORMAI_ANDROID_KEY_PASSWORD` are set (`FORMPDF_ANDROID_*` as fallbacks), with the debug key otherwise.

For releases, formcompiler's experimental `android` extra runs `setup/build_android "$FORMCOMPILER_VERSION"` on ubuntu-24.04 and uploads the APK ([[Releasing]]). It is a heavy build: run it under the shared build lock on a shared machine.

## What works and what does not

| Area | On Android |
| --- | --- |
| Drawing, the library, font basics, kerning and features, variable fonts, builds and icon exports | The same engine and window |
| Removing overlaps, path booleans, stroke outlining (stroked SVGs and stroked library icons stay out), CFF hinting, `.glyphs` import | Not available: skia-pathops, cffsubr, afdko and openstep-plist have no Android build. Builds keep overlaps and skip CFF subroutinisation, with a note in the result |
| TrueType hinting | Works when the APK carries ttfautohint (v0.17.1) |
| The Assistant with a model provider | Works; keys protected by the Android Keystore |
| Claude Code, Codex, OpenCode, Grok Build | In Termux, from the dock's Termux tab |
| Ollama | By its address |
| Terminal tabs, the desktop agent programs | Not on Android |

None of these rows has a recorded device check in this repository.

## Saving

Android keeps the app's folder under `/data/` out of the Files app and every other app, so nothing counts as saved until it went through one of the system's sheets. FormMark asks for no storage permission: `MANAGE_EXTERNAL_STORAGE` ("All files access") is not declared and is not needed, and Google Play allows it only to file managers and the like. Since v0.24.0:

| What | How it leaves the app |
| --- | --- |
| Projects (Save, Save As, Save Packed Copy) | ACTION_CREATE_DOCUMENT, as one packed `.fmark` file ([[Projects]]). Save writes to the same file again; when it is gone, FormMark asks for a new place |
| Build Font, Build Icon Font, Export Icons, Batch Export, and UFO, VFJ, SFD, BDF, EOT and library exports from the File menu or the palette | A list of the files with Save (ACTION_CREATE_DOCUMENT), Share (the share sheet) and Save All (ACTION_OPEN_DOCUMENT_TREE, with subfolders) |
| Scripting, Save as File; action sets, Export | ACTION_CREATE_DOCUMENT |
| Opening: projects, fonts, sources, images, scripts, action sets | ACTION_OPEN_DOCUMENT, or ACTION_OPEN_DOCUMENT_TREE for a project folder, a `.ufo` or a folder of icons |

The engine works on a copy in the app: `Projects/` holds the working folder of each saved project, `Outbox/` files on their way out and `Inbox/` files that came in; the last two are emptied when the app starts. The bridge's calls are `save`, `saveFolder`, `share`, `pickSave`, `pickOpen`, `pickFolder`, `write`, `link`, `linked`, `fresh` and `outbox` in `MainActivity.kt`, and the window reaches them through `bridge`, `ask` and `answer` in `frontend/src/io/device.ts`. A new export needs nothing more: any command whose answer has `files` ends in the list.

## Settings and the live link

The engine keeps its port in `window-port.txt`, since the WebView keeps the window's settings per port, and holds a copy of them in `window-store.json` for the day the port is taken (`backend/app/services/window_store.py`). Keys are never in either. Android can freeze the app while the window's link to the engine is open, so the window asks the link for a sign of life when the person comes back and every 20 seconds, and makes a new one after 3 seconds of silence.

## The contract

1. Android-only behaviour lives in `frontend/src/io/device.ts`, `frontend/src/ui/android.ts`, `frontend/src/ui/ready-files.ts`, `frontend/src/ui/param-places.ts`, `frontend/src/ui/termux.ts` and the Kotlin shell. No path is shown, asked for or announced, and a save is announced only after the shell's answer.
2. Engine features without an Android build are guarded (`config.on_android()`, `config.not_on_android()`, `paths.available()`) and say so in plain words.
3. The shared files stay identical to the family's except the package line.
4. The version comes from `src-tauri/tauri.conf.json`.

## Related

[[Architecture]] · [[Agents-and-MCP]] · [[Releasing]] · [[Manual-Android]]
