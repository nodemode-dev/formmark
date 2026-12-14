# Making a new app from FormMark

FormMark is written so that a new Form app is a copy of it with its names replaced. FormAnything does this for you when it starts a project; this page says what it does, so the result can be checked by hand.

## What gets replaced

Every name of the app is spelled one way everywhere, so each is a plain substitution:

| What | In FormMark | Example in a new app |
| --- | --- | --- |
| Registry name, launcher, catalogue id | `formmark` | `formdemo` |
| Display name | `FormMark` | `FormDemo` |
| Environment prefix | `FORMMARK_` | `FORMDEMO_` |
| Identifier | `ai.nodemode.formmark` | `ai.nodemode.formdemo` |
| Window, preview and engine ports | 5440, 5441, 8440 | the new app's three |
| Kind and summary | `starter` and its one sentence | the new app's |
| Licence | `Apache-2.0` | the SPDX id chosen with `--licence`, such as `MIT` |

File names carry the registry name too (`formmark`, `formmark.bat`, `formmark_oc_install`, `backend/formmark_engine.py`, `apps/formmark.json`, the two skill packs), and are renamed with it. The dock module in `frontend/src/dock/` and binary files are copied unchanged. Installed and built folders (`node_modules`, `venv`, `dist`, `target`, `src-tauri/engine`) are never copied.

## The licence

Apache-2.0 is the default, and then `LICENSE` is copied unchanged. With another licence on the registry's list (MIT, BSD-2-Clause, BSD-3-Clause, ISC, MPL-2.0, GPL-3.0-only, GPL-3.0-or-later), `formapp.py new --licence <id>` writes that licence's standard text into `LICENSE` and names it in every place this app states its licence: `license` in `frontend/package.json`, the root entry of `frontend/package-lock.json` and `src-tauri/Cargo.toml`, the licence in both files under `apps/`, the README's badge and licence section, `NOTICE.md`, `CONTRIBUTING.md`, the licence line of `CLAUDE.md` and the `license` of both skill packs. The files taken from this template, the dock module and the window's shell above all, stay under the Apache License 2.0 with their attribution to NodeAgentc, Inc. whatever the new app's licence, so the new app also gets the Apache text in `LICENSES/Apache-2.0.txt` and its `NOTICE.md` and README say which files stay under it.

Another SPDX id is not refused: it is marked for the owners' decision at review, and `LICENSE` is a placeholder (first line `LICENSE PLACEHOLDER`) that the author replaces with the licence's full text before checking or submitting. A copyleft licence (MPL-2.0 and the GPLs) means the app cannot share code with the family's Apache-2.0 apps, and the owners weigh it at review.

## After the copy

```sh
./<app>_oc_install          # the engine venv and the window's packages
./<app> agents sync         # the manifest, the command reference and the mirrors under the new names
./<app> doctor              # exits 0
./<app>                     # boots the engine and the window
./<app> agents check        # exits 0
python3 kit/tools/formapp.py validate <folder>   # from a FormAnything checkout: no MUST failure
```

The checker's clause 1.5 reports any file of the new app that still names `formmark`. Then replace the notes with the app's own work: a command in `backend/app/cmd/commands/`, its pane in the window, `./<app> agents sync`, and the `HASHOUT_LOG.md` entry that says why.

## What a new app writes for itself

- Its own `README.md` sections, `CHANGELOG.md`, the icons in `src-tauri/icons` (and its favicon in `frontend/public/`, named by a `<link rel="icon">` in `frontend/index.html` in place of the empty one the template carries so that no browser asks for a missing `/favicon.ico`) and the desktop menu category (`bundle.category` in `src-tauri/tauri.conf.json`, `Productivity` until changed).
- Its `NOTICE.md` rows for every dependency it adds, and the credit to the family apps it came from, which stays.
- `notes_for_owner` in `apps/<app>.json`, and for an unlisted licence the licence's full text in `LICENSE` in place of the placeholder (clause 8.1). A licence changed by hand after the copy is changed everywhere it is named (clauses 8.2 and 8.8).
