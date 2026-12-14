import { onShellMounted } from '../../app';
import { api } from '../../io/api';
import { glyphEditor } from '../canvas';
import { commands } from '../commands';
import { el, q, setAttr, setText } from '../dom';
import { icon } from '../icons';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';
import { openOverlay } from './overlay';
import { proposeSpacing } from './space-dialog';

const NS = 'http://www.w3.org/2000/svg';
const STRINGS = ['nnonoo', 'HHOHOO', 'nanbncndnenfngnhninjnknlnmnonpnqnrnsntnunvnwnxnynzn', 'HAHBHCHDHEHFHGHHHIHJHKHLHMHNHOHPHQHRHSHTHUHVHWHXHYHZH', 'oaobocodoeofogohoiojokolomonoooopoqorosotouovowoxoyozo', '0123456789'];

const VIEW = `<section class="ui-spacing" aria-label="Spacing" hidden>
<div class="ui-preview-bar"><input class="ui-input ui-spacing-text" name="stext" value="nnonoo" placeholder="Glyphs, or /name for any glyph" autocomplete="off" spellcheck="false" aria-label="Spacing string">
<select class="ui-input" name="sstring" aria-label="Control strings"><option value="">Control strings</option>${STRINGS.map((s) => `<option>${s}</option>`).join('')}</select>
<label class="ui-row">Size<input type="range" name="ssize" min="24" max="320" value="120"><span data-sp="size">120</span></label>
<span class="ui-insp-note" data-sp="sel" aria-live="polite">Click a glyph; Alt and the arrows move its left side, Alt Shift the right side.</span>
<label class="ui-row">Left<input class="ui-input ui-spacing-num" name="sleft" inputmode="decimal"></label><label class="ui-row">Right<input class="ui-input ui-spacing-num" name="sright" inputmode="decimal"></label>
<label class="ui-row">Width<input class="ui-input ui-spacing-num" name="swidth" inputmode="decimal"></label>
<button class="ui-btn" type="button" data-sp="propose" title="Propose sidebearings for the glyphs in the line, by rule">Propose Spacing...</button>
<button class="ui-icon-btn" type="button" data-sp="close" title="Close spacing" aria-label="Close spacing">${icon('close')}</button></div>
<div class="ui-preview-scroll ui-spacing-scroll" tabindex="0"><svg class="ui-spacing-svg" aria-label="Spacing string"><defs></defs><g data-sp="glyphs"></g></svg></div></section>`;

interface Metric { width: number; lsb: number | null; rsb: number | null }

class Spacing {
  readonly root: HTMLElement;
  private readonly svg: SVGSVGElement;
  private readonly defs: SVGDefsElement;
  private readonly layer: SVGGElement;
  private readonly metrics = new Map<string, Metric>();
  private names: string[] = [];
  private selected = -1;
  private readonly slots: Array<{ g: SVGGElement; box: SVGRectElement; ink: SVGUseElement; left: SVGRectElement; right: SVGRectElement }> = [];

  constructor(private readonly main: HTMLElement) {
    this.root = el(VIEW);
    main.append(this.root);
    this.svg = q<SVGSVGElement>(this.root, '.ui-spacing-svg');
    this.defs = q<SVGDefsElement>(this.svg, 'defs');
    this.layer = q<SVGGElement>(this.root, '[data-sp="glyphs"]');
    this.root.addEventListener('input', (e) => {
      const t = e.target as HTMLInputElement;
      if (t.name === 'stext') void this.parse();
      if (t.name === 'ssize') { setText(q(this.root, '[data-sp="size"]'), t.value); this.layout(); }
    });
    this.root.addEventListener('change', (e) => {
      const t = e.target as HTMLInputElement;
      if (t.name === 'sstring' && t.value) { q<HTMLInputElement>(this.root, '[name="stext"]').value = t.value; t.value = ''; void this.parse(); }
      const n = Number(t.value.replace(',', '.'));
      if (t.name === 'sleft' && Number.isFinite(n)) void this.set({ left: n });
      if (t.name === 'sright' && Number.isFinite(n)) void this.set({ right: n });
      if (t.name === 'swidth' && Number.isFinite(n)) void this.set({ width: n });
    });
    this.root.addEventListener('keydown', (e) => this.key(e));
    this.root.addEventListener('click', (e) => {
      const t = e.target as Element;
      if ((t as HTMLElement).closest?.('[data-sp="close"]')) { this.close(); return; }
      if ((t as HTMLElement).closest?.('[data-sp="propose"]')) { proposeSpacing([...new Set(this.names)]); return; }
      const slot = t.closest('[data-slot]');
      if (slot) { this.selected = Number(slot.getAttribute('data-slot')); this.paintSelection(); q(this.root, '.ui-spacing-scroll').focus({ preventScroll: true }); }
    });
    this.root.addEventListener('dblclick', (e) => {
      const slot = (e.target as Element).closest('[data-slot]');
      const name = slot ? this.names[Number(slot.getAttribute('data-slot'))] : '';
      if (name) { this.close(); void glyphEditor()?.open(name); }
    });
    document.addEventListener('formmark:view', (e) => { if ((e as CustomEvent).detail !== 'spacing' && this.isOpen) this.close(); });
    window.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && this.isOpen && !e.defaultPrevented && !openOverlay()) { this.close(); e.preventDefault(); }
    }, true);
    projectStore.onChange(({ kind, names }) => {
      if (!this.isOpen) return;
      const mine = this.names.filter((n) => names.has(n));
      if (kind === 'previews') { for (const n of names) this.define(n); this.layout(); }
      if (kind === 'glyphs' && mine.length) void this.refresh([...new Set(mine)]);
      if (kind === 'all') void this.parse();
    });
  }

  get isOpen(): boolean { return !this.root.hidden; }

  open(): void {
    document.dispatchEvent(new CustomEvent('formmark:view', { detail: 'spacing' }));
    this.main.dataset.spacing = '';
    this.root.hidden = false;
    void this.parse();
    q<HTMLInputElement>(this.root, '[name="stext"]').focus();
  }

  close(): void {
    if (this.root.contains(document.activeElement)) (document.activeElement as HTMLElement).blur();
    this.root.hidden = true;
    delete this.main.dataset.spacing;
  }

  private async parse(): Promise<void> {
    const text = q<HTMLInputElement>(this.root, '[name="stext"]').value;
    const byCode = new Map<string, string>();
    for (const g of projectStore.doc.glyphs ?? []) for (const u of g.unicodes) if (!byCode.has(u)) byCode.set(u, g.name);
    const have = new Set((projectStore.doc.glyphs ?? []).map((g) => g.name));
    const out: string[] = [];
    for (const m of text.matchAll(/\/([A-Za-z0-9_.-]+)\s?|([\s\S])/gu)) {
      if (m[1]) { if (have.has(m[1])) out.push(m[1]); continue; }
      const code = (m[2].codePointAt(0) ?? 0).toString(16).toUpperCase().padStart(4, '0');
      const name = byCode.get(code);
      if (name) out.push(name);
    }
    this.names = out.slice(0, 400);
    if (this.selected >= this.names.length) this.selected = -1;
    await this.refresh([...new Set(this.names)].filter((n) => !this.metrics.has(n)));
  }

  private async refresh(names: string[]): Promise<void> {
    if (names.length) {
      try {
        const r = await api.run('font.glyphs', { sides: true, names: names.join(' ') }) as { result: { glyphs: Array<{ name: string; width: number; lsb: number | null; rsb: number | null }> } };
        for (const g of r.result.glyphs) if (this.names.includes(g.name)) this.metrics.set(g.name, { width: g.width, lsb: g.lsb ?? null, rsb: g.rsb ?? null });
      } catch (err) { noticeError(err); }
      for (const n of names) this.define(n, true);
    }
    projectStore.want([...new Set(this.names)]);
    this.layout();
    this.paintSelection();
  }

  private define(name: string, force = false): void {
    if (!this.names.includes(name)) return;
    const p = projectStore.preview(name);
    if (!p) return;
    const id = `sp-${name}`;
    let node = this.defs.querySelector<SVGPathElement>(`#${CSS.escape(id)}`);
    if (node && !force && node.getAttribute('d') === p.path) return;
    if (!node) { node = document.createElementNS(NS, 'path'); node.id = id; this.defs.appendChild(node); }
    if (node.getAttribute('d') !== p.path) node.setAttribute('d', p.path);
  }

  private layout(): void {
    if (!this.isOpen) return;
    const size = Number(q<HTMLInputElement>(this.root, '[name="ssize"]').value);
    const doc = projectStore.doc;
    const upm = doc.unitsPerEm ?? 1000, asc = doc.ascender ?? upm * 0.8, desc = doc.descender ?? -upm * 0.2;
    const k = size / upm;
    const top = 24 + asc * k, height = (asc - desc) * k + 48;
    let x = 24;
    this.names.forEach((name, i) => {
      const m = this.metrics.get(name) ?? { width: upm / 2, lsb: null, rsb: null };
      let s = this.slots[i];
      if (!s) {
        const g = document.createElementNS(NS, 'g');
        const box = document.createElementNS(NS, 'rect'); box.setAttribute('class', 'ui-sp-box');
        const left = document.createElementNS(NS, 'rect'); left.setAttribute('class', 'ui-sp-side');
        const right = document.createElementNS(NS, 'rect'); right.setAttribute('class', 'ui-sp-side');
        const ink = document.createElementNS(NS, 'use'); ink.setAttribute('class', 'ui-sp-ink');
        g.append(box, left, right, ink);
        this.layer.appendChild(g);
        s = { g, box, ink, left, right };
        this.slots.push(s);
      }
      const w = m.width * k;
      set(s.g, { 'data-slot': String(i), transform: `translate(${x.toFixed(2)} 0)` });
      set(s.box, { x: '0', y: '12', width: Math.max(0, w).toFixed(2), height: (height - 24).toFixed(2) });
      set(s.left, { x: '0', y: '12', width: Math.max(0, (m.lsb ?? 0) * k).toFixed(2), height: (height - 24).toFixed(2) });
      set(s.right, { x: Math.max(0, w - (m.rsb ?? 0) * k).toFixed(2), y: '12', width: Math.max(0, (m.rsb ?? 0) * k).toFixed(2), height: (height - 24).toFixed(2) });
      set(s.ink, { href: `#sp-${name}`, transform: `translate(0 ${top.toFixed(2)}) scale(${k.toFixed(5)} ${(-k).toFixed(5)})` });
      if (s.g.style.display) s.g.style.display = '';
      x += w;
    });
    for (let i = this.names.length; i < this.slots.length; i++) if (this.slots[i].g.style.display !== 'none') this.slots[i].g.style.display = 'none';
    setAttr(this.svg, 'width', String(Math.ceil(x + 24)));
    setAttr(this.svg, 'height', String(Math.ceil(height)));
  }

  private paintSelection(): void {
    this.slots.forEach((s, i) => s.g.classList.toggle('is-selected', i === this.selected));
    const name = this.names[this.selected];
    const m = name ? this.metrics.get(name) : undefined;
    setText(q(this.root, '[data-sp="sel"]'), name ? `${name}` : 'Click a glyph; Alt and the arrows move its left side, Alt Shift the right side.');
    const put = (n: string, v: number | null | undefined): void => { const i = q<HTMLInputElement>(this.root, `[name="${n}"]`); if (document.activeElement !== i) i.value = v === null || v === undefined ? '' : String(v); i.disabled = !name; };
    put('sleft', m?.lsb); put('sright', m?.rsb); put('swidth', m?.width);
  }

  private async set(values: { left?: number; right?: number; width?: number }, delta = false): Promise<void> {
    const name = this.names[this.selected];
    if (!name) return;
    try { await api.run('glyph.set_metrics', { names: name, ...values, delta }); } catch (err) { noticeError(err); }
  }

  private key(e: KeyboardEvent): void {
    if (e.key === 'Escape') return;
    const inField = e.target instanceof HTMLInputElement;
    e.stopPropagation();
    if (inField) return;
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      const step = (e.key === 'ArrowRight' ? 1 : -1) * ((e.metaKey || e.ctrlKey) ? 10 : 1) * (e.altKey ? 1 : 0);
      if (!e.altKey) { this.selected = Math.max(0, Math.min(this.names.length - 1, this.selected + (e.key === 'ArrowRight' ? 1 : -1))); this.paintSelection(); e.preventDefault(); return; }
      e.preventDefault();
      void this.set(e.shiftKey ? { right: step } : { left: step }, true);
    }
  }
}

function set(node: Element, values: Record<string, string>): void {
  for (const [k, v] of Object.entries(values)) if (node.getAttribute(k) !== v) node.setAttribute(k, v);
}

let spacing: Spacing | null = null;
onShellMounted(({ hosts }) => {
  spacing = new Spacing(hosts.main);
  commands.add({
    id: 'font.spacing_view', title: 'Spacing', summary: 'Space glyphs in a line of control strings like nnonoo and HHOHOO: click a glyph, then set its sidebearings, or move them with Alt and the arrows.', icon: 'glyph', group: 'Font', keys: 'Mod+Alt+K',
    enabled: () => projectStore.doc.open && projectStore.doc.kind === 'font', run: () => { if (spacing?.isOpen) spacing.close(); else spacing?.open(); },
  });
});
