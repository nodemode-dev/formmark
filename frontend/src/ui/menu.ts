import { onShellMounted } from '../app';
import { catalogue, type CatalogueCommand } from '../io/catalogue';
import { commands, keyLabel, type WindowCommand } from './commands';
import { el, patchList, q, setAttr, setHidden, setHtml, setText, setTitle } from './dom';
import { icon } from './icons';
import { invoke } from './run';

interface Item { key: string; label: string; meta: string; icon: string; why: string; enabled: boolean; run: () => void }

const ITEM = '<button class="ui-menu-item" type="button" role="menuitem"><span class="ui-menu-icon"></span><span class="ui-menu-label"></span><span class="ui-menu-meta"></span></button>';

function fill(node: HTMLElement, item: Item): void {
  setHtml(q(node, '.ui-menu-icon'), icon(item.icon), item.icon);
  setText(q(node, '.ui-menu-label'), item.label);
  setText(q(node, '.ui-menu-meta'), item.meta);
  setTitle(node, item.why);
  (node as HTMLButtonElement).disabled = !item.enabled;
}

const fromEngine = (c: CatalogueCommand): Item => ({ key: c.name, label: c.params.length ? `${c.title}...` : c.title, meta: '', icon: 'command', why: c.summary, enabled: true, run: () => invoke(c) });
const fromWindow = (c: WindowCommand): Item => ({ key: c.id, label: c.title, meta: keyLabel(c.keys), icon: c.icon, why: c.summary, enabled: commands.enabled(c), run: () => { commands.run(c.id); } });

onShellMounted(({ hosts }) => {
  const { menu, menuButton } = hosts;
  menu.innerHTML = '<div class="ui-menu-head">Commands</div><div class="ui-menu-group" data-group="engine"></div><p class="ui-menu-empty">The engine has not sent its commands yet.</p><div class="ui-menu-sep"></div><div class="ui-menu-head">Window</div><div class="ui-menu-group" data-group="window"></div>';
  const engineGroup = q(menu, '[data-group="engine"]');
  const windowGroup = q(menu, '[data-group="window"]');
  const empty = q(menu, '.ui-menu-empty');
  const items = new Map<string, Item>();

  const paint = (): void => {
    const engine = catalogue.all().map(fromEngine);
    const own = commands.all().map(fromWindow);
    items.clear();
    for (const i of engine) items.set(`engine:${i.key}`, i);
    for (const i of own) items.set(`window:${i.key}`, i);
    patchList(engineGroup, engine, { key: (i) => `engine:${i.key}`, create: () => el(ITEM), update: fill });
    patchList(windowGroup, own, { key: (i) => `window:${i.key}`, create: () => el(ITEM), update: fill });
    setHidden(empty, engine.length > 0);
  };

  const buttons = (): HTMLButtonElement[] => Array.from(menu.querySelectorAll<HTMLButtonElement>('.ui-menu-item:not(:disabled)'));

  const close = (refocus: boolean): void => {
    if (menu.hidden) return;
    setHidden(menu, true);
    setAttr(menuButton, 'aria-expanded', 'false');
    if (refocus) menuButton.focus();
  };

  const open = (): void => {
    paint();
    setHidden(menu, false);
    setAttr(menuButton, 'aria-expanded', 'true');
    buttons()[0]?.focus();
    void catalogue.refresh();
  };

  menuButton.addEventListener('click', () => { if (menu.hidden) open(); else close(true); });
  menu.addEventListener('click', (e) => {
    const node = (e.target as HTMLElement).closest<HTMLElement>('.ui-menu-item');
    const item = node?.dataset.key ? items.get(node.dataset.key) : undefined;
    if (!item?.enabled) return;
    close(false);
    item.run();
  });
  menu.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true); return; }
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
    e.preventDefault();
    const list = buttons();
    const at = list.indexOf(document.activeElement as HTMLButtonElement);
    list[(at + (e.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length]?.focus();
  });
  document.addEventListener('pointerdown', (e) => {
    if (!menu.hidden && !menu.contains(e.target as Node) && !menuButton.contains(e.target as Node)) close(false);
  });
  catalogue.onChange(() => { if (!menu.hidden) paint(); });
  paint();
});
