# Releasing FormMark

Nothing in this repository pushes, signs or publishes a release. The family's compiler, formcompiler, builds every release from the registry entry; an owner publishes it.

## The pieces

| Piece | Where | Who runs it |
| --- | --- | --- |
| Application release (macOS app and disk image, Windows installers, AppImage, deb, rpm, `SHA256SUMS.txt`) | formcompiler, from `apps/formmark.json` | formcompiler, after `ci.yml` passed on a `compile_vX.Y.Z` branch |
| `form-app.json` and `formmark-skills-vX.Y.Z.zip` | formcompiler, from this checkout at the release commit | formcompiler, beside the installers |
| Registry entry and portal row | `apps/formmark.json`, `apps/products-row.json` | copied by an owner into formcompiler and the portal on approval |

## A release, step by step

1. Bump the version by hand at every site in one commit: `src-tauri/tauri.conf.json`, `src-tauri/Cargo.toml`, `src-tauri/Cargo.lock` (the shell's own package), `frontend/package.json`, `frontend/package-lock.json` (both fields), `frontend/src/version.ts`, `backend/app/__init__.py`, and a new `## X.Y.Z` section at the top of `CHANGELOG.md`. A version is three numbers `x.yy.z`: the first and last one digit, the middle 0 to 99; after 0.9.9 comes 0.10.0.
2. Write the changelog section plainly: what changed for the person, then what changed for developers. formcompiler publishes it as the release notes.
3. Land it on `main` through a pull request; `ci.yml` must pass.
4. An owner starts the build. formcompiler creates `compile_vX.Y.Z` at that commit, checks that the version file names the version and that `ci.yml` passed, and runs on each runner, from the root of a fresh checkout:

   ```
   ./formmark install --lite
   ./formmark install-desktop
   ./formmark desktop build --config <file>
   ```

   (On Windows the same in Git Bash; `windows_shell: "cmd"` in the entry switches to `formmark.bat`.) These three run with no question asked and fail with a non-zero exit when they fail.
5. formcompiler signs the installers, makes a draft release tagged `vX.Y.Z` on this repository, and an owner publishes it.

## Secrets

This repository holds no signing key, certificate or release token, and its workflows must never be given one. `setup/freeze_backend` signs the frozen engine on macOS with `APPLE_SIGNING_IDENTITY` when formcompiler sets it, and ad hoc otherwise; that is the only signing step here.

## Before the first release

- The desktop bundle needs the app's icons in `src-tauri/icons`; there are none yet.
- The app installs and starts on macOS, Windows and Linux from the installers of the family's candidate build.
