# Notices

FormMark
Copyright 2026 NodeAgentc, Inc.
https://github.com/nodemode-dev/formmark

This product is licensed under the Apache License 2.0 (see `LICENSE`).

## Third-party works

Every dependency, binary, font or asset gets a row here before it lands, with its licence and where it is used.

### Adapted from the Form family

FormMark was made from FormAnything's app template, which is FormCAD's skeleton with everything about drafting and modelling taken out. Every file it adapts comes from an Apache-2.0 family app.

| Work | Licence | Where |
| --- | --- | --- |
| FormCAD 0.31.0 (nodemode-dev/formCAD): the launcher, the setup scripts and their batch twins, the agents kit (`setup/agents.py`), the check workflow, the engine's entry, core layout and command registry, the root documents | Apache-2.0, Copyright 2026 NodeAgentc, Inc. | `formmark`, `formmark.bat`, `formmark_oc_install`, `build_app`, `setup/`, `.github/workflows/ci.yml`, `backend/`, the root `.md` files |
| FormVis (nodemode-dev/formvis): the design tokens, theme boot, shell, splash and window state | Apache-2.0, Copyright 2026 NodeAgentc, Inc. | `frontend/`, `src-tauri/` |
| The family's shared agent dock module, copied unchanged and listed file by file in its `MANIFEST.json` | Apache-2.0, Copyright 2026 NodeAgentc, Inc. | `frontend/src/dock/` |
| IcoLab 1.5.1 (NodeAgentc, Inc.'s own build): the icon guide templates (Apple app icon grid and squircle mask, Material and Google Play keylines, golden circles, thirds, diagonals), the bitmap tracer with its corner-pinned smoothing and median-cut colour split, and the curve fitter, ported to FormMark's window and engine with comments moved to HASHOUT logs. No icon geometry from IcoLab's bundled icon sets is included. | NodeAgentc, Inc.'s own code, used under this repository's Apache-2.0 licence | `frontend/src/ui/canvas/guides.ts`, `backend/app/doc/trace.py` |

FormMark was made from that template on 2026-12-13 with the template's own maker (`formapp.py new`, Form App Contract kit 1), whose `kit/` folder is Apache-2.0. Nothing outside `kit/` of the FormAnything repository, which is GPL-3.0-only, was copied.

### Drawn for FormMark

The official FormMark icon (the six files in `assets/app-icon/`, the generated sizes in `src-tauri/icons/`, and `frontend/public/formmark-mark.png` and `favicon.png` cut from the bare mark) is NodeAgentc, Inc.'s own artwork for this project, under the same licence as the rest of the repository. So are the 20 icons of the demo set in `assets/demo/FormMark-Demo-Icons.fmark`, drawn for FormMark as SVG and imported in it, and the Light and Bold O and I of `assets/demo/FormMark-Demo-Duo.fmark`, drawn in FormMark to show interpolation.

### Bundled icon sets

The icon library carries ten open icon sets, taken from IcoLab 1.5.1's data (the Iconify packages named below, normalized to inner SVG markup in `currentColor`) and stored unchanged in `backend/app/library/corpus/`. Each set stays under its own licence; FormMark does not modify the icons, and an icon placed in a project and edited there carries its set's licence. LobeHub's brand logos and IcoLab's Customized set are not included, because both are made of company brand marks.

| Set | Source | Licence | Notice |
| --- | --- | --- | --- |
| Lucide, 2,023 icons | `@iconify-json/lucide` (lucide-icons/lucide) | ISC | Copyright Lucide Contributors, with portions from Feather by Cole Bemis (MIT) |
| Tabler Icons, 6,378 | `@iconify-json/tabler` (tabler/tabler-icons) | MIT | Copyright Paweł Kuna |
| Phosphor, 9,198 | `@iconify-json/ph` (phosphor-icons/core) | MIT | Copyright Phosphor Icons |
| Bootstrap Icons, 2,090 | `@iconify-json/bi` (twbs/icons) | MIT | Copyright The Bootstrap Authors |
| Heroicons, 1,297 | `@iconify-json/heroicons` (tailwindlabs/heroicons) | MIT | Copyright Tailwind Labs, Inc. |
| Iconoir, 2,020 | `@iconify-json/iconoir` (iconoir-icons/iconoir) | MIT | Copyright Luca Burgio |
| Remix Icon, 3,244 | `@iconify-json/ri` (Remix-Design/RemixIcon) | Apache-2.0 | Copyright Remix Design; redistributed unmodified |
| Solar, 7,410 | `@iconify-json/solar` (480-Design/Solar-Icon-Set) | CC BY 4.0 | **Solar icons by 480 Design (CC BY 4.0).** The credit is shown in About, on every Solar icon in the library, and when a Solar icon is placed in a project |
| Boxicons, 2,423 | `@iconify-json/bx` (atisawd/boxicons) | MIT | Copyright Aniket Suvarna |
| Myna UI Icons, 2,888 | `@iconify-json/mynaui` (praveenjuge/mynaui-icons) | MIT | Copyright Praveen Juge |

The full text of each set's licence is at its licence link, which the library shows with every icon of the set. Holder names follow each project's own licence file as IcoLab's sourcing recorded it; the project's licence file is authoritative.

### Window (frontend)

| Work | Licence | Where |
| --- | --- | --- |
| @fontsource/inter 5.3.0, @fontsource/jetbrains-mono 5.3.0 | OFL-1.1 (fonts), MIT (package) | `frontend/package.json` |
| @tauri-apps/api 2.12.5 | Apache-2.0 OR MIT | `frontend/package.json` |
| harfbuzzjs 1.6.4 (HarfBuzz built to WebAssembly), for shaping text in the font preview, loaded only when the preview opens | MIT, Copyright the harfbuzzjs and HarfBuzz authors | `frontend/package.json` |
| bidi-js 1.1.0, the Unicode bidirectional algorithm for right-to-left and mixed text in the preview, with its dependency require-from-string 2.0.2 | MIT, Copyright Jason Johnston (bidi-js) and Vsevolod Strukchinsky (require-from-string) | `frontend/package.json` |
| @xterm/xterm 6.0.0, @xterm/addon-fit 0.11.0 | MIT, Copyright (c) 2017-2019 The xterm.js authors and others; the agent dock's terminal, loaded only when a tab opens | `frontend/package.json` |
| @tauri-apps/cli 2.12.5, typescript 7.0.2, vite 8.3.5 | Apache-2.0 OR MIT, Apache-2.0, MIT | build tools, not shipped |

### Engine (backend)

| Work | Licence | Where |
| --- | --- | --- |
| fastapi 0.141.1 (with starlette and pydantic) | MIT (fastapi, pydantic), BSD-3-Clause (starlette) | `backend/requirements.txt` |
| uvicorn 0.53.0 with its standard extra (uvloop, httptools, watchfiles, websockets, python-dotenv, PyYAML) | BSD-3-Clause (uvicorn, websockets, python-dotenv), MIT OR Apache-2.0 (uvloop), MIT (httptools, watchfiles, PyYAML) | `backend/requirements.txt` |
| pytest 9.2.0 and httpx 0.29.0 (with httpcore, iniconfig, pluggy, packaging), for the check workflow's tests only, never in a build | MIT (pytest, iniconfig, pluggy); BSD-3-Clause (httpx, httpcore); Apache-2.0 OR BSD-2-Clause (packaging) | `backend/requirements-dev.txt` |
| fontTools 4.61.1 with its woff and unicode extras (brotli 1.2.1, unicodedata2 18.0.0) | MIT (fontTools, brotli), Apache-2.0 (unicodedata2) | `backend/requirements.txt` |
| ufoLib2 0.19.1 (with attrs 26.1.0) | Apache-2.0 (ufoLib2), MIT (attrs) | `backend/requirements.txt` |
| glyphsLib 6.17.2 (with openstep-plist 0.5.2), including its GlyphData glyph names and categories | Apache-2.0 (glyphsLib), MIT (openstep-plist) | `backend/requirements.txt` |
| skia-pathops 0.9.2, Python bindings to Skia's path operations, with Skia built into its wheel | BSD-3-Clause (skia-pathops and Skia) | `backend/requirements.txt` |
| ufo2ft 3.11.0 with cffsubr 0.4.0 (which carries AFDKO's tx program), booleanOperations 0.10.0, pyclipper 1.4.0 and fontMath 0.11.0, compiling fonts | MIT (ufo2ft, booleanOperations, pyclipper, fontMath), Apache-2.0 (cffsubr and tx) | `backend/requirements.txt` |
| afdko 5.0.1 for otfautohint, with defcon, fontParts, fontPens, ufonormalizer, lxml and tqdm, used unedited | Apache-2.0 (afdko), MIT (defcon, fontParts), BSD-3-Clause (fontPens, ufonormalizer, lxml), MPL-2.0 and MIT (tqdm) | `backend/requirements.txt` |
| Pillow 13.0.0 for PNG, WebP, JPEG, ICO and ICNS exports | MIT-CMU | `backend/requirements.txt` |
| brotli 1.2.1 for WOFF2, through fontTools' woff extra | MIT | `backend/requirements.txt` |
| cryptography 51.0.1 (48.0.1 on Intel Macs, the last with a wheel there), AES-GCM for the provider keys file when no keychain answers, with cffi and pycparser | Apache-2.0 OR BSD-3-Clause (cryptography), MIT (cffi), BSD-3-Clause (pycparser) | `backend/requirements.txt` |
| keyring 25.7.0, the provider keys in the system keychain, with jaraco.classes, jaraco.context, jaraco.functools, more-itertools, and SecretStorage and jeepney on Linux | MIT (keyring, jaraco.*, more-itertools, jeepney), BSD-3-Clause (SecretStorage) | `backend/requirements.txt` |
| The Form family's shared key store, `form_secrets.py`, copied unchanged | Apache-2.0, Copyright 2026 NodeAgentc, Inc. | `backend/app/form_secrets.py` |

TrueType hinting uses ttfautohint 1.8.4 (with FreeType and HarfBuzz built in). It is offered under the FreeType License or the GNU GPL version 2; FormMark's builds are distributed under the FreeType License from `nodemode-dev/formai-binaries`, and it links gnulib code under the LGPL 2.1 or later. FormMark does not carry it in this repository or its installer: it downloads it only when a person asks for TrueType hinting, and checks every file against `backend/app/data/ttfautohint-licence.json` before using it. CFF hinting uses otfautohint from afdko, listed above.
| ptyprocess 0.7.0 | ISC; pure Python, the agent dock's pseudo-terminals on macOS and Linux | `backend/requirements.txt` (macOS and Linux only) |
| pywinpty 3.0.5 | MIT; the agent dock's pseudo-terminals on Windows | `backend/requirements.txt` (Windows only) |
| PyInstaller 6.22.3 | GPL-2.0-or-later with the bootloader exception | build tool only; the exception covers the bootloader inside the frozen engine |

### Android app

| Work | Licence | Where |
| --- | --- | --- |
| FormPDF's Android shell (nodemode-dev/formPDF): the Gradle layout, the activity, engine and file code, and the build and notice scripts, adapted | Apache-2.0, Copyright 2026 NodeAgentc, Inc. | `android/`, `setup/build_android`, `setup/android_wheels.py`, `setup/notices_android.py` |
| The Form family's shared Android files `SecretKey.kt`, `Termux.kt` and `EngineProvider.kt`, copied unchanged except the package line | Apache-2.0, Copyright 2026 NodeAgentc, Inc. | `android/app/src/main/java/ai/nodemode/formmark/` |
| Chaquopy 17.2.0 (Gradle plugin and runtime) with CPython 3.13 and the libraries it links (OpenSSL, SQLite, bzip2, xz, libffi) | MIT (Chaquopy), PSF-2.0 (CPython), Apache-2.0 (OpenSSL), public domain (SQLite), bzip2-1.0.6, 0BSD, MIT | `android/build.gradle.kts`, inside the APK |
| AndroidX AppCompat 1.7.1, Activity 1.10.1, WebKit 1.14.0 and the Kotlin standard library 2.2.21 | Apache-2.0 | `android/app/build.gradle.kts`, inside the APK |
| Gradle wrapper 8.14.3 | Apache-2.0 | `android/gradlew`, `android/gradle/wrapper/`, build tool only |
| libjpeg-turbo 1.5.3 (`chaquopy-libjpeg`), which Pillow loads, and libffi 3.3 (`chaquopy-libffi`), which cffi loads for cryptography, both as Chaquopy builds them, unpatched. This software is based in part on the work of the Independent JPEG Group | IJG, BSD-3-Clause and Zlib (libjpeg-turbo), MIT (libffi) | `backend/requirements_android.txt`, inside the APK |
| The Python packages the APK carries, listed with their licence texts in its `THIRD-PARTY-NOTICES.txt` by `setup/notices_android.py` | as listed there; none is GPL or AGPL | `backend/requirements_android.txt` |

The APK carries ttfautohint as its own program (`libttfautohint.so` in its native library folder), built for `aarch64-linux-android` by `nodemode-dev/formai-binaries` and checked against `backend/app/data/ttfautohint-licence.json` when the APK is built, because Android runs no program downloaded after install. It is started as a separate process and never linked into the app; its licences and written offer of source go into the APK's notices. A build made while formai-binaries publishes no Android release carries none.

### Desktop shell

| Work | Licence | Where |
| --- | --- | --- |
| tauri 2, tauri-plugin-shell, tauri-plugin-dialog, tauri-plugin-single-instance, regex, serde, serde_json | MIT OR Apache-2.0 | `src-tauri/Cargo.toml`, exact versions in `src-tauri/Cargo.lock` |
| tauri-build 2 | MIT OR Apache-2.0; build tool only, run by `src-tauri/build.rs` | `src-tauri/Cargo.toml` (`build-dependencies`), exact version in `src-tauri/Cargo.lock` |
| windows-sys 0.61.2 (Windows) | MIT OR Apache-2.0 | `src-tauri/Cargo.toml` |
| objc2, objc2-app-kit (macOS) | MIT OR Apache-2.0 OR Zlib | `src-tauri/Cargo.toml` |

## Licence vetting, 0.13.0

`THIRD-PARTY-NOTICES.txt` lists every package that ships, written by `setup/notices.py`, which CI runs with `--check` so the list cannot drift from the lock files and no GPL or AGPL package can enter what ships.

For 0.13.0 every dependency was read at its source, not only the ones named above:

- The window: 8 npm packages ship (OFL-1.1 fonts, MIT, and Apache-2.0 OR MIT); the rest of the lock file is build tooling that never ships.
- The engine: 53 installed Python distributions, read from their metadata. None is GPL or AGPL. `ufonormalizer` declares no licence field; it is BSD-3-Clause by its own LICENSE file. `tqdm` (MPL-2.0 and MIT) is used unedited.
- The desktop shell: 469 Rust crates, read with `cargo metadata`. None is GPL or AGPL and every crate declares a licence: MIT, Apache-2.0, BSD-3-Clause, Zlib, Unicode-3.0, Unlicense and their dual forms, and MPL-2.0 for 5 crates used unedited.
- ttfautohint is not part of FormMark or its build; it is downloaded only on request from formai-binaries, as described above.
