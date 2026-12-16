# Getting started

Needs Node 22.12 or newer and Python 3.12 or newer; Rust only for the desktop app.

```sh
./formmark_oc_install    # the engine's venv and the window's packages
./formmark               # engine on 127.0.0.1:8440, window on http://localhost:5440
./formmark doctor        # checks the toolchain, the installs and the ports
```

On Windows use `formmark_oc_install.bat` and `formmark.bat`. The desktop app: `./formmark install-desktop`, then `./formmark desktop dev`, or `./build_app` to build and install it.

| Service | Address |
| --- | --- |
| Window | http://localhost:5440 |
| Window preview | http://localhost:5441 |
| Engine | http://127.0.0.1:8440 (`FORMMARK_PORT` moves it) |

## The window

FormMark's window is the family's: the mark and name at the top left (a click goes Home), the menu bar from File to Help, the current page's name in the middle of the top bar, and undo, redo, search, the theme and the agent dock at the right. In a window too narrow for all eleven menus, the ones that do not fit are under More at the end of the bar. On Linux and Windows this bar is the window's titlebar, with minimise, maximise and close at the far right; on macOS the menus are in the menu bar at the top of the screen instead. On Android every menu stays in the row, which scrolls sideways when it does not fit.

The sidebar holds the pages and the project's steps:

| Group | What is in it |
| --- | --- |
| Pages | Home, the Icon Library and Commands, every command of the window with its keys and a filter |
| Font or Icon set | shown only while a project is open: Font Info, Kerning, Feature Code and Build Font for a font; Build Icon Font and Export Icons for an icon set; Save for both |
| Create | New Icon Set, New Font, Open or Import |
| At the foot | Local only (what FormMark sends, which is nothing on its own), Preferences and Help, the keyboard shortcuts |

The handle on the sidebar's edge folds it to a minirail of icons, with each name in its tooltip; FormMark remembers which you chose. In a window 900 pixels wide or less it folds by itself, and comes back when the window is wider.

Preferences opens as two floating panels joined by a wire: the sections at the left (General, Interface, Agents, Providers, Network) and the settings at the right. General has the applications menu entry and Use the desktop's titlebar on Linux, and Reset; Interface the 26 family themes, the accent and the interface size; Agents the agent dock, Follow Agents and the outside agents; Providers the language model provider, its model and key, and the Assistant; Network what FormMark sends.

Home greets you, starts an icon set or a font, opens or imports a file, and shows your recent projects and the three demo projects as cards. With a project open, Home is its glyph grid; double-click a glyph, or select it and press Enter, to draw it on the canvas, and All glyphs (or Home) to come back. The first paint is already in your theme, FORM-DARK unless you chose another.
