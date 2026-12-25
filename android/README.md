# FormMark for Android

The same window and the same engine as the desktop app, in an Android app: Chaquopy runs FormMark's Python engine inside the app on 127.0.0.1, and an Android WebView shows the window. It installs on Android 14 (API 34) and newer, arm64.

## Build

From the repository root:

```
export ANDROID_SDK_ROOT=/path/to/android-sdk
setup/build_android            # release-dist/formmark-<version>-android-arm64.apk
```

It needs Java 17, the Android SDK, Node 22, Python 3.13 as `python3.13` and Rust with the `aarch64-linux-android` target; the NDK (28.2.13676358) is installed by the script unless `NDK_HOME` names one. The steps: the window (`npm run build`), pydantic-core built for Android (`setup/android_wheels.py`), ttfautohint from formai-binaries' `aarch64-linux-android` release into `jniLibs` (`setup/android_binaries.py`), the engine, the window and the demo projects staged for Chaquopy, the notices (`setup/notices_android.py`), Gradle, then a check that every library in the APK has the libraries it needs (`setup/android_check.py`).

Packages: `backend/requirements_android.txt` is installed with `--no-deps`, so it lists everything, including the `chaquopy-*` packages with the native libraries another package loads (libjpeg for Pillow, libffi for cffi). When one is missing the build stops and names it. `python3 setup/android_check.py FILE.apk` checks any APK.

ttfautohint: while formai-binaries publishes no Android release of `ttfautohint-<release>`, the build stops with "formai-binaries has no aarch64-linux-android release of ttfautohint yet; publish it first". `FORMAI_ANDROID_ALLOW_MISSING_BINARIES=1` builds without it, and TrueType hinting then says it is not in this build.

Signing: the family's release key when `FORMAI_ANDROID_KEYSTORE` (a path), `FORMAI_ANDROID_KEYSTORE_PASSWORD`, `FORMAI_ANDROID_KEY_ALIAS` and `FORMAI_ANDROID_KEY_PASSWORD` are set (`FORMPDF_ANDROID_*` are read as fallbacks), Android's debug key otherwise.

## What is in it

| File | What it does |
| --- | --- |
| `app/src/main/java/ai/nodemode/formmark/MainActivity.kt` | The WebView on the engine's address, the window key and `window.__FORM_PLATFORM__` injected at document start, fonts and SVGs opened or shared from other apps (`content:` only, copied with a size cap), Android's save, open and folder sheets, sharing, and the Termux bridge's calls |
| `Engine.kt` | Unwraps the key store's data key, starts `backend/formmark_android.py` under Chaquopy, publishes the engine to `EngineProvider`, watches it and clears the provider when it stops |
| `Files.kt` | The app's folders, copying files and folders in and out, and which document each saved project belongs to |
| `FormmarkApp.kt` | Holds the engine; empties the inbox and the outbox when the app starts |
| `SecretKey.kt`, `Termux.kt`, `EngineProvider.kt` | The Form family's shared files, copied unchanged except the package line |
| `AndroidManifest.xml` | VIEW and SEND for OTF, TTF, WOFF, WOFF2 and SVG, Termux's run-command permission, the engine provider with no permission of its own |

## Files and permissions

The app's folder under `/data/` is closed to the Files app, so every save goes through one of Android's sheets: a file through the save sheet, a set of files through the folder picker. No storage permission is declared, and All files access (`MANAGE_EXTERNAL_STORAGE`) is not needed. A project is saved as one packed `.fmark` file, which FormMark on a computer opens too. The full list is in the wiki's Android page.

## What Android does not have

FormMark's engine uses compiled packages that are not built for Android: removing overlaps, the path booleans, turning strokes into outlines (so stroked SVGs and stroked library icons stay out), CFF hinting and `.glyphs` import say so in the app, and font builds keep overlaps and skip CFF subroutinisation, with a note in the build's result. Terminal tabs and the desktop agent programs are not on Android; the dock has the Assistant, the agents Termux reports, and Ollama by its address.
