import { onShellMounted } from '../../app';
import { api } from '../../io/api';
import { commands } from '../commands';
import { Dialog } from '../dialogs';
import { el, q, setAttr, setClass, setHidden, setText, store, stored } from '../dom';
import { icon } from '../icons';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';
import { attrs, type Editor, Pool, svg, type Pointer, type Tool } from './editor';
import { hitPoint, key, type Ref } from './geometry';
import { glyphEditor } from './index';

type Axis = 'x' | 'y';
type P2 = [number, number];
interface Hint { index: number; cmd: string; axis: Axis; pt?: P2; from?: P2; to?: P2; a?: P2; b?: P2; ref?: P2; zone?: string; stem?: string; round?: boolean; min?: boolean; ppem?: P2; shift?: number; phase?: string; missing?: P2[] }
interface Zone { name: string; axis: Axis; pos: number; overshoot: number }
interface Stem { name: string; axis: Axis; width: number }
interface Listing { hints: Hint[]; zones: Zone[]; stems: Stem[]; automaticZones: boolean; master: string }
interface Bitmap { x0: number; y0: number; width: number; height: number; rows: string[]; path: string; advance: number }
interface Preview { hinted: Bitmap; unhinted: Bitmap; source: 'manual' | 'auto'; dropped: number; ok: boolean }
interface Mark { index: number; x: number; y: number }

const SHOW_KEY = 'formmark.ttHints';
const PPEM_KEY = 'formmark.ttHintsPpem';
const POINTS: Record<string, string[]> = { align: ['pt'], link: ['from', 'to'], double: ['a', 'b'], interpolate: ['pt', 'a', 'b'], shift: ['pt', 'ref'], anchor: ['pt'], round: ['pt'], delta: ['pt'] };
const NEEDS: Record<string, number> = { align: 1, link: 2, double: 2, interpolate: 3, shift: 2, anchor: 1, round: 1, delta: 1 };
const HOW: Record<string, string> = {
  align: 'Align the picked point to a zone', link: 'Link: pick the reference point, then the point to place at a distance (a stem width when one is chosen)',
  double: 'Double link: pick both edges of a stem; both are placed on the grid around their middle', interpolate: 'Interpolate: pick the two reference points, then the point to keep in proportion between them',
  shift: 'Shift: pick the reference point, then the point that moves as far as it did', anchor: 'Anchor: touch the picked point where it is', round: 'Round the picked point to the pixel grid',
  delta: 'Delta: move the picked point by a fraction of a pixel at the sizes given',
};
const SHIFTS = [-1, -0.875, -0.75, -0.625, -0.5, -0.375, -0.25, -0.125, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1];
const TOOL_ICON = '<span class="ui-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h16M4 4h16"/><path d="M8 20V8M8 8l-2.5 2.5M8 8l2.5 2.5"/><rect x="13" y="9" width="6" height="6"/></svg></span>';
const BAR_ICON = '<span class="ui-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 5h18M3 19h18"/><path d="M7 19c0-7 3-10 7-10"/><path d="M12 7l2 2-2 2"/><circle cx="17" cy="9" r="1.5"/></svg></span>';

const SECTION = `<section class="ui-insp-section ui-tth" data-part="tthints"><h3 class="ui-insp-head">TrueType hints</h3>
<div class="ui-tth-size"><label class="ui-insp-field"><span>Pixels per em</span><input type="range" name="tth-ppem" min="6" max="72" step="1" value="12"></label><output class="ui-tth-ppem">12</output></div>
<div class="ui-tth-previews"><figure class="ui-tth-fig"><canvas class="ui-tth-canvas" data-tth="hinted" width="128" height="150" aria-label="Hinted pixels"></canvas><figcaption>Hinted</figcaption></figure><figure class="ui-tth-fig"><canvas class="ui-tth-canvas" data-tth="plain" width="128" height="150" aria-label="Unhinted pixels"></canvas><figcaption>Unhinted</figcaption></figure></div>
<div class="ui-insp-note ui-tth-state" data-tth="state"></div>
<div class="ui-seg" data-group="tth-axis"><button class="ui-btn" type="button" data-axis="y" aria-pressed="true">Y heights</button><button class="ui-btn" type="button" data-axis="x" aria-pressed="false">X widths</button></div>
<div class="ui-insp-note ui-tth-picks" data-tth="picks"></div>
<div class="ui-tth-cmds">${Object.keys(NEEDS).map((c) => `<button class="ui-btn" type="button" data-tth-add="${c}" title="${HOW[c]}">${c === 'double' ? 'Double' : c[0].toUpperCase() + c.slice(1)}</button>`).join('')}</div>
<div class="ui-insp-grid"><label class="ui-insp-field"><span>Zone</span><select class="ui-input" name="tth-zone"></select></label><label class="ui-insp-field"><span>Stem width</span><select class="ui-input" name="tth-stem"></select></label></div>
<div class="ui-insp-grid ui-tth-delta"><label class="ui-insp-field"><span>Delta from ppem</span><input class="ui-input" name="tth-dfrom" inputmode="numeric" value="12"></label><label class="ui-insp-field"><span>to ppem</span><input class="ui-input" name="tth-dto" inputmode="numeric" value="12"></label>
<label class="ui-insp-field"><span>Shift (pixels)</span><select class="ui-input" name="tth-dshift">${SHIFTS.map((s) => `<option value="${s}"${s === 0.125 ? ' selected' : ''}>${s > 0 ? '+' : ''}${s}</option>`).join('')}</select></label>
<label class="ui-insp-field"><span>When</span><select class="ui-input" name="tth-dphase"><option value="middle">Before smoothing</option><option value="final">After smoothing</option></select></label></div>
<div class="ui-tth-list" role="listbox" aria-label="Hints of this glyph"><span class="ui-insp-note" data-tth="empty">No hints of its own yet; the preview shows the autohint.</span></div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-tth-do="apply" title="Give the selected hint the zone, stem and delta values above">Apply to selected</button><button class="ui-icon-btn" type="button" data-tth-do="up" title="Run the selected hint earlier" aria-label="Move hint up">${icon('chevronLeft')}</button><button class="ui-icon-btn" type="button" data-tth-do="down" title="Run the selected hint later" aria-label="Move hint down">${icon('chevronRight')}</button><button class="ui-icon-btn" type="button" data-tth-do="remove" title="Remove the selected hint (Delete)" aria-label="Remove hint">${icon('delete')}</button></div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-tth-do="auto">Autohint glyph</button><button class="ui-btn" type="button" data-tth-do="clear">Remove all</button><button class="ui-btn" type="button" data-tth-do="zones">Zones and stems...</button></div></section>`;

const label = (h: Hint): string => {
  const p = (r?: P2): string => (r ? `${r[0]}:${r[1]}` : '?');
  const ax = h.axis.toUpperCase();
  switch (h.cmd) {
    case 'align': return `${ax} align ${p(h.pt)} to ${h.zone}`;
    case 'link': return `${ax} link ${p(h.from)} to ${p(h.to)}${h.stem ? ` (${h.stem})` : ''}${h.round === false ? ', unrounded' : ''}`;
    case 'double': return `${ax} double ${p(h.a)} and ${p(h.b)}${h.stem ? ` (${h.stem})` : ''}`;
    case 'interpolate': return `${ax} interpolate ${p(h.pt)} between ${p(h.a)} and ${p(h.b)}`;
    case 'shift': return `${ax} shift ${p(h.pt)} with ${p(h.ref)}`;
    case 'anchor': return `${ax} anchor ${p(h.pt)}`;
    case 'round': return `${ax} round ${p(h.pt)}`;
    default: return `${ax} delta ${p(h.pt)} ${h.shift && h.shift > 0 ? '+' : ''}${h.shift} px at ${h.ppem?.[0]}${h.ppem && h.ppem[1] !== h.ppem[0] ? `-${h.ppem[1]}` : ''} ppem, ${h.phase === 'final' ? 'after' : 'before'} smoothing`;
  }
};

class HintPanel {
  private readonly section: HTMLElement;
  private readonly host: SVGGElement;
  private readonly lines: Pool<'path'>;
  private readonly texts: Pool<'text'>;
  private readonly rows: HTMLElement[] = [];
  private readonly list: HTMLElement;
  readonly button: HTMLButtonElement;
  private listing: Listing | null = null;
  private preview: Preview | null = null;
  private shownId = '';
  private previewId = '';
  private timer = 0;
  private token = 0;
  private marks: Mark[] = [];
  picks: Ref[] = [];
  selected = -1;
  axis: Axis = 'y';
  show = stored(SHOW_KEY) === 'on';
  ppem = Math.min(72, Math.max(6, Number(stored(PPEM_KEY) ?? 12) || 12));

  constructor(private readonly ed: Editor) {
    this.section = el(SECTION);
    q(ed.section, '.ui-insp').append(this.section);
    this.list = q(this.section, '.ui-tth-list');
    const overlay = q<SVGGElement>(ed.canvas, '[data-layer="overlay"]');
    this.host = svg('g', { 'data-part': 'tthints', class: 'ui-tth-layer' });
    overlay.appendChild(this.host);
    this.lines = new Pool(this.host, 'path', 'ui-tth-mark');
    this.texts = new Pool(this.host, 'text', 'ui-tth-label');
    this.button = el<HTMLButtonElement>(`<button class="ui-btn ui-stems-btn" type="button" data-act="tthints" aria-pressed="false" title="Show the TrueType hints of this glyph on the outline">${BAR_ICON}<span>Hints</span></button>`);
    this.button.addEventListener('click', () => { this.toggle(); ed.canvas.focus({ preventScroll: true }); });
    const range = q<HTMLInputElement>(this.section, '[name="tth-ppem"]');
    range.value = String(this.ppem);
    setText(q(this.section, '.ui-tth-ppem'), String(this.ppem));
    range.addEventListener('input', () => {
      this.ppem = Number(range.value);
      store(PPEM_KEY, String(this.ppem));
      setText(q(this.section, '.ui-tth-ppem'), String(this.ppem));
      this.want(60);
    });
    range.addEventListener('keydown', (e) => e.stopPropagation());
    this.section.addEventListener('keydown', (e) => { if ((e.target as HTMLElement).matches('input, select')) e.stopPropagation(); });
    this.section.addEventListener('click', (e) => this.click(e));
    ed.onRender((what) => {
      if (what.has('glyph')) { this.want(120); this.prune(); }
      if (what.has('glyph') || what.has('overlay') || what.has('view')) this.paint();
    });
    projectStore.onChange(({ kind, names }) => {
      const g = ed.glyph;
      if (!g) return;
      if (kind === 'all' || (kind === 'glyphs' && names.has(g.name))) this.want(80);
    });
    this.sync();
  }

  get glyphOpen(): boolean { return this.ed.isOpen && !!this.ed.glyph; }

  toggle(force?: boolean): void {
    this.show = force ?? !this.show;
    store(SHOW_KEY, this.show ? 'on' : 'off');
    this.sync();
  }

  private sync(): void {
    setAttr(this.button, 'aria-pressed', String(this.show));
    this.paint();
  }

  private ident(): string {
    const g = this.ed.glyph;
    return g ? `${g.name}\n${g.master}\n${projectStore.doc.revision}` : '';
  }

  private prune(): void {
    const cs = this.ed.contours;
    const before = this.picks.length;
    this.picks = this.picks.filter((r) => !!cs[r.c]?.[r.i]);
    if (before !== this.picks.length) this.paintPicks();
  }

  want(delay: number): void {
    if (!this.glyphOpen) return;
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.fetch(), delay);
  }

  private async fetch(): Promise<void> {
    const g = this.ed.glyph;
    if (!g) return;
    const id = this.ident();
    const pid = `${id}\n${this.ppem}`;
    const token = ++this.token;
    try {
      const jobs: Array<Promise<unknown>> = [id !== this.shownId ? api.run('hint.list', { name: g.name, master: g.master }) : Promise.resolve(null),
        pid !== this.previewId ? api.run('hint.preview', { name: g.name, master: g.master, ppem: this.ppem }) : Promise.resolve(null)];
      const [l, p] = await Promise.all(jobs) as Array<{ result: unknown } | null>;
      if (token !== this.token) return;
      if (l) { this.listing = l.result as Listing; this.shownId = id; if (this.selected >= this.listing.hints.length) this.selected = -1; this.paintList(); }
      if (p) { this.preview = p.result as Preview; this.previewId = pid; }
    } catch (err) {
      if (token !== this.token) return;
      this.preview = null;
      this.previewId = '';
      setText(q(this.section, '[data-tth="state"]'), err instanceof Error ? err.message : String(err));
    }
    this.paintPreview();
    this.paint();
  }

  private paintList(): void {
    const l = this.listing;
    if (!l) return;
    const hints = l.hints;
    while (this.rows.length < hints.length) {
      const row = el(`<div class="ui-tth-row" role="option" aria-selected="false" tabindex="-1"><span class="ui-tth-text"></span><button class="ui-icon-btn" type="button" data-tth-drop title="Remove hint" aria-label="Remove hint">${icon('close')}</button></div>`);
      this.list.append(row);
      this.rows.push(row);
    }
    this.rows.forEach((row, k) => {
      const h = hints[k];
      setHidden(row, !h);
      if (!h) return;
      row.dataset.index = String(k);
      setText(q(row, '.ui-tth-text'), `${k + 1}. ${label(h)}${h.missing ? ' (point gone)' : ''}`);
      setClass(row, 'is-selected', k === this.selected);
      setClass(row, 'is-missing', !!h.missing);
      setAttr(row, 'aria-selected', String(k === this.selected));
    });
    setHidden(q(this.section, '[data-tth="empty"]'), hints.length > 0);
    const fill = (sel: HTMLSelectElement, items: Array<{ name: string }>, none: string): void => {
      const want = [none, ...items.map((i) => i.name)];
      const have = Array.from(sel.options).map((o) => o.value);
      if (have.join('\n') === want.join('\n')) return;
      const keep = sel.value;
      sel.replaceChildren(...want.map((v) => { const o = document.createElement('option'); o.value = v; o.textContent = v || 'None'; return o; }));
      if (want.includes(keep)) sel.value = keep;
    };
    fill(q<HTMLSelectElement>(this.section, '[name="tth-zone"]'), l.zones.filter((z) => z.axis === this.axis), '');
    fill(q<HTMLSelectElement>(this.section, '[name="tth-stem"]'), l.stems.filter((s) => s.axis === this.axis), '');
  }

  private paintPreview(): void {
    const p = this.preview;
    const state = p ? `${p.source === 'manual' ? 'Own hints' : 'Autohint (no hints of its own)'} at ${this.ppem} ppem${p.dropped ? `, ${p.dropped} hints skipped (points not in the built outline)` : ''}${p.ok ? '' : ', the program stopped early'}.` : '';
    setText(q(this.section, '[data-tth="state"]'), state);
    for (const [which, bm] of [['hinted', p?.hinted], ['plain', p?.unhinted]] as const) this.draw(q<HTMLCanvasElement>(this.section, `[data-tth="${which}"]`), bm ?? null, p);
  }

  private draw(cv: HTMLCanvasElement, bm: Bitmap | null, p: Preview | null): void {
    const css = getComputedStyle(this.section);
    const tok = (n: string): string => css.getPropertyValue(n).trim() || '#888';
    const dpr = window.devicePixelRatio || 1;
    const W = 128, H = 150;
    if (cv.width !== Math.round(W * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
    const ctx = cv.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = tok('--bg-input');
    ctx.fillRect(0, 0, W, H);
    if (!bm || !p) return;
    const both = [p.hinted, p.unhinted];
    const xa = Math.min(0, ...both.map((b) => b.x0)), xb = Math.max(Math.ceil(p.hinted.advance), ...both.map((b) => b.x0 + b.width));
    const yb = Math.max(1, ...both.map((b) => b.y0)), ya = Math.min(0, ...both.map((b) => b.y0 - b.height));
    const cols = Math.max(1, xb - xa), rows = Math.max(1, yb - ya);
    const cell = Math.max(1, Math.floor(Math.min((W - 8) / cols, (H - 8) / rows)));
    const ox = Math.floor((W - cols * cell) / 2), oy = Math.floor((H - rows * cell) / 2);
    const X = (x: number): number => ox + (x - xa) * cell;
    const Y = (y: number): number => oy + (yb - y) * cell;
    ctx.fillStyle = tok('--text-primary');
    bm.rows.forEach((row, r) => { for (let c = 0; c < row.length; c++) if (row[c] === '#') ctx.fillRect(X(bm.x0 + c), Y(bm.y0 - r), cell, cell); });
    if (cell >= 4) {
      ctx.strokeStyle = tok('--line-2');
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let c = 0; c <= cols; c++) { ctx.moveTo(ox + c * cell + 0.5, oy); ctx.lineTo(ox + c * cell + 0.5, oy + rows * cell); }
      for (let r = 0; r <= rows; r++) { ctx.moveTo(ox, oy + r * cell + 0.5); ctx.lineTo(ox + cols * cell, oy + r * cell + 0.5); }
      ctx.stroke();
    }
    ctx.strokeStyle = tok('--accent-color');
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(ox, Y(0) + 0.5);
    ctx.lineTo(ox + cols * cell, Y(0) + 0.5);
    ctx.stroke();
    if (bm.path) {
      ctx.save();
      ctx.translate(X(0), Y(0));
      ctx.scale(cell, -cell);
      ctx.lineWidth = 1.25 / cell;
      ctx.stroke(new Path2D(bm.path));
      ctx.restore();
    }
  }

  private point(r?: P2): { x: number; y: number } | null {
    if (!r) return null;
    const p = this.ed.contours[r[0]]?.[r[1]];
    return p ? this.ed.camera.toScreen(p.x, p.y) : null;
  }

  paint(): void {
    this.lines.begin();
    this.texts.begin();
    this.marks = [];
    const l = this.listing;
    const on = (this.show || this.ed.tool.id === 'tthint') && this.glyphOpen && !this.ed.draft && !!l && this.shownId.split('\n', 2).join('\n') === this.ident().split('\n', 2).join('\n');
    if (on && l) {
      const cam = this.ed.camera;
      const head = (x: number, y: number, dx: number, dy: number): string => {
        const n = Math.hypot(dx, dy) || 1, ux = dx / n, uy = dy / n, s = 6;
        return `M${x} ${y}l${-ux * s - uy * s * 0.5} ${-uy * s + ux * s * 0.5}M${x} ${y}l${-ux * s + uy * s * 0.5} ${-uy * s - ux * s * 0.5}`;
      };
      const put = (k: number, h: Hint, d: string, text: string, mx: number, my: number, extra = ''): void => {
        attrs(this.lines.take(), { d, class: `ui-tth-mark is-${h.axis}${k === this.selected ? ' is-selected' : ''}${extra}` });
        if (text) {
          const t = this.texts.take();
          attrs(t, { x: mx + 4, y: my - 4, class: `ui-tth-label is-${h.axis}${k === this.selected ? ' is-selected' : ''}` });
          if (t.textContent !== text) t.textContent = text;
        }
        this.marks.push({ index: k, x: mx, y: my });
      };
      l.hints.forEach((h, k) => {
        const pts = (POINTS[h.cmd] ?? []).map((n) => this.point((h as unknown as Record<string, P2>)[n]));
        if (pts.some((p) => !p)) return;
        const [p0, p1, p2] = pts as Array<{ x: number; y: number }>;
        const off = h.axis === 'y' ? [0, -1] : [1, 0];
        if (h.cmd === 'align') {
          const z = l.zones.find((x) => x.name === h.zone);
          const zs = z ? cam.toScreen(h.axis === 'y' ? 0 : z.pos, h.axis === 'y' ? z.pos : 0) : p0;
          const tx = h.axis === 'y' ? p0.x : zs.x, ty = h.axis === 'y' ? zs.y : p0.y;
          const sx = p0.x + off[0] * 22, sy = p0.y + off[1] * 22;
          put(k, h, `M${sx} ${sy}L${p0.x} ${p0.y}${head(p0.x, p0.y, p0.x - sx, p0.y - sy)}M${tx - (h.axis === 'y' ? 8 : 0)} ${ty - (h.axis === 'x' ? 8 : 0)}L${tx + (h.axis === 'y' ? 8 : 0)} ${ty + (h.axis === 'x' ? 8 : 0)}`, h.zone ?? '', sx, sy);
        } else if (h.cmd === 'link' || h.cmd === 'shift') {
          const [a, b] = h.cmd === 'link' ? [p0, p1] : [p1, p0];
          const mx = (a.x + b.x) / 2 + off[0] * 18, my = (a.y + b.y) / 2 + off[1] * 18;
          put(k, h, `M${a.x} ${a.y}Q${mx} ${my} ${b.x} ${b.y}${head(b.x, b.y, b.x - mx, b.y - my)}`, h.cmd === 'link' ? h.stem ?? '' : 'shift', mx, my, h.cmd === 'shift' ? ' is-shift' : '');
        } else if (h.cmd === 'double') {
          const mx = (p0.x + p1.x) / 2, my = (p0.y + p1.y) / 2;
          put(k, h, `M${p0.x} ${p0.y}L${p1.x} ${p1.y}${head(p1.x, p1.y, p1.x - p0.x, p1.y - p0.y)}${head(p0.x, p0.y, p0.x - p1.x, p0.y - p1.y)}`, h.stem ?? 'stem', mx, my);
        } else if (h.cmd === 'interpolate') {
          put(k, h, `M${p1.x} ${p1.y}L${p0.x} ${p0.y}M${p2.x} ${p2.y}L${p0.x} ${p0.y}M${p0.x - 4} ${p0.y - 4}l8 8M${p0.x - 4} ${p0.y + 4}l8 -8`, 'ip', p0.x + 6, p0.y + 6, ' is-ip');
        } else if (h.cmd === 'anchor' || h.cmd === 'round') {
          const r = 8;
          put(k, h, h.cmd === 'anchor' ? `M${p0.x - r} ${p0.y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0` : `M${p0.x - r} ${p0.y - r}h${2 * r}v${2 * r}h${-2 * r}Z`, h.cmd, p0.x + r, p0.y - r);
        } else {
          const r = 7, dx = off[0], dy = off[1];
          const sx = p0.x - dy * 10 + dx * 12, sy = p0.y + dx * 10 + dy * 12;
          put(k, h, `M${sx} ${sy}l${-r / 2} ${r}h${r}Z`, `${h.shift && h.shift > 0 ? '+' : ''}${h.shift}@${h.ppem?.[0]}${h.ppem && h.ppem[1] !== h.ppem[0] ? `-${h.ppem[1]}` : ''}`, sx, sy, h.phase === 'final' ? ' is-final' : '');
        }
      });
      this.picks.forEach((r, n) => {
        const p = this.point([r.c, r.i]);
        if (!p) return;
        attrs(this.lines.take(), { d: `M${p.x - 9} ${p.y}a9 9 0 1 0 18 0a9 9 0 1 0 -18 0`, class: 'ui-tth-pick' });
        const t = this.texts.take();
        attrs(t, { x: p.x - 14, y: p.y - 10, class: 'ui-tth-label is-pick' });
        if (t.textContent !== String(n + 1)) t.textContent = String(n + 1);
      });
    }
    this.lines.end();
    this.texts.end();
  }

  paintPicks(): void {
    const n = this.picks.length;
    setText(q(this.section, '[data-tth="picks"]'), n ? `Picked ${this.picks.map((r) => `${r.c}:${r.i}`).join(', ')}` : 'Pick points with the TrueType hints tool, then choose a hint.');
    this.paint();
  }

  hitMark(sx: number, sy: number): number {
    let best = -1, gap = this.ed.reach(10, 22);
    for (const m of this.marks) { const d = Math.hypot(m.x - sx, m.y - sy); if (d < gap) { gap = d; best = m.index; } }
    return best;
  }

  select(k: number): void {
    this.selected = k;
    this.paintList();
    const h = this.listing?.hints[k];
    if (h) {
      if (h.axis !== this.axis) this.setAxis(h.axis);
      const set = (n: string, v: string | number | undefined): void => { if (v !== undefined) q<HTMLInputElement | HTMLSelectElement>(this.section, `[name="${n}"]`).value = String(v); };
      set('tth-zone', h.zone);
      if (h.cmd === 'link' || h.cmd === 'double') set('tth-stem', h.stem ?? '');
      if (h.cmd === 'delta') { set('tth-dfrom', h.ppem?.[0]); set('tth-dto', h.ppem?.[1]); set('tth-dshift', h.shift); set('tth-dphase', h.phase); }
      this.rows[k]?.scrollIntoView({ block: 'nearest' });
    }
    this.paint();
  }

  private setAxis(a: Axis): void {
    this.axis = a;
    this.section.querySelectorAll<HTMLElement>('[data-axis]').forEach((b) => setAttr(b, 'aria-pressed', String(b.dataset.axis === a)));
    this.paintList();
  }

  private v(n: string): string { return q<HTMLInputElement | HTMLSelectElement>(this.section, `[name="${n}"]`).value; }

  private extras(cmd: string): Record<string, unknown> {
    if (cmd === 'align') return { zone: this.v('tth-zone') };
    if (cmd === 'link' || cmd === 'double') return { stem: this.v('tth-stem') };
    if (cmd === 'delta') return { ppem: [Number(this.v('tth-dfrom')), Number(this.v('tth-dto') || this.v('tth-dfrom'))], shift: Number(this.v('tth-dshift')), phase: this.v('tth-dphase') };
    return {};
  }

  private async run(name: string, params: Record<string, unknown>): Promise<unknown> {
    const g = this.ed.glyph;
    if (!g) return null;
    try {
      const r = await api.run(name, { ...(name === 'hint.autohint' ? { names: g.name } : { name: g.name }), master: g.master, ...params }) as { result: Listing & { added?: number[] } };
      if (Array.isArray(r.result.hints)) { this.listing = { ...r.result, master: g.master }; this.paintList(); }
      this.shownId = '';
      this.want(10);
      return r.result;
    } catch (err) { noticeError(err); return null; }
  }

  async add(cmd: string): Promise<void> {
    const need = NEEDS[cmd];
    if (this.picks.length < need) { notice(`${HOW[cmd]}. ${need === 1 ? 'Pick one point' : `Pick ${need} points`} with the TrueType hints tool first.`, 'info'); return; }
    if (cmd === 'align' && !this.v('tth-zone')) { notice(`There is no ${this.axis.toUpperCase()} zone; add one under Zones and stems.`, 'info'); return; }
    const pk = this.picks.slice(-need).map((r) => [r.c, r.i]);
    const h: Record<string, unknown> = { cmd, axis: this.axis, ...this.extras(cmd) };
    if (cmd === 'link') { h.from = pk[0]; h.to = pk[1]; }
    else if (cmd === 'double') { h.a = pk[0]; h.b = pk[1]; }
    else if (cmd === 'interpolate') { h.a = pk[0]; h.b = pk[1]; h.pt = pk[2]; }
    else if (cmd === 'shift') { h.ref = pk[0]; h.pt = pk[1]; }
    else h.pt = pk[0];
    if (h.stem === '') delete h.stem;
    const r = await this.run('hint.add', { hint: JSON.stringify(h) }) as { added?: number[] } | null;
    if (r?.added?.length) { this.picks = []; this.paintPicks(); this.select(r.added[0]); }
  }

  async remove(k: number): Promise<void> {
    if (k < 0) return;
    await this.run('hint.remove', { indexes: String(k) });
    this.selected = -1;
    this.paintList();
  }

  private click(e: MouseEvent): void {
    const t = e.target as HTMLElement;
    const g = this.ed.glyph;
    if (!g) return;
    const axis = t.closest<HTMLElement>('[data-axis]')?.dataset.axis as Axis | undefined;
    if (axis) { this.setAxis(axis); return; }
    const add = t.closest<HTMLElement>('[data-tth-add]')?.dataset.tthAdd;
    if (add) { void this.add(add); return; }
    const row = t.closest<HTMLElement>('.ui-tth-row');
    if (row) {
      const k = Number(row.dataset.index);
      if (t.closest('[data-tth-drop]')) void this.remove(k);
      else this.select(k);
      return;
    }
    const act = t.closest<HTMLElement>('[data-tth-do]')?.dataset.tthDo;
    const sel = this.selected;
    const h = this.listing?.hints[sel];
    if (act === 'apply') {
      if (!h) { notice('Select a hint in the list or on the canvas first.', 'info'); return; }
      const fields = this.extras(h.cmd);
      if (h.cmd === 'link' || h.cmd === 'double') fields.stem = this.v('tth-stem');
      void this.run('hint.change', { index: sel, fields: JSON.stringify(fields) });
    } else if (act === 'up' || act === 'down') {
      if (!h) return;
      const to = sel + (act === 'up' ? -1 : 1);
      if (to < 0 || to >= (this.listing?.hints.length ?? 0)) return;
      void this.run('hint.change', { index: sel, to }).then(() => this.select(to));
    } else if (act === 'remove') void this.remove(sel);
    else if (act === 'auto') void this.run('hint.autohint', { replace: true });
    else if (act === 'clear') void this.run('hint.remove', { all: true });
    else if (act === 'zones') void zonesDialog().show();
  }

  refresh(): void { this.shownId = ''; this.previewId = ''; this.want(10); }
}

function hintTool(ed: Editor, panel: HintPanel): Tool {
  return {
    id: 'tthint',
    cursor: 'crosshair',
    down(p: Pointer) {
      const hit = hitPoint(ed.contours, p.x, p.y, ed.tol);
      if (hit && !(p.alt && panel.hitMark(p.sx, p.sy) >= 0)) {
        const k = key(hit);
        const at = panel.picks.findIndex((r) => key(r) === k);
        if (at >= 0) panel.picks.splice(at, 1);
        else { if (!p.shift && panel.picks.length >= 3) panel.picks.shift(); panel.picks.push(hit); }
        panel.paintPicks();
        return;
      }
      const m = panel.hitMark(p.sx, p.sy);
      if (m >= 0) { panel.select(m); return; }
      panel.picks = [];
      panel.select(-1);
      panel.paintPicks();
    },
    move() { return; },
    up() { return; },
    key(e: KeyboardEvent) {
      if ((e.key === 'Delete' || e.key === 'Backspace') && panel.selected >= 0) { void panel.remove(panel.selected); return true; }
      if (e.key === 'Escape' && (panel.picks.length || panel.selected >= 0)) { panel.picks = []; panel.select(-1); panel.paintPicks(); return true; }
      return false;
    },
    cancel() { panel.paint(); },
  };
}

interface ZoneRow { box: HTMLElement; name: HTMLInputElement; axis: HTMLSelectElement; a: HTMLInputElement; b: HTMLInputElement }

class ZonesDialog extends Dialog {
  private readonly zoneRows: ZoneRow[] = [];
  private readonly stemRows: ZoneRow[] = [];
  private readonly zoneList: HTMLElement;
  private readonly stemList: HTMLElement;
  private readonly state: HTMLElement;

  constructor() {
    super('TrueType Zones and Stems');
    this.body.append(el(`<div class="ui-metrics-form ui-tth-zones"><p class="ui-note">Zones line up the tops and bottoms of letters: the position is the flat edge, the overshoot how far round letters pass it (negative below). Stem widths become control values that keep stems even. They belong to the master shown on the canvas.</p>
<p class="ui-note" data-z="state"></p><h3 class="ui-insp-head">Zones</h3><div class="ui-tth-zrow is-head" aria-hidden="true"><span>Name</span><span>Axis</span><span>Position</span><span>Overshoot</span><span></span></div><div class="ui-tth-zlist" data-z="zones"></div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-z-add="zone">Add zone</button></div>
<h3 class="ui-insp-head">Stem widths</h3><div class="ui-tth-zrow is-head" aria-hidden="true"><span>Name</span><span>Axis</span><span>Width</span><span></span><span></span></div><div class="ui-tth-zlist" data-z="stems"></div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-z-add="stem">Add stem width</button></div></div>`));
    this.zoneList = q(this.body, '[data-z="zones"]');
    this.stemList = q(this.body, '[data-z="stems"]');
    this.state = q(this.body, '[data-z="state"]');
    const measure = el<HTMLButtonElement>('<button class="ui-btn" type="button" title="Measure the zones and stems from the outlines again and keep them with the master">Measure again</button>');
    const follow = el<HTMLButtonElement>('<button class="ui-btn" type="button" title="Forget these values; zones and stems then follow the outlines as they change">Follow outlines</button>');
    const save = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Save</button>');
    this.foot.append(measure, follow, save);
    measure.addEventListener('click', () => void this.send({ reset: true }));
    follow.addEventListener('click', () => void this.send({ clear: true }));
    save.addEventListener('click', () => void this.send({ zones: JSON.stringify(this.read(this.zoneRows, true)), stems: JSON.stringify(this.read(this.stemRows, false)) }));
    this.body.addEventListener('click', (e) => {
      const t = e.target as HTMLElement;
      const add = t.closest<HTMLElement>('[data-z-add]')?.dataset.zAdd;
      if (add === 'zone') this.fill(this.zoneRows, this.zoneList, [...this.read(this.zoneRows, true), { name: `zone${this.zoneRows.filter((r) => !r.box.hidden).length + 1}`, axis: 'y', pos: 0, overshoot: 0 }], true);
      if (add === 'stem') this.fill(this.stemRows, this.stemList, [...this.read(this.stemRows, false), { name: `S${this.stemRows.filter((r) => !r.box.hidden).length + 1}`, axis: 'x', width: 80 }], false);
      const drop = t.closest<HTMLElement>('[data-z-drop]');
      if (drop) { const row = drop.closest<HTMLElement>('.ui-tth-zrow'); if (row) row.hidden = true; }
    });
  }

  private row(list: HTMLElement, zone: boolean): ZoneRow {
    const box = el(`<div class="ui-tth-zrow"><input class="ui-input" name="zname" maxlength="31" aria-label="Name" spellcheck="false" autocomplete="off"><select class="ui-input" name="zaxis" aria-label="Axis"><option value="y">Y</option><option value="x">X</option></select><input class="ui-input" name="za" inputmode="decimal" aria-label="${zone ? 'Position' : 'Width'}">${zone ? '<input class="ui-input" name="zb" inputmode="decimal" aria-label="Overshoot">' : '<span><input class="ui-input" name="zb" hidden></span>'}<button class="ui-icon-btn" type="button" data-z-drop title="Remove" aria-label="Remove">${icon('close')}</button></div>`);
    list.append(box);
    return { box, name: q<HTMLInputElement>(box, '[name="zname"]'), axis: q<HTMLSelectElement>(box, '[name="zaxis"]'), a: q<HTMLInputElement>(box, '[name="za"]'), b: q<HTMLInputElement>(box, '[name="zb"]') };
  }

  private fill(rows: ZoneRow[], list: HTMLElement, items: Array<Zone | Stem>, zone: boolean): void {
    while (rows.length < items.length) rows.push(this.row(list, zone));
    rows.forEach((r, k) => {
      const it = items[k];
      r.box.hidden = !it;
      if (!it) return;
      r.name.value = it.name;
      r.axis.value = it.axis;
      r.a.value = String(zone ? (it as Zone).pos : (it as Stem).width);
      r.b.value = zone ? String((it as Zone).overshoot) : '';
    });
  }

  private read(rows: ZoneRow[], zone: boolean): Array<Zone | Stem> {
    return rows.filter((r) => !r.box.hidden).map((r) => {
      const a = Number(r.a.value.replace(',', '.')), b = Number(r.b.value.replace(',', '.') || 0);
      return zone ? { name: r.name.value.trim(), axis: r.axis.value as Axis, pos: a, overshoot: b } : { name: r.name.value.trim(), axis: r.axis.value as Axis, width: a };
    });
  }

  private master(): string { return glyphEditor()?.glyph?.master ?? projectStore.master; }

  private paint(l: { zones: Zone[]; stems: Stem[]; automaticZones?: boolean; auto?: boolean }, master: string): void {
    this.fill(this.zoneRows, this.zoneList, l.zones, true);
    this.fill(this.stemRows, this.stemList, l.stems, false);
    const auto = l.automaticZones ?? l.auto;
    setText(this.state, `${master || 'First master'}: ${auto ? 'measured from the outlines, and following them until you save' : 'kept with the master'}.`);
  }

  async show(): Promise<void> {
    const g = glyphEditor()?.glyph ?? null;
    const name = g?.name ?? projectStore.doc.glyphs?.find((x) => x.name !== '.notdef')?.name;
    if (!name) return;
    try {
      const r = await api.run('hint.list', { name, master: this.master() }) as { result: Listing };
      this.paint(r.result, r.result.master);
      this.open();
    } catch (err) { noticeError(err); }
  }

  private async send(params: Record<string, unknown>): Promise<void> {
    try {
      const r = await api.run('hint.zones', { master: this.master(), ...params }) as { result: { masters: Array<{ master: string; zones: Zone[]; stems: Stem[]; auto: boolean }> } };
      const m = r.result.masters[0];
      if (m) this.paint(m, m.master);
      notice(params.clear ? 'Zones and stems follow the outlines again.' : 'Zones and stems saved with the master.', 'ok');
      panel?.refresh();
    } catch (err) { noticeError(err); }
  }
}

let panel: HintPanel | null = null;
let dialog: ZonesDialog | null = null;
const zonesDialog = (): ZonesDialog => (dialog ??= new ZonesDialog());

onShellMounted(() => {
  const ed = glyphEditor();
  if (!ed) return;
  panel = new HintPanel(ed);
  ed.addTool(hintTool(ed, panel));
  const rail = q(ed.section, '.ui-rail');
  rail.append(el(`<button class="ui-icon-btn ui-rail-btn" type="button" data-tool="tthint" title="TrueType hints: pick points, then add hints in the inspector" aria-label="TrueType hints" aria-pressed="false">${TOOL_ICON}</button>`));
  const bar = q(ed.section, '.ui-editor-bar-inner');
  bar.insertBefore(panel.button, q(bar, '[data-act="fit"]'));
  panel.paintPicks();
});

commands.add(
  { id: 'canvas.tt_hints', title: 'Show TrueType Hints', summary: 'Turn on or off the TrueType hints drawn over the glyph on the canvas: zone alignments, links, interpolations, shifts, anchors and deltas.', icon: 'toolMeasure', group: 'View', enabled: () => !!glyphEditor()?.glyph, run: () => panel?.toggle() },
  { id: 'canvas.tt_hint_tool', title: 'TrueType Hints Tool', summary: 'Pick points on the canvas and add TrueType hints to them from the inspector.', icon: 'toolMeasure', group: 'Glyph', enabled: () => !!glyphEditor()?.glyph, run: () => glyphEditor()?.useTool('tthint') },
  { id: 'hint.zones_dialog', title: 'TrueType Zones and Stems...', summary: 'Edit the alignment zones and stem widths FormMark\'s TrueType hinting uses for a master.', icon: 'toolMeasure', group: 'Font', enabled: () => !!projectStore.doc.open && projectStore.doc.kind === 'font', run: () => void zonesDialog().show() },
  {
    id: 'hint.autohint_font', title: 'Autohint TrueType for Every Glyph', summary: 'Store FormMark\'s TrueType autohint with every glyph in every master that has no hints of its own, ready to edit.', icon: 'toolMeasure', group: 'Font',
    enabled: () => !!projectStore.doc.open && projectStore.doc.kind === 'font',
    run: () => void api.run('hint.autohint', { all_masters: true }).then((r) => { const x = (r as { result: { hinted: number; keptOwn: number } }).result; notice(`Autohinted ${x.hinted} glyph masters; ${x.keptOwn} kept their own hints.`, 'ok'); panel?.refresh(); }, noticeError),
  },
);
