import { catalogue } from './io/catalogue';
import { live } from './io/live';
import { comboOf, commands } from './ui/commands';
import { anyDialogOpen } from './ui/dialogs';
import { projectStore } from './ui/project-store';
import { q, revealApp } from './ui/dom';
import { enhanceAllSelects } from './ui/dropdown';

const SHELL = `<div class="ui-app">
<header class="ui-topbar">
<div class="ui-top-l"><button class="ui-wordmark" type="button" data-cmd="view.home" title="Home"><img class="ui-wordmark-mark" src="/formmark-mark.png" width="18" height="18" alt="" decoding="sync"><span translate="no">FormMark</span></button><nav class="ui-menubar" aria-label="Menus"></nav></div>
<span class="ui-brand ui-top-title" aria-live="polite"></span>
<div class="ui-topbar-tools"></div>
<div class="ui-caption" role="group" aria-label="Window"><button type="button" data-caption="min"></button><button type="button" data-caption="max"></button><button type="button" data-caption="close"></button></div>
</header>
<aside class="ui-panel" id="ui-side" aria-label="Pages">
<div class="ui-side-scroll">
<div class="ui-home-brand"><img src="/formmark-mark.png" alt="" width="26" height="26" decoding="sync"><span class="ui-home-brand-text" translate="no"><b>FormMark</b><span>by nodemode.ai</span></span></div>
<nav class="ui-side-nav" data-group="pages" aria-label="Pages"></nav>
<div class="ui-side-title" id="ui-side-project" data-group-head="project" hidden>Project</div>
<nav class="ui-side-nav" data-group="project" aria-labelledby="ui-side-project" hidden></nav>
<div class="ui-side-title" id="ui-side-create">Create</div>
<nav class="ui-side-nav" data-group="create" aria-labelledby="ui-side-create"></nav>
<div class="ui-side-title" id="ui-side-agents">Agents</div>
<nav class="ui-side-nav" data-group="agents" aria-labelledby="ui-side-agents"></nav>
<nav class="ui-side-nav ui-side-foot" data-group="foot" aria-label="Preferences and help"></nav>
</div>
<div class="ui-side-seam" role="separator" aria-orientation="vertical" aria-label="Resize the side panel" tabindex="0" aria-valuemin="180" aria-valuemax="420" aria-valuenow="232" title="Drag to resize, double-click to reset"></div>
<button class="ui-side-fold" type="button" aria-controls="ui-side" aria-expanded="true" title="Collapse the side panel to icons" aria-label="Collapse the side panel to icons"></button>
</aside>
<main class="ui-main" aria-label="Project"></main>
<footer class="ui-status"></footer>
<div class="ui-edges" aria-hidden="true"><div class="ui-edge" data-edge="North"></div><div class="ui-edge" data-edge="South"></div><div class="ui-edge" data-edge="East"></div><div class="ui-edge" data-edge="West"></div><div class="ui-edge" data-edge="NorthEast"></div><div class="ui-edge" data-edge="NorthWest"></div><div class="ui-edge" data-edge="SouthEast"></div><div class="ui-edge" data-edge="SouthWest"></div></div>
</div>`;

export type NavGroup = 'pages' | 'project' | 'create' | 'agents' | 'foot';

export interface ShellHosts {
  root: HTMLElement;
  topbar: HTMLElement;
  menubar: HTMLElement;
  title: HTMLElement;
  tools: HTMLElement;
  panel: HTMLElement;
  nav: Record<NavGroup, HTMLElement>;
  main: HTMLElement;
  status: HTMLElement;
}

export interface AppContext { hosts: ShellHosts }

let context: AppContext | null = null;
const mountHooks: Array<(ctx: AppContext) => void> = [];

export const appContext = (): AppContext | null => context;

export function onShellMounted(fn: (ctx: AppContext) => void): void {
  if (context) fn(context);
  else mountHooks.push(fn);
}

function mountShell(appHost: HTMLElement): ShellHosts {
  if (appHost.childElementCount > 0) throw new Error('the shell is already mounted');
  appHost.innerHTML = SHELL;
  const root = q(appHost, '.ui-app');
  const own = document.documentElement.classList.contains('has-own-titlebar');
  if (document.documentElement.dataset.shell === 'mac' || own) for (const part of ['.ui-topbar', '.ui-top-l', '.ui-brand']) q(root, part).setAttribute('data-tauri-drag-region', '');
  const nav = (group: NavGroup): HTMLElement => q(root, `.ui-side-nav[data-group="${group}"]`);
  return {
    root,
    topbar: q(root, '.ui-topbar'),
    menubar: q(root, '.ui-menubar'),
    title: q(root, '.ui-top-title'),
    tools: q(root, '.ui-topbar-tools'),
    panel: q(root, '.ui-panel'),
    nav: { pages: nav('pages'), project: nav('project'), create: nav('create'), agents: nav('agents'), foot: nav('foot') },
    main: q(root, '.ui-main'),
    status: q(root, '.ui-status'),
  };
}

function bindCommandButtons(root: HTMLElement): void {
  root.addEventListener('click', (e) => {
    const target = e.target instanceof Element ? e.target.closest<HTMLElement>('[data-cmd]') : null;
    if (target?.dataset.cmd) commands.run(target.dataset.cmd);
  });
}

function bindShortcuts(): void {
  window.addEventListener('keydown', (e) => {
    if (anyDialogOpen() || e.defaultPrevented) return;
    const t = e.target;
    const typing = t instanceof HTMLElement && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
    const combo = comboOf(e);
    const cmd = commands.forCombo(combo);
    if (!cmd || (typing && !combo.startsWith('Mod+'))) return;
    if (typing && /^Mod\+(Shift\+)?Z$/.test(combo)) return;
    if (commands.run(cmd.id)) e.preventDefault();
  });
}

function reveal(): void {
  const fonts = (document as Document & { fonts?: { ready: Promise<unknown> } }).fonts;
  const settled = fonts ? Promise.race([fonts.ready, new Promise((r) => setTimeout(r, 2500))]) : Promise.resolve();
  void settled.then(revealApp);
}

export function startApp(): void {
  const appHost = document.getElementById('app');
  if (!appHost) return;
  const hosts = mountShell(appHost);
  context = { hosts };
  bindCommandButtons(hosts.root);
  bindShortcuts();
  for (const fn of mountHooks.splice(0)) fn(context);
  enhanceAllSelects();
  void catalogue.refresh();
  live.onState((s) => { if (s === 'open') void catalogue.refresh(); });
  projectStore.start();
  live.connect();
  reveal();
}
