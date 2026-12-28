---
name: projects-and-glyphs
description: Makes, opens, imports and saves FormMark projects and adds, renames, outlines and deletes glyphs through MCP. Use for project.*, glyph.* and font.set_info, formmark_execute, formmark_undo and formmark_redo.
---

# Projects and glyphs

Start with `formmark_status` and `formmark_get_doc` (`sub-skills/connect-and-status/SUB-SKILL.md`): `open` false means no project is open yet.

## Projects

| Command | Arguments | Effect |
| --- | --- | --- |
| `project.new` | `kind` (icons or font), `name`, optional `units_per_em`, `grid`, `discard` | Makes and opens a new unsaved project. A font starts with `.notdef` and `space`. |
| `project.open` | `path`, optional `cubic`, `discard` | Opens a `.fmark` folder, or imports a UFO, designspace, `.glyphs`, `.glyphspackage`, OTF, TTF, WOFF or WOFF2 as a new unsaved project. `cubic` turns TrueType outlines into exact cubic ones. |
| `project.save` | none | Saves to the project's `.fmark` folder. |
| `project.save_as` | `path`, optional `replace` | Saves as a `.fmark` folder; `.fmark` is added when missing. Refused when a different project is at that path. `replace: true` deletes that project and everything in its folder, so ask the person first. |
| `project.close`, `project.revert` | `discard` for close | Closes, or throws away unsaved changes and reopens the last save. |
| `project.info` | none | The same summary as `formmark_get_doc`. |

Opening, making or closing a project with unsaved changes is refused unless `discard` is true. Ask the person before you pass it: it drops their work.

## Glyphs

| Command | Arguments | Effect |
| --- | --- | --- |
| `glyph.add` | `name` and/or `unicodes`, optional `width`, `after` | A known name gets its Unicode value (A gets 0041); a Unicode value alone gets the standard name. |
| `glyph.rename` | `name`, `new_name` | Follows components, kerning, groups, metrics keys and saved selections. Many at once: `glyph.rename_pattern`, `glyph.rename_many` (`sub-skills/actions-and-batch/SUB-SKILL.md`). |
| `glyph.delete` | `name` | Refused while another glyph uses it as a component. |
| `glyph.duplicate` | `name`, optional `new_name` | Copies without Unicode values. |
| `glyph.set_unicodes` | `name`, `unicodes` (hex, spaces between, empty clears) | A value another glyph holds is refused. |
| `glyph.set_width` | `name`, `width`, optional `master` | |
| `glyph.set_outline` | `name`, `svg_path` or `points`, optional `y_down`, `top`, `keep_components`, `master` | Replaces the contours. SVG y grows down and is flipped about `top` (the ascender when left out). |
| `glyph.paste_svg` | `name`, `svg` (path data or a whole SVG document), optional `fit`, `master` | Adds contours and keeps what is there. `fit` maps the document's viewBox onto descender to ascender, so a 24 by 24 icon fills a 24-cell grid. |
| `glyph.decompose` | `name`, optional `all_masters`, `master` | Turns components into the glyph's own outlines. |
| `glyph.set_guidelines` | `name`, `guidelines` (JSON list of x, y, angle, name), optional `master` | Replaces the glyph's guidelines. |
| `glyph.get` | `name`, optional `master` | Points, components, anchors, the outline as SVG path data with y up, components alone, and bounds. |
| `glyph.info` | `name` | Standard Unicode value and category for any glyph name. |
| `font.set_info` | `field`, `value` (text), optional `master` | Names, licence, version and units per em go to every master. |

## Recipes

- An icon from an SVG file: `project.new` with kind icons if none is open, `glyph.add` with a name such as `arrow-right`, then `glyph.paste_svg` with the whole SVG document and `fit: true`. For bare path data in the icon's own units, use `glyph.set_outline` with `top` set to the grid's height in units (the ascender of an icon set is the full em).
- The person draws on the canvas in the window; every drag there is one `Set Glyph Outline` step in the shared undo history.
- A letter: `glyph.add` with `name` A, then `glyph.set_outline` with `points` in font units.
- Check your work: `glyph.get` and compare the point count and bounds with what you meant.

## Undo and redo

Every glyph and font command is one undo step named with its title (`Add Glyph`); project commands are not. `formmark_undo` takes back the newest steps; the history is shared with the person, so undo only what you made, by count. A command that fails changes nothing.
