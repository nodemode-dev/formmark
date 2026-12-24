# Troubleshooting

Known problems and their fixes, from the CHANGELOG, the HASHOUT logs and the Android notes. `./formmark doctor` checks the toolchain, the installs and the ports first.

| Symptom | Cause | Fix |
| --- | --- | --- |
| The window cannot reach the engine | the engine is not running, or not on 8440 | `./formmark backend` in a terminal shows why; `./formmark doctor` checks the ports; `FORMMARK_PORT` moves the engine |
| Port 5440 or 5441 is busy | another FormMark or another program | stop it; the window's ports are fixed while developing |
| A TrueType build with hinting failed before v0.17.1 | no ttfautohint build was published | fixed in v0.17.1: FormMark downloads ttfautohint 1.8.4 from formai-binaries the first time and checks every file |
| TrueType hinting says it is not in this build (Android) | the APK was built with `FORMAI_ANDROID_ALLOW_MISSING_BINARIES=1` because formai-binaries had no Android ttfautohint | build again once formai-binaries publishes it |
| Variable TTFs have no TrueType hints | known issue of v0.19.0 | FormMark's hints go into static TTFs |
| Glyphs mixing contours or skins with variable components are decomposed in the VARC table | known issue of v0.19.0 | none yet |
| Cancel in Batch Export does not stop at once | it lands between build stages | wait for the current style to finish |
| BDF bitmaps lose thin strokes at small sizes | BDF is drawn without TrueType hinting (known issue of v0.18.0) | thicken the strokes or use larger sizes |
| A static build coloured every master like the first | fixed in v0.18.0 | update |
| A kerning exception set to 0 fell back to the group value | fixed in v0.18.0 | update |
| Menus were crowded under Edit | fixed in v0.17.2: commands moved to Font, File and Help | update |
| On Android: "FormMark could not start its engine", with `libjpeg_chaquopy.so` not found | releases before v0.23.2 left two libraries out of the app | update to v0.23.2 or newer |
| `setup/build_android` stops with "is not in the APK" | a package loads a native library that `backend/requirements_android.txt` does not list | add the `chaquopy-*` package that carries it, see [[Android]] |
| On Android: removing overlaps, path booleans, stroke outlining, CFF hinting or `.glyphs` import says it is not available | their compiled packages have no Android build | use the desktop app; Android font builds keep overlaps and skip CFF subroutinisation, with a note in the build result |
| On Android before v0.24.0: a saved project or an export is not in the Files app | it was written into the app's own folder, which no other app can see | update; Save As and every export now ask Android where to put the file, see [[Android]] |
| CI fails on `agents check` | the catalogue, a skill or the vendored dock changed without a sync | `./formmark agents sync`, then commit what it wrote |
| CI fails on the layer check | a `z-index` does not read a layer token | use the token from the styles |
| CI fails on the dash or pictograph scan | one slipped into tracked text | rewrite with a comma, colon or the interpunct |

## Reporting a problem

Include the FormMark version (the About dialog), the system, and what `./formmark doctor` prints.

## Related

[[Getting-Started]] · [[Android]] · [[Development-Workflow]]
