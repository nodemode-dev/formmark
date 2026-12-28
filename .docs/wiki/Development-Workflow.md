# Development Workflow

How changes are made to FormMark. The branch model is in `.docs/BRANCHING.md`; the laws are in `CLAUDE.md` and `AGENTS.md`.

## Conventions

| Rule | What it means |
| --- | --- |
| HASHOUT logs | Source files carry almost no comments. The reason behind a non-obvious decision goes in the HASHOUT log of the area it touches (`backend/HASHOUT_LOG.md`, `frontend/HASHOUT_LOG.md`, `setup/HASHOUT_LOG.md`, `android/HASHOUT_LOG.md`), anchored by file and symbol. Read the log before you edit. |
| Surgical edits | Change existing files one region at a time, by hand. No scripted rewrites, codemods or patch files. |
| One owner of state | The engine changes the project only through a command; the window never edits the project itself ([[Architecture]]). |
| Layers | Every `z-index` reads a layer token; `setup/check_layers.py` checks it. |
| No emoji, no em dash | Anywhere in tracked text; CI scans for both. |
| Versions with dots | `x.y.z` in version files, `vX.Y.Z` in prose and tags. |
| Commits | One coherent change each, `type(scope): sentence (x.y.z)`, no attribution lines. nodemode-ai's own work is authored as `nodemode-ai <mackin@nodemode.ai>`; a contributor, and any chat or agent working for one, commits under the contributor's own name and GitHub email, and nobody else's commits are re-authored, re-signed, squashed or rebased. |
| Times | US Eastern, never UTC. |
| Generated agent files | After a change to the command catalogue or a skill, run `./formmark agents sync` and commit what it writes. |

## What CI runs

`.github/workflows/ci.yml` runs on pull requests and on pushes to main and `compile_v*`:

| Job | What it checks |
| --- | --- |
| frontend | `npm ci`, `npm run typecheck`, `npm run build` |
| backend | install, compile every module, `formmark_engine.py --selfcheck`, the window authority and MCP tests in `backend/tests`, then boot the engine and probe it |
| scripts | `setup/check_layers.py`, `setup/notices.py --check` (notices match the lock files, nothing GPL ships), shell syntax and executable bits, no long dash in tracked Markdown and no pictograph in tracked text |
| agents | `./formmark agents check`: the catalogue, the manifest, the references and the skill mirrors |

`.github/workflows/wiki.yml` publishes `.docs/wiki` to the GitHub wiki after a push to main that changes it. Nothing in CI builds the desktop app or the Android APK; formcompiler does ([[Releasing]]).

## A quick local pass

```sh
./formmark doctor
cd frontend && npm run typecheck && npm run build
./formmark agents check
```

## Pull requests

Work branches are named by intent and carry the version they are for (`feat/<topic>-x.y.z`, `fix/<topic>-x.y.z`, `docs/<topic>`, `chore/<topic>`). The owner's `fpush` and `formpr` sign the commits, open the pull request and merge it with a merge commit when CI passes. Never squash, never rebase-merge. Details: `.docs/BRANCHING.md`.

## Related

[[Architecture]] · [[Releasing]] · [[Troubleshooting]]
