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
| `project.save_as` | `path` | Saves as a `.fmark` folder; `.fmark` is added when missing. |
| `project.close`, `project.revert` | `discard` for close | Closes, or throws away unsaved changes and reopens the last save. |
| `project.info` | none | The same summary as `formmark_get_doc`. |

Opening, making or closing a project with unsaved changes is refused unless `discard` is true. Ask the person before you pass it: it drops their work.

## Glyphs

| Command | Arguments | Effect |
| --- | --- | --- |
| `glyph.add` | `name` and/or `unicodes`, optional `width`, `after` | A known name gets its Unicode value (A gets 0041); a Unicode value alone gets the standard name. |
| `glyph.rename` | `name`, `new_name` | Follows components, kerning and groups. |
| `glyph.delete` | `name` | Refused while another glyph uses it as a component. |
| `glyph.duplicate` | `name`, optional `new_name` | Copies without Unicode values. |
| `glyph.set_unicodes` | `name`, `unicodes` (hex, spaces between, empty clears) | A value another glyph holds is refused. |
| `glyph.set_width` | `name`, `width`, optional `master` | |
| `glyph.set_outline` | `name`, `svg_path` or `points`, optional `y_down`, `top`, `keep_components`, `master` | Replaces the contours. SVG y grows down and is flipped about `top` (the ascender when left out). |
| `glyph.get` | `name`, optional `master` | Points, components, anchors, the outline as SVG path data with y up, and bounds. |
| `glyph.info` | `name` | Standard Unicode value and category for any glyph name. |
| `font.set_info` | `field`, `value` (text), optional `master` | Names, licence, version and units per em go to every master. |

## Recipes

- An icon from SVG: `project.new` with kind icons if none is open, `glyph.add` with a name such as `arrow-right`, then `glyph.set_outline` with the icon's path data and `top` set to the grid's height in units (the ascender of an icon set is the full em).
- A letter: `glyph.add` with `name` A, then `glyph.set_outline` with `points` in font units.
- Check your work: `glyph.get` and compare the point count and bounds with what you meant.

## Undo and redo

Every glyph and font command is one undo step named with its title (`Add Glyph`); project commands are not. `formmark_undo` takes back the newest steps; the history is shared with the person, so undo only what you made, by count. A command that fails changes nothing.
