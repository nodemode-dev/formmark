# HASHOUT_LOG · Android app (android/)

Living record of decisions and removed context for the Android app, newest first. Read before editing.

## The app starts, and a build that would not is stopped · 0.23.2 (../backend/requirements_android.txt, ../setup/android_check.py, ../setup/build_android, ../setup/notices_android.py)

Issue #32: "libjpeg_chaquopy.so needed by _imaging.so is missing". No released FormMark for Android could start. The packages are installed with `--no-deps`, and Chaquopy ships the native libraries a wheel needs as wheels of their own, named in that wheel's requirements, which `--no-deps` does not read. Pillow needs `chaquopy-libjpeg`; cffi, which cryptography imports, needs `chaquopy-libffi`, and that was the next failure behind the reported one. Both are in the list now.

- Pillow's `_imagingft` also names libfreetype. FormMark draws no text through Pillow, so nothing loads that module, and FreeType stays out: the one Chaquopy publishes is 2.9.1 from 2018.
- `--no-deps` stays, because ufo2ft names cffsubr and booleanOperations, which cannot install there. `setup/android_check.py` makes up for it: after Gradle it reads, from the ELF files in the APK, which libraries each one asks for, and the build stops when neither the APK nor Android has one. Run on the published 0.22.1 APK it names both missing libraries.
- libffi's wheel carries `LICENSE-BUILDTOOLS`, the GPL text for the scripts libffi is built with. None of those scripts ship, so the notices leave that file out, and `notices_android.py` names the licences of the two wheels, whose metadata has none.

## FormMark for Android, FormPDF's frame · 0.17.0 (everything under android/, ../setup/build_android, ../setup/android_wheels.py, ../setup/android_binaries.py, ../setup/notices_android.py)

The suite's contracts C5 and C9. FormPDF's shell as the family carries it (AGP 8.13.2, Kotlin 2.2.21, Chaquopy 17.2.0, Gradle 8.14.3, Python 3.13, Java 17, minSdk 34, targetSdk and compileSdk 35, arm64-v8a only), with FormMark's names, launcher icons cut from `assets/app-icon/formmark_icon_dark.png`, and its own file types: OTF, TTF, WOFF, WOFF2 (opened as a new project through `project.open`) and SVG (read by the shell, at most 2 MB, and imported into the open icon set). Only `content:` addresses are taken, copied into `FormMark/Inbox` with a size cap; a `file:` address is refused.

Chaquopy installs `backend/requirements_android.txt` with `--no-deps`, because ufo2ft names cffsubr and booleanOperations as requirements and neither can install for Android; the list is the complete set the engine imports there. `extractPackages` unpacks `app`, `formmark_dist` (the built window) and `formmark_demo` (the demo projects), since the engine reads them as files.

ttfautohint is the one program the app runs. Android does not let an app targeting API 29 or newer run a program from storage it can write, so it ships as `jniLibs/arm64-v8a/libttfautohint.so` with `extractNativeLibs="true"` and `useLegacyPackaging = true`, fetched when the APK is built by `setup/android_binaries.py` from the address and checked against the record FormMark already ships for the desktop download; the engine finds it through `FORMMARK_TTFAUTOHINT`. formai-binaries' `ttfautohint-1.8.4` release is not published yet, so the build stops unless `FORMAI_ANDROID_ALLOW_MISSING_BINARIES=1`.

Keys: `SecretKey.kt` is the family's file, unchanged but for the package line. `Engine` loads the data key (`FormSecretKey.load(context, "formmark-secrets")`) before Python starts, passes it to `formmark_android.start`, and zeroes it; a `SecretKeyError` stops the start and its message is shown as it is, never retried with a new key. `Termux.kt` and `EngineProvider.kt` are the family's files too: no permission of our own in the manifest (debug-signed Form apps install side by side), `EngineProvider.clear()` when the engine stops, fails to start or exits (the watch thread), and `Termux.probe` calls back on the main thread.

Saving: Android keeps the app's files private, so the window can hand the shell a file (`save`, the system's Create document sheet), a whole build folder (`saveFolder`, the system's folder picker, every file copied into it) or a file to share (`share`, through the FileProvider on the app's files folder). Each bridge call checks that the page is the engine's own and that the path is inside the app's files folder.
