import { onShellMounted, type NavGroup } from '../app';
import { commands } from './commands';
import { el, q, setClass, setDisabled, setHidden, setText, setTitle } from './dom';
import { icon } from './icons';
import { projectStore } from './project-store';

interface NavItem { cmd: string; label: string; art: string; page?: string; kind?: 'icons' | 'font' }

const NAV: Record<NavGroup, NavItem[]> = {
  pages: [
    { cmd: 'view.home', label: 'Home', art: 'home', page: 'home' },
    { cmd: 'library.open_view', label: 'Icon Library', art: 'library', page: 'library' },
    { cmd: 'view.commands', label: 'Commands', art: 'command', page: 'commands' },
    { cmd: 'scripting.view', label: 'Scripting', art: 'script', page: 'scripting' },
  ],
  project: [
    { cmd: 'font.info_dialog', label: 'Font Info', art: 'info', kind: 'font' },
    { cmd: 'kern.view', label: 'Kerning', art: 'kern', page: 'kerning', kind: 'font' },
    { cmd: 'features.view', label: 'Feature Code', art: 'note', page: 'features', kind: 'font' },
    { cmd: 'build.font_dialog', label: 'Build Font', art: 'build', kind: 'font' },
    { cmd: 'build.iconfont_dialog', label: 'Build Icon Font', art: 'build', kind: 'icons' },
    { cmd: 'export.icons_dialog', label: 'Export Icons', art: 'save', kind: 'icons' },
    { cmd: 'file.save', label: 'Save', art: 'save' },
  ],
  create: [
    { cmd: 'file.new_icons', label: 'New Icon Set', art: 'add' },
    { cmd: 'file.new_font', label: 'New Font', art: 'add' },
    { cmd: 'file.open', label: 'Open or Import', art: 'open' },
  ],
  foot: [
    { cmd: 'app.preferences_network', label: 'Local only', art: 'cloudOff' },
    { cmd: 'app.settings', label: 'Preferences', art: 'settings' },
    { cmd: 'help.shortcuts', label: 'Help', art: 'help' },
  ],
};

const PAGES = ['library', 'kerning', 'features', 'commands', 'scripting'] as const;
const TITLES: Record<string, string> = { library: 'Icon Library', kerning: 'Kerning', features: 'Feature Code', commands: 'Commands', scripting: 'Scripting' };

const SIDE_KEY = 'formmark.side';

function button(item: NavItem): HTMLButtonElement {
  const b = el<HTMLButtonElement>(`<button class="ui-nav" type="button" data-cmd="${item.cmd}">${icon(item.art)}<span class="ui-nav-label"></span></button>`);
  setText(q(b, '.ui-nav-label'), item.label);
  b.setAttribute('aria-label', item.label);
  if (item.page) b.dataset.page = item.page;
  if (item.kind) b.dataset.kind = item.kind;
  return b;
}

commands.add({
  id: 'view.home',
  title: 'Home',
  summary: 'Back to the start screen, or to the open project\'s glyphs, closing the library, Commands and any font view.',
  icon: 'home',
  group: 'View',
  run: () => {
    document.dispatchEvent(new CustomEvent('formmark:view', { detail: 'home' }));
    commands.run('glyph.close_editor');
  },
});

onShellMounted(({ hosts }) => {
  const buttons: HTMLButtonElement[] = [];
  for (const group of Object.keys(NAV) as NavGroup[]) {
    for (const item of NAV[group]) {
      const b = button(item);
      buttons.push(b);
      hosts.nav[group].append(b);
    }
  }
  const projectHead = q(hosts.panel, '[data-group-head="project"]');
  const main = hosts.main;
  const page = (): string => PAGES.find((p) => main.hasAttribute(`data-${p}`)) ?? 'home';
  let projectName = '';

  const paint = (): void => {
    const on = page();
    for (const b of buttons) {
      setClass(b, 'is-on', b.dataset.page === on);
      const c = commands.get(b.dataset.cmd ?? '');
      const usable = !!c && commands.enabled(c);
      setDisabled(b, !usable);
      if (c) setTitle(b, `${b.getAttribute('aria-label') ?? ''}: ${c.summary}`);
    }
    setText(hosts.title, on === 'home' ? projectName || 'Home' : TITLES[on] ?? '');
  };

  const fold = q<HTMLButtonElement>(hosts.panel, '.ui-side-fold');
  fold.innerHTML = icon('chevronLeft');
  const paintFold = (): void => {
    const rail = document.documentElement.dataset.side === 'rail';
    const label = rail ? 'Expand the side panel' : 'Collapse the side panel to icons';
    if (fold.title !== label) { fold.title = label; fold.setAttribute('aria-label', label); }
    fold.setAttribute('aria-expanded', String(!rail));
  };
  fold.addEventListener('click', () => {
    const rail = document.documentElement.dataset.side !== 'rail';
    if (rail) document.documentElement.dataset.side = 'rail';
    else delete document.documentElement.dataset.side;
    try { localStorage.setItem(SIDE_KEY, rail ? 'rail' : 'full'); } catch { void 0; }
    paintFold();
  });
  const narrow = window.matchMedia('(max-width: 900px)');
  narrow.addEventListener('change', () => {
    let saved = '';
    try { saved = localStorage.getItem(SIDE_KEY) ?? ''; } catch { void 0; }
    if (narrow.matches || saved === 'rail') document.documentElement.dataset.side = 'rail';
    else delete document.documentElement.dataset.side;
    paintFold();
  });
  paintFold();

  projectStore.onChange(({ doc }) => {
    const open = !!doc.open;
    setHidden(projectHead, !open);
    setHidden(hosts.nav.project, !open);
    projectName = open ? doc.name ?? '' : '';
    setText(projectHead, open ? (doc.kind === 'icons' ? 'Icon set' : 'Font') : 'Project');
    for (const b of hosts.nav.project.querySelectorAll<HTMLButtonElement>('[data-kind]')) setHidden(b, !open || b.dataset.kind !== (doc.kind === 'icons' ? 'icons' : 'font'));
    paint();
  });
  new MutationObserver(paint).observe(main, { attributes: true, attributeFilter: PAGES.map((p) => `data-${p}`) });
  paint();
});
