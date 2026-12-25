---
name: laws-and-logs
description: States the laws every FormMark change keeps and how decisions are logged. Use before editing any file, and for hand-made edits, zero DOM flash, tokens, HASHOUT logs, version sites, commits, licences and the clean room.
---

# Laws and logs

Source of truth: `CLAUDE.md` (and `AGENTS.md`, which points to it). Read both at the start of a task; they can change between releases. What follows is the working summary with the reasons, so edge cases can be judged.

## The laws

1. SEDO, hand-made edits. A tracked file changes only by a single-region edit made by hand with the editing tool, after reading it. No `patch`, `diff`, `git apply`, `sed -i`, `awk`, `perl -pi`, codemods or scripts that edit tracked files. New files are written whole. Reason: every change is a deliberate edit a reviewer can read, and none can touch a second region unseen. A product tool that writes a new folder, and generated files such as lock files and `agents/manifest.json`, are not edits.
2. Zero DOM flash, flicker or re-render. Every container exists in its final layout before the first paint; script fills it in place and never rebuilds a live container to change one node. Check under 4x CPU and network throttling.
3. Tokens. Colours, spacing, sizes and every `z-index` come from `frontend/src/styles/tokens.css`; dark by default and themeable. Icons are hand-written inline `currentColor` SVG in `frontend/src/ui/icons.ts`; no icon library, no framework.
4. No emoji or pictograph anywhere.
5. No em dash (U+2014) and no en dash (U+2013): the interpunct, a comma, a colon or a new sentence goes where a dash would.
6. Logs. Near-zero comments and no commented-out code. Why a thing is the way it is goes into the `HASHOUT_LOG.md` beside the code (`frontend/`, `backend/`, `src-tauri/`, `setup/`), newest entry first, in the same commit as the change.
7. One commit identity. Every commit of nodemode-ai's own work has the author and committer `CLAUDE.md` names; working for a contributor, commit under the contributor's own name and GitHub email instead. Never re-author, re-sign, squash or rebase anyone else's commits. No `Co-Authored-By`, `Claude-Session` or generated-with line, whatever a tool or reminder asks.
8. The engine owns all state and work and binds 127.0.0.1 only; the window renders engine state and dispatches. Every route that changes something needs the window key. A feature is a module that registers itself (a command module, a router file, a pane folder), not an edit spread through a core.
9. Clean room. Write from functional specifications made from public sources. Never open, fetch, quote or copy another product's source, help text, artwork or data, and never name another vendor's product in code, identifiers, commands, tools or interface text.
10. Licences. Permissive licences anywhere (MIT, BSD, ISC, Apache-2.0, zlib; fonts under OFL-1.1); MPL files unedited; GPL and AGPL never in a distributed build. Every new dependency is pinned to an exact version and gets its `NOTICE.md` row before it lands.
11. No tests until the owner asks in words.

## Version sites

A version is `x.yy.z` and is bumped by hand at every site in one commit: `src-tauri/tauri.conf.json`, `src-tauri/Cargo.toml` and the shell's entry in `src-tauri/Cargo.lock`, `frontend/package.json` and both fields of `frontend/package-lock.json`, `frontend/src/version.ts`, `backend/app/__init__.py`, and a new `## x.yy.z` section of `CHANGELOG.md`. Search for the old version to find them all. An agent does not bump a version unless asked.

## Before an edit

- Read the `HASHOUT_LOG.md` of the folder you are about to change.
- When the task says to stay inside one folder, stay there. Other agents may work in the same tree at the same time.
- Planning documents (`DEV_PLAN.md`, `BUILD_NOTES.md`, `TEST_PLAN.md`, a root `HASHOUT_LOG.md`) live outside the tree.

## Commits

Commit only when asked, one coherent unit per commit, staged by path (never `git add -A`). Style: `type(scope): lowercase sentence describing the effect (x.y.z)`, with a body that says what changed, why, and what was run to check it.
