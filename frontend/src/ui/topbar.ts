import { onShellMounted } from '../app';
import { CommandPalette } from './command-palette';
import { commands, keyLabel } from './commands';
import { el, setHtml, setTitle } from './dom';
import { icon } from './icons';
import { redo, undo } from './run';
import { currentTheme, onTheme, type Theme } from './themes';

let palette: CommandPalette | null = null;

commands.add(
  {
    id: 'palette.open',
    title: 'Search Commands',
    summary: 'Open the command palette to find and run any command by name.',
    icon: 'search',
    group: 'Window',
    keys: 'Mod+K',
    run: () => { palette ??= new CommandPalette(); palette.show(); },
  },
  {
    id: 'edit.undo',
    title: 'Undo',
    summary: 'Undo the last change to the project.',
    icon: 'undo',
    group: 'Edit',
    keys: 'Mod+Z',
    run: () => { void undo(); },
  },
  {
    id: 'edit.redo',
    title: 'Redo',
    summary: 'Redo the last change that was undone.',
    icon: 'redo',
    group: 'Edit',
    keys: 'Mod+Shift+Z',
    run: () => { void redo(); },
  },
);

function button(id: string): HTMLButtonElement {
  const c = commands.get(id);
  const title = c ? [c.title, keyLabel(c.keys)].filter(Boolean).join(' · ') : id;
  const b = el<HTMLButtonElement>(`<button class="ui-icon-btn" type="button" data-cmd="${id}">${icon(c?.icon ?? 'info')}</button>`);
  b.title = title;
  b.setAttribute('aria-label', c?.title ?? id);
  return b;
}

onShellMounted(({ hosts }) => {
  const theme = button('theme.toggle');
  theme.dataset.part = 'theme';
  const gear = el<HTMLButtonElement>(`<button class="ui-icon-btn" type="button" data-cmd="app.settings" data-prefs-open title="Preferences" aria-label="Preferences" aria-haspopup="dialog" aria-expanded="false">${icon('settings')}</button>`);
  hosts.tools.append(button('edit.undo'), button('edit.redo'), el('<span class="ui-topbar-gap"></span>'), button('palette.open'), theme, gear);
  const paint = (t: Theme): void => {
    setHtml(theme, icon(t === 'dark' ? 'sun' : 'moon'), t);
    setTitle(theme, t === 'dark' ? 'Switch to the light theme' : 'Switch to the dark theme');
  };
  paint(currentTheme());
  onTheme(paint);
});
