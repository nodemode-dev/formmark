# Icon library

The icon library keeps every icon you have in one searchable place: ten open icon sets that come with FormMark (38,971 icons), folders, icon fonts and sprites you import, and your own projects. Open it with Window, Icon Library (Ctrl+Shift+L, Command+Shift+L on a Mac); Escape closes it.

The library lives in FormMark's data folder, apart from your projects. Nothing in it leaves your computer.

## Searching

Type in the search box. Words match the start of names, tags, descriptions and categories, so `arrow left` finds arrow-left, arrow-left-circle and more.

| Write | To |
| --- | --- |
| `"arrow left"` | match the exact words |
| `-circle` | leave out icons with that word |
| `set:lucide` | look in one set, by its id or name |
| `tag:arrow` | icons with that tag |
| `style:fill`, `category:weather`, `licence:MIT` | filter by style, category or licence |
| `starred:yes` | only starred icons |
| `name:/^arrow-.*-left$/` | names matching a regular expression |

The style, category and licence menus filter too. Recent searches are offered as you type. Exact name matches come first, then names that start with your words.

## Browsing

- The sidebar lists All icons, Starred, Recently used, your smart sets and every set by group. Drag a set onto another group to move it there. Double-click a set to change its name, licence, licence link, the credit it needs, notes and group, or to remove an imported set (your files stay where they are).
- Choose the preview size (24, 32, 48 or 64 pixels) and background (dark, panel, light, white, accent or a checkerboard) above the grid.
- Arrows move through the icons; Space shows a quick preview at six sizes on dark and light.

## Smart sets

A smart set is a saved search that fills itself: New smart set, give it a name and rules in the search language, like `tag:arrow set:lucide`. Icons that match later join it on their own. Double-click a smart set to change its rules or delete it.

## Using an icon

- **Place in open set** (or Enter) copies the icon into the open icon set as an editable icon, fitted to the artboard. Icons drawn with one stroke width come in as live strokes. **Edit a copy** (or a double-click) also opens it on the canvas.
- **Copy SVG, JSX, data URI, name or PNG**. JSX is a small React component.
- Drag an icon out of the grid to another app or the desktop, as SVG or as PNG at the chosen size.
- **Export these icons** writes the set, smart set or search on screen to a folder as SVG files.
- Star icons to keep them first in searches; add tags and a description to find them later.
- **Similar icons** lists icons shaped like the selected one; **Duplicates in this set** lists icons with the same geometry under different names.

## Licences and credit

Every icon shows its set's licence, and its link, in the detail pane and in its tooltip. Solar icons need visible credit: "Solar icons by 480 Design (CC BY 4.0)". FormMark shows it with each Solar icon, when you place one, and in About. The bundled sets and their licences are listed in `NOTICE.md`.

## Importing

- **Import folder**: every SVG and PNG icon in a folder and its subfolders. Subfolder names and Finder tags become tags. PDF icons are not read yet; export them as SVG first. From an SVG, a sprite's too, only the drawing is kept: scripts, links, outside pictures and editor data are removed.
- **Import icon font**: an OTF, TTF, WOFF or WOFF2 icon font becomes one icon per character, with its name and codepoint.
- **Import sprite**: an SVG sprite of `symbol` elements, or a PNG sprite sheet with the cell size after the path.
- **Add open project**: every drawn icon or glyph of the open project becomes a set you can search beside the others.

## Backups

The library backs itself up once a day while it holds anything of your own, and Back up library makes one now. The last ten are kept. Restore a backup puts one back, after backing up the library as it is.

## For agents

Agents search with `library.search`, read with `library.get` or the resource formmark://library/SET/NAME.svg, and place with `library.add_to_set`. See the formmark-driving pack.
