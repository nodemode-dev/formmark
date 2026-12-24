---
name: formmark-driving
description: "Use when asked to work in FormMark through its MCP server (./formmark mcp, or the engine's /mcp route from a dock tab): make, open, import and save icon sets and fonts, add, outline, rename and delete glyphs, remove overlap, combine, flip, rotate, offset, stroke or cut paths, round corners, build accented glyphs from components and anchors, import, trace and check icons, make live stroke and colour icons, find library icons, set font info, undo and redo, and run any command of the catalogue by name. Use when asked to draw or add an icon or glyph in FormMark, import an SVG path, open or save a .fmark project, import a UFO, .glyphs or font file, run a FormMark command, register the formmark MCP server with an agent program, or work from a tab of FormMark's agent dock. Covers the first call (formmark_status), the six fixed tools and the cmd_ tool made for each command, the person's approval of changes, results and refusals. Not for changing FormMark's source code, installing or building it (formmark-harness)."
license: Apache-2.0
metadata:
  product: FormMark
  pack-version: "0.15.0"
  audience: operating agent
---

# Driving FormMark

FormMark keeps one open project in its engine, an icon set or a font, saved as a `.fmark` folder of UFO masters. The window, the command line and every agent change it through the same command catalogue, so what an agent does through MCP the person sees in the window at once, and either can undo it. This pack gives the order of operations and the traps; tool names and arguments come from the live server.

## Route first

| Task | Load |
| --- | --- |
| Registering the server, the first call, the person's approval, results and refusals | `sub-skills/connect-and-status/SUB-SKILL.md` |
| Making, opening and saving projects, adding and outlining glyphs, font info, running a command by name, undo and redo | `sub-skills/projects-and-glyphs/SUB-SKILL.md` |
| Curve handles, sliding points, checking and repairing outlines, remove overlap, booleans and live booleans, flipping, rotating, scaling or slanting chosen contours or points, path direction, extremes, simplify, offset, stroke, rounded corners, ink traps, slant, the knife, previews; accented and composite glyphs, components and anchors | `sub-skills/paths-and-composites/SUB-SKILL.md` |
| Drawing with the pencil, brush and polygon tools, fitting curves to points, harmonizing smooth points, background images, tracing a glyph or a folder of images | `sub-skills/drawing-and-tracing/SUB-SKILL.md` |
| An icon set's grid and style, live stroke icons, importing SVG, tracing images, text to outlines, colour layers and palettes, variants, the set check, icon SVG resources | `sub-skills/icon-sets/SUB-SKILL.md` |
| Finding icons in the library, placing them in the open set, copying them as SVG or JSX, licences and credit, organizing the library when asked | `sub-skills/icon-library/SUB-SKILL.md` |
| A font's info and vertical metrics, the glyph table, character sets and missing glyphs, sidebearings, tabular figures, metrics keys, the preview font | `sub-skills/font-basics/SUB-SKILL.md` |
| Kerning groups, pairs, exceptions and locks, spacing and kerning proposals, OpenType feature code and generated features, icon ligatures | `sub-skills/kerning-and-features/SUB-SKILL.md` |
| Axes and mappings, masters (from a style name or another font file), matching masters, named instances, interpolation and compatibility, delta transforms that keep stems (small caps, condensed, slanted), alternate and intermediate layers, icon weight and optical size axes | `sub-skills/variable-fonts/SUB-SKILL.md` |
| FormMark's TrueType hinting: zones and stem widths, manual hints per glyph, the autohinter, the pixel preview, building hinted TTFs | `sub-skills/truetype-hinting/SUB-SKILL.md` |
| Glyph axes and glyph layers, variable components, skins on skeleton paths, VARC builds and what source exports carry of them | `sub-skills/variable-components-and-skins/SUB-SKILL.md` |
| Building OTF, TTF, variable and web fonts, hinting, colour tables, icon fonts with CSS and cheatsheets, exporting icon files, app icons and code, presets, the export basket, installing test fonts | `sub-skills/build-and-export/SUB-SKILL.md` |
| Saved action sets and recording, renaming glyphs by pattern, transform and round, the autohint setting, export profiles and batch export over many files | `sub-skills/actions-and-batch/SUB-SKILL.md` |
| Working from a tab of the agent dock, beside a person in the open window | `sub-skills/agent-dock/SUB-SKILL.md` |
| Python scripts on the project with `script.run` and the formmark API: loops over many glyphs, sidebearings, anchors, renames, batch kerning, builds | `sub-skills/scripting/SUB-SKILL.md` |

## Core loop

0. `formmark_status` first: the version, the revision, the open project's name, glyph count and whether it has unsaved changes, whether the window's engine is running, and the person's standing choice for outside agents (ask, allowed or blocked). Plan only what it allows.
1. Discover: `formmark_list_commands` (with an optional `filter`), or `scripts/list_tools.py` for every tool with its arguments. Never invent a tool or an argument; `references/command-catalogue.md` is the catalogue as `agents sync` last wrote it, and the live list wins.
2. Read: `formmark_get_doc` gives the project summary (`open`, `kind`, `name`, `dirty`, `unitsPerEm`, masters and every glyph's name, Unicode values, width and point count); `cmd_agent_glyphs` gives every glyph on one line (width, sidebearings, and with `outline: true` the rounded path); `cmd_agent_kerning` and `cmd_agent_metrics` do the same for kerning and metrics; `cmd_glyph_get` gives one glyph's points; `cmd_agent_window` says what the person has open.
3. Act with the command's own tool (`cmd_glyph_add`, `cmd_glyph_set_outline`, `cmd_project_save`: the name with `.` and `-` turned into `_`), or with `formmark_execute` and `{command, params}` for any command. For more than a few changes, send them as one `formmark_batch`: one undo step, one question to the person, all or nothing.
4. Check every result: a failed call answers `error` and `fix`, the change to make. Read both before the next step; a declined change is not retried.
5. Verify by looking: `formmark://png/128/NAME.png` for one glyph, `formmark://proof.html` for the project. Take back a mistake with `formmark_undo`.

## The tools

| Tool | What it does |
| --- | --- |
| `formmark_status` | What this FormMark is and the state it is in. Read only; call it first. |
| `formmark_list_commands` | The command catalogue: name, title, summary, typed parameters, read-only flag and the `cmd_` tool. Read only. |
| `formmark_get_doc` | The open project's summary and the revision. Read only. |
| `formmark_execute` | Runs any command by name: `{command: "glyph.add", params: {name: "A"}}`. |
| `formmark_batch` | Runs up to 500 `{command, params}` steps as one change: one undo step and one question to the person. Commands that write files cannot be batched. |
| `formmark_undo`, `formmark_redo` | Take back or put back changes, one step per command; optional `steps`. |
| `cmd_*` | One tool per command, its parameters as the schema and example arguments in its description. |

Resources: `formmark://glyph/NAME.svg`, `formmark://icon/NAME.svg`, `formmark://png/SIZE/NAME.png` (16 to 512), `formmark://proof.html` and `formmark://library/SET/NAME.svg`. Prompts: `make_icon_set`, `space_font` and `build_release` give a tested plan for each job. For the design judgement behind a font or an icon set, load `formmark-type-design` or `formmark-icon-design`.

## Traps

- A change from outside the window waits until the person allows it there. Reading never waits.
- Builds, exports, installs and saves write files, so the person is asked first with every argument shown, even from a dock tab. Say what will be written before the call.
- Glyph names are the project's: read them from `formmark_get_doc`, never guess a font's naming.
- `discard: true` throws away the person's unsaved work; ask before you send it.
- Project commands (new, open, save, close, revert) are not undo steps.
- Undo is shared: it takes back the person's last change as readily as yours.
- FormMark for Android has the same tools, but remove overlap, the path booleans, offset, stroke expansion, CFF hinting and `.glyphs` import answer that they are not available there; plan around them instead of retrying. Its builds keep overlaps and say so in their notes.
- OpenCode registers the server with `./formmark agents install opencode`; Grok Build reads the checkout's `.mcp.json` or `~/.grok/config.toml`.

## Scripts and reference

`scripts/list_tools.py` starts the server and prints each tool with a read or write tag and its arguments (exit 2 when the launcher is not found). `references/command-catalogue.md` is written from the catalogue by `./formmark agents sync`; never edit it by hand.
