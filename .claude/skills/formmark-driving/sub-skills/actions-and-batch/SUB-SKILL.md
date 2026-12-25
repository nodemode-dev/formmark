---
name: actions-and-batch
description: Saved action sets (named, ordered lists of glyph and font steps run as one undo step on chosen glyphs and masters), recording actions from the window, batch renaming glyphs by pattern, and batch export profiles run over the open project and files on disk as a background job. Use for actions.*, glyph.rename_pattern, glyph.rename_many, glyph.transform, path.round, font.set_hinting, export.profiles_* and export.batch*.
---

# Action sets and batch export

Action sets and export profiles live in FormMark's data folder, not in a project, so they work on every project. The window reaches them from Edit > Actions... and File > Batch Export...

## Action sets

A set is `{name, note, steps}`; a step is `{command, params}` with an optional `"off": true`. Any catalogue command that changes the project and writes no files can be a step: `actions.commands` lists them with the parameters a step keeps. The glyph (`name`), the glyph list (`names`) and the master are not kept; the run fills them in.

| Command | Arguments | Effect |
| --- | --- | --- |
| `actions.list` | none | Saved sets, and whether recording is on with what it caught. |
| `actions.commands` | none | Commands that can be steps, each with its slot: `glyph` (runs once per glyph), `glyphs` (once with every glyph) or `font` (once). |
| `actions.save` | `name`, `steps` (JSON), optional `note`, `replace` | Saves or replaces a set. Unknown commands and wrong parameter types are refused. |
| `actions.preview` | as `actions.run` | Runs the steps and rolls them back: how many glyphs would change, in which masters, and which steps fail. Read only. |
| `actions.run` | `set` or `steps`, `target` (selected, current, all, selection), `glyphs`, `selection`, `masters` (current or all), `master` | One undo step. A step that cannot apply to a glyph is skipped and listed in `errors`; the rest still run. |
| `actions.record` | `on`, optional `clear` | While on, every eligible command run from the window is caught as a step, without glyph, master or node choices. Commands an agent runs are not recorded. |
| `actions.export`, `actions.import` | `path`, optional `names`, `replace` | JSON as `{format: formmark-actions, version: 1, sets}`. Export writes a file, so the person is asked first. A name already taken gets a number unless `replace`. |
| `actions.delete`, `actions.rename` | `name`, `new_name` | |

Typical steps: `path.remove_overlap`, `path.correct_direction`, `path.add_extremes`, `path.round` (`grid`), `glyph.set_metrics` (`left`, `right`, `width`, `delta`), `glyph.transform` (`scale_x`, `scale_y` in percent, `rotate`, `move_x`, `move_y`, `origin` origin, centre or baseline, `metrics`), `path.slant`, `font.apply_metrics_keys`, `glyph.decompose`, `glyph.rename_pattern`, `font.set_hinting`.

Preview first, tell the person the count, then run. A rename step changes the names later steps act on; the run follows them.

## Renaming many glyphs

`glyph.rename_pattern` (`find`, `replace`, `regex`, `prefix`, `suffix`, optional `names`, `dry_run`) and `glyph.rename_many` (`pairs` like `a.alt=a.ss01, b=c`) rename in one undo step. Every rename, `glyph.rename` included, follows the glyph into components, kerning, groups, metrics keys, saved selections, sparse layers, substitution rules, kerning locks and icon code points. A rename that would give two glyphs one name stops the whole command. Run with `dry_run: true` first and show the person the pairs. Feature code is not rewritten.

## Autohint setting

FormMark hints when it builds, never in the drawing. `font.set_hinting` (`otf`, `ttf`) saves the choice with the project; `build.font` and `export.eot` use it when `hint` is left out, and so do export profiles with hinting `project`. `font.hinting` reads it.

## Export profiles and batch export

| Command | Arguments | Effect |
| --- | --- | --- |
| `export.profiles_list` | none | Saved profiles, the outputs and the naming tokens. |
| `export.profiles_save` | `name`, `outputs`, optional `hinting` (none, auto, project), `download`, `colour` (none, colr0, colr1), `svg`, `naming`, `folder`, `instances` (all, masters, or names), `bdf_sizes`, `glyphs_version`, `prefix`, `replace` | Outputs: otf, ttf, woff, woff2, variable, cff2, ufo, glyphs, vfj, sfd, bdf, eot, iconfont. |
| `export.profiles_delete` | `name` | |
| `export.batch` | `profiles`, optional `files` (one per line), `project`, `folder`, `overwrite` | Starts a background job and answers at once. The open project is used as it is now, saved or not. A row that would replace files writes nothing and names them under `kept`; ask the person before you run it again with `overwrite: true`. A file the batch reads is never replaced. |
| `export.batch_status` | none | Progress, stage, and per file and profile: status (waiting, running, done, partial, failed, cancelled), files written with whether each opens again, notes and errors. |
| `export.batch_cancel` | none | Stops after the step in progress; finished files stay, the output being built is dropped. |

File names: `{family}` `{style}` `{version}` `{project}` `{date}` `{format}` `{profile}` `{size}` (BDF pixel size); the extension is added. Destinations may use `{family}` `{version}` `{project}` `{date}` `{profile}`; left empty, each run writes under the builds folder in the data folder. UFO sources and icon fonts keep their own file names because their files refer to each other. When two rows of a batch come to the same name, the later file gets a number (`Inter-Regular-2.ttf`) and later UFO sources or icon fonts a folder of their own (`Inter-2`); the row's notes say so. Saving or deleting a profile and running a batch write files, so the person is asked with every argument shown. One build or batch runs at a time; poll `export.batch_status` every few seconds rather than starting another.
