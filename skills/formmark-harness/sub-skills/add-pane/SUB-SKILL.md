---
name: add-pane
description: Adds a pane or another part of FormMark's window as a module that registers itself, painted complete before the first frame and patched in place. Use when adding a view, a panel, a top bar tool, a status cell or a window command with a key.
---

# Add a pane

Load `sub-skills/laws-and-logs/SUB-SKILL.md` first. The window renders what the engine says and dispatches commands; it keeps no truth of its own. A pane that holds state the engine does not have breaks `cli` and `mcp`, which must see what the window sees.

## How the window is put together

- `frontend/index.html` boots the theme in an inline script before anything paints and keeps `#app` hidden until the shell is mounted and the fonts are ready.
- `frontend/src/app.ts` is the composition root. `startApp()` writes the shell once (top bar, sidebar, main area, status bar) and calls every hook registered with `onShellMounted(fn)`, in the order the modules were first loaded, handing each the hosts: `hosts.topbar`, `hosts.tools`, `hosts.menubar`, `hosts.title`, `hosts.panel`, `hosts.nav` (the sidebar's `pages`, `project`, `create` and `foot` groups), `hosts.main`, `hosts.status`.
- Each part is a module under `frontend/src/ui/` that registers itself: `project-view.ts` fills `hosts.main` with the start screen and the glyph grid, and `canvas/index.ts` adds the glyph editor beside them (shown with `data-mode="edit"` on the main element), `sidebar.ts` fills the sidebar's groups with page and step buttons that run commands and owns its fold to a minirail (`data-side="rail"` on the root, kept in `formmark.side`), `prefs.ts` is Preferences (`app.settings`), `library.ts` and `commands-page.ts` add whole pages to `hosts.main` (one page shows at a time, announced with the `formmark:view` event), `status.ts` fills `hosts.status`, `menubar.ts` fills `hosts.menubar`. `frontend/src/main.ts` imports each once for its side effect. `project-view.ts` writes `hosts.main`'s markup, so a module that adds to the main area must load after it, and a module that loads before it must not import one that does (reach the canvas through a command such as `glyph.close_editor` instead).
- Engine state reaches the window through stores: `ui/project-store.ts` (the project summary, with the glyph names each change touched, and outline previews on request), `io/catalogue.ts` (the command catalogue). Subscribe with `onChange`; never fetch on a timer.
- Commands go out through `ui/run.ts` (`runCommand(name, params)`), which sends the window key; the pane shows a result only when the revision comes back.

## Steps

1. Write `frontend/src/ui/[name].ts`. In `onShellMounted(({ hosts }) => { ... })`, write the pane's whole structure into its host once, with `innerHTML` or `el()`, including every empty line, count and button it will ever show, so nothing appears or moves later.
2. Fill it from a store: subscribe with `docStore.onChange` or `catalogue.onChange`, and patch with the helpers in `ui/dom.ts`: `patchList` keeps rows by key and touches only changed ones, `setText`, `setHidden`, `setDisabled`, `setAttr` write only when the value differs. Never rebuild a live container to change one node.
3. Add one line to `frontend/src/main.ts`: `import './ui/[name]';`.
4. Style it in `frontend/src/styles/[name].css`, linked once in `frontend/index.html` beside the others. Every colour, space, size and layer is a `var(--...)` from `styles/tokens.css`; add a token there when none fits. No raw colour, no numeric `z-index`.
5. Icons: add a hand-written inline `currentColor` SVG to `ui/icons.ts` and use `icon('[name]')`. No icon library, no copied icon art.
6. A window command (a button, a menu item, a key) is added with `commands.add({ id, title, summary, icon, group, keys, run })` from `ui/commands.ts`, so the palette, the menu and the keys all find it. Write `keys` as `Mod`, `Alt`, `Shift` and the key cap in that order (`Mod+Shift+P`): `Mod` is Command on a Mac and Ctrl elsewhere, `Alt` is Option on a Mac, and `keyLabel` writes the words for the system (`Shift+Cmd+P`, `Ctrl+Shift+P`), so never write Ctrl or Cmd in a string. A key the system or text editing owns (Mod+Q, W, H, M, C, V, X, A, Tab, Space, the backquote, Mod+Alt+H, Mod+Shift+3 to 5) is refused with a console warning and the command keeps no key. A command that changes the document calls `runCommand` with an engine command; it never changes the view directly.
7. A new region of the shell (a second panel, a tab strip) is a change to `SHELL` in `app.ts` and to the grid in `styles/shell.css`. Make it only when no existing host fits, and log why in `frontend/HASHOUT_LOG.md`.
8. Verify: `npm run typecheck` and `npm run build` in `frontend/`, then a hard reload under 4x CPU and network throttling: the first frame shows the pane in its final place and nothing shifts. Say what you saw, or that it was not run. Log the decision in `frontend/HASHOUT_LOG.md` in the same commit.
