# Releasing

Nothing in this repository pushes, signs or publishes a release. formcompiler (nodemode-dev/formcompiler) builds every release from FormMark's registry entry, and an owner publishes it. The repository's own notes are in `docs/RELEASE.md`.

## The release flow

1. **The work** lands on main through pull requests that the owner's `fpush` (or `formpr`) signs, opens and merges with a merge commit, never squashed.
2. **The release commit** is the last on the branch: `chore(release): version x.y.z (x.y.z)`. It bumps every version site by hand and writes the `CHANGELOG.md` section, newest first, dated in US Eastern time, written for the person first and then for developers (formcompiler publishes it as the release notes).
3. **The build.** After the pull request has merged, the owner runs `formai-build`, which alone creates `compile_vX.Y.Z` at main's head and starts formcompiler's release from apps/formmark.json in formcompiler. formcompiler checks that the version file names the version and that `ci.yml` passed on that commit, and runs from a fresh checkout on each runner:

   ```sh
   ./formmark install --lite
   ./formmark install-desktop
   ./formmark desktop build --config <file>
   ```

   On Windows the same in Git Bash (`windows_shell: "cmd"` in the entry switches to `formmark.bat`). formcompiler's watch also runs every hour.
4. **The Android extra.** formcompiler's experimental `android` extra runs `setup/build_android "$FORMCOMPILER_VERSION"` on ubuntu-24.04 with Node 22, Python 3.13, Java 17 and Rust for `aarch64-linux-android`, and uploads the APK. When it fails, the desktop release still goes out ([[Android]]).
5. **Publish.** formcompiler signs the installers and drafts the release; an owner reviews and publishes it, then `fship` does the rest. `docs/RELEASE.md` says the draft is tagged `vX.Y.Z` on this repository, while the other Form apps' drafts sit on formcompiler's release page; which one holds for FormMark today was not checked here.

## Version sites

The v0.19.0 release commit (`git show --stat 8562695`) changed these, and every release changes the same set:

| File | What changes |
| --- | --- |
| `src-tauri/tauri.conf.json` | `version` (the version file formcompiler and the Android build read) |
| `src-tauri/Cargo.toml`, `src-tauri/Cargo.lock` | the shell's own package |
| `frontend/package.json`, `frontend/package-lock.json` | `version` (both fields in the lock) |
| `frontend/src/version.ts` | the window's version |
| `backend/app/__init__.py` | the engine's version |
| `README.md` | the badges |
| `CHANGELOG.md` | the release's section |

A version is three numbers with dots, `x.yy.z`: the first and last one digit, the middle 0 to 99; after v0.9.9 comes v0.10.0. Tags read `v*.*.*`.

## Secrets

This repository holds no signing key, certificate or release token, and its workflows are never given one. `setup/freeze_backend` signs the frozen engine on macOS with `APPLE_SIGNING_IDENTITY` when formcompiler sets it, and ad hoc otherwise. The Android release key (`FORMAI_ANDROID_*`) lives in formcompiler.

## What else formcompiler ships

form-app.json and `formmark-skills-vX.Y.Z.zip` are built from this checkout at the release commit and published beside the installers. apps/products-row.json is the portal row an owner copies on approval.

## Related

[[Development-Workflow]] · [[Android]] · `.docs/BRANCHING.md`
