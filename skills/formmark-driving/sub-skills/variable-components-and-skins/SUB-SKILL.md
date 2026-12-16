---
name: variable-components-and-skins
description: Glyph axes and glyph layers, variable components placed on them or on the font's axes with a full transform, skins that expand skeleton paths into outlines, and how they build (decomposed, or kept in a VARC table) and export in a running FormMark. Use when a glyph is reused at different settings, or when strokes are drawn as skeletons.
---

# Variable components and skins

Every command below is one undo step and changes the open project only; `project.save` keeps it in the .fmark project.

## Glyph axes and glyph layers

A glyph can have axes of its own (at most 8), such as `length` or `width`, in its own units. Its own drawing sits at each axis's default; glyph layers are further drawings of the glyph at other places on those axes, and each font master has its own copy of them, so a stroke can be heavier in Bold.

- `glyph.add_axis` with `name`, `axis`, `minimum`, `default`, `maximum` adds an axis in every master. `glyph.set_axis` renames it or changes its range (glyph layers and the components that use it follow a rename); `glyph.remove_axis` removes it with the glyph layers that sat only on it.
- `glyph.add_local_master` with `layer` and `location` like `length=700` adds a glyph layer in every master, as a copy of the own drawing (or `source=instance` for the interpolation there). Draw it with `glyph.set_local_master` (`points` or `svg_path`, `width`, a new `location`) per master; it must keep the own drawing's contours, points and components.
- `glyph.local_instance` answers the glyph at a place on its axes, as a component would draw it.

## Variable components

A component becomes variable when it carries a `location`: values for the base glyph's own axes, or for the font's axes in user units (`Weight=700` draws the base as it is at Weight 700 whatever the master). It is drawn live at that place everywhere: canvas, previews, proofs, exports and builds.

- `glyph.set_component` with `name`, `index` (from 0) and any of `location` (`length=480`), `x`, `y`, `scale_x`, `scale_y`, `rotation`, `skew_x`, `skew_y`, `center_x`, `center_y` changes one component in one master, or every master with `all_masters`. `clear_location` makes it plain again.
- `glyph.set_components` takes the whole list as JSON, each item `{base, transform}` or `{base, parts, location}`.
- `glyph.component_preview` answers the components' outline with one change, without changing anything.
- `glyph.variable_components` lists, for one glyph or all, the axes, glyph layers and components with their places and transforms.
- A component's place and transform may differ between font masters; `interp.check` reports components that set different axes in different masters, glyph layers that do not match the glyph's own drawing, and glyph axes or layers that differ between masters.

## Skins

A skin is a stroke style defined once per font and applied to skeleton paths (open contours drawn with the pen; closed ones work too): an elliptical nib with `width`, `angle` and `contrast` (0 is an even round brush, up to 0.95 a flat broad nib), `cap` (round, butt, square), `join` (round, miter, bevel) and a width `profile` along the path as `place:factor` pairs (`0:0.3, 0.5:1, 1:0.3`). The skeleton stays the source; the outline is generated whenever the path or the skin changes.

- `skin.add`, `skin.set`, `skin.remove`, `skin.list`. Width, angle and contrast given to `skin.set` with `master` apply to that master only, so a skin can be heavier in Bold; `clear_master` drops a master's own values.
- `skin.apply` gives contours of a glyph a skin in every master (every open contour when `contours` is left out); `skin.clear` takes it away.
- `skin.expand` (Expand Skin) replaces skinned skeletons with their plain outlines. With more than one master it keeps overlaps unless `remove_overlap` is true, so the masters stay compatible.
- `skin.preview` answers the outline for draft skeleton points, for live previews.

## Building and exporting

- Static fonts always get variable components and skins decomposed into outlines, at each master or named instance.
- The variable TTF and CFF2 OTF get them decomposed at each master. `build.font` with `varc=true` also keeps them in the variable TTF as a VARC table: glyph axes become hidden axes, glyph layers become intermediate sources, and glyphs made only of components keep them as variable components, with the decomposed outline beside them for programs that do not read VARC. Glyphs that also have their own contours or skins stay decomposed.
- UFO export keeps everything in glyph lib keys (`ai.formmark.components`, `ai.formmark.axes`, `ai.formmark.localMasters`, `ai.formmark.skins`) and the font's skins in the font lib.
- A .glyphs export writes glyph axes and glyph layers as smart component axes and pole layers and component places as smart component values, where every glyph layer and default sits at an end of its axis; the rest stays in user data that only FormMark reads, and the export notes say which glyphs. VFJ has no record for any of it: the notes list the glyphs whose components read back plain and whose skeletons are written as open paths.
