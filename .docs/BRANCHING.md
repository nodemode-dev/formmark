# Branching and release model

- **main** is always releasable. It accepts changes only through a pull request that merges when `ci.yml` passes. No force push to `main`.
- **Work branches** are named by intent and carry the version they are for: `feat/<topic>-x.y.z`, `fix/<topic>-x.y.z`, `docs/<topic>`, `chore/<topic>`. The names `main`, `compile_v*` and `gh-pages` are never a work branch.
- **Commits** are one coherent change each, in the form `type(scope): lowercase sentence describing the effect (x.y.z)`. The identity on every commit of the owner's own work is `nodemode-ai <mackin@nodemode.ai>`; a contributor commits under their own name and email, and their commits are never rewritten ([CONTRIBUTING.md](../CONTRIBUTING.md)). No commit or pull request carries a `Co-Authored-By`, `Claude-Session` or "Generated with" line. A pull request carries at least 26 commits when it is one of the planned phases.
- **Merging** is by merge commit, through the owner's `fpush` and `formpr`. Never squash and never rebase-merge.
- **Signing and pushing** belong to the owner. An agent never signs, pushes or opens the pull request; it hands back the repository as a zip with `.git`, on its work branch.
- **Versions** are `x.y.z` with dots and are bumped together in one commit, the last on the branch, `chore(release): version x.y.z (x.y.z)`, at every site `CLAUDE.md` lists. That commit also writes the `CHANGELOG.md` section and the README's status badge.
- **Releases.** Nothing is built in this repository. After the pull request has merged, the owner runs `formai-build`, which alone makes `compile_vx.y.z` and starts formcompiler's release workflow from `apps/formmark.json`; the owner publishes the draft, then `fship` does the rest.
- **Generated files.** `agents/manifest.json`, the driving pack's command reference, `.claude/skills` and `.agents/skills` are written by `./formmark agents sync` and committed with the change that caused them. `./formmark agents check`, run by `ci.yml`, fails on drift.
- **Times.** Every time written in a commit, a pull request or a note is US Eastern, labelled EST or EDT, never UTC.
- **Tags** read `v` and three dot-separated numbers (`v*.*.*`, for example `v0.19.0`), never underscores or hyphens inside the version.
- **The wiki** is the folder `.docs/wiki/`. Edit its pages there, in a pull request like any other change. `.github/workflows/wiki.yml` publishes the folder to the GitHub wiki on a push to `main` that touches it; the GitHub wiki needs one page created by hand before the first publish.
