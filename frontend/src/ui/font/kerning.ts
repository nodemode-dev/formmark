import { onShellMounted } from '../../app';
import { api } from '../../io/api';
import { commands } from '../commands';
import { el, q, setAttr, setClass, setText } from '../dom';
import { icon } from '../icons';
import { placeAt } from '../menu-fit';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';
import { KernAudit } from './kern-audit';
import { KernGroups } from './kern-groups';
import { KernTable } from './kern-table';
import { openOverlay } from './overlay';
import { loadShaper, ShapedFont } from './shaper';

const NS = 'http://www.w3.org/2000/svg';
const START = 'AVATAR Toyota WAVE LYNX Type To Ta Te Yo';

const VIEW = `<section class="ui-kerning" aria-label="Kerning" hidden>
<div class="ui-preview-bar"><div class="ui-tabs" role="tablist" aria-label="Kerning views">
<button class="ui-tab is-active" type="button" role="tab" aria-selected="true" data-ktab="words">Words</button><button class="ui-tab" type="button" role="tab" aria-selected="false" data-ktab="pairs">Pairs</button><button class="ui-tab" type="button" role="tab" aria-selected="false" data-ktab="groups">Groups</button><button class="ui-tab" type="button" role="tab" aria-selected="false" data-ktab="audit">Audit</button></div>
<span class="ui-kern-spacer"></span><button class="ui-icon-btn" type="button" data-kn="close" title="Close kerning" aria-label="Close kerning">${icon('close')}</button></div>
<div class="ui-kern-pane" data-kpane="words">
<div class="ui-preview-bar"><input class="ui-input ui-kern-text" name="ktext" dir="auto" autocomplete="off" spellcheck="false" aria-label="Kerning text" value="${START}">
<select class="ui-input" name="klang" aria-label="Word list"><option value="">Words</option></select>
<label class="ui-row">Size<input type="range" name="ksize" min="24" max="320" value="120"><span data-kn="size">120</span></label></div>
<div class="ui-preview-bar ui-kern-pair"><span class="ui-kern-names" data-kn="names">Click between two glyphs</span>
<label class="ui-row">Value<input class="ui-input ui-spacing-num" name="kvalue" inputmode="decimal" disabled></label>
<span class="ui-insp-note" data-kn="source"></span>
<button class="ui-btn" type="button" data-kn="exception" disabled title="Kern these two glyphs apart from their groups">Exception</button>
<button class="ui-icon-btn" type="button" data-kn="lock" disabled title="Lock this pair" aria-label="Lock this pair">${icon('lock')}</button>
<button class="ui-btn" type="button" data-kn="words" disabled title="Fill the line with words that hold this pair">Words with pair</button>
<span class="ui-insp-note ui-kern-hint">Alt and the arrows kern by 5, with Shift by 1; drag the second glyph.</span></div>
<div class="ui-preview-scroll ui-kern-scroll" tabindex="0"><svg class="ui-kern-svg" aria-label="Kerning line"><defs></defs><rect class="ui-kern-gap" height="0" width="0"></rect><g data-kn="glyphs"></g></svg></div></div>
<div class="ui-kern-pane" data-kpane="pairs" hidden></div>
<div class="ui-kern-pane" data-kpane="groups" hidden></div>
<div class="ui-kern-pane" data-kpane="audit" hidden></div></section>`;

interface Pair { left: string; right: string; value: number; source: string; leftGroup: string; rightGroup: string; locked: boolean; pair: [string, string]; rtl?: boolean }
interface Slot { name: string; x: number; rtl: boolean }

class Kerning {
  readonly root: HTMLElement;
  private readonly svg: SVGSVGElement;
  private readonly defs: SVGDefsElement;
  private readonly layer: SVGGElement;
  private readonly gap: SVGRectElement;
  private readonly uses: SVGUseElement[] = [];
  private font: ShapedFont | null = null;
  private order: string[] = [];
  private fontRevision = -1;
  private slots: Slot[] = [];
  private kern = new Map<string, Pair>();
  private shift: number[] = [];
  private sel = -1;
  private k = 1;
  private lineWidth = 0;
  private lefts: number[] = [];
  private drag: { start: number; k: number; delta: number } | null = null;
  private timer = 0;
  private auto = START;
  private readonly table: KernTable;
  private readonly groups: KernGroups;
  private readonly audit: KernAudit;
  private menuBack: HTMLElement | null = null;
  private readonly menu = el(`<div class="ui-pop ui-kern-menu" role="menu" aria-label="Pair" hidden><div class="ui-pop-list" role="none">
<button class="ui-pop-item" type="button" role="menuitem" data-km="exception"><i class="ui-pop-check"></i><span>Make exception</span></button>
<button class="ui-pop-item" type="button" role="menuitem" data-km="lock"><i class="ui-pop-check"></i><span>Lock pair</span></button>
<button class="ui-pop-item" type="button" role="menuitem" data-km="propose"><i class="ui-pop-check"></i><span>Propose by rule</span></button>
<button class="ui-pop-item" type="button" role="menuitem" data-km="words"><i class="ui-pop-check"></i><span>Words with this pair</span></button>
<div class="ui-pop-sep"></div><button class="ui-pop-item" type="button" role="menuitem" data-km="remove"><i class="ui-pop-check"></i><span>Remove pair</span></button></div></div>`);

  constructor(private readonly main: HTMLElement) {
    this.root = el(VIEW);
    main.append(this.root);
    (document.getElementById('overlay-root') ?? document.body).appendChild(this.menu);
    this.svg = q<SVGSVGElement>(this.root, '.ui-kern-svg');
    this.defs = q<SVGDefsElement>(this.svg, 'defs');
    this.layer = q<SVGGElement>(this.svg, '[data-kn="glyphs"]');
    this.gap = q<SVGRectElement>(this.svg, '.ui-kern-gap');
    this.table = new KernTable(q(this.root, '[data-kpane="pairs"]'));
    this.groups = new KernGroups(q(this.root, '[data-kpane="groups"]'));
    this.audit = new KernAudit(q(this.root, '[data-kpane="audit"]'), (left, right) => this.showPair(left, right));
    this.root.addEventListener('click', (e) => this.click(e));
    this.root.addEventListener('input', (e) => {
      const t = e.target as HTMLInputElement;
      if (t.name === 'ktext') this.later(120);
      if (t.name === 'ksize') { setText(q(this.root, '[data-kn="size"]'), t.value); this.layout(); }
    });
    this.root.addEventListener('change', (e) => {
      const t = e.target as HTMLInputElement;
      if (t.name === 'klang' && t.value) void this.fillWords('', '', t.value);
      if (t.name === 'kvalue') void this.setValue(Number(t.value.replace(',', '.')));
    });
    q(this.root, '[data-kpane="words"]').addEventListener('keydown', (e) => { if (!(e.target as HTMLElement).matches('input, select, textarea')) this.key(e); });
    this.svg.addEventListener('pointerdown', (e) => { if (e.button === 0) this.down(e); });
    this.svg.addEventListener('contextmenu', (e) => this.context(e));
    this.menu.addEventListener('keydown', (e) => this.menuKey(e));
    this.menu.addEventListener('click', (e) => {
      const act = (e.target as HTMLElement).closest<HTMLElement>('[data-km]')?.dataset.km;
      this.hideMenu();
      const p = this.pair();
      if (!act || !p) return;
      if (act === 'exception') void this.exception();
      if (act === 'lock') void this.lock();
      if (act === 'words') void this.fillWords(this.charOf(p.left), this.charOf(p.right), '');
      if (act === 'remove') void api.run('kern.set', { left: p.pair[0], right: p.pair[1], value: 0, master: projectStore.master }).catch(noticeError);
      if (act === 'propose') void api.run('assist.kern', { pairs: `${p.left} ${p.right}` }).then((r) => {
        const got = (r as { result: { proposals: Array<{ proposal: number | null }> } }).result.proposals[0];
        setText(q(this.root, '[data-kn="source"]'), got?.proposal === null || got === undefined ? 'No proposal: one of the glyphs has no outline.' : `Proposed by rule: ${got.proposal}`);
      }, noticeError);
    });
    document.addEventListener('pointerdown', (e) => { if (!this.menu.hidden && !this.menu.contains(e.target as Node)) this.hideMenu(); }, true);
    window.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !this.menu.hidden) { e.preventDefault(); e.stopPropagation(); this.hideMenu(); } }, true);
    document.addEventListener('formmark:view', (e) => { if ((e as CustomEvent).detail !== 'kerning' && this.isOpen) this.close(); });
    window.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && this.isOpen && !e.defaultPrevented && !openOverlay()) { this.close(); e.preventDefault(); }
    }, true);
    projectStore.onChange(({ kind, names }) => {
      if (!this.isOpen) return;
      if (kind === 'previews') { for (const n of names) this.define(n); this.layout(); }
      if (kind === 'glyphs') { for (const n of names) this.define(n, true); this.later(300, true); }
      if (kind === 'type') { this.later(60, [...names].some((p) => p === 'features')); this.table.later(); this.groups.later(); this.audit.later(); }
      if (kind === 'all') { this.later(200, true); this.table.later(); this.groups.later(); this.audit.later(); }
    });
    this.root.addEventListener('keydown', (e) => { if (e.key !== 'Escape') e.stopPropagation(); });
  }

  get isOpen(): boolean { return !this.root.hidden; }

  open(tab = 'words'): void {
    document.dispatchEvent(new CustomEvent('formmark:view', { detail: 'kerning' }));
    this.main.dataset.kerning = '';
    this.ownText();
    this.root.hidden = false;
    this.tab(tab);
    void this.languages();
    void this.refresh(true);
  }

  close(): void {
    if (this.root.contains(document.activeElement)) (document.activeElement as HTMLElement).blur();
    this.root.hidden = true;
    delete this.main.dataset.kerning;
  }

  tab(name: string): void {
    for (const b of this.root.querySelectorAll<HTMLElement>('[data-ktab]')) {
      const on = b.dataset.ktab === name;
      setClass(b, 'is-active', on);
      setAttr(b, 'aria-selected', String(on));
    }
    for (const p of this.root.querySelectorAll<HTMLElement>('[data-kpane]')) { const on = p.dataset.kpane === name; if (p.hidden === on) p.hidden = !on; }
    if (name === 'pairs') this.table.show();
    if (name === 'groups') this.groups.show();
    if (name === 'audit') this.audit.showPane();
    if (name === 'words') q(this.root, '.ui-kern-scroll').focus({ preventScroll: true });
  }

  private click(e: Event): void {
    const t = e.target as HTMLElement;
    const tab = t.closest<HTMLElement>('[data-ktab]')?.dataset.ktab;
    if (tab) { this.tab(tab); return; }
    const act = t.closest<HTMLElement>('[data-kn]')?.dataset.kn;
    if (act === 'close') this.close();
    if (act === 'exception') void this.exception();
    if (act === 'lock') void this.lock();
    if (act === 'words') { const p = this.pair(); if (p) void this.fillWords(this.charOf(p.left), this.charOf(p.right), ''); }
  }

  private async languages(): Promise<void> {
    const sel = q<HTMLSelectElement>(this.root, '[name="klang"]');
    if (sel.options.length > 1) return;
    try {
      const r = await api.run('kern.words', {}) as { result: { languages: Record<string, string> } };
      sel.append(...Object.entries(r.result.languages).map(([k, v]) => { const o = document.createElement('option'); o.value = k; o.textContent = v; return o; }));
    } catch { return; }
  }

  async showPair(left: string, right: string): Promise<void> {
    const a = this.charOf(left), b = this.charOf(right);
    if (!a || !b) { notice(`${a ? right : left} has no Unicode value, so it cannot be typed in the line.`); return; }
    q<HTMLInputElement>(this.root, '[name="ktext"]').value = `${a}${b}`;
    this.sel = -1;
    this.tab('words');
    await this.refresh(false);
    this.select(1);
  }

  private charOf(name: string): string {
    const g = (projectStore.doc.glyphs ?? []).find((x) => x.name === name);
    const u = g?.unicodes[0];
    return u ? String.fromCodePoint(parseInt(u, 16)) : '';
  }

  private async fillWords(left: string, right: string, language: string): Promise<void> {
    try {
      const r = await api.run('kern.words', left || right ? { left, right, language } : { language }) as { result: { words: string[] } };
      const input = q<HTMLInputElement>(this.root, '[name="ktext"]');
      input.value = r.result.words.join(' ');
      q<HTMLSelectElement>(this.root, '[name="klang"]').value = '';
      this.sel = -1;
      void this.refresh(false);
    } catch (err) { noticeError(err); }
  }

  private later(ms: number, rebuild = false): void {
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.refresh(rebuild), ms);
  }

  private async refresh(rebuild: boolean): Promise<void> {
    if (!this.isOpen || projectStore.doc.kind !== 'font') return;
    try {
      await loadShaper();
      if (rebuild || !this.font || this.fontRevision < 0) {
        const r = await api.run('font.preview_binary', { master: projectStore.master }) as { result: { data: string; glyphOrder: string[]; revision: number } };
        this.font = new ShapedFont(bytes(r.result.data));
        this.order = r.result.glyphOrder;
        this.fontRevision = r.result.revision;
      }
      this.ownText();
      const text = q<HTMLInputElement>(this.root, '[name="ktext"]').value;
      const line = this.font.shapeLine(text, 0, ['-kern']);
      this.slots = line.glyphs.map((g) => ({ name: this.order[g.gid] ?? '.notdef', x: g.x, rtl: g.rtl }));
      this.lineWidth = line.width;
      const logical: string[] = [];
      for (let i = 0; i < this.slots.length;) {
        let j = i;
        while (j < this.slots.length && this.slots[j].rtl === this.slots[i].rtl) j++;
        const run = this.slots.slice(i, j).map((s) => s.name);
        logical.push(...(this.slots[i].rtl ? run.reverse() : run), '.notdef');
        i = j;
      }
      const r = await api.run('kern.resolve', { names: logical.join(' '), master: projectStore.master }) as { result: { pairs: Pair[] } };
      this.kern = new Map(r.result.pairs.map((p) => [`${p.left} ${p.right}`, p]));
      if (this.sel >= this.slots.length) this.sel = -1;
      projectStore.want([...new Set(this.slots.map((s) => s.name))]);
      for (const s of this.slots) this.define(s.name);
      this.layout();
      this.paintPair();
    } catch (err) { noticeError(err); }
  }

  private ownText(): void {
    const input = q<HTMLInputElement>(this.root, '[name="ktext"]');
    if (input.value !== this.auto) return;
    this.auto = this.sample();
    if (input.value !== this.auto) input.value = this.auto;
  }

  private sample(): string {
    const have = new Set((projectStore.doc.glyphs ?? []).flatMap((g) => g.unicodes.map((u) => String.fromCodePoint(parseInt(u, 16)))));
    const wanted = [...START].filter((c) => c !== ' ');
    if (wanted.filter((c) => have.has(c)).length * 2 >= wanted.length) return START;
    const own = [...have].filter((c) => /[\p{L}\p{N}]/u.test(c));
    const upper = own.filter((c) => c !== c.toLowerCase()).slice(0, 26), rest = own.filter((c) => c === c.toLowerCase()).slice(0, 26);
    return [upper.join(''), rest.join('')].filter(Boolean).join(' ') || START;
  }

  private define(name: string, force = false): void {
    const p = projectStore.preview(name);
    if (!p) return;
    const id = `kn-${name}`;
    let node = this.defs.querySelector<SVGPathElement>(`#${CSS.escape(id)}`);
    if (node && !force && node.getAttribute('d') === p.path) return;
    if (!node) { node = document.createElementNS(NS, 'path'); node.id = id; this.defs.appendChild(node); }
    if (node.getAttribute('d') !== p.path) node.setAttribute('d', p.path);
  }

  private pairAt(i: number): Pair | undefined {
    if (i <= 0 || i >= this.slots.length) return undefined;
    const a = this.slots[i - 1], b = this.slots[i];
    if (a.rtl !== b.rtl) return undefined;
    return this.kern.get(a.rtl ? `${b.name} ${a.name}` : `${a.name} ${b.name}`);
  }

  private pair(): Pair | undefined { return this.pairAt(this.sel); }

  private layout(): void {
    if (!this.isOpen || !this.font) return;
    const size = Number(q<HTMLInputElement>(this.root, '[name="ksize"]').value);
    const k = size / this.font.upem;
    const doc = projectStore.doc;
    const upm = doc.unitsPerEm ?? this.font.upem;
    const asc = doc.ascender ?? upm * 0.8, desc = doc.descender ?? -upm * 0.2;
    const base = 24 + asc * k, height = (asc - desc) * k + 48;
    let acc = 0;
    this.shift = this.slots.map((_, i) => { acc += this.pairAt(i)?.value ?? 0; if (this.drag && i === this.sel) acc += this.drag.delta; return acc; });
    const width = this.slots.length ? this.lineWidth + acc : 0;
    const box = this.svg.parentElement!.clientWidth - 32;
    const rtl = this.slots.length > 0 && this.slots.every((s) => s.rtl);
    const x0 = 16 + (rtl ? Math.max(0, box - width * k) : 0);
    this.lefts = this.slots.map((s, i) => x0 + (s.x + this.shift[i]) * k);
    this.slots.forEach((s, i) => {
      let use = this.uses[i];
      if (!use) { use = document.createElementNS(NS, 'use'); use.setAttribute('class', 'ui-kern-ink'); this.layer.appendChild(use); this.uses.push(use); }
      setAttr(use, 'href', `#kn-${s.name}`);
      setAttr(use, 'data-i', String(i));
      setAttr(use, 'transform', `translate(${(x0 + (s.x + this.shift[i]) * k).toFixed(2)} ${base.toFixed(2)}) scale(${k.toFixed(5)} ${(-k).toFixed(5)})`);
      if (use.style.display) use.style.display = '';
    });
    for (let i = this.slots.length; i < this.uses.length; i++) if (this.uses[i].style.display !== 'none') this.uses[i].style.display = 'none';
    if (this.sel > 0 && this.sel < this.slots.length) {
      const x = x0 + (this.slots[this.sel].x + this.shift[this.sel]) * k;
      setAttr(this.gap, 'x', (x - 1).toFixed(2)); setAttr(this.gap, 'y', '8'); setAttr(this.gap, 'width', '2'); setAttr(this.gap, 'height', (height - 16).toFixed(2));
    } else setAttr(this.gap, 'height', '0');
    setAttr(this.svg, 'width', String(Math.ceil(Math.max(box, width * k + 32))));
    setAttr(this.svg, 'height', String(Math.ceil(height)));
    this.k = k;
  }

  private paintPair(): void {
    const p = this.pair();
    const value = q<HTMLInputElement>(this.root, '[name="kvalue"]');
    for (const b of this.root.querySelectorAll<HTMLButtonElement>('[data-kn="exception"], [data-kn="lock"], [data-kn="words"]')) b.disabled = !p;
    value.disabled = !p;
    if (!p) { setText(q(this.root, '[data-kn="names"]'), 'Click between two glyphs'); setText(q(this.root, '[data-kn="source"]'), ''); if (document.activeElement !== value) value.value = ''; return; }
    setText(q(this.root, '[data-kn="names"]'), p.rtl ? `${p.right}  ${p.left}  · RTL` : `${p.left}  ${p.right}`);
    if (document.activeElement !== value) value.value = String(p.value);
    const groups = [p.leftGroup && `@${p.leftGroup}`, p.rightGroup && `@${p.rightGroup}`].filter(Boolean).join(' and ');
    const from = p.source === 'groups' ? `from the groups ${groups}` : p.source === 'exception' ? 'an exception' : p.source === 'glyphs' ? 'a glyph pair' : groups ? `none yet; would use ${groups}` : 'none yet';
    setText(q(this.root, '[data-kn="source"]'), `${from}${p.locked ? ', locked' : ''}`);
    const lock = q<HTMLButtonElement>(this.root, '[data-kn="lock"]');
    setHtmlOnce(lock, icon(p.locked ? 'unlock' : 'lock'), p.locked ? 'u' : 'l');
    setAttr(lock, 'title', p.locked ? 'Unlock this pair' : 'Lock this pair');
  }

  private select(i: number): void {
    this.sel = Math.max(1, Math.min(this.slots.length - 1, i));
    this.layout();
    this.paintPair();
  }

  private async adjust(delta: number): Promise<void> {
    const p = this.pair();
    if (!p || !delta) return;
    p.value += delta;
    this.layout();
    this.paintPair();
    try { await api.run('kern.adjust', { left: p.left, right: p.right, delta, master: projectStore.master }); } catch (err) { p.value -= delta; this.layout(); this.paintPair(); noticeError(err); }
  }

  private async setValue(v: number): Promise<void> {
    const p = this.pair();
    if (!p || !Number.isFinite(v)) return;
    await this.adjust(v - p.value);
  }

  private async exception(): Promise<void> {
    const p = this.pair();
    if (!p) return;
    try { await api.run('kern.adjust', { left: p.left, right: p.right, delta: 0, level: 'exception', master: projectStore.master }); } catch (err) { noticeError(err); }
  }

  private async lock(): Promise<void> {
    const p = this.pair();
    if (!p) return;
    try { await api.run('kern.lock', { pairs: p.pair.join(' '), locked: !p.locked }); } catch (err) { noticeError(err); }
  }

  private key(e: KeyboardEvent): void {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    e.preventDefault();
    const dir = e.key === 'ArrowRight' ? 1 : -1;
    if (!e.altKey) { this.select((this.sel < 0 ? 0 : this.sel) + dir); return; }
    const step = e.shiftKey ? 1 : (e.metaKey || e.ctrlKey) ? 50 : 5;
    void this.adjust(dir * step);
  }

  private down(e: PointerEvent): void {
    const i = this.slotAt(e.clientX);
    if (i <= 0) return;
    e.preventDefault();
    this.select(i);
    q(this.root, '.ui-kern-scroll').focus({ preventScroll: true });
    this.drag = { start: e.clientX, k: this.k, delta: 0 };
    this.svg.setPointerCapture(e.pointerId);
    const move = (ev: PointerEvent): void => { if (!this.drag) return; this.drag.delta = Math.round((ev.clientX - this.drag.start) / this.drag.k); this.layout(); };
    const up = (): void => {
      this.svg.removeEventListener('pointermove', move);
      const d = this.drag?.delta ?? 0;
      this.drag = null;
      void this.adjust(d);
    };
    this.svg.addEventListener('pointermove', move);
    this.svg.addEventListener('pointerup', up, { once: true });
  }

  private context(e: MouseEvent): void {
    const i = this.slotAt(e.clientX);
    if (i <= 0 || !this.pairAt(i)) return;
    e.preventDefault();
    this.select(i);
    const p = this.pair()!;
    setText(q(this.menu, '[data-km="lock"] span'), p.locked ? 'Unlock pair' : 'Lock pair');
    q<HTMLButtonElement>(this.menu, '[data-km="remove"]').disabled = !p.source;
    this.menuBack = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    placeAt(this.menu, e.clientX, e.clientY);
    q<HTMLButtonElement>(this.menu, '.ui-pop-item').focus();
  }

  private menuKey(e: KeyboardEvent): void {
    const rows = Array.from(this.menu.querySelectorAll<HTMLButtonElement>('.ui-pop-item:not(:disabled)'));
    const at = rows.indexOf(document.activeElement as HTMLButtonElement);
    const to = e.key === 'ArrowDown' ? at + 1 : e.key === 'ArrowUp' ? at - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? rows.length - 1 : NaN;
    if (Number.isNaN(to)) return;
    e.preventDefault();
    e.stopPropagation();
    rows[(to + rows.length) % rows.length]?.focus();
  }

  private hideMenu(): void {
    if (this.menu.hidden) return;
    const inside = this.menu.contains(document.activeElement);
    this.menu.hidden = true;
    if (inside && this.menuBack?.isConnected) this.menuBack.focus({ preventScroll: true });
    this.menuBack = null;
  }

  private slotAt(clientX: number): number {
    const x = clientX - this.svg.getBoundingClientRect().left;
    let at = -1;
    this.lefts.forEach((left, i) => { if (left <= x) at = i; });
    return at;
  }
}

function setHtmlOnce(node: HTMLElement, html: string, key: string): void {
  if (node.dataset.key === key) return;
  node.dataset.key = key;
  node.innerHTML = html;
}

function bytes(b64: string): Uint8Array {
  const raw = atob(b64);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

let view: Kerning | null = null;
onShellMounted(({ hosts }) => {
  view = new Kerning(hosts.main);
  const font = (): boolean => projectStore.doc.open && projectStore.doc.kind === 'font';
  commands.add({ id: 'kern.view', title: 'Kerning', summary: 'Kern in real words: click between two glyphs, then type a value, use Alt and the arrows, or drag the second glyph. Group pairs, exceptions and locks show for each pair.', icon: 'kern', group: 'Kerning', keys: 'Mod+Alt+J', enabled: font, run: () => { if (view?.isOpen) view.close(); else view?.open('words'); } });
  commands.add({ id: 'kern.pairs_view', title: 'Kerning Pairs', summary: 'Every kerning pair in a table to sort, filter and change in bulk, with proposals by rule, scaling and copying between masters.', icon: 'kern', group: 'Kerning', enabled: font, run: () => view?.open('pairs') });
  commands.add({ id: 'kern.groups_view', title: 'Kerning Groups', summary: 'Drag glyphs onto the left and right side groups that share kerning.', icon: 'kern', group: 'Kerning', enabled: font, run: () => view?.open('groups') });
  commands.add({ id: 'kern.audit_view', title: 'Audit Kerning', summary: 'List exceptions and the redundant ones, pairs whose outlines collide or nearly collide, and common pairs with no kerning; remove, convert or add each with one click.', icon: 'kern', group: 'Kerning', enabled: font, run: () => view?.open('audit') });
});
