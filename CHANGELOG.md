# Changelog

Every release of FormMark, newest first. Each section is the release notes formcompiler publishes: what changed for the person using the app, then what changed for developers.

## 0.24.1

A fix release: saving, building and exporting no longer delete or replace your files without asking, and imported SVG icons look the way they were drawn.

For the person using it:

### Changed
- Build Font, Build Icon Font and every export ask before they replace files that are already in the folder you choose, so an original font or UFO is not overwritten by accident. Batch Export never replaces a file it reads.
- Save As asks before it replaces another project, and offers the open project's own name each time.
- Opening another project, or closing one, with unsaved changes asks whether to save, to go on without saving, or to stay. Revert to Saved asks too.

### Fixed
- Saving leaves everything else in the project folder alone, a git history or notes for example. Before, every save deleted it.
- When a save cannot be finished, the last one is put back and FormMark says why. Before, the project could be missing from its place.
- Deleting a glyph no longer removes the intermediate drawings of other glyphs.
- Restoring the oldest library backup brings the library back. Before, it deleted that backup and failed.
- Batch Export keeps the result of every file when two of them have the same family name. Styles with similar names, or with Cyrillic, Greek or Japanese names, each get a font file of their own.
- Icons whose names differ only in case or punctuation, or come from two sets, each get a file in an export, and a note lists the new names. The zip has the folder's whole name, also with a dot in it.
- PNG, WebP, JPEG, ICO, ICNS, PDF, Xcode and Android exports show overlapping parts filled, like the canvas, and PDF and Xcode draw the curves of TrueType fonts exactly.
- SVG import: holes drawn by the even-odd rule stay holes, style sheets inside the file are read, as Illustrator writes them, and invisible shapes are left out. One odd file no longer stops the import of a whole folder, and the note says when white shapes came in as solid ones or a mask was left out. Thirty-one bundled icons that were placed without a part of their drawing, or not at all, come in whole.
- Icons imported into the library keep their own colours and gradients, and only their drawing is kept: scripts, links and outside pictures are removed, also from sets you imported earlier. The library is backed up before that.
- Substitution rules of an imported designspace apply in every range they name.
- Two masters called Bold and bold keep their own drawings on macOS and Windows.
- An icon font builds when an icon already has a Private Use value of its own, and the icon keeps that value.
- A phone photo stands upright behind the glyph and in its trace, and 16-bit grey scans can be traced.
- Android: a change made while a save is being written is saved too, or stays marked as unsaved.
- When a file cannot be read or written, FormMark names it and the reason instead of saying Internal Server Error.

For developers:

- **Agents and scripts:** when something is already there, `build.font`, `build.iconfont`, `export.icons`, `export.ufo`, `export.glyphs`, `export.vfj`, `export.sfd`, `export.bdf`, `export.eot` and `export.batch` write nothing into a `folder` unless `overwrite` is true, and `project.save_as` does not replace another project unless `replace` is true. `./formmark script --output` needs `--replace` for that. A batch row lists what it left alone under `kept`.
- Over HTTP such a refusal is a 409 with `detail.code` `exists`, the fact and the parameter that allows it. A file error is a 422 with the path and the reason, and only an unknown command is a 404.
- `project.pack` answers the `revision` it holds; `project.save` and `project.save_as` take it and answer `unsaved`. `export.eot` takes `ttf`, `export.icons` answers `notes`, and `library.import_folder` and `library.add_to_set` answer `dropped`.
- A save swaps only `formmark.json`, `project.designspace` and `masters`, and keeps the last ones in `NAME.fmark.last-save` until it is done.
- The window served from source has the same Content-Security-Policy as the built one.
- No new commands and no new dependencies.

## 0.24.0

On Android, projects and exports are saved where you choose and show up in the Files app. No permission is needed.

For the person using it:

### New
- A project can be one `.fmark` file: **File, Save Packed Copy** on every system. FormMark opens it like any project, on a computer, a tablet or a phone.
- Android: Save As asks where to put the project and writes one `.fmark` file there. Save writes to that file again. Projects also open from the Files app and from other apps, and FormMark asks first when the open project has unsaved changes.
- Android: after any export, a list shows the files with Save, Share and Save All. This covers Build Font, icon fonts, Export Icons, Batch Export, UFO, VFJ, SFD, BDF and EOT, library icons, scripts and action sets.

### Fixed
- Android: saved projects and most exports went into FormMark's own folder, which the Files app cannot see.
- Android: Save All on exported icons saved nothing, because the icons lie in subfolders.
- Android: FormMark no longer says a file is saved before it is, or when you cancel.
- Android: the theme, language, layout and other settings are still there after a restart.
- Android: after a while in the background the window shows the project as it is now, not as it was.
- Android: a list with a search field stays open when the keyboard comes, and the field you type in stays in view.
- Android: points, handles, guides and buttons are easier to catch with a finger. A mouse or trackpad is as exact as before.
- Phones: Undo, Redo, search and Preferences are back on screen, and the glyph editor has room to draw, with the inspector under it.
- Your own change shows at once even when the window lost touch with the engine, and long builds and exports are no longer reported as "did not answer in time".
- Build Font no longer shows a "Save All to This Device" button on computers, where it did nothing.

For developers:

- New command `project.pack`: 285 commands and 292 MCP tools. `project.open` takes a packed `.fmark` file.
- No storage permission is declared, and none should be: `MANAGE_EXTERNAL_STORAGE` is not needed for any of this. `frontend/src/io/device.ts` is the bridge to the Android shell; a command that answers `files` gets the list of files by itself.
- The engine keeps its port between starts on Android (`window-port.txt`) and a copy of the window's settings (`window-store.json`, never a key). The live link answers `ping` with `pong`.
- No new dependencies.

## 0.23.2

A small fix release: FormMark starts on Android. For issue #32.

### Fixed
- Android: FormMark opens. Every earlier Android release stopped at "FormMark could not start its engine", because two libraries it needs (`libjpeg_chaquopy.so` and `libffi.so`) were left out of the app.
- Android: icons export as WebP. Before, that export ended in an error.
- Android: a glyph added by name, such as A or aacute, gets its Unicode value, as on a computer.

For developers:

- `setup/build_android` ends with `setup/android_check.py`: the build stops when a library in the APK needs one that neither the APK nor Android has, and names both. `python3 setup/android_check.py FILE.apk` checks any APK.
- New in the APK, as Chaquopy builds them: libjpeg-turbo 1.5.3 (IJG, BSD-3-Clause, Zlib) and libffi 3.3 (MIT). The desktop app is unchanged.

## 0.23.1

A small fix release: imported OTF and TTF fonts build as they come in.

### Fixed
- Fonts with small capitals or alternates, such as Work Sans, Arsenal SC and Big Shoulders, build after you import them. Two glyphs could claim the same letter (i and dotless i both have I as their capital), and the build stopped with "Already defined substitution". Each letter now gets one replacement, the one with the closer name. Icon sets where two icons share a ligature word build too.
- Fonts with TrueType curves build as OTF and TTF, and the hinting preview shows their glyphs. Before, both stopped with an error unless you converted the curves first.
- Contours with TrueType curves that overlap nothing go into the built font with all their points, so hints you set by hand stay on them.
- When one glyph's overlaps cannot be merged, the font is built with that glyph as drawn, and the note names it.
- Shapes made only of curve handles, such as the dots of some TrueType fonts, count as TrueType curves in Convert to Cubic Curves, the handle tools and Match Masters.

For developers:

- `app/build/overlaps.py` holds the overlap step of the build, and `paths.merge_overlaps` the merge that keeps untouched contours. Fonts drawn with cubic curves are built as before.
- No new commands and no new dependencies.

## 0.23.0

Handles come out of any point, outlines are checked while you draw, the pencil redraws what is there, and a variable font starts from a style name. For issue #31.

For the person using it:

- **Pull handles out of a point:** hold Alt and drag a corner or any point without handles, and they come out with the pointer; Shift keeps 45 degree steps. Add handles, Remove handles and Balance are in the inspector and the Path menu, and double-clicking a corner between two lines makes it smooth with handles.
- **Slide a point:** hold Alt and Shift and drag a point along its outline. The shape stays.
- **Tunni Lines:** a dashed line joins the two handles of a selected curve. Drag it to make the curve tighter or softer, hold Shift to even the handles out, double-click it to balance them.
- **Outline check:** FormMark rings what may be wrong as you draw, from missing extremes to handles that are too long, and Fix repairs one problem or all of them. Font, Outline Audit does it for the whole font.
- **Pencil:** draw over an outline to redraw that part, or from the end of an open contour to carry it on. Hold Ctrl or Command for a new contour. Freehand strokes come out smoother, with fewer points.
- **Guides that hold points:** double-click a guide and it holds every point and handle on it, so dragging the guide moves them all.
- **Line Measurements:** select a point to read the length and angle of the straight lines beside it, how far they go across and up, and the point's position. Curves are left out.
- **Adaptive and Sidebearings,** two switches over the canvas: neighbouring smooth points move part of the way along with the one you move, and a glyph keeps its sidebearings while its outline changes.
- **Variable fonts:** Add variation makes a master from a style name such as Condensed or Bold, with a first sketch of every glyph; Add as master takes another font file of the family. Match masters gives every glyph the same points in all masters. Change width and weight keeps the stems, and Make from stops makes the instances.
- **While you edit:** a map of the design space, axes that play back and forth, places beyond the masters, and a strip with your text or the glyph in seven steps, all following the point you drag.
- **Changed:** holding Alt before you drag a point without handles now pulls handles. To measure the drag, press Alt once it has started.

### Fixed
- Correct Path Direction no longer turns a part that only overlaps another, such as the bar of an H drawn in three pieces, which cut a hole in the letter.
- Check Compatibility no longer reports contours in another order when they are in order.
- Built variable fonts carry the names of the places on their axes, such as Condensed and Bold, so apps can show them. The list in Axes and Masters names each axis's own places when a font has more than one axis.
- Axes and Masters opens with its lists filled in, instead of pushing them down a moment later.

For developers:

- 16 new engine commands, with their MCP tools and command line entries: `path.add_handles`, `path.remove_handles`, `path.balance`, `path.slide_point`, `path.to_cubic`, `path.redraw`, `audit.glyph`, `audit.font`, `audit.fix`, `master.add_variation`, `master.import_font`, `master.adjust`, `interp.match`, `interp.model`, `instance.from_axes` and `glyph.move_guide`. The engine lists 284 commands.
- `glyph.set_outline` takes `sidebearings`, `guidelines` and `match_handles`, and `glyph.match_moves` takes `sidebearings` and `guidelines`. All are optional.
- A guideline may have `magnet`; the UFO glyph lib keeps it under `ai.formmark.magnetGuides`.
- `Editor.grabs` in the window is a list of canvas gestures the Select tool asks before its own.
- No new dependencies.

## 0.22.1

A small fix release: right-click behaves like a desktop app's.

### Fixed
- Right-clicking the window no longer opens the browser's menu (Back, Refresh, Save as, Print). Text fields and the terminal keep Cut, Copy and Paste, and the kerning pair's own right-click menu works as before.

For developers:

- `frontend/src/ui/browser-menu.ts` is the family's shared file, copied unchanged and called once in `frontend/src/main.ts`.

## 0.22.0

Quick transformations: flip the selection with one key, and turn, scale or slant it while a key is held. This finishes issue #28.

For the person using it:

- **Quick Mirror:** select a contour or points and press W to flip them left to right, or E to flip them top to bottom, about their own centre. The same key again flips them back.
- **Turn, scale and slant:** hold T, S or L and drag anywhere on the canvas. The angle or percentage shows beside the pointer, Shift goes in steps (15 degrees, 5 percent, 5 degrees), Escape drops it, and each drag is one undo step.
- **Path menu:** Flip Horizontal, Flip Vertical, Rotate 90 Degrees Left and Rotate 90 Degrees Right, also in Search Commands. With nothing selected they change the whole glyph, its components and anchors included.
- **Match Moves:** when it is on, a flip, turn, scale or slant is done in every master whose points match, each about its own centre.
- **Changed:** with something selected in the Select tool, E flips instead of taking the Ellipse tool. Shift+E, or E with nothing selected, is the Ellipse tool.

### Fixed
- The right side of the inspector is no longer cut off: the second field of each row and the buttons beside it fit the panel.
- Flipping a contour chosen by its points or segments no longer fills in its counter.
- Flip, Rotate, Scale and Skew in the inspector now also work on a glyph made of components. Before, nothing happened.
- With Match Moves on, flipping a contour no longer bends it in the other masters.
- Help, Keyboard Shortcuts shows the keys again. A long row pushed them out of sight.

For developers:

- New engine command `path.transform` (flip, scale, slant, rotate, by contours, points or the whole glyph, in every master with `all_masters`), with its MCP tool and command line entry. The engine lists 268 commands.
- `glyph.transform` with one negative scale keeps the path direction.
- New window modules: `ui/canvas/quick-transform.ts` (the keys, the held tool and the Path rows) and `ui/canvas/reshape.ts` (the same points as the engine's `doc/reshape.py`). A window command may have `canvasKey`, a key the canvas handles that menus show.
- No new dependencies.

## 0.21.0

The window works the way the other Form apps do, the agent dock's tour shows only once, and one command starts the MCP server.

For the person using it:

- **Side panel:** drag its edge to make it wider or narrower; FormMark remembers it. Double-click the edge for the first width. Its new Agents row opens the agent dock.
- **Lists:** every list you pick from is FormMark's own, in the theme's colours, and long ones, such as the library's categories, have a search field.
- **Menus:** Snap Suggestions, Quick Measurements and Follow Agents show a tick when they are on. The kerning pair's right-click menu opens at the pointer wherever you click, and takes the arrow keys.
- **Preferences:** a gear at the end of the top bar opens it. Drag it by its title and it opens where you left it. Up, Down, Home and End move through its sections, and a narrow window keeps them as icons.
- **Preferences:** opening it no longer reads your saved keys from the system keychain, so no password question comes up. A key is read only when it is used.
- **Agent dock:** its tour comes by itself only the first time you open the dock. Done, Skip or closing the dock ends it for good, also after a restart or an update. Preferences, Agents and the Window menu have Show Agent Dock Tour Again.
- **Start:** the theme, the side panel's width and the other choices kept in the window stay when FormMark starts on another port.
- **MCP:** `./formmark run mcp` starts the MCP server, the same words in every Form app, and `./formmark run mcp --check` says in one line how many tools it offers. `./formmark mcp` still works.

### Fixed
- Windows: two ways a start could hang are closed. The engine no longer asks a Windows service (WMI) that may never answer, and nothing it loads or starts can wait on the pipe to its window, which stopped FormWav on one PC. Neither was reported for FormMark. When a start takes longer than 30 seconds, the log says at which step.

For developers:

- `backend/engine_start.py` is the family's start file. `agents/manifest.json` has `mcp.launch`, written by `./formmark agents sync`.
- `backend/app/key_index.py` answers key status from `keys.json` (names and last four characters); `backend/app/core/window_flags.py` keeps the tour's mark behind `/api/window/flags`; `src-tauri/src/window_store.rs` keeps the page's storage.
- Lists are `frontend/src/ui/dropdown.ts` (`data-native` keeps a select as the system draws it), the side panel's edge `side-seam.ts`, menu placing `menu-fit.ts`. A window command may have `checked`.
- The checks keep pip's downloads between runs.

## 0.20.0

Moving a whole contour from its selection box, Match Measurements while dragging, angles and thickness in Quick Measurements, and standard stems with stem suggestions. This finishes issue #25.

For the person using it:

- **Move from the box:** press anywhere inside a selected contour's box and drag to move the whole selection, with snapping, Shift to keep to one axis and one undo step. The corner and edge grips still scale, and the pointer shows the move cursor over the box.
- **Match Measurements:** while you drag a point, a handle or whole contours, FormMark offers what is already in the glyph: the same stem width (slanted stems too), the same angle as another straight edge or handle, the same gap between contours, or a line-up with another contour's left, right, centre, top, bottom or middle. Each shows a green guide with a label like "= 122" or "= 74.9°". It only pulls within 5 pixels, never forces a position, and gives way to node, handle, metric and guide snaps, Shift and a standard stem; hold Ctrl or Command to place freely, or turn it off in View, Match Measurements.
- **Angles in Quick Measurements:** the Measure tool and the point to point readout give the angle of the line and its slant from the vertical, beside distance, dx and dy. Every stem the line crosses gets its true thickness across the stem and the length the line runs inside it, and Shift keeps the line at 0, 45, 90 or 135 degrees or at the font's italic angle.
- **Thickness under the pointer:** with the Measure tool, or holding Alt in any tool, point inside the fill to read the thickness between the two nearest sides, its angle and the stroke's slant, with the thickness at both ends of the segment, its centre line and a thin to thick colour band. Point at an outline to read that segment's angle.
- **Standard stems:** each master keeps named vertical and horizontal stem widths, the same list TrueType hinting uses. The Stems section of the inspector lists, renames, resizes, adds and removes them, and Auto stems (also Font, Auto Stems) learns the most common widths of the master. Font, Stem Analytics marks them under each histogram and adds the dominant widths with one click.
- **Stem suggestions:** with View, Stem Suggestions on, stems that match a standard stem get a green mark, and stems within 8 percent get a label like "60 to 64 X1" that fits the stem with a click (Alt moves the outer side). Fit glyph (Glyph, Fit Stems to Standard Stems) fits them all. The rectangle tool snaps its width and height to a standard stem while you draw, and dragging a point across a stem offers the standard widths first.
- **Fonts:** built OTF fonts take the standard stems as their CFF stem snap values (StdVW and StdHW) when Font Info has none.

### Fixed
- Pressing inside a selected contour's box no longer clears the selection and starts a new marquee.
- The Measure tool's line and labels no longer drift on zoom or pan, stay on screen after release, label the gaps between stems as stems, or sit on top of the measured points.
- Editing a master's stems no longer freezes its alignment zones at the values measured then.

### Known issues
- When the measuring line's end is off the canvas, its main label sits at the canvas edge and can be under the readout panel.
- View, Match Measurements and View, Stem Suggestions report their state with a notice; the menu shows no check mark yet.
- Fit glyph measures every stem before the first fit, so two stems that share an edge point fit only once.

For developers:

- New engine commands, each with its MCP tool and command line entry: `stems.list`, `stems.set`, `stems.auto`. The project summary carries `italicAngle`. The engine lists 267 commands.
- New window modules: `ui/canvas/snap-match.ts` (Match Measurements), `ui/canvas/measure-line.ts` (the Measure tool's geometry), `ui/canvas/stem-standard.ts` and `ui/canvas/stem-store.ts` (standard stems). One order for what a drag suggests: strong snaps, Shift and steering, then a standard stem, then a match, then the weaker snaps.
- No new dependencies.

## 0.19.0

TrueType hinting by hand with FormMark's own autohinter and preview, variable components, glyph axes and skins, drawing and tracing tools, Python scripting, action sets and batch export, and live booleans and delta transforms. This finishes issue #19.

For the person using it:

- **TrueType hinting by hand:** hint each glyph per master with align-to-zone, single and double links with stem widths, interpolate, shift, anchor, round and middle or final deltas at a range of sizes, on both axes, with the TrueType hints tool and the TrueType hints section of the inspector; hints are drawn on the outline and kept in .fmark and UFO files. A master's alignment zones and stem widths are measured from the font and can be edited (TrueType Zones and Stems).
- **FormMark's own TrueType autohinter:** autohint a glyph or the whole font into editable hints; glyphs without hints are autohinted when building. The Build Font dialog chooses no hinting, ttfautohint, or FormMark's TrueType hints.
- **Hinting preview:** the inspector shows the hinted glyph at any size from 6 to 72 pixels per em beside the unhinted one, rendered by FormMark's own TrueType bytecode interpreter (checked against FreeType: the same hinted points at 9 to 24 ppem).
- **Variable components:** a component can sit at its own place on its base glyph's axes or on the font's axes, with a full transform (offset, scale, rotation, skew and centre); the canvas draws it live and the inspector edits it with sliders.
- **Glyph axes and glyph layers:** a glyph can have axes of its own, such as a stroke's length, with its own drawings along them in every master, reused at different settings in each composite.
- **Skins:** reusable stroke styles (nib width, angle and contrast, caps, joins and a width profile) turn skeleton paths into filled outlines live; widths can differ per master, and Expand Skin turns them into plain outlines.
- **Variable components in builds:** static and variable fonts get variable components and skins as outlines; the variable TTF can also keep variable components in a VARC table.
- **Pencil (N), Brush (B) and Polygon (F) tools:** freehand strokes fitted to clean curves with corners and extremes, filled brush strokes with an elliptical nib that follows pen pressure, and clicked or dragged polygons with fitted curves; Draw in every master keeps new contours compatible. Harmonize Smooth Points also lines up nearly straight handles.
- **Background images and tracing:** place a PNG or JPEG behind a glyph (opacity, size, position, lock), saved with the project; trace it into clean outlines by threshold or colour with a live preview and one undo step, or trace a whole folder of images into the glyphs their file names name.
- **Python scripting:** a `formmark` scripting API over the open project (font info, masters, axes, instances, glyphs and their layers, contours, points, components, anchors, guides, sidebearings, Unicode values, kerning, groups, features, selection), run from a new Scripting page with Run, Cancel, progress, output and tracebacks, saved scripts and examples; every run is one undo step, and an error or Cancel changes nothing. `./formmark script FILE.py --project PATH.fmark` runs a script without the window.
- **Actions:** build, save, record and run named action sets (remove overlap, direction, extremes, round coordinates, sidebearings, transform, slant, metrics keys, decompose, rename by pattern and any other suitable command) on selected glyphs, the current glyph, all glyphs or a saved selection, in one master or all, with a preview of how many glyphs change; one undo step; import and export as JSON (Edit, Actions).
- **Batch Export:** saved export profiles (OTF, TTF, WOFF, WOFF2, variable TTF and CFF2, UFO, .glyphs, VFJ, SFD, BDF, EOT, icon font; hinting, colour tables, file naming, destination, instances) run over the open project or project and source files on disk in the background, with progress, a result per file and Cancel (File, Batch Export).
- **Live booleans:** union, subtract, intersect and exclude between a glyph's contours and components without losing them; the operands stay editable, the canvas shows the result, builds and exports use it, and .fmark and UFO keep it live. Apply makes it permanent and Release drops it; results are checked for compatibility across masters.
- **Delta Transform:** scale, condense or expand and slant glyphs in every master while keeping their stems, by moving between the masters (small caps, superiors, condensed and slanted variants), with stem targets, a preview of stems before and after, and one undo step.
- **Exports:** the .glyphs export writes metrics expressions as the format's own metrics keys and glyph axes as smart components; every source export says what its format cannot keep, live booleans included.

### Fixed
- Opening a glyph no longer shifts the inspector, and opening a font no longer moves the glyph grid when the font bar appears.
- Clicking a button in the inspector's anchors or paint sections no longer hides the glyph's fill on the canvas.
- Renaming a glyph updates saved selections, metrics keys (a key naming the glyph no longer makes the rename fail), sparse layers, substitution rules, kerning locks and icon code points, in the same undo step.

### Known issues
- Variable TTFs are built without TrueType hints; FormMark's hints go into static TTFs.
- Glyphs that mix their own contours or skins with variable components stay decomposed in the VARC table.
- Cancel in Batch Export lands between build stages, so one large style finishes compiling first.
- Pen pressure was tried with simulated pen events, not a real stylus.

For developers:

- New engine commands, each with its MCP tool: `hint.list`, `hint.add`, `hint.remove`, `hint.change`, `hint.zones`, `hint.autohint`, `hint.preview`, `hint.program`; `glyph.add_axis`, `glyph.set_axis`, `glyph.remove_axis`, `glyph.add_local_master`, `glyph.set_local_master`, `glyph.remove_local_master`, `glyph.local_instance`, `glyph.set_component`, `glyph.component_preview`, `glyph.variable_components`, `skin.list`, `skin.add`, `skin.set`, `skin.remove`, `skin.apply`, `skin.clear`, `skin.expand`, `skin.preview`; `glyph.set_image`, `glyph.remove_image`, `glyph.image`, `glyph.trace`, `glyph.trace_preview`, `font.trace_folder`, `path.fit_points`, `path.brush_outline`, `path.draw`, `glyph.add_contours`, `path.harmonize`; `script.run`, `script.status`, `script.cancel`, `script.list`, `script.read`, `script.save`, `script.delete`; `actions.*`, `export.profiles_list`, `export.profiles_save`, `export.profiles_delete`, `export.batch`, `export.batch_status`, `export.batch_cancel`, `glyph.transform`, `path.round`, `glyph.rename_pattern`, `glyph.rename_many`, `font.set_hinting`, `font.hinting`; `boolean.get`, `boolean.add`, `boolean.set`, `boolean.remove`, `boolean.apply`, `boolean.release`, `boolean.check`, `glyph.delta_transform`; `hinter` and `varc` on `build.font`. The engine lists 264 commands.
- Commands that write files or run code (`script.run`, `script.save`, `script.delete`, `export.batch`, `export.profiles_save`, `export.profiles_delete`, `actions.export`) ask the person every time an agent calls them.
- New driving sub-skills: `truetype-hinting`, `variable-components-and-skins`, `drawing-and-tracing`, `scripting`, `actions-and-batch`; a Scripting page in the wiki.
- No new dependencies: the hinter, interpreter, tracer, curve fitter, skin expander and VARC builder are FormMark's own, written from the published specifications.

## 0.18.0

Snap Suggestions and Quick Measurements on the canvas, colour fonts in depth, new source and bitmap exports, a kerning audit with right-to-left pairs, metrics expressions, saved selections, Generate Glyphs, Compare Fonts, Check Glyph Set, Match Moves and Stem Analytics. Part of issue #19.

For the person using it:

- **Snap Suggestions:** dragging a node, a handle, whole contours or a component suggests where it can land (nodes, extremes, stem edges, metric lines and overshoots, sidebearings, guides, other masters, related glyphs), with the nearest highlighted and named; release lands on it. Tab and Shift Tab cycle the suggestions, 1 to 9 keep to one kind (0 for all), and Ctrl or Cmd moves without snapping. Components can be dragged on the canvas to place them.
- **Quick Measurements:** point at one point, then another, to read the distance, the angle and dx and dy; hold Alt (Option) to measure several points from the first. Holding Alt while dragging shows the offset from where the drag began, the stem and bar the point makes and how much they changed, and the change in both sidebearings. With points selected, the canvas shows the selection's width and height, and the stem when two selected points sit across one. Measurements reach across masters and neighbouring glyphs, and the Measure tool's readout locks its ends to points.
- **Canvas preferences:** Preferences has a Canvas section to turn Snap Suggestions and Quick Measurements on or off, choose the kinds it suggests and keep the readout until Escape or a click. View has Snap Suggestions (Ctrl or Cmd, Shift and ;) and Quick Measurements (Ctrl or Cmd, Shift and M).
- **Colour gradients:** colour layers take linear, radial and sweep gradients with stops from the palette and their own alpha, a repeat or reflect mode, a transform and a blend mode. Builds write them as COLRv1 and keep flat layers as COLRv0 for older systems. The canvas shows gradients as they will look, with handles to drag a gradient's start, end, centre, radius or angles.
- **Variable colour:** with "This master only", a layer's gradient can differ between masters, and variable fonts get colour that changes along the axes; named instances get the colour in between.
- **Bitmap and SVG colour glyphs:** import a PNG per glyph for each pixel size (written as sbix and CBDT/CBLC), or give a glyph an SVG, see it on the canvas and change the colour of each element (written to the SVG table).
- **Colour in fonts:** colour layers, palettes and colour builds work in fonts as well as icon sets, and variable fonts now get their colour tables.
- **Source exports:** export as UFO 3 (with a .designspace when the project has axes), as a .glyphs file (format 3, or 2) or as VFJ, from Build Font or the File menu. Each export is read back and checked, and anything the format could not keep is listed instead of being dropped. VFJ files open as new projects.
- **SFD, BDF and EOT:** export SFD sources (one per master, with outlines, components, anchors, kerning and intermediate layers), BDF 2.1 bitmap fonts at the pixel sizes you choose, and EOT around the built TTF, from File or Build Font.
- **Kerning Audit:** a new tab in the kerning view lists exceptions and the redundant ones, glyph pairs whose outlines collide or come closer than a distance you set, and common pairs with no kerning; fix each with one click, or remove every redundant exception at once.
- **Right-to-left kerning:** Hebrew, Arabic and other right-to-left pairs, including unencoded alternates, are measured, proposed and shown in reading order in the kerning view, the Pairs table (with a right-to-left filter) and the audit.
- **Metrics expressions:** a sidebearing or width can be an expression like =n, =o+10, =|H or =n*0.9, typed straight into the inspector; it updates whenever a glyph it names changes, and an expression that would loop is refused and named.
- **Saved selections:** Edit, Saved Selections keeps named sets of glyphs or of nodes in a glyph in the project. Shift, Ctrl or Cmd click selects several glyphs in the grid.
- **Generate Glyphs:** Font, Generate Glyphs makes accented letters from components placed by anchors, ligatures from their parts, and small caps and alternates as copies to edit, each with its Unicode value, from names like aacute, uni0108, f_f_i, a.sc or A.alt.
- **Compare Fonts:** compares the open font with another project or a built font file: glyphs only in one, and outlines, widths, components, anchors, Unicode values, kerning and features that differ, with both outlines drawn over each other.
- **Check Glyph Set:** checks the font against a Unicode block, the letters a language needs (36 languages), your own list or a sample text, and adds the missing glyphs.
- **Match Moves:** moving a point, handle or contour in one master moves the same points in the other masters, by the same distance or scaled; one undo takes it back everywhere.
- **Stem Analytics:** measures stems in every glyph and master, shows the dominant stems and the glyphs that stray, and the canvas can show each stem's width.

### Fixed
- Importing a .glyphs file keeps each glyph's export setting, note, mark colour and guides, and a one-master file no longer gets an extra Weight axis.
- A static build of each master coloured every master like the first one.
- A kerning exception set to 0 is kept instead of silently falling back to the group value.

### Known issues
- BDF bitmaps are drawn without TrueType hinting, so thin strokes can drop out at small sizes.
- The .glyphs and VFJ exports keep substitution rules only where the format can, and the .glyphs export does not yet write metrics expressions as that format's metrics keys; every export lists what it left out.
- A saved selection is not updated when one of its glyphs is renamed.
- Opening a glyph in a font with axes shifts the inspector once as the axes section appears (also in 0.17.2).

For developers:

- New engine commands, each with its MCP tool: `export.ufo`, `export.glyphs`, `export.vfj`, `export.sfd`, `export.bdf`, `export.eot` (asked every time, because they write files); `colour.read`, `colour.set_paint`, `colour.set_bitmap`, `colour.remove_bitmap`, `colour.set_svg`, `colour.remove_svg`, `colour.set_svg_colour`; `kern.audit`, `kern.exception`, `kern.remove_redundant`; `font.generate_glyphs`; `selection.save`, `selection.list`, `selection.get`, `selection.rename`, `selection.delete`; `font.compare`, `font.compare_glyph`, `font.glyph_sets`, `font.check_glyph_set`, `font.stems`, `glyph.stems` and `glyph.match_moves`. `kern.list` and `kern.resolve` mark right-to-left pairs. The engine lists 190 commands.
- No new dependencies: fontTools, ufoLib2, glyphsLib and ufo2ft were already pinned.

## 0.17.2

A small fix release.

### Fixed
- Help now holds What FormMark Sends and What the Person Sees, with the other agent readouts. Edit no longer collects about sixty commands that are not edits: the axis, master, instance and interpolation commands and the builds are under Font, exports under File, layers under Glyph and the library under Icon. Every command keeps its name and shortcut, and the command palette is unchanged.

## 0.17.1

A small fix release.

### Fixed
- TrueType hinting works: FormMark downloads ttfautohint 1.8.4 the first time a TrueType font is built with hinting on macOS (Apple silicon and Intel), Windows and Linux, and checks every file against its record. Before, no ttfautohint build was published, so hinting said it was not available.
- Android: the app carries ttfautohint, so TrueType hinting works there too.

## 0.17.0

FormMark for Android, language model providers and the Assistant, OpenCode, Grok Build and Ollama in the agent dock, and FormMark's own titlebar on Linux and Windows.

For the person using it:

- **Android:** FormMark runs on Android 14 and newer (arm64): the same window and engine, with the desktop layout on a wide window with a mouse and touch-sized controls on tablets and phones. Every menu stays in the menu row, which scrolls sideways when it does not fit. Fonts (OTF, TTF, WOFF, WOFF2) and SVG icons open from other apps through Share or Open with, and a build's files can be saved or shared to the device one by one or all at once. Removing overlaps, path booleans, offset, turning strokes into outlines, PostScript hinting and `.glyphs` import are not available on Android yet, and say so; font builds there keep overlaps and say that too.
- **Providers:** Preferences has a new Providers section: OpenCode, OpenCode Go, Anthropic, OpenAI, xAI, Google, OpenRouter, Ollama and LM Studio are ready, and you can add your own OpenAI-compatible provider with its address, key and model, picked from its list. Keys are kept in your system's keychain, or where there is none in a file encrypted for you alone, and are sent only to their own provider.
- **The Assistant:** a new tab in the agent dock (Window, Assistant), off until you turn it on in Preferences, Providers. Ask it in words and it runs FormMark's own commands on the open project, where you see each change and can undo it. It never saves, builds, exports or opens and closes projects; those stay yours.
- **Agent dock:** OpenCode and Ollama join Claude Code, Codex, Cursor and Antigravity, and Grok is called Grok Build. OpenCode tabs are connected to FormMark like the others; an Ollama tab runs the model you chose for Ollama. On Android the dock offers the Assistant and the agents Termux has on the device (Claude Code, Codex, OpenCode, Grok Build), or the two steps that set Termux up, and says whether Ollama answers at its address.
- **Titlebar:** on Linux and Windows the top bar is the window's titlebar, with the menus in it and minimise, maximise or restore and close at the right; drag it to move the window, double-click it to maximise, and resize from any edge. On Linux, Preferences, General has Use the desktop's titlebar, which puts your desktop's titlebar back with the menus in a row under it. On macOS the menus stay in the menu bar at the top of the screen, and are never drawn in the window.
- **Command line:** `./formmark agents install opencode` registers FormMark with OpenCode, and `agents status` lists OpenCode and Ollama.

For developers:

- Android: `android/` is FormPDF's Kotlin and Chaquopy shell (AGP 8.13.2, Kotlin 2.2.21, Chaquopy 17.2.0, minSdk 34, arm64-v8a), `backend/formmark_android.py` its engine entry and `backend/requirements_android.txt` the complete list Chaquopy installs with `--no-deps`. `setup/build_android` builds `release-dist/formmark-0.17.0-android-arm64.apk`: the window, pydantic-core for Android, ttfautohint from formai-binaries as `jniLibs/arm64-v8a/libttfautohint.so` (the build stops while no Android release exists, unless `FORMAI_ANDROID_ALLOW_MISSING_BINARIES=1`), the staged engine, window and demos, and the notices. Signed with `FORMAI_ANDROID_*` (or `FORMPDF_ANDROID_*`), else the debug key.
- The family's shared files are copied unchanged except the Kotlin package line: `SecretKey.kt`, `Termux.kt`, `EngineProvider.kt` (no custom permission; `clear()` on stop, failed start and exit) and `backend/app/form_secrets.py`, which keeps provider keys by CONTRACTS.md C5's rule. `cryptography` and `keyring` are required dependencies now, with NOTICE rows, and the freeze collects keyring's backends.
- The engine guards what is not built for Android (skia-pathops, cffsubr, afdko, openstep-plist): `paths.available()`, `config.on_android()` and `config.not_on_android()`; font builds keep overlaps and use CFF specialisation without them. The desktop builds the same fonts as before.
- `backend/app/services/providers.py` and `backend/app/routers/assistant.py`: the provider setting in `settings.json`, keys, model lists, the endpoint chosen per OpenCode model, and the Assistant's turn with three tools (`list_commands`, `run_command`, `run_window_command`); commands that write files or open, close or replace the project are not offered.
- `backend/app/services/agent_extra.py` registers OpenCode and Ollama with the hash-locked finder at run time and names Grok Build; the dock module stays 2.3.1 and unchanged.
- `src-tauri/src/titlebar.rs` builds the main window undecorated on Linux and Windows (decorated on macOS, and on Linux when `titlebar.json` asks for the desktop's titlebar), tells the page through `window.__FORMMARK_TITLEBAR`, and adds `titlebar_get` and `titlebar_set`; the page's boot script sets the titlebar class before the first paint. A macOS menu bar that cannot be built no longer brings the in-window menus back.
- The harness pack gains `android-providers-menus`; the driving pack covers the dock's new programs, the Assistant and what Android cannot do.
- Checked: `npm ci`, `tsc --noEmit` and `npm run build`; `cargo check --locked` on Linux; the engine's selfcheck, a start on a free port, the providers routes, keys sealed without a keychain, and an Assistant turn against a stand-in provider; the MCP server's `initialize` and `tools/list` from source; the engine started as Android starts it with only `requirements_android.txt`, building a font and an icon font; `./gradlew help` and `:app:compileReleaseKotlin`, which installs every Android requirement through Chaquopy. Not run: the APK, the frozen engine, a Mac, Windows, a real keychain and live providers.

## 0.16.1

On macOS the menus are in the system menu bar, and the window buttons hold still.

For the person using it:

- **Menus on macOS:** File, Edit, View and the rest are in the system menu bar at the top of the screen, with their shortcuts, and items you cannot use yet are dimmed. The menu bar inside the window, which is the Windows and Linux one, is no longer drawn on macOS. About FormMark and Settings are in the FormMark menu.
- **The red, yellow and green buttons** stay in their place when the window is resized, focused or renamed. Before, they could jump.

For developers:

- `frontend/src/ui/native-menu.ts` is new: it builds the macOS system menu from the same `MENUS` as the in-window bar, keeps each item's enabled state in step, and falls back to the in-window bar if the system menu cannot be built. `rowOf` is exported from `menubar.ts`, and `has-native-menus` is set before first paint in a macOS window.
- The shell places the window buttons with Tauri's `traffic_light_position` in place of its own `traffic_lights::place`, which is removed with its calls.
- Checked by a type check for `aarch64-apple-darwin` and in a window presented as macOS in headless Chrome. Not run on a Mac.

## 0.16.0

A window that works at its smallest: the menus fold into More, the side panel folds by itself, and the Icon Library fits the room it has.

For the person using it:

- **Menus:** in a window too narrow for all eleven menus, the ones that do not fit are under More at the end of the bar. Before, they ran on under Undo, Redo and Search, and at the smallest window Window and Help could not be clicked.
- **Side panel:** at 900 pixels wide and under it folds to its icons by itself, and comes back when the window is wider. At the smallest window it no longer disappears.
- **Icon Library:** the search box, the filters and the icons keep clear of the panel at the right in a small window, where they ran under it. The filters take fewer rows at every size, so more icons show.
- **Icon Library:** the panel at the right stays empty until you choose an icon. It showed an empty picture and buttons that did nothing.
- **Glyph editor:** an icon set, or a font with one master, no longer shows a Masters section with nothing in it, and "Fix order, starts and directions" shows only for a glyph whose masters disagree.
- **Kerning:** opens with letters your font has. A font with few of the letters in the usual line of words opened on a nearly blank canvas.

For developers:

- `MenuBar` keeps a More button after the last menu and fits the bar from a `ResizeObserver` (`fit`, `near`, `byLetter` in `ui/menubar.ts`); a folded menu is `hidden` and listed under More from its own definition.
- `.ui-main` is a size container named `ui-main`; the Icon Library's columns and filter bar are container queries on it. The side panel's hide rule is `max-width: 719px`, and the first-paint script folds the panel at `innerWidth <= 900`.
- `.ui-insp [hidden] { display: none; }` replaces the per-part list in `styles/canvas.css`.

## 0.15.0

FormDeck's Home, a side panel that folds to a minirail, and the family's Preferences.

For the person using it:

- **Side panel:** the sidebar looks as FormDeck's does, with Local only above Preferences and Help at its foot. The handle on its edge folds it to a minirail of icons, and FormMark remembers which you chose.
- **Home:** laid out as FormDeck's: the greeting with Open or Import and Icon Library beside it, the Make icons and type card with the formats FormMark opens and New Icon Set, New Font and Use your agent, then your recent projects and the three demos as cards.
- **Preferences:** two floating panels joined by a wire, as in the other Form apps: the sections at the left, and at the right General (the applications menu entry and Reset), Interface (the 26 themes as swatches, ten accents and a custom one, and the interface size), Agents (the agent dock, Follow Agents and outside agents) and Network (what FormMark sends). The section list folds to icons.

For developers:

- `ui/prefs.ts` and `styles/prefs.css` replace `ui/settings.ts`; the command keeps its id `app.settings`, and `app.preferences_network` opens it at Network.
- `data-side="rail"` on the root, set by the first-paint script from `formmark.side`, folds the side panel; `--panel-w` is 232px and `--minirail-w` 56px. New tokens `--accent-wash`, `--sheen` and `--sheen-tile`.
- The README's screens are new.

## 0.14.0

The family's standard: FormMark's window, agents and README now match the other Form apps.

For the person using it:

- The family's window: FormMark's mark and name at the top left (a click goes Home), the page's name in the top bar, and a sidebar of pages (Home, the Icon Library, Commands), the open project's steps (Font Info, Kerning, Feature Code and Build Font for a font; Build Icon Font and Export Icons for an icon set; Save), Create, Preferences and Help. The old side panel that listed every command is gone; Commands is a page of its own with a filter.
- Home greets you by the time of day and starts an icon set or a font, or opens a file, from one card above the demos.
- Settings is called Preferences, as in the other Form apps.
- The first paint is already FORM-DARK, or the look you chose, and text on the accent colour stays readable in every theme. The theme once named after another product is now Harbor Dark.
- `./formmark grok` starts Grok here with FormMark attached, like the other four agent programs.
- On Windows, a terminal tab in the agent dock starts your own shell, falling back to PowerShell, and every agent program starts through the family's program finder, so a program installed in any usual place is found.
- The README follows the family's structure, with the icon and new pictures of 0.14.0.

For developers:

- `ui/sidebar.ts` and `ui/commands-page.ts` replace `ui/side-panel.ts`; `ShellHosts` gains `title` and `nav`. Pages take turns through the `formmark:view` event. Modules that load before `project-view.ts` must not import the canvas (see the frontend's HASHOUT log).
- `backend/app/services/batch_words.py` removed: program starts use `agent_lookup.start_argv` with the finder 1.2.0, and `setup/agent_launch.py` is the template's.
- `setup/grok` and `setup/grok.bat`; the agents manifest, `AGENTS.md` and the dock name five programs.
- `--accent-contrast` in the tokens and in each saved look; `data-look` on the root before the first paint.
- `apps/formmark.json` catalog state `live`; `apps/products-row.json` status `available`, with the hue and the Linux minimum.
- Wiki: Getting started describes the window; the harness's add-pane guide describes the sidebar.

## 0.13.0

The release phase: demos, accessibility, the window's security policy, notices and new ports.

For the person using it:

- Three demo projects on the start screen, with pictures FormMark drew: the demo icon set, Demo Sans (a two-master Latin font on a weight axis) and Demo Duo. Each opens as an unsaved copy, so the demo itself never changes.
- `assets/demo/web/index.html` shows the demo fonts in any browser, straight from disk: Demo Sans along its weight axis and the demo icon font by class and by ligature.
- FormMark now uses window 5440 and engine 8440, because another Form app took 5430 and 8430. Bookmarks to the old address need the new port.
- Screen readers hear a message raised inside an open dialog, such as a failed build, from the dialog itself.
- The start screen no longer jumps as it loads.

For developers:

- The engine serves the window with a Content-Security-Policy (the desktop window loads from the engine, so Tauri's policy only covered the splash): hashed inline script, WebAssembly for HarfBuzz, inline styles for xterm, connections to this engine only.
- `project.demos` and `project.open_demo`; the frozen engine carries `assets/demo`. 161 commands and 168 MCP tools in all.
- `THIRD-PARTY-NOTICES.txt`, written by `setup/notices.py` and checked in CI, which also fails on any GPL or AGPL licence in what ships. Every npm package, Python distribution and Rust crate vetted for this version (8, 53 and 469).
- User Timing marks `formmark:ready`, `formmark:glyph-open` and `formmark:project-paint`.
- The Linux bundle lists every icon size; the registry entry and FormPortal row name `.fmark`.
- Wiki pages: MCP tools, Formats and The project folder.

## 0.12.0

Agents in depth.

For the person using it:

- Anything an agent does that writes files (a build, an icon export, installing a test font, saving, exporting or restoring the library) asks you every time, with every argument shown, even when you have allowed agents or the agent runs in a dock tab.
- An agent can make hundreds of changes as one step: one question to you, one undo.
- The window follows an agent to the glyph it changes while you are not working in it: the grid scrolls to the glyph and rings it, or the canvas opens it. View, Follow Agents turns it off.
- `./formmark agents remove` takes FormMark out of Claude Code, Codex, Cursor, Antigravity and Grok, keeping a backup of every file it changes.

For developers:

- MCP: `formmark_batch` (up to 500 steps, one undo step, all or nothing); prompts `make_icon_set`, `space_font` and `build_release`; resources for any glyph as SVG, glyphs as PNG at eight sizes and a proof page; example arguments on every command tool and `writes_files` in `formmark_list_commands`; failed calls answer `fix` beside `error`.
- Four new read commands: `agent.glyphs`, `agent.kerning`, `agent.metrics` and `agent.window`; 159 commands and 166 MCP tools in all. `POST /api/window` carries the window's state.
- CLI: `batch`, `prompt` and `resource`.
- Skill packs: `formmark-type-design` and `formmark-icon-design`; `formmark-driving` 0.12.0; every pack passes the skill validator with no failure. `agents install` copies all three operating packs. `agents sync` writes AGENTS.md's tool surface from the catalogue.

## 0.11.0

Build and export.

For the person using it:

- File, Build Font (Ctrl+B, Command+B): OTF and TTF per master or named instance, variable TTF and CFF2, WOFF and WOFF2, after a check of the project; automatic hinting (otfautohint for CFF, ttfautohint fetched on request for TrueType); COLR v0 or v1 colour tables; Install for testing.
- File, Build Icon Font (Ctrl+Alt+B, Command+Option+B): an icon font whose code points never change between builds, with ligature words, colour, CSS, a code point JSON and a searchable HTML cheatsheet.
- File, Export Icons (Ctrl+Shift+E, Command+Shift+E): SVG, PNG, WebP, JPEG, PDF, ICO, ICNS, an Xcode asset catalogue, Android vectors and adaptive icons, SF Symbols templates, TypeScript, React, Vue and Svelte components, an SVG sprite and web favicons; sizes, scales, naming, colour, a place on the axes, zipping and presets.
- The export basket: Add to basket in the icon library, then export icons from many sets at once, with credits.

For developers:

- `app/build/` (validation, fonts, hinting, colour, icon fonts, jobs, test installs) and `app/export/` (records, rasterizing, every format).
- 11 new commands: `build.validate`, `build.hinters`, `build.font`, `build.iconfont`, `build.verify`, `build.install`, `build.uninstall`, `export.icons`, `export.basket`, `export.presets`, `export.preset`. 155 commands and 161 MCP tools in all.
- New pins: ufo2ft 3.11.0, afdko 5.0.1, Pillow 13.0.0; the freeze collects them. `app/data/ttfautohint-licence.json` is the record downloads are checked against.
- The driving pack gains a build-and-export sub-skill.

## 0.10.0

Masters, axes and variable fonts.

For the person using it:

- Font, Axes and Masters (Ctrl+Alt+A, Command+Option+A): add Weight, Width, Optical size, Slant, Italic or custom axes; draw an axis's avar curve; add masters as copies or interpolations; extrapolate a Light or a Black; name instances and choose whether each exports as a static font and in the variable font; see the STAT names.
- A master menu in the font view and the canvas: the grid, the canvas, kerning and the preview show and edit the master you choose.
- Compatibility: a check for contours, points, curves, components and anchors, with one-button fixes for contour order, start points and directions, and warnings where smooth curves kink between masters; on the canvas for the open glyph too.
- Axis sliders on the canvas draw the interpolated outline over the master; the text preview sets the line at any place or named instance, with widths and kerning interpolated.
- Alternate layers that switch along an axis (exported as feature variations) and intermediate layers for one glyph between masters.
- Kerning per master.
- Icon, Weight Axis and Optical Sizes: stroke icons at every weight and size from one drawing.
- A Light and Bold demo family in `assets/demo/`.

For developers:

- `app/doc/interp.py`: interpolation through fontTools' variation model with mappings and extrapolation, the compatibility check, fixes and instances.
- The designspace keeps axis maps, instances, rules and intermediate layers, and builds unchanged in fontmake.
- 24 new commands: `axis.add`, `set`, `remove`, `set_map`; `master.add`, `extrapolate`, `remove`, `set`; `instance.add`, `set`, `remove`; `font.axes`; `interp.check`, `fix`, `glyph`, `previews`, `preview_binary`; `layer.add_alternate`, `remove_alternate`, `add_intermediate`, `set_intermediate`, `remove_intermediate`; `icon.weight_axis`, `icon.optical_sizes`. 144 commands and 150 MCP tools in all.
- The driving pack gains a variable-fonts sub-skill.

## 0.9.0

Kerning and OpenType features.

For the person using it:

- Kerning, Kerning Groups: left and right side groups as cards; drag glyphs onto a group or onto New group, take them out with a click, rename in place.
- Kerning, Kerning (Ctrl+Alt+J, Command+Option+J): real words shaped in your font with kerning applied live. Click between two glyphs, then kern with Alt and the arrows (5 units, Shift for 1, Ctrl or Command for 50), drag the second glyph, or type a value. The bar shows whether the value comes from groups, an exception or a glyph pair; make exceptions and lock pairs there or from a right-click menu. Word lists in twelve languages; Arabic and Hebrew kern right to left.
- Kerning, Kerning Pairs: every pair in a table with sort, filter, editing in place and bulk set, add, scale, lock and delete; it stays smooth with tens of thousands of pairs. Scale all kerning, or copy it between masters.
- Proposals by rule, never applied unasked: Propose Spacing in the spacing view, Propose Kerning in the pairs table and the pair menu.
- Features, Feature Code (Ctrl+Alt+F, Command+Option+F): an editor for OpenType feature code with colours, completion of glyph and class names, and compiling as you type with errors on their line.
- Generated features, kept up to date: kern, mark and mkmk, liga and dlig, case, small caps, fractions, figure sets, superiors and inferiors, slashed zero, stylistic sets with names, Arabic positional forms and language systems. Turn any off, or lock one into your code to edit.
- The text preview shows the font's features as chips to turn on and off.
- Icon sets: a ligature word per icon (its name by default), so the icon font types icons from words.

For developers:

- `app/doc/kerning.py` (groups, resolution, outline profiles and the proposal rules), `app/doc/features.py` (feature generation and assembly), `app/doc/words.py`; `compile.build_font` reports feature errors on the person's line.
- 23 new commands: `kern.list`, `resolve`, `set`, `adjust`, `lock`, `bulk`, `groups`, `group`, `rename_group`, `copy_master`, `scale`, `words`; `assist.space`, `assist.kern`; `features.get`, `set`, `check`, `generate`, `lock`, `set_generate`, `set_name`, `set_languages`; `icon.set_ligature`. 120 commands and 126 MCP tools in all.
- Feature settings are kept in the UFO lib as `ai.formmark.features`; groups and kerning stay UFO's own.
- Kerning, group and feature edits reach the window as a type change without reloading glyphs.
- The driving pack gains a kerning-and-features sub-skill.

## 0.8.0

The font core.

For the person using it:

- A bar above a font's glyph grid: search by name, filter by category, script, colour mark, components only, empty or not exported, change the cell size, and switch to a table of Unicode, category, script, width and sidebearings.
- Font, Font Info (Ctrl+Alt+I, Command+Option+I): names, designer, licence, version, weight and width classes, vertical metrics with OS/2 and hhea, italic angle, underline and stems, saved as you type; one button sets OS/2 and hhea from the metrics.
- Glyph info in the inspector: category and script, colour mark, export, a note and metrics keys; left and right sidebearings can be typed.
- Font, Character Sets: what the font has and lacks of Latin Basic, Latin-1, Latin Extended-A, B and Additional, Greek, Cyrillic, Hebrew, Arabic, punctuation, currency and figures, and one button to add the missing glyphs, with accented letters built from their parts.
- Font, Spacing (Ctrl+Alt+K, Command+Option+K): control strings like nnonoo and HHOHOO with sidebearings shaded; select a glyph and type its sides or nudge them with Alt and the arrows.
- Metrics keys such as `=n`, `=|d` and `=o+10`, followed at once through chains; Font, Apply Metrics Keys respaces the whole font.
- Font, Sidebearings and Widths (Ctrl+Alt+M, Command+Option+M): set or add to many glyphs' sides and widths at once, and make figures tabular.
- Font, Text Preview (Ctrl+Alt+P, Command+Option+P): text shaped by HarfBuzz with the font's features and kerning, Arabic joining and right-to-left and mixed text, size, tracking, line height, feature switches, samples in seven scripts, a waterfall, any installed font to compare, and a proof to save as PDF. Editing a glyph updates it in the preview straight away.

For developers:

- New commands: `font.get_info`, `font.glyphs`, `font.charsets`, `font.charset_report`, `font.add_glyphs`, `font.set_metrics`, `font.apply_metrics_keys`, `font.set_tabular`, `font.preview_binary`, `font.system_fonts`, `font.reference_binary`, `glyph.set_metrics`, `glyph.set_metrics_keys` and `glyph.set_info`. 97 commands and 103 MCP tools in all.
- `.fmark` and UFO carry colour marks as `public.markColor`, the export flag as `public.skipExportGlyphs` and metrics keys in the glyph lib; font info keeps UFO's field names.
- `app/doc/charsets.py` and `app/doc/compile.py` (the shaping-only preview font, about 70 ms for 6,000 glyphs).
- The window adds harfbuzzjs 1.6.4 and bidi-js 1.1.0 (both MIT), loaded only when the preview opens.
- The driving pack gains a font-basics sub-skill.

## 0.7.0

The icon library.

For the person using it:

- Window, Icon Library (Ctrl+Shift+L, Command+Shift+L on a Mac): every icon you have in one place, with ten open icon sets built in, 38,971 icons from Lucide, Tabler, Phosphor, Bootstrap Icons, Heroicons, Iconoir, Remix Icon, Solar, Boxicons and Myna UI.
- Search by name, tag, description and category in a few milliseconds, with "exact phrases", -exclusions and filters for set, tag, style, category, licence, starred icons and name patterns; recent searches are kept.
- Sets in groups (drag them between groups), smart sets that fill themselves from a saved search, stars, recently used icons, tags and descriptions.
- Four preview sizes on six backgrounds, a quick preview on Space, and a grid that stays smooth through tens of thousands of icons.
- Place an icon in the open icon set, or open an editable copy on the canvas; copy it as SVG, JSX, a data URI, its name or PNG; drag it out as SVG or PNG; export a set or a search to a folder.
- Every icon shows its licence; Solar icons show the credit their licence asks for, which About lists too.
- Import folders of SVG and PNG icons (with Finder tags), icon fonts, SVG sprites and PNG sprite sheets, and add your open project to the library.
- Similar icons by shape, and duplicates by geometry.
- The library backs itself up daily; back up and restore from the sidebar.
- Colour icons now show in colour in the glyph grid.

For developers:

- `backend/app/library/`: the SQLite and FTS5 index, the bundled corpus (from IcoLab's data, without the LobeHub logos and the Customized set), imports, shape signatures and backups.
- New commands: `library.search`, `status`, `sets`, `get`, `get_svg`, `recent`, `tag`, `star`, `smart_set`, `delete_smart_set`, `smart_icons`, `set_info`, `import_folder`, `import_font`, `import_sprite`, `add_project`, `remove_set`, `duplicates`, `similar`, `add_to_set`, `export`, `backup`, `backups` and `restore`. 83 commands and 89 MCP tools in all.
- MCP resources: library icons as `formmark://library/SET/NAME.svg`.
- The freeze carries the corpus; NOTICE lists each bundled set; the driving pack gains an icon-library sub-skill.

## 0.6.0

The icon studio.

For the person using it:

- Icon sets have a style: grid, padding, stroke width, caps, joins and corner radius in grid cells, set once and shared by every icon.
- Live stroke icons: draw the centre lines and FormMark draws the stroke around them while you drag; change the set's stroke width and every icon follows. Expand a stroke into plain contours when you want to edit the outline itself.
- Guide overlays: keylines from the padding, the Apple app icon grid and squircle mask, Material and Google Play keylines, golden circles, thirds and diagonals.
- The icon at 12 to 64 pixels on dark and light, in ink or accent, and a pixel grid preview at 16 to 48 pixels, both live while you edit.
- Drop SVG files on the window (or Icon, Import SVG Icons) to make one icon each, named from the SVG's title or file name, with transforms, arcs and references resolved and editor leftovers removed. All-stroke SVGs come in as live strokes.
- Trace a picture into an icon, in one colour or as colour layers, and draw text from any installed font as outlines.
- Colour icons: colour layers in palette colours, palette swatches to edit, recolouring, alternative palettes, and an eyedropper on the canvas.
- Outline and filled variants, linked to each other.
- Check Icon Set names icons whose stroke width, padding or grid fit differ from the set, and empty icons.
- Corner components: draw a corner shape once as `_corner.something` and add it to, or cut it from, any corners.
- A demo set of 20 icons in `assets/demo/`.

For developers:

- Icon style in the project's `icons` settings; each icon's own data (`stroke`, `layers`, `variantOf`, `variants`, `layerOf`) in the glyph lib as `ai.formmark.icon`.
- New engine modules: `svgimport.py`, `trace.py` (ported from IcoLab, with a pure-Python PNG reader) and `textoutline.py`; corner components in `paths.py`.
- New commands: `icon.settings`, `icon.set_grid`, `icon.set_style`, `icon.set_stroke`, `icon.set_source`, `icon.import_svg`, `icon.fonts`, `icon.text`, `icon.variant`, `icon.check_set`, `icon.svg`, `icon.set_palette`, `icon.swap_palette`, `icon.add_layer`, `icon.set_layer_colour`, `icon.recolour`, `icon.trace`, `icon.layers` and `path.apply_corner`. 59 commands and 65 MCP tools in all.
- MCP resources: every icon of the open set as `formmark://icon/NAME.svg`.
- The project summary carries the icon set's style and cell size; the formmark-driving pack gains an icon-sets sub-skill.

## 0.5.0

Path operations, components and anchors, and a gold accent.

For the person using it:

- A Path menu: Remove Overlap (Ctrl+Shift+O, Command+Shift+O on a Mac), Union, Subtract, Intersect and Exclude, Correct Path Direction (Ctrl+Shift+R), Add Extremes, Remove Redundant Points, Simplify, Offset Outline, Outline Stroke with caps, joins and dashes, Round Corners with a smooth option, Ink Trap and Slant with rotation correction. Curves stay curves.
- Offset, stroke, simplify, corners, ink traps and slant show their result on the canvas as you change the numbers, before you apply them.
- The knife (K) cuts an outline along a line into pieces that meet exactly.
- Align contours to each other, or one contour to the glyph's width and height, and distribute three or more evenly.
- Build Composite makes accented glyphs from their parts: Aacute from A and acutecomb, placed by anchors. Composites follow every later change to their parts, in the grid and on the canvas.
- Anchors show on the canvas, and the inspector adds, renames, moves and removes them, lists a glyph's components (click one to open it) and aligns them.
- FormMark's colour is now gold. A look saved with the old default green changes to gold; an accent you picked yourself is kept.
- Escape that closes a menu no longer also leaves the glyph.

For developers:

- `backend/app/doc/paths.py`: path geometry on skia-pathops 0.9.2 (BSD-3-Clause), the library ufo2ft removes overlaps with, plus FormMark's own direction, extremes, redundant points, simplify, fillets, ink traps, slant and knife. Each answers in under 50 ms on DejaVu Sans' largest glyph (1213 points).
- New engine commands: `path.remove_overlap`, `path.boolean`, `path.correct_direction`, `path.add_extremes`, `path.remove_redundant`, `path.simplify`, `path.offset`, `path.stroke`, `path.round_corners`, `path.ink_trap`, `path.slant`, `path.knife` and the read-only `path.preview`; `glyph.add_component`, `glyph.set_components`, `glyph.users`, `glyph.set_anchors`, `glyph.add_anchor`, `glyph.align_components` and `glyph.build`. 40 commands and 46 MCP tools in all.
- The window's store refreshes every glyph that uses a changed glyph as a component, through any depth.
- The freeze collects `pathops`; NOTICE lists skia-pathops and Skia.
- The formmark-driving pack gains a paths-and-composites sub-skill.

## 0.4.0

The canvas: draw and edit icons and glyphs by hand.

For the person using it:

- Double-click a glyph (or press Enter) to open it on the canvas, with its metric lines, width, the icon grid, rulers and an inspector. Page Up and Page Down step through the glyphs.
- Tools: select, pen, curvature, rectangle (with rounded corners), ellipse, polygon and star, measure, hand and zoom, each on one key.
- The measure tool reads a line's length and angle and the thickness of every stem it crosses.
- Points: smooth, corner and tangent points; harmonize smooth points for even curvature (G2); circle and squircle curve tension; add, delete, join, open and close contours, set the start point, reverse direction, duplicate contours, and decompose components.
- Move points with the arrows by 1, 10 or 100 units, scale the selection with its box and grips, and rotate, scale, skew or flip it from the inspector.
- Points snap to the metric lines, the width, guides, other points and the icon grid. Drag guides out of the rulers.
- Outline, fill and preview views, node sizes, other glyphs in context, and a tracing image from your computer.
- Copy contours as SVG for other apps, and paste SVG from them.
- Every gesture is one undo step, in the same history agents use.
- Help, Keyboard Shortcuts lists every key.

For developers:

- `frontend/src/ui/canvas/`: geometry on the engine's own point lists, a camera, snapping, the editor with one SVG group per layer and pooled nodes, the tools, rulers and guides, context glyphs, the inspector, and the mount with keys and the clipboard. A gesture commits once with `glyph.set_outline`.
- New engine commands: `glyph.set_guidelines`, `glyph.paste_svg` (path data or a whole SVG, optionally fitted to the em by its viewBox) and `glyph.decompose`; `glyph.get` also answers the components' outline.
- The project summary carries the x-height and cap height.
- A drawing chapter in the wiki.

## 0.3.0

FormMark gets its own document: icon sets and fonts, kept as `.fmark` projects, and its new official icon.

For the person using it:

- The new FormMark icon everywhere: the app, the splash, the browser tab, the side panel and About.
- Make an icon set (on a square grid) or a font with File, New Icon Set or New Font, and save it as a `.fmark` project. Inside is a UFO for each master and, for a font with axes, a designspace, so other font tools open your work too.
- File, Open or Import opens a `.fmark` project, or brings in a UFO, designspace, Glyphs file (`.glyphs` or `.glyphspackage`) or an OTF, TTF, WOFF or WOFF2 font as a new project. TrueType outlines can stay quadratic or become cubic.
- A grid of every glyph, drawn at one scale, that loads as you scroll; a font of 6000 glyphs opens in a few seconds. Add a glyph by name or Unicode value; a known name like Eacute gets its Unicode value by itself. Arrows move between glyphs and Delete removes one.
- Every change to a glyph or the font info is one undo step. Unsaved work survives FormMark stopping: the project opens again with its changes and its undo history.
- Opening, making or closing a project never drops unsaved changes without asking.
- On the desktop, choose files and folders with the system's own dialogs, and open `.fmark`, `.glyphs` and `.designspace` files from your file manager.
- Agents in the dock can make, open, import and save projects, add, rename, duplicate and delete glyphs, set Unicode values, widths and font info, and draw any outline from SVG path data or points.

For developers:

- `backend/app/doc/`: `model.py` (the project as plain data), `outline.py` (fontTools pens, SVG in and out, exact quadratic to cubic), `project.py` (an undo journal of the paths each command touched, events naming them, the open project kept on disk) and `fmark.py` (the `.fmark` format and every importer).
- 17 commands replace the template's note commands: `project.*`, `glyph.*` and `font.set_info`. `session=True` marks commands that replace or save the whole project and are not undo steps.
- `GET /api/doc/glyphs?names=` gives outline previews with each glyph's summary; live `doc` events carry the changed paths.
- fontTools 4.61.1, ufoLib2 0.19.1 and glyphsLib 6.17.2 are pinned; the freeze collects their submodules and data.
- `open_paths.rs` hands paths from the command line, a second launch or the Finder to the window; `.fmark`, `.glyphs` and `.designspace` are associated with the app.
- The driving skill pack covers projects and glyphs; the MCP smoke script makes a project and adds a glyph, and now allows the tools it calls.

## 0.2.0

FormMark takes on the parts every Form app shares, so it looks, starts and works with agents the way the rest of the family does.

For the person using it:

- A menu bar: File, Edit, View, Glyph, Font, Icon, Window and Help. A long menu never covers the bar, is at most three quarters of the window tall, and shows a small fade and pill at its bottom while more rows are below. Glyph, Font and Icon say what will fill them; they fill as the canvas, the font view and the library arrive.
- Settings (File, Settings, or Ctrl and comma; Command and comma on a Mac): interface size from 50 to 200 percent, the 26 family themes with FORM-DARK as the start, and the accent colour, with Default green to go back. The interface size is kept for the next start and the smallest window grows with it.
- View, Zoom In, Zoom Out and Actual Size change the size of the whole interface. They have no keys, because the canvas will use those keys for its own zoom.
- Grok joins Claude Code, Codex, Cursor and Antigravity in the agent dock. Grok needs a SuperGrok or X Premium+ plan to sign in; FormMark works the same without it.
- Window, Install an agent program runs a missing program's own installer in a dock tab, where you see every line, and opens the program when it ends.
- Claude Code tabs start with FormMark connected even when the note it is given is long, and a tab that restarts gets a new key.
- On Linux, the AppImage adds FormMark to your applications menu, tells you once, and lets you remove it then or later in Settings. FormMark's own Wayland libraries are set aside when they would stop the window from opening.
- On Windows, the installer ends a running engine before it replaces it, and a second engine never fights the first for the port.
- Help, About FormMark shows the version and the licence. The side panel starts with the FormMark name and mark.

For developers:

- The agent dock module is 2.3.1 and the shared finder `agent_lookup.py` is 1.2.0, both byte for byte; `agents check` holds both to their hashes.
- `./formmark agents install` registers the server with five programs, Grok through `~/.grok/config.toml`; `POST /api/agents/install` runs a program's installer in a dock tab.
- The engine lock records the shell's process and both start times, so a leftover engine is ended and a busy one is refused.
- `src-tauri/windows/hooks.nsh`, `system_wayland.rs`, `desktop_entry.rs` and `ui_scale.rs` come from the family as they ship there.
- `menubar.ts` follows FORM-MENU-OVERLAP-FIX 1.2.0: `openUnder`, `menuCap`, `barFloor` and the more-below hint.

## 0.1.0

The first version of FormMark: its foundation, under its own name. The drawing canvas, the icon library and font building come in the versions that follow.

For the person using it:

- FormMark's own window, icon and splash, in its accent green, with dark text on green buttons and a darker green in the light theme so every label stays readable.
- The engine on your computer and the window on your screen, on FormMark's own ports (window 5430, engine 8430), which no other Form app uses.
- An agent dock in the window, and an MCP server, so an agent program can work in the same engine you do. For now the document it keeps is the family template's list of notes: add a note, remove one, clear the list.
- Nothing is sent over the network.

For developers:

- `./formmark` boots the engine on 127.0.0.1:8430 and the window on http://localhost:5430; `install`, `install-desktop`, `desktop dev`, `desktop build`, `doctor`, `mcp`, `cli`, `agents`, `build`, `serve`, `freeze`, `clean` and `version` work on macOS, Linux and Windows (`formmark.bat`).
- One command catalogue in the engine feeds the MCP tools, the command line and the driving skill pack's reference; `./formmark agents sync` writes `agents/manifest.json` and the mirrors, and `agents check` fails on drift.
- `ci.yml` type-checks and builds the window, compiles, self-checks and probes the engine, checks the scripts and runs `agents check`.
- `apps/formmark.json` and `apps/products-row.json` propose the registry entry and the portal row.
- One layer scale in `tokens.css` for the canvas, panels, menus, dialogs, drags and toasts, and `setup/check_layers.py` in CI so no `z-index` leaves it.
- `docs/ARCHITECTURE.md`, `docs/PORTS.md`, `PROVENANCE.md` and the wiki in `.docs/wiki`.
