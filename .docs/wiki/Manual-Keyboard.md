# Keyboard shortcuts

Every key FormMark binds, from its command list (`frontend/src/ui/shortcuts.ts` shows the same in Help > Keyboard Shortcuts, **Ctrl+/**). Keys are for Windows and Linux; on macOS use `Cmd` for `Ctrl` and `Option` for `Alt`. Part of the [[User-Manual]].

## Commands

| Key | Command | Key | Command |
| --- | --- | --- | --- |
| `Ctrl+N` | New Icon Set | `Shift+Ctrl+N` | New Font |
| `Ctrl+O` | Open or Import | `Ctrl+S` | Save |
| `Shift+Ctrl+S` | Save As | `Ctrl+K` | Search Commands |
| `Ctrl+Z` | Undo | `Shift+Ctrl+Z` | Redo |
| `Ctrl+B` | Build Font... | `Alt+Ctrl+B` | Build Icon Font... |
| `Shift+Ctrl+E` | Export Icons... | `Alt+Shift+Ctrl+B` | Batch Export... |
| `Shift+Ctrl+Y` | Actions... | `Alt+Ctrl+S` | Saved Selections... |
| `Alt+Ctrl+I` | Font Info... | `Alt+Ctrl+G` | Generate Glyphs... |
| `Alt+Ctrl+A` | Axes and Masters... | `Alt+Ctrl+M` | Sidebearings and Widths... |
| `Alt+Ctrl+K` | Spacing | `Alt+Ctrl+P` | Text Preview |
| `Alt+Ctrl+J` | Kerning | `Alt+Ctrl+F` | Feature Code |
| `Alt+Ctrl+R` | Scripting | `Shift+Ctrl+L` | Icon Library |
| `Ctrl+,` | Preferences | **Ctrl+/** | Keyboard Shortcuts |
| `Ctrl+J` | the agent dock | | |

## Canvas tools

| Key | Tool | Key | Tool |
| --- | --- | --- | --- |
| `V` | Select and move points | `P` | Pen: click for corners, drag for curves |
| `C` | Curvature: click smooth points | `N` | Pencil: draw freehand, or over an outline to redraw it (`Shift` for a straight line) |
| `B` | Brush: a filled stroke that follows pen pressure | `F` | Polygon: click corners, drag smooth points |
| `R` | Rectangle (`Shift` square, `Alt` from centre) | `E` | Ellipse (`Shift` circle, `Alt` from centre) |
| `Y` | Polygon and star | `M` | Measure distances and stems |
| `K` | Knife (`Shift` for 45 degrees) | `H` | Hand (or hold `Space`) |
| `Z` | Zoom (`Alt`-click out, drag an area) | | |

## On the canvas

| Action | Keys |
| --- | --- |
| Nudge selected points by 1, 10 or 100 units | arrow keys, with `Shift`, or `Shift` and `Ctrl` |
| Select every point | `Ctrl+A` |
| Flip the selection left to right | `W` |
| Flip the selection top to bottom | `E` with something selected (with nothing selected it is the Ellipse tool) |
| Ellipse tool while something is selected | `Shift+E` |
| Turn, scale or slant the selection | hold `T`, `S` or `L` and drag, with `Shift` for steps, `Escape` to cancel |
| Delete selected points | `Delete` |
| Smooth or corner point | double-click the point |
| Pull handles out of a point | hold `Alt` and drag the point, with `Shift` for 45 degree steps |
| Slide a point along its outline, keeping the shape | hold `Alt` and `Shift`, then drag the point |
| Move both handles of a selected curve together | drag its dashed Tunni line, with `Shift` to even them out |
| Balance the handles of a selected curve | double-click its Tunni line |
| Add a point on a segment | `Alt`-click the segment |
| Move without snapping | hold `Ctrl` while dragging |
| Next or previous snap suggestion | `Tab`, `Shift+Tab` while dragging |
| Snap to one kind only | `1` to `9` while dragging, `0` for all |
| Measure the drag | press `Alt` once the drag has started |
| Thickness or segment angle under the pointer | Measure tool, or hold `Alt` |
| Measure line at 0, 45, 90 degrees or the italic angle | Measure tool, hold `Shift` while dragging |
| Constrain to horizontal or vertical | hold `Shift` while dragging |
| Make a guide hold the points on it, or let them go | double-click the guide |
| Move a guide without the points it holds | hold `Ctrl` and drag the guide |
| Redraw part of an outline | Pencil (`N`), from the outline back to it; `Ctrl` draws a new contour |
| Pan | `Space` and drag, the middle button, or scroll |
| Zoom at the pointer | `Ctrl` and scroll |
| Zoom in, out | `Ctrl+=`, `Ctrl+-` |
| Fit glyph, zoom to selection, 100 percent | `Ctrl+0`, `Alt+Ctrl+0`, `Ctrl+1` |
| Finish the pen or curvature contour | `Enter` or `Escape` |
| Clear the selection, then leave the canvas | `Escape` |
| Previous or next glyph | `Page Up`, `Page Down` |
| Duplicate contours | `Ctrl+D` |
| Copy, cut and paste as SVG | `Ctrl+C`, `Ctrl+X`, `Ctrl+V` |

## In the Icon Library

Arrow keys move through the icons, `Space` shows a quick preview at six sizes, `Enter` places the icon in the open set, a double-click places it and edits the copy, and dragging an icon to another app gives it as SVG.

## Keys FormMark leaves to the system

FormMark does not bind the keys the system keeps, such as `Ctrl+Q`, `Ctrl+W`, `Ctrl+H`, `Ctrl+M` and `Ctrl+Tab`.
