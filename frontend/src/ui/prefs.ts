import { openOutsideAgents } from '../dock-outside';
import { onSnapSettings, setSnapSettings, SNAP_KINDS, snapSettings, type SnapSettings } from './canvas/snap-settings';
import type { SnapKind } from './canvas/snap-suggest';
import { commands } from './commands';
import { desktopEntry, onDesktopEntry, setDesktopEntry } from './desktop-entry';
import { Dialog } from './dialogs';
import { el, isMac, q, setAttr, setHidden, setText } from './dom';
import { icon } from './icons';
import { noticeError } from './notice';
import { forgetDockTour, showDockTourAgain } from '../dock-tour';
import { expandGears, markTab, movableFrame, railKeys } from './prefs-frame';
import { providersSection } from './providers-prefs';
import { THEMES } from './theme-list';
import { linuxSetting, useDesktopTitlebar, watchTitlebar } from './titlebar';
import { DEFAULT_ACCENT, readLook, setLook, shownAccent } from './themes';
import { readScale, setScale, UI_SCALE_EVENT, UI_SCALE_MAX, UI_SCALE_MIN, UI_SCALE_PRESETS } from './ui-scale';

const RAIL_KEY = 'formmark.prefsRailCollapsed';
const SPOT_KEY = 'formmark.dialogSpots';
const FOLLOW_KEY = 'formmark.followAgents';
const ACCENTS = [DEFAULT_ACCENT, '#f97316', '#ef4444', '#ec4899', '#a855f7', '#6366f1', '#3b82f6', '#14b8a6', '#22c55e', '#9af04c'];
const SECTIONS: Array<{ name: string; art: string }> = [
  { name: 'General', art: 'sliders' },
  { name: 'Interface', art: 'palette' },
  { name: 'Canvas', art: 'toolSelect' },
  { name: 'Agents', art: 'terminal' },
  { name: 'Providers', art: 'providers' },
  { name: 'Network', art: 'cloudOff' },
];

const SNAP_KIND_LABELS: Record<SnapKind, string> = {
  grid: 'Grid',
  node: 'Nodes',
  handle: 'Handles',
  extreme: 'Extremes',
  stem: 'Stems',
  metric: 'Sidebearings and metric lines',
  guide: 'Guides',
  master: 'Other masters',
  neighbour: 'Neighbouring glyphs',
};
const SNAP_SUPPRESS = isMac ? 'holding Cmd' : 'holding Ctrl';
const MEASURE_KEY = isMac ? 'Option' : 'Alt';

const read = (key: string): string | null => { try { return localStorage.getItem(key); } catch { return null; } };
const pct = (scale: number): string => `${Math.round(scale * 100)}%`;

class Preferences {
  private readonly dialog = new Dialog('Preferences', 'prefs');
  private readonly nav = el('<nav class="ui-prefs-nav" role="tablist" aria-label="Preference sections"></nav>');
  private readonly pages = el('<div class="ui-prefs-pages"></div>');
  private readonly sections = new Map<string, HTMLElement>();
  private readonly tabs = new Map<string, HTMLButtonElement>();
  private readonly syncs: Array<() => void> = [];
  private readonly rail = el('<div class="ui-prefs-rail"></div>');
  private readonly port = el('<span class="ui-prefs-port" aria-hidden="true"></span>');
  private readonly shade: SVGPathElement;
  private readonly line: SVGPathElement;
  private current = '';
  private spyRaf = 0;
  private wireRaf = 0;
  private spyMuted = 0;
  private wireD = '';
  private portY = -1;
  private readonly place: () => void;

  constructor() {
    const frame = this.dialog.frame;
    q(frame, '.ui-dialog-head').prepend(el(`<span class="ui-prefs-headicon">${icon('settings')}</span>`));
    this.dialog.body.classList.add('ui-prefs');
    this.dialog.body.appendChild(this.pages);
    for (const s of SECTIONS) this.addSection(s.name, s.art);
    this.fillGeneral(this.body('General'));
    this.fillInterface(this.body('Interface'));
    this.fillCanvas(this.body('Canvas'));
    this.fillAgents(this.body('Agents'));
    this.body('Providers').appendChild(providersSection());
    this.fillNetwork(this.body('Network'));
    const done = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Done</button>');
    done.addEventListener('click', () => this.dialog.close());
    this.dialog.foot.appendChild(done);
    let collapsed = read(RAIL_KEY) === '1';
    const fold = el<HTMLButtonElement>(`<button class="ui-prefs-fold" type="button">${icon('chevronLeft')}</button>`);
    const paintRail = (): void => {
      frame.classList.toggle('is-rail-collapsed', collapsed);
      const label = collapsed ? 'Expand tabs' : 'Collapse tabs';
      if (fold.title !== label) { fold.title = label; fold.setAttribute('aria-label', label); }
      setAttr(fold, 'aria-expanded', String(!collapsed));
    };
    fold.addEventListener('click', () => {
      collapsed = !collapsed;
      try { localStorage.setItem(RAIL_KEY, collapsed ? '1' : '0'); } catch { void 0; }
      paintRail();
      this.queueWire();
    });
    paintRail();
    this.rail.append(this.nav, fold);
    const wire = el('<svg class="ui-prefs-wire" aria-hidden="true"><path class="ui-prefs-wire-shade"></path><path class="ui-prefs-wire-line"></path></svg>');
    this.shade = q<SVGPathElement>(wire, '.ui-prefs-wire-shade');
    this.line = q<SVGPathElement>(wire, '.ui-prefs-wire-line');
    frame.append(this.rail, wire, this.port);
    railKeys(this.nav);
    this.place = movableFrame(frame, q(frame, '.ui-dialog-head'), SPOT_KEY);
    this.dialog.onClose = () => expandGears(false);
    this.pages.addEventListener('scroll', () => this.queueSpy(), { passive: true });
    new ResizeObserver(() => this.queueWire()).observe(frame);
    window.addEventListener('resize', () => this.queueWire());
  }

  open(section = ''): void {
    for (const s of this.syncs) s();
    const target = this.sections.has(section) ? section : this.current || 'General';
    this.markSection(target);
    this.dialog.open(this.tabs.get(target));
    this.place();
    expandGears(true);
    this.scrollToSection(target, 'auto');
    this.queueWire();
  }

  private body(name: string): HTMLElement {
    return q(this.sections.get(name) as HTMLElement, '.ui-prefs-secbody');
  }

  private addSection(name: string, art: string): void {
    const tab = el<HTMLButtonElement>(`<button class="ui-prefs-railtab" type="button" role="tab" aria-selected="false"><span class="ui-prefs-tabicon">${icon(art)}</span><span class="ui-prefs-tablabel"></span></button>`);
    setText(q(tab, '.ui-prefs-tablabel'), name);
    tab.title = name;
    tab.addEventListener('click', () => { this.markSection(name); this.scrollToSection(name, 'smooth'); });
    this.nav.appendChild(tab);
    this.tabs.set(name, tab);
    const sec = el(`<section class="ui-prefs-sec" role="tabpanel"><button class="ui-prefs-sechead" type="button" aria-expanded="true"><span class="ui-prefs-secicon">${icon(art)}</span><span class="ui-prefs-seclabel"></span><span class="ui-prefs-chev">${icon('chevronRight')}</span></button><div class="ui-prefs-secbody"></div></section>`);
    setText(q(sec, '.ui-prefs-seclabel'), name);
    q(sec, '.ui-prefs-sechead').addEventListener('click', () => this.foldSection(name));
    this.pages.appendChild(sec);
    this.sections.set(name, sec);
  }

  private group(title: string): { node: HTMLElement; rows: HTMLElement } {
    const node = el('<section class="ui-prefs-group"><h3 class="ui-prefs-gtitle"></h3><div class="ui-prefs-rows"></div></section>');
    setText(q(node, '.ui-prefs-gtitle'), title);
    return { node, rows: q(node, '.ui-prefs-rows') };
  }

  private fillGeneral(body: HTMLElement): void {
    const desk = this.group('Applications Menu');
    const deskRow = el<HTMLLabelElement>('<label class="ui-prefs-field is-check"><span class="ui-prefs-label">Add to the applications menu (AppImage)</span><input type="checkbox"></label>');
    const box = q<HTMLInputElement>(deskRow, 'input');
    box.addEventListener('change', () => void setDesktopEntry(box.checked));
    desk.rows.append(deskRow, el('<p class="ui-prefs-note">On, FormMark keeps an entry with its icon in your desktop\'s applications menu that opens this AppImage, and moves it with the file. Off removes the entry.</p>'));
    const paintDesk = (): void => {
      const s = desktopEntry();
      setHidden(desk.node, !s?.appimage);
      box.checked = !!s?.enabled;
    };
    onDesktopEntry(paintDesk);
    this.syncs.push(paintDesk);
    const bar = this.group('Titlebar');
    const barRow = el<HTMLLabelElement>('<label class="ui-prefs-field is-check"><span class="ui-prefs-label">Use the desktop\'s titlebar</span><input type="checkbox"></label>');
    const barBox = q<HTMLInputElement>(barRow, 'input');
    barBox.addEventListener('change', () => { useDesktopTitlebar(barBox.checked).catch(noticeError); });
    bar.rows.append(barRow, el('<p class="ui-prefs-note">Off, FormMark draws its own titlebar with the menus in it, the same on every Linux desktop. On, your desktop draws the titlebar and its buttons, and the menus sit in a row of their own under it. Kept on this computer; the window is built this way at the next start too.</p>'));
    watchTitlebar((mode) => {
      setHidden(bar.node, !linuxSetting());
      if (barBox.checked !== (mode === 'desktop')) barBox.checked = mode === 'desktop';
    });
    const reset = this.group('Reset');
    const btn = el<HTMLButtonElement>('<button class="ui-btn ui-prefs-danger" type="button">Reset All Preferences...</button>');
    let armed = false;
    btn.addEventListener('click', () => {
      if (!armed) { armed = true; setText(btn, 'Press again to reset and reload'); return; }
      try { for (const k of Object.keys(localStorage)) if (k.startsWith('formmark.')) localStorage.removeItem(k); } catch { return; }
      void forgetDockTour().catch(() => undefined).then(() => location.reload());
    });
    btn.addEventListener('blur', () => { if (armed) { armed = false; setText(btn, 'Reset All Preferences...'); } });
    const row = el('<div class="ui-prefs-field is-run"><span class="ui-prefs-label">The theme, the interface size, the side panel and every other choice kept in this window go back to how FormMark comes. Projects and the icon library are kept.</span></div>');
    row.appendChild(btn);
    reset.rows.appendChild(row);
    body.append(desk.node, bar.node, reset.node);
  }

  private fillInterface(body: HTMLElement): void {
    const theme = this.group('Theme');
    const themeRow = el('<div class="ui-prefs-field is-top"><span class="ui-prefs-label">Theme</span><div class="ui-prefs-ctl"><div class="ui-prefs-swatches" role="group" aria-label="Theme"></div><span class="ui-prefs-note ui-prefs-themename"></span></div></div>');
    const grid = q(themeRow, '.ui-prefs-swatches');
    const themeName = q(themeRow, '.ui-prefs-themename');
    const swatches = new Map<string, HTMLButtonElement>();
    for (const [id, t] of Object.entries(THEMES)) {
      const b = el<HTMLButtonElement>('<button class="ui-prefs-theme" type="button" aria-pressed="false"></button>');
      b.style.background = t.vars['--bg-secondary'] ?? '';
      b.title = t.label;
      b.setAttribute('aria-label', t.label);
      b.addEventListener('click', () => setLook({ theme: id }));
      swatches.set(id, b);
      grid.appendChild(b);
    }
    const accentRow = el(`<div class="ui-prefs-field"><span class="ui-prefs-label">Accent</span><div class="ui-prefs-accents">${ACCENTS.map((a) => `<button class="ui-prefs-accent" type="button" data-accent="${a}" style="--swatch:${a}" aria-label="Accent ${a}" title="${a}"></button>`).join('')}<label class="ui-prefs-custom" title="Custom accent">${icon('palette')}<input type="color" aria-label="Custom accent colour"></label></div></div>`);
    const accents = q(accentRow, '.ui-prefs-accents');
    const picker = q<HTMLInputElement>(accentRow, 'input');
    accents.addEventListener('click', (e) => {
      const a = (e.target as HTMLElement).closest<HTMLElement>('[data-accent]')?.dataset.accent;
      if (a) setLook({ accent: a });
    });
    picker.addEventListener('change', () => setLook({ accent: picker.value }));
    const paintLook = (): void => {
      const look = readLook();
      const shown = shownAccent(look);
      for (const [id, b] of swatches) {
        const on = id === look.theme;
        setAttr(b, 'aria-pressed', String(on));
        const border = on ? shown : THEMES[id]?.vars['--border-color'] ?? '';
        if (b.style.borderColor !== border) b.style.borderColor = border;
      }
      setText(themeName, THEMES[look.theme]?.label ?? '');
      for (const b of Array.from(accents.querySelectorAll<HTMLElement>('[data-accent]'))) b.classList.toggle('is-chosen', b.dataset.accent?.toLowerCase() === shown.toLowerCase());
      if (picker.value !== shown) picker.value = shown;
    };
    document.addEventListener('formmark:look', paintLook);
    this.syncs.push(paintLook);
    theme.rows.append(themeRow, accentRow, el('<p class="ui-prefs-note">Every theme is one of the Form family\'s 26; the accent is FormMark\'s gold unless you choose another.</p>'));
    const size = this.group('Interface Size');
    const seg = el(`<div class="ui-prefs-field"><span class="ui-prefs-label">Size</span><div class="ui-prefs-seg" role="group" aria-label="Interface size">${UI_SCALE_PRESETS.map((p) => `<button type="button" data-scale="${p}" aria-pressed="false">${pct(p)}</button>`).join('')}</div></div>`);
    const segEl = q(seg, '.ui-prefs-seg');
    segEl.addEventListener('click', (e) => {
      const v = (e.target as HTMLElement).closest<HTMLElement>('[data-scale]')?.dataset.scale;
      if (v) void setScale(Number(v));
    });
    const custom = el<HTMLLabelElement>(`<label class="ui-prefs-field"><span class="ui-prefs-label">Custom</span><span class="ui-prefs-ctl is-inline"><input class="ui-input ui-prefs-num" type="number" min="${UI_SCALE_MIN * 100}" max="${UI_SCALE_MAX * 100}" step="5" inputmode="numeric" aria-label="Interface size in percent"><span class="ui-prefs-unit">%</span></span></label>`);
    const num = q<HTMLInputElement>(custom, 'input');
    num.addEventListener('change', () => { const v = Number(num.value); if (Number.isFinite(v) && num.value !== '') void setScale(v / 100); });
    const paintScale = (): void => {
      const s = readScale();
      for (const b of Array.from(segEl.querySelectorAll<HTMLElement>('[data-scale]'))) setAttr(b, 'aria-pressed', String(Math.abs(Number(b.dataset.scale) - s) < 0.001));
      if (document.activeElement !== num) num.value = String(Math.round(s * 100));
    };
    document.addEventListener(UI_SCALE_EVENT, paintScale);
    this.syncs.push(paintScale);
    size.rows.append(seg, custom, el('<p class="ui-prefs-note">From 50% to 200%. Also View, Zoom In and Zoom Out. The canvas zoom is separate.</p>'));
    body.append(theme.node, size.node);
  }

  private fillCanvas(body: HTMLElement): void {
    const check = (label: string, sub = false): { row: HTMLLabelElement; box: HTMLInputElement } => {
      const row = el<HTMLLabelElement>(`<label class="ui-prefs-field is-check${sub ? ' is-sub' : ''}"><span class="ui-prefs-label"></span><input type="checkbox"></label>`);
      setText(q(row, '.ui-prefs-label'), label);
      return { row, box: q<HTMLInputElement>(row, 'input') };
    };
    const snap = this.group('Snap Suggestions');
    const suggest = check('Show snap suggestions while dragging');
    suggest.box.addEventListener('change', () => setSnapSettings({ suggest: suggest.box.checked }));
    snap.rows.append(suggest.row);
    const kinds = new Map<SnapKind, HTMLInputElement>();
    for (const k of SNAP_KINDS) {
      const c = check(SNAP_KIND_LABELS[k], true);
      c.box.addEventListener('change', () => setSnapSettings({ kinds: { ...snapSettings().kinds, [k]: c.box.checked } }));
      kinds.set(k, c.box);
      snap.rows.append(c.row);
    }
    snap.rows.append(el(`<p class="ui-prefs-note">While you drag a point, a handle, a contour or a component, the places it can land are marked and the nearest is highlighted; letting go lands on it. Tab and Shift Tab move through them, ${SNAP_SUPPRESS} drops snapping while it is held, and 1 to 9 keep to one kind, in the order above (0 for all). Off, points snap to the grid, guides, metrics and other points as before. Also View, Snap Suggestions.</p>`));
    const measure = this.group('Quick Measurements');
    const quick = check('Show measurements on the canvas');
    quick.box.addEventListener('change', () => setSnapSettings({ measure: quick.box.checked }));
    const hold = check('Keep the readout until Escape or a click', true);
    hold.box.addEventListener('change', () => setSnapSettings({ measureHold: hold.box.checked }));
    measure.rows.append(quick.row, hold.row, el(`<p class="ui-prefs-note">Point at one point, then another, to read the distance, the angle and dx and dy; hold ${MEASURE_KEY} to measure several points from the first. Hold ${MEASURE_KEY} while you drag to read the offset, the stem the point makes and the sidebearing change. With points selected, their width and height stay on screen. Hold ${MEASURE_KEY} over the fill to read the thickness under the pointer, with its angle, the thickness at both ends of the segment, the centre line and a thin to thick colour band; over an outline it reads the segment's angle. Readouts also compare other masters and related glyphs. Also View, Quick Measurements.</p>`));
    const paint = (s: SnapSettings): void => {
      if (suggest.box.checked !== s.suggest) suggest.box.checked = s.suggest;
      for (const [k, box] of kinds) {
        if (box.checked !== s.kinds[k]) box.checked = s.kinds[k];
        if (box.disabled === s.suggest) box.disabled = !s.suggest;
      }
      if (quick.box.checked !== s.measure) quick.box.checked = s.measure;
      if (hold.box.checked !== s.measureHold) hold.box.checked = s.measureHold;
      if (hold.box.disabled === s.measure) hold.box.disabled = !s.measure;
    };
    onSnapSettings(paint);
    this.syncs.push(() => paint(snapSettings()));
    body.append(snap.node, measure.node);
  }

  private fillAgents(body: HTMLElement): void {
    const dock = this.group('Agent Dock');
    const dockRow = el(`<div class="ui-prefs-field is-run"><span class="ui-prefs-label">A terminal, Chat for Claude Code, the Assistant, and a tab for each of Claude Code, Codex, OpenCode, Grok Build, Cursor, Antigravity and Ollama, beside your work.</span><button class="ui-btn" type="button">${icon('terminal')}<span>Show or Hide</span></button></div>`);
    q(dockRow, 'button').addEventListener('click', () => { this.dialog.close(); commands.run('dock.toggle'); });
    const followRow = el<HTMLLabelElement>('<label class="ui-prefs-field is-check"><span class="ui-prefs-label">Follow agents to the glyphs they change while you are not working</span><input type="checkbox"></label>');
    const follow = q<HTMLInputElement>(followRow, 'input');
    follow.addEventListener('change', () => { if (follow.checked !== (read(FOLLOW_KEY) !== 'off')) commands.run('view.follow_agents'); });
    this.syncs.push(() => { follow.checked = read(FOLLOW_KEY) !== 'off'; });
    const tourRow = el('<div class="ui-prefs-field is-run"><span class="ui-prefs-label">Agent dock tour</span><button class="ui-btn" type="button">Show Agent Dock Tour Again</button></div>');
    const tourNote = el('<p class="ui-prefs-note" role="status"></p>');
    q(tourRow, 'button').addEventListener('click', () => {
      showDockTourAgain().then((now) => { if (now) this.dialog.close(); else setText(tourNote, 'The tour starts the next time you open the agent dock.'); }, noticeError);
    });
    this.syncs.push(() => setText(tourNote, 'The tour shows by itself only the first time the agent dock is opened.'));
    dock.rows.append(dockRow, followRow, tourRow, tourNote);
    const outside = this.group('Outside Agents');
    const outRow = el(`<div class="ui-prefs-field is-run"><span class="ui-prefs-label">Connect Claude Code, Codex, OpenCode, Grok Build, Cursor or Antigravity running outside FormMark to this engine.</span><button class="ui-btn" type="button">Open...</button></div>`);
    q(outRow, 'button').addEventListener('click', () => { this.dialog.close(); openOutsideAgents(); });
    outside.rows.append(outRow, el('<p class="ui-prefs-note">Anything an agent would write to a file asks you first, with every argument shown.</p>'));
    body.append(dock.node, outside.node);
  }

  private fillNetwork(body: HTMLElement): void {
    const g = this.group('What FormMark Sends');
    g.rows.append(
      el('<p class="ui-prefs-note">Nothing on its own. FormMark has no account, no telemetry and no update check, and its engine listens on 127.0.0.1 only. Your projects and your icon library stay on this computer.</p>'),
      el('<p class="ui-prefs-note">The one exception is TrueType hinting: ttfautohint is downloaded only when you build with it and ask for the download, and every file is checked against a fingerprint FormMark carries before it is used. When an agent program is missing, the dock shows its maker\'s install line and runs it only when you press Install.</p>'),
      el('<p class="ui-prefs-note">The Assistant, off until you turn it on in Providers, sends what you ask it, the names of FormMark\'s commands and their results to the language model provider you chose there, and nowhere else. List Models asks that provider for its models.</p>'),
    );
    body.appendChild(g.node);
  }

  private markSection(name: string): void {
    if (this.current === name) return;
    this.current = name;
    for (const [n, sec] of this.sections) sec.classList.toggle('is-current', n === name);
    for (const [n, tab] of this.tabs) { tab.classList.toggle('is-active', n === name); markTab(tab, n === name); }
    this.queueWire();
  }

  private scrollToSection(name: string, behavior: ScrollBehavior): void {
    const sec = this.sections.get(name);
    if (!sec) return;
    if (sec.classList.contains('is-folded')) this.foldSection(name);
    const top = sec.getBoundingClientRect().top - this.pages.getBoundingClientRect().top + this.pages.scrollTop - 12;
    this.spyMuted = performance.now() + 700;
    this.pages.scrollTo({ top, behavior });
  }

  private foldSection(name: string): void {
    const sec = this.sections.get(name);
    if (!sec) return;
    const folded = !sec.classList.contains('is-folded');
    sec.classList.toggle('is-folded', folded);
    setHidden(q(sec, '.ui-prefs-secbody'), folded);
    setAttr(q(sec, '.ui-prefs-sechead'), 'aria-expanded', String(!folded));
    this.queueWire();
    this.queueSpy();
  }

  private queueSpy(): void {
    if (this.spyRaf) return;
    this.spyRaf = requestAnimationFrame(() => {
      this.spyRaf = 0;
      const pages = this.pages;
      if (!pages.clientHeight || performance.now() < this.spyMuted) return;
      const edge = pages.getBoundingClientRect().top + 24;
      const names = Array.from(this.sections.keys());
      let best = '';
      let bestD = Infinity;
      if (pages.scrollHeight > pages.clientHeight + 4 && pages.scrollTop + pages.clientHeight >= pages.scrollHeight - 2) best = names[names.length - 1] ?? '';
      else for (const [n, sec] of this.sections) {
        const top = sec.getBoundingClientRect().top;
        const d = top <= edge ? edge - top : top - edge + 100000;
        if (d < bestD) { bestD = d; best = n; }
      }
      if (best) this.markSection(best);
    });
  }

  private queueWire(): void {
    if (this.wireRaf) return;
    this.wireRaf = requestAnimationFrame(() => { this.wireRaf = 0; this.drawWire(); });
  }

  private drawWire(): void {
    if (!this.dialog.isOpen) return;
    const frame = this.dialog.frame;
    const F = frame.getBoundingClientRect();
    const tab = this.nav.querySelector<HTMLElement>('.ui-prefs-railtab.is-active');
    const head = frame.querySelector<HTMLElement>('.ui-dialog-head');
    if (!F.width || !tab || !head) return;
    const N = this.nav.getBoundingClientRect();
    let T = tab.getBoundingClientRect();
    if (T.top < N.top || T.bottom > N.bottom) {
      this.nav.scrollTop += T.top < N.top ? T.top - N.top - 6 : T.bottom - N.bottom + 6;
      T = tab.getBoundingClientRect();
    }
    const R = this.rail.getBoundingClientRect();
    const H = head.getBoundingClientRect();
    const portY = Math.round(H.bottom - F.top);
    const sx = Math.round(T.right - F.left);
    const ty = Math.round(T.top - F.top + T.height / 2);
    const rr = R.right - F.left;
    const trunk = Math.round(rr - rr * 0.45);
    const dy = portY - ty;
    const r = 10;
    const dir = dy > 0 ? 1 : -1;
    const d = Math.abs(dy) < 2 * r ? `M ${sx} ${ty} H ${trunk} V ${portY} H -7` : `M ${sx} ${ty} H ${trunk - r} a ${r} ${r} 0 0 ${dir > 0 ? 1 : 0} ${r} ${dir * r} V ${portY - dir * r} a ${r} ${r} 0 0 ${dir > 0 ? 0 : 1} ${r} ${dir * r} H -7`;
    if (d !== this.wireD) { this.wireD = d; this.shade.setAttribute('d', d); this.line.setAttribute('d', d); }
    if (portY !== this.portY) { this.portY = portY; this.port.style.transform = `translateY(${portY}px)`; }
  }
}

let prefs: Preferences | null = null;

export function openPreferences(section = ''): void {
  prefs ??= new Preferences();
  prefs.open(section);
}

commands.add({
  id: 'app.settings',
  title: 'Preferences',
  summary: 'The theme and accent, the interface size, snap suggestions and quick measurements on the canvas, the agent dock, language model providers and the Assistant, and what FormMark sends over the network.',
  icon: 'settings',
  group: 'File',
  keys: 'Mod+,',
  run: () => openPreferences(),
}, {
  id: 'app.preferences_network',
  title: 'What FormMark Sends',
  summary: 'Local only: Preferences at Network, which says what FormMark sends over the network, and when.',
  icon: 'cloudOff',
  group: 'Help',
  run: () => openPreferences('Network'),
}, {
  id: 'app.preferences_providers',
  title: 'Providers and the Assistant',
  summary: 'Preferences at Providers: the language model provider, its model and key, and whether the Assistant is on.',
  icon: 'providers',
  group: 'File',
  run: () => openPreferences('Providers'),
});
