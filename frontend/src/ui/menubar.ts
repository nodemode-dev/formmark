import { onShellMounted } from '../app';
import { catalogue, type CatalogueCommand } from '../io/catalogue';
import { onAndroid } from './android';
import { commands, keyLabel } from './commands';
import { anyDialogOpen } from './dialogs';
import { el, isMac, q, setClass, setText, setTitle } from './dom';
import { icon } from './icons';
import { SHADOWED_ENGINE } from './project-dialogs';
import { invoke } from './run';

export type MenuItem = string | '-' | SubMenu;
export interface SubMenu { label: string; items: MenuItem[] }
export interface MenuDef { label: string; items: () => MenuItem[] }
const isSub = (i: MenuItem): i is SubMenu => typeof i === 'object';

const MENU_SHARE = 0.75, MENU_PAD = 4;
const menuCap = (top: number): number => Math.max(0, Math.min(Math.floor(window.innerHeight * MENU_SHARE), Math.floor(window.innerHeight - top - MENU_PAD)));
const barFloor = (): number => { const r = document.querySelector('.ui-menubar')?.getBoundingClientRect(); return r && r.height > 0 ? r.bottom + MENU_PAD : MENU_PAD; };
const MORE = '<div class="ui-pop-more" aria-hidden="true"><svg viewBox="0 0 12 8"><path d="M1.5 1.5 6 6l4.5-4.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg></div>';
const EMPTY = 'empty:';

interface Row { label: string; keys: string; why: string; enabled: boolean; run: () => void }

export function rowOf(item: string): Row | null {
  if (item.startsWith(EMPTY)) return { label: item.slice(EMPTY.length), keys: '', why: '', enabled: false, run: () => undefined };
  if (item.startsWith('engine:')) {
    const c = catalogue.find(item.slice(7));
    return c ? { label: c.params.length ? `${c.title}...` : c.title, keys: '', why: c.summary, enabled: true, run: () => invoke(c) } : null;
  }
  const c = commands.get(item.slice(7));
  return c ? { label: c.title, keys: keyLabel(c.keys), why: c.summary, enabled: commands.enabled(c), run: () => { commands.run(c.id); } } : null;
}

export class PopupMenu {
  readonly panel: HTMLElement;
  private readonly list: HTMLElement;
  private rows: Array<{ id: string; node: HTMLButtonElement }> = [];
  private subs: Array<{ sub: SubMenu; node: HTMLButtonElement; menu: PopupMenu }> = [];
  private key = '';
  private openSub: PopupMenu | null = null;
  private subTop = 0;
  private floor: number | null = null;
  onClose: (() => void) | null = null;

  constructor(private readonly parent: PopupMenu | null = null, standalone = false) {
    this.panel = el<HTMLElement>(`<div class="ui-pop" role="menu" hidden><div class="ui-pop-list" role="none"></div>${MORE}</div>`);
    this.list = q(this.panel, '.ui-pop-list');
    (document.getElementById('overlay-root') ?? document.body).appendChild(this.panel);
    this.panel.addEventListener('contextmenu', (e) => e.preventDefault());
    this.list.addEventListener('scroll', () => { if (this.list.scrollTop !== this.subTop) this.closeSub(); this.showMore(); }, { passive: true });
    if (standalone) document.addEventListener('pointerdown', (e) => { if (this.isOpen && !this.contains(e.target as Node)) this.close(); }, true);
  }

  get isOpen(): boolean { return !this.panel.hidden; }

  contains(t: Node): boolean { return this.panel.contains(t) || !!this.openSub?.contains(t); }

  setItems(items: MenuItem[]): void {
    const key = JSON.stringify(items);
    if (key === this.key) return;
    this.key = key;
    this.closeSub();
    for (const s of this.subs) s.menu.panel.remove();
    this.list.replaceChildren();
    this.rows = [];
    this.subs = [];
    for (const item of items) {
      if (item === '-') { this.list.appendChild(el('<div class="ui-pop-sep"></div>')); continue; }
      if (isSub(item)) {
        const node = el<HTMLButtonElement>(`<button class="ui-pop-item ui-pop-sub" role="menuitem" aria-haspopup="menu" type="button"><span class="ui-pop-label"></span><span class="ui-pop-keys">${icon('chevronRight')}</span></button>`);
        setText(q(node, '.ui-pop-label'), item.label);
        const menu = new PopupMenu(this);
        menu.setItems(item.items);
        node.addEventListener('pointerenter', () => this.showSub(menu, node));
        node.addEventListener('click', () => this.showSub(menu, node));
        this.subs.push({ sub: item, node, menu });
        this.list.appendChild(node);
        continue;
      }
      if (!rowOf(item)) continue;
      const node = el<HTMLButtonElement>('<button class="ui-pop-item" role="menuitem" type="button"><span class="ui-pop-label"></span><span class="ui-pop-keys"></span></button>');
      node.addEventListener('pointerenter', () => this.closeSub());
      node.addEventListener('click', () => { const r = rowOf(item); this.root().close(); if (r?.enabled) r.run(); });
      this.rows.push({ id: item, node });
      this.list.appendChild(node);
    }
  }

  private root(): PopupMenu { let m: PopupMenu = this; while (m.parent) m = m.parent; return m; }

  items(): HTMLButtonElement[] { return Array.from(this.list.children).filter((n): n is HTMLButtonElement => n instanceof HTMLButtonElement && !n.disabled); }

  deepest(): PopupMenu { let m: PopupMenu = this; while (m.openSub?.isOpen) m = m.openSub; return m; }

  openSubAt(row: HTMLElement): PopupMenu | null {
    const s = this.subs.find((x) => x.node === row);
    if (!s) return null;
    this.showSub(s.menu, row);
    return s.menu;
  }

  leave(): boolean {
    const p = this.parent;
    if (!p) return false;
    const row = p.subs.find((x) => x.menu === this)?.node;
    p.closeSub();
    row?.focus();
    return true;
  }

  private showSub(menu: PopupMenu, row: HTMLElement): void {
    if (this.openSub === menu && menu.isOpen) return;
    this.closeSub();
    this.openSub = menu;
    this.subTop = this.list.scrollTop;
    setClass(row, 'is-open', true);
    menu.onClose = () => setClass(row, 'is-open', false);
    menu.openBeside(row.getBoundingClientRect());
  }

  private closeSub(): void {
    const s = this.openSub;
    this.openSub = null;
    s?.close();
  }

  openAt(x: number, y: number): void {
    this.floor = barFloor();
    this.refresh();
    this.panel.style.visibility = 'hidden';
    this.panel.hidden = false;
    this.panel.style.maxHeight = `${menuCap(this.floor)}px`;
    this.list.scrollTop = 0;
    const { width: w, height: h } = this.panel.getBoundingClientRect();
    const fitsRight = x + w <= window.innerWidth - MENU_PAD, fitsBelow = y + h <= window.innerHeight - MENU_PAD;
    const left = Math.max(MENU_PAD, Math.min(fitsRight ? x : x - w, window.innerWidth - w - MENU_PAD));
    const top = Math.max(this.floor, Math.min(fitsBelow ? y : y - h, window.innerHeight - h - MENU_PAD));
    this.panel.style.left = `${Math.round(left)}px`;
    this.panel.style.top = `${Math.round(top)}px`;
    this.showMore(true);
    this.panel.style.visibility = '';
  }

  openUnder(x: number, y: number): void {
    this.floor = y;
    this.refresh();
    this.panel.style.visibility = 'hidden';
    this.panel.hidden = false;
    this.panel.style.maxHeight = `${menuCap(y)}px`;
    this.list.scrollTop = 0;
    const w = this.panel.offsetWidth;
    const left = Math.max(MENU_PAD, Math.min(x, window.innerWidth - w - MENU_PAD));
    this.panel.style.left = `${Math.round(left)}px`;
    this.panel.style.top = `${Math.round(y)}px`;
    this.showMore(true);
    this.panel.style.visibility = '';
  }

  private openBeside(row: DOMRect): void {
    this.refresh();
    this.panel.style.visibility = 'hidden';
    this.panel.hidden = false;
    const floor = this.root().floor;
    this.panel.style.maxHeight = floor === null ? '' : `${menuCap(floor)}px`;
    this.list.scrollTop = 0;
    const w = this.panel.offsetWidth, h = this.panel.offsetHeight;
    const right = row.right - 2, left = row.left - w + 2;
    const x = right + w <= window.innerWidth - MENU_PAD ? right : Math.max(MENU_PAD, left);
    const y = Math.max(floor ?? MENU_PAD, Math.min(row.top - MENU_PAD, window.innerHeight - h - MENU_PAD));
    this.panel.style.left = `${Math.round(x)}px`;
    this.panel.style.top = `${Math.round(y)}px`;
    this.showMore(true);
    this.panel.style.visibility = '';
  }

  private showMore(instant = false): void {
    const l = this.list;
    const more = this.root().floor !== null && !this.panel.hidden && l.scrollHeight - l.clientHeight - l.scrollTop > 1;
    if (instant) setClass(this.panel, 'no-fade', true);
    setClass(this.panel, 'has-more', more);
    if (instant) { void getComputedStyle(this.panel.lastElementChild ?? this.panel).opacity; setClass(this.panel, 'no-fade', false); }
  }

  private refresh(): void {
    for (const r of this.rows) {
      const row = rowOf(r.id);
      if (!row) continue;
      setText(q(r.node, '.ui-pop-label'), row.label);
      setText(q(r.node, '.ui-pop-keys'), row.keys);
      if (r.node.disabled === row.enabled) r.node.disabled = !row.enabled;
      setTitle(r.node, row.why);
    }
  }

  close(): void {
    this.closeSub();
    if (this.panel.hidden) return;
    this.panel.hidden = true;
    this.onClose?.();
  }
}

export class MenuBar {
  private readonly bars: Array<{ btn: HTMLButtonElement; menu: PopupMenu; def: MenuDef }> = [];
  private openIndex = -1;
  private returnTo: HTMLElement | null = null;
  private typed = '';
  private typedAt = 0;
  private altLone = false;
  private barBack: HTMLElement | null = null;
  private widths: number[] = [];

  constructor(private readonly host: HTMLElement, defs: MenuDef[]) {
    const more: MenuDef = { label: 'More', items: () => this.bars.slice(0, -1).filter((b) => b.btn.hidden).map((b) => ({ label: b.def.label, items: b.def.items() })) };
    for (const def of [...defs, more]) {
      const btn = el<HTMLButtonElement>('<button class="ui-menubar-btn" type="button" aria-haspopup="menu"></button>');
      setText(btn, def.label);
      if (def === more) { btn.hidden = true; btn.title = 'The menus that do not fit in this window'; }
      host.appendChild(btn);
      const menu = new PopupMenu();
      const idx = this.bars.length;
      menu.onClose = () => {
        if (this.openIndex !== idx) return;
        const inside = !!document.activeElement?.closest('.ui-pop'), back = this.returnTo;
        this.openIndex = -1;
        setClass(btn, 'is-open', false);
        this.returnTo = null;
        if (inside && back?.isConnected) back.focus();
      };
      btn.addEventListener('pointerdown', (e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        if (this.openIndex === idx) this.close(); else this.open(idx);
      });
      btn.addEventListener('pointerenter', () => { if (this.openIndex >= 0 && this.openIndex !== idx) this.open(idx); });
      this.bars.push({ btn, menu, def });
    }
    document.addEventListener('pointerdown', (e) => {
      if (this.openIndex < 0) return;
      const m = this.bars[this.openIndex];
      const t = e.target as Node;
      if (!m.menu.contains(t) && !m.btn.contains(t)) this.close();
    }, true);
    window.addEventListener('blur', () => { this.close(); this.altLone = false; setClass(document.documentElement, 'is-menu-mnemonics', false); });
    window.addEventListener('resize', () => this.close());
    host.addEventListener('scroll', () => this.close(), { passive: true });
    document.addEventListener('keydown', (e) => this.key(e), true);
    document.addEventListener('keyup', (e) => this.altUp(e), true);
    document.addEventListener('pointerdown', () => { this.altLone = false; }, true);
    const bar = host.closest<HTMLElement>('.ui-topbar'), tools = bar?.querySelector<HTMLElement>('.ui-topbar-tools');
    if (bar && tools && !onAndroid()) {
      const watch = new ResizeObserver(() => this.fit(bar, tools));
      watch.observe(bar);
      watch.observe(tools);
      void document.fonts?.ready.then(() => { this.widths = []; this.fit(bar, tools); });
    }
  }

  private fit(bar: HTMLElement, tools: HTMLElement): void {
    const menus = this.bars.slice(0, -1), more = this.bars[this.bars.length - 1].btn;
    if (this.widths.length !== this.bars.length) {
      const was = this.bars.map((b) => b.btn.hidden);
      for (const b of this.bars) if (b.btn.hidden) b.btn.hidden = false;
      this.widths = this.bars.map((b) => b.btn.offsetWidth);
      this.bars.forEach((b, i) => { if (b.btn.hidden !== was[i]) b.btn.hidden = was[i]; });
    }
    const gap = parseFloat(getComputedStyle(bar).columnGap) || 0;
    const room = tools.getBoundingClientRect().left - gap * 2 - this.host.getBoundingClientRect().left;
    const total = menus.reduce((sum, _, i) => sum + this.widths[i], 0);
    let keep = menus.length;
    if (total > room) {
      let used = this.widths[menus.length];
      keep = 0;
      while (keep < menus.length && used + this.widths[keep] <= room) used += this.widths[keep++];
    }
    if (menus.every((b, i) => b.btn.hidden === (i >= keep))) return;
    this.close();
    menus.forEach((b, i) => { const fold = i >= keep; if (b.btn.hidden !== fold) b.btn.hidden = fold; });
    const all = keep === menus.length;
    if (more.hidden !== all) more.hidden = all;
  }

  private near(i: number, step: number): number {
    const n = this.bars.length;
    let k = ((i % n) + n) % n;
    for (let c = 0; c < n && this.bars[k].btn.hidden; c++) k = (k + step + n) % n;
    return k;
  }

  private byLetter(letter: string): number {
    const last = this.bars.length - 1;
    const hit = this.bars.findIndex((b) => (b.btn.textContent ?? '').trim().charAt(0).toLowerCase() === letter);
    if (hit < 0 || !this.bars[hit].btn.hidden) return hit;
    return hit === last ? -1 : last;
  }

  get isOpen(): boolean { return this.openIndex >= 0; }

  private altUp(e: KeyboardEvent): void {
    if (e.key !== 'Alt') return;
    setClass(document.documentElement, 'is-menu-mnemonics', false);
    if (!this.altLone) return;
    this.altLone = false;
    if (this.openIndex >= 0 || anyDialogOpen() || !this.bars.length) return;
    e.preventDefault();
    const from = document.activeElement;
    this.barBack = from instanceof HTMLElement && !this.bars.some((b) => b.btn === from) ? from : this.barBack;
    this.bars[this.near(0, 1)].btn.focus();
  }

  private leaveBar(): void {
    const back = this.barBack;
    this.barBack = null;
    if (back?.isConnected && back !== document.body) back.focus(); else (document.activeElement as HTMLElement | null)?.blur();
  }

  private key(e: KeyboardEvent): void {
    const stop = (): void => { e.preventDefault(); e.stopPropagation(); };
    if (e.key === 'Alt') {
      if (!e.repeat && !isMac && this.openIndex < 0 && !anyDialogOpen() && !e.ctrlKey && !e.metaKey && !e.shiftKey) { this.altLone = true; setClass(document.documentElement, 'is-menu-mnemonics', true); }
      return;
    }
    this.altLone = false;
    if (this.openIndex < 0) {
      if (anyDialogOpen() || e.ctrlKey || e.metaKey) return;
      const at = this.bars.findIndex((b) => b.btn === document.activeElement);
      if (at >= 0 && !e.altKey && !e.shiftKey) {
        const focus = (i: number, step: number): void => this.bars[this.near(i, step)].btn.focus();
        if (e.key === 'ArrowRight') { stop(); focus(at + 1, 1); return; }
        if (e.key === 'ArrowLeft') { stop(); focus(at - 1, -1); return; }
        if (e.key === 'Home') { stop(); focus(0, 1); return; }
        if (e.key === 'End') { stop(); focus(-1, -1); return; }
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp' || e.key === 'Enter' || e.key === ' ') { stop(); this.open(at, true); return; }
        if (e.key === 'Escape') { stop(); this.leaveBar(); return; }
        if (e.key.length === 1 && /\S/.test(e.key)) {
          const hit = this.byLetter(e.key.toLowerCase());
          if (hit >= 0) { stop(); this.open(hit, true); }
          return;
        }
      }
      if (e.key === 'F10' && !e.altKey && !e.shiftKey) { stop(); this.open(this.near(0, 1), true); return; }
      if (!e.altKey || e.shiftKey || isMac || !/^Key[A-Z]$/.test(e.code)) return;
      const letter = e.code.slice(3).toLowerCase();
      const hit = this.byLetter(letter);
      if (hit < 0) return;
      stop();
      this.open(hit, true);
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const cur = this.bars[this.openIndex].menu.deepest(), items = cur.items(), row = document.activeElement, at = items.findIndex((n) => n === row);
    const go = (i: number): void => { if (items.length) items[(i + items.length) % items.length].focus(); };
    if (e.key === 'ArrowDown') { stop(); go(at + 1); }
    else if (e.key === 'ArrowUp') { stop(); go(at < 0 ? -1 : at - 1); }
    else if (e.key === 'Home') { stop(); go(0); }
    else if (e.key === 'End') { stop(); go(-1); }
    else if (e.key === 'ArrowRight') { stop(); const sub = at >= 0 ? cur.openSubAt(items[at]) : null; if (sub) sub.items()[0]?.focus(); else this.open(this.near(this.openIndex + 1, 1), true); }
    else if (e.key === 'ArrowLeft') { stop(); if (!cur.leave()) this.open(this.near(this.openIndex - 1, -1), true); }
    else if ((e.key === 'Enter' || e.key === ' ') && at >= 0) { stop(); const sub = cur.openSubAt(items[at]); if (sub) sub.items()[0]?.focus(); else items[at].click(); }
    else if (e.key === 'Escape') { stop(); if (!cur.leave()) this.close(); }
    else if (e.key === 'Tab') { stop(); this.close(); }
    else if (e.key.length === 1 && /\S/.test(e.key) && !e.shiftKey) {
      stop();
      const now = performance.now(), word = now - this.typedAt < 700 ? this.typed + e.key.toLowerCase() : e.key.toLowerCase();
      this.typed = word;
      this.typedAt = now;
      const starts = (n: HTMLElement): boolean => (n.querySelector('.ui-pop-label')?.textContent ?? '').trim().toLowerCase().startsWith(word);
      const from = word.length === 1 ? at + 1 : Math.max(0, at);
      for (let k = 0; k < items.length; k++) { const n = items[(from + k) % items.length]; if (starts(n)) { n.focus(); break; } }
    }
  }

  open(i: number, keyboard = false): void {
    if (document.documentElement.classList.contains('has-native-menus')) return;
    const from = document.activeElement, keep = this.returnTo;
    this.shut();
    this.returnTo = keep ?? (keyboard && from instanceof HTMLElement && !from.closest('.ui-pop') ? from : null);
    const b = this.bars[i];
    b.menu.setItems(b.def.items());
    this.openIndex = i;
    setClass(b.btn, 'is-open', true);
    const r = b.btn.getBoundingClientRect();
    b.menu.openUnder(r.left, r.bottom + MENU_PAD);
    if (keyboard) b.menu.items()[0]?.focus();
  }

  private shut(): void {
    if (this.openIndex < 0) return;
    const b = this.bars[this.openIndex];
    this.openIndex = -1;
    setClass(b.btn, 'is-open', false);
    b.menu.close();
  }

  close(): void {
    const inside = !!document.activeElement?.closest('.ui-pop');
    this.shut();
    const back = this.returnTo;
    this.returnTo = null;
    if (inside && back?.isConnected) back.focus();
  }
}

const ENGINE_MENU: Record<string, string> = {
  file: 'File', doc: 'File', project: 'File', export: 'File', edit: 'Edit', view: 'View', glyph: 'Glyph', layer: 'Glyph', colour: 'Glyph', path: 'Path',
  font: 'Font', axis: 'Font', master: 'Font', instance: 'Font', interp: 'Font', build: 'Font', kern: 'Kerning', assist: 'Kerning',
  features: 'Features', icon: 'Icon', library: 'Icon', agent: 'Help', help: 'Help', script: 'File',
};
const engineMenu = (c: CatalogueCommand): string => ENGINE_MENU[c.name.split('.')[0]] ?? 'Edit';

function groupItems(name: string): MenuItem[] {
  const own = commands.all().filter((c) => c.group === name).map((c) => `window:${c.id}`);
  const engine = name === 'Path' ? [] : catalogue.all().filter((c) => engineMenu(c) === name && !SHADOWED_ENGINE.has(c.name)).map((c) => `engine:${c.name}`);
  return own.length && engine.length ? [...own, '-', ...engine] : [...own, ...engine];
}

const orEmpty = (items: MenuItem[], label: string): MenuItem[] => (items.length ? items : [`${EMPTY}${label}`]);

export const MENUS: MenuDef[] = [
  { label: 'File', items: () => orEmpty(groupItems('File'), 'No file commands yet') },
  { label: 'Edit', items: () => orEmpty(groupItems('Edit'), 'No edit commands yet') },
  { label: 'View', items: () => orEmpty(groupItems('View'), 'No view commands yet') },
  { label: 'Glyph', items: () => orEmpty(groupItems('Glyph'), 'Glyph commands arrive with the canvas') },
  { label: 'Path', items: () => orEmpty(groupItems('Path'), 'Open a glyph for path commands') },
  { label: 'Font', items: () => orEmpty(groupItems('Font'), 'Font commands arrive with the font view') },
  { label: 'Kerning', items: () => orEmpty(groupItems('Kerning'), 'Open a font for kerning') },
  { label: 'Features', items: () => orEmpty(groupItems('Features'), 'Open a font for features') },
  { label: 'Icon', items: () => orEmpty(groupItems('Icon'), 'Icon commands arrive with the library') },
  { label: 'Window', items: () => {
    const agents = groupItems('Agents');
    const own = groupItems('Window');
    return agents.length ? [...own, '-', { label: 'Install an agent program', items: agents }] : own;
  } },
  { label: 'Help', items: () => orEmpty(groupItems('Help'), 'No help commands yet') },
];

onShellMounted(({ hosts }) => {
  new MenuBar(hosts.menubar, MENUS);
});
