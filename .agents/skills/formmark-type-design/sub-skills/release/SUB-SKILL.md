---
name: release
description: The check before building a font in FormMark, choosing formats and hinting, asking the person before files are written, and verifying the built files. Use when asked to build, export, release or install a font.
---

# Release

## Before the build

1. `cmd_build_validate`: it marks what blocks a build (missing .notdef, a glyph name a font cannot hold, an outline that will not compile) and what only warns. Fix the blockers, each as its own command so the person can undo it; report the warnings.
2. Font info: family name, style names, version, designer and licence through `cmd_font_get_info` and `cmd_font_set_info`. A release with an empty licence field is not finished.
3. For a family, `cmd_interp_check` must be clean before a variable build.
4. Proof once more on `formmark://proof.html`.

## Choosing what to build

| Need | Formats |
| --- | --- |
| Desktop install | `otf` (or `ttf` for Windows-first use) |
| Web | `woff2` |
| One file for a whole family | `variable` |
| Screens at small sizes on Windows | `ttf` with hinting |

`cmd_build_font` takes `formats` as a comma list and `hint: true` to hint static fonts. Builds write files, so the person is asked first with every argument shown: say what you will build and where before the call.

## After the build

`cmd_build_verify` on the files the build wrote: each must round trip through its tables. Report the paths and what each is for. Install a test copy only when the person asks; `cmd_build_install` asks them first too, and `cmd_build_uninstall` takes it back.
