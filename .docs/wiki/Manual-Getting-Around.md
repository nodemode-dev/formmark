# Getting around

Installing FormMark and finding your way around its window. Part of the [[User-Manual]].

## Install

| System | How |
| --- | --- |
| macOS, Windows, Linux | Download the installer for your system from https://formai.tools/download/ and run it |
| Android 14 or later, arm64 | Install the APK ([[Manual-Android]]) |
| From the source folder | `./formmark_oc_install`, then `./formmark`, and open http://localhost:5440 (on Windows, `formmark_oc_install.bat` and `formmark.bat`) |

## Home

Home greets you, starts an icon set or a font, opens or imports a file, and shows your recent projects and the three demo projects as cards. With a project open, Home is its glyph grid: double-click a glyph, or select it and press `Enter`, to draw it on the canvas; All glyphs (or Home) comes back.

## The window

| Part | What is there |
| --- | --- |
| Top bar | the mark and name (a click goes Home), the menus from File to Help, the current page's name, and undo, redo, search, the theme, the agent dock and Preferences at the right. Menus that do not fit go under More. On Windows and Linux this bar is the title bar, with minimise, maximise and close; on macOS the menus are in the menu bar at the top of the screen |
| Sidebar | the pages and the project's steps (below). The handle on its edge folds it to a minirail of icons; in a window 900 pixels wide or less it folds by itself |
| Page | Home with the glyph grid, the canvas, the Icon Library, Commands, Scripting, Kerning, Feature Code |
| Inspector | the selected glyph's or point's settings |
| Agent dock | terminals, agent programs and the Assistant (`Ctrl+J`) |

**The sidebar:**

| Group | What is in it |
| --- | --- |
| Pages | Home, Icon Library, Commands (every command with its keys and a filter), Scripting |
| Font or Icon set (while a project is open) | Font Info, Kerning, Feature Code and Build Font for a font; Build Icon Font and Export Icons for an icon set; Save for both |
| Create | New Icon Set, New Font, Open or Import |
| Agents | the agent dock |
| At the foot | Help, Local only (what FormMark sends: nothing on its own), Preferences |

Drag the panel's edge to make it wider or narrower (double-click it for the first width); the arrow on the edge folds it to icons.

## Preferences

Preferences (`Ctrl+,`) opens as two floating panels joined by a wire: the sections at the left and the settings at the right.

| Section | What it sets |
| --- | --- |
| General | Reset; on Linux, the applications menu entry (AppImage) and Use the desktop's titlebar |
| Interface | Theme (26 family themes, FORM-DARK unless you chose another), the accent, Interface Size |
| Canvas | Snap Suggestions (on or off, and which kinds), Quick Measurements, keeping the readout until `Escape` or a click |
| Agents | the agent dock, Follow Agents, Show Agent Dock Tour Again (by itself the short tour comes only the first time the dock is opened), Outside Agents |
| Providers | the language model provider, its model and key, and Turn the Assistant on |
| Network | What FormMark Sends |

## Searching commands

Search Commands (`Ctrl+K`, or the search button in the top bar) finds any command by name. The Commands page lists every command with its keys.
