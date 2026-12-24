import { api } from '../../io/api';
import { el, q, setText, store, stored } from '../dom';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';
import { attrs, type Editor, type Pointer, svg, type Tool } from './editor';
import { type Contour, copyContours, hitSegment, isClosed, key, type PointType, type Pt, round } from './geometry';
import { isCubic } from './handles';
import { snapPoint } from './snap';
import { SnapDrag } from './snap-drag';

const KEY = 'formmark.drawSettings';
const DRAG_PX = 3;
const CLOSE_PX = 10;
const TRAIL_PX = 1.5;
const REACH_PX = 10;

export interface DrawSettings { smooth: number; corner: number; nib: number; angle: number; roundness: number; pressure: boolean; everyMaster: boolean; redraw: boolean }

export const drawSettings: DrawSettings = { smooth: 3, corner: 60, nib: 40, angle: 30, roundness: 100, pressure: true, everyMaster: false, redraw: true };
try { Object.assign(drawSettings, JSON.parse(stored(KEY) ?? '{}') as Partial<DrawSettings>); } catch { store(KEY, '{}'); }
const saveSettings = (): void => store(KEY, JSON.stringify(drawSettings));

const wire = (cs: Contour[]): string => JSON.stringify(cs.map((c) => c.map((p) => [p.x, p.y, p.type ?? null, !!p.smooth])));
const masters = (): number => projectStore.doc.masters?.length ?? 0;

export async function addDrawn(ed: Editor, contours: Contour[]): Promise<void> {
  const g = ed.glyph;
  if (!g || !contours.length) return;
  const first = ed.contours.length;
  const next = [...copyContours(ed.contours), ...copyContours(contours)];
  ed.sel = new Set(next.slice(first).flatMap((c, k) => c.map((_, i) => key({ c: first + k, i }))));
  if (!drawSettings.everyMaster || masters() < 2 || g.stroke) { await ed.commit(next); return; }
  const before = g.contours;
  g.contours = next;
  ed.draft = null;
  ed.invalidate('glyph', 'overlay');
  try { await api.run('glyph.add_contours', { name: g.name, points: wire(contours), all_masters: true }); } catch (err) { g.contours = before; ed.invalidate('glyph', 'overlay'); noticeError(err); }
}

const SQRT2 = Math.sqrt(2), SQRT5 = Math.sqrt(5);

function hobby(theta: number, phi: number): number {
  const st = Math.sin(theta), sp = Math.sin(phi), ct = Math.cos(theta), cp = Math.cos(phi);
  const den = 3 * (1 + 0.5 * (SQRT5 - 1) * ct + 0.5 * (3 - SQRT5) * cp);
  return den > 1e-9 ? Math.max(0.05, Math.min(1.2, (2 + SQRT2 * (st - sp / 16) * (sp - st / 16) * (ct - cp)) / den)) : 1 / 3;
}

const unit = (x: number, y: number): [number, number] => { const d = Math.hypot(x, y); return d < 1e-9 ? [0, 0] : [x / d, y / d]; };
const angleBetween = (a: [number, number], b: [number, number]): number => Math.abs(Math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1]));

export interface RapidPoint { x: number; y: number; smooth: boolean; t?: [number, number] }

export function rapidContour(pts: RapidPoint[], closed: boolean): Contour {
  const n = pts.length;
  if (n < 2) return [];
  const at = (i: number): RapidPoint => (closed ? pts[(i + n) % n] : pts[Math.max(0, Math.min(n - 1, i))]);
  const tangent = (i: number): [number, number] => {
    const p = pts[i];
    if (p.t) return p.t;
    if (!closed && i === 0) return unit(pts[1].x - p.x, pts[1].y - p.y);
    if (!closed && i === n - 1) return unit(p.x - pts[n - 2].x, p.y - pts[n - 2].y);
    const a = at(i - 1), b = at(i + 1);
    return unit(b.x - a.x, b.y - a.y);
  };
  const out: Pt[] = closed ? [] : [{ x: round(pts[0].x), y: round(pts[0].y), type: 'move' }];
  const count = closed ? n : n - 1;
  for (let i = 0; i < count; i++) {
    const j = closed ? (i + 1) % n : i + 1;
    const a = pts[i], b = pts[j];
    const len = Math.hypot(b.x - a.x, b.y - a.y);
    if ((!a.smooth && !b.smooth) || len < 1e-9) { out.push({ x: round(b.x), y: round(b.y), type: 'line' }); continue; }
    const u = unit(b.x - a.x, b.y - a.y);
    let ta: [number, number] | null = a.smooth ? tangent(i) : null;
    let tb: [number, number] | null = b.smooth ? tangent(j) : null;
    if (!ta && tb) ta = unit(u[0] * 2 - tb[0], u[1] * 2 - tb[1]);
    if (!tb && ta) tb = unit(u[0] * 2 - ta[0], u[1] * 2 - ta[1]);
    const t1 = ta as [number, number], t2 = tb as [number, number];
    const th = angleBetween(u, t1), ph = angleBetween(t2, u);
    const r1 = hobby(th, ph) * len, r2 = hobby(ph, th) * len;
    out.push({ x: round(a.x + t1[0] * r1), y: round(a.y + t1[1] * r1) }, { x: round(b.x - t2[0] * r2), y: round(b.y - t2[1] * r2) });
    out.push({ x: round(b.x), y: round(b.y), type: 'curve' as PointType, ...(b.smooth && (closed || j < n - 1) ? { smooth: true } : {}) });
  }
  return out;
}

function trail(layer: SVGGElement, cls: string, d: string, width = 0): void {
  let path = layer.querySelector<SVGPathElement>(`.${cls}`);
  if (!d) { path?.remove(); return; }
  if (!path) { path = svg('path', { class: cls }); layer.appendChild(path); }
  attrs(path, width ? { d, 'stroke-width': width } : { d });
}

const screenPath = (ed: Editor, pts: Array<{ x: number; y: number }>): string => pts.map((p, i) => { const s = ed.camera.toScreen(p.x, p.y); return `${i ? 'L' : 'M'}${round(s.x)} ${round(s.y)}`; }).join('');

function constrain(from: { x: number; y: number }, to: { x: number; y: number }): { x: number; y: number } {
  const dx = to.x - from.x, dy = to.y - from.y;
  const a = Math.round(Math.atan2(dy, dx) / (Math.PI / 4)) * (Math.PI / 4);
  const len = Math.hypot(dx, dy) * Math.cos(Math.atan2(dy, dx) - a);
  return { x: round(from.x + Math.cos(a) * len), y: round(from.y + Math.sin(a) * len) };
}

function snapper(ed: Editor): { at: (p: Pointer) => { x: number; y: number }; end: () => void } {
  const sd = new SnapDrag(ed);
  return {
    at(p) {
      const live = ed.snapOn && !p.mod;
      if (sd.on) {
        if (!sd.active) sd.begin([...ed.contours, ...sd.componentContours()], new Set());
        return sd.resolve(p.x, p.y, live);
      }
      const s = snapPoint(p.x, p.y, ed.snapSources(new Set()), ed.camera.scale, live);
      return { x: s.x, y: s.y };
    },
    end() { sd.end(); },
  };
}

function meets(cs: Contour[], a: { x: number; y: number }, b: { x: number; y: number }, reach: number): boolean {
  const near = (p: Pt): boolean => [a, b].some((q) => Math.hypot(p.x - q.x, p.y - q.y) <= reach);
  const own = cs.filter((c) => c.length > 1 && isCubic(c));
  if (own.length < cs.length) return false;
  return own.some((c) => (!isClosed(c) && (near(c[0]) || near(c[c.length - 1]))) || (hitSegment([c], a.x, a.y, reach) !== null && hitSegment([c], b.x, b.y, reach) !== null));
}

export function pencilTool(ed: Editor): Tool {
  let pts: Array<{ x: number; y: number }> = [];
  let start: Pointer | null = null;
  let busy = 0;
  const snap = snapper(ed);
  const clear = (): void => { pts = []; start = null; snap.end(); trail(ed.layers.tool, 'ui-pencil-trail', ''); };
  return {
    id: 'pencil',
    cursor: 'crosshair',
    down(p) { const s = snap.at(p); pts = [{ x: s.x, y: s.y }]; start = p; snap.end(); },
    move(p, held) {
      if (!held || !start) return;
      if (p.shift) pts = [pts[0], constrain(pts[0], { x: p.x, y: p.y })];
      else for (const s of p.samples ?? [{ x: p.x, y: p.y }]) {
        const last = pts[pts.length - 1];
        if (Math.hypot(s.x - last.x, s.y - last.y) * ed.camera.scale >= TRAIL_PX) pts.push({ x: s.x, y: s.y });
      }
      ed.tool.paint?.(ed.layers.tool);
    },
    up(p) {
      if (!start) return;
      const g = ed.glyph;
      if (!p.shift && pts.length > 1) { const s = snap.at(p); pts[pts.length - 1] = { x: s.x, y: s.y }; snap.end(); }
      const length = pts.reduce((sum, q, i) => (i ? sum + Math.hypot(q.x - pts[i - 1].x, q.y - pts[i - 1].y) : 0), 0) * ed.camera.scale;
      const first = pts[0], last = pts[pts.length - 1];
      const closed = pts.length > 3 && length > CLOSE_PX * 4 && Math.hypot(first.x - last.x, first.y - last.y) * ed.camera.scale <= CLOSE_PX;
      if (!g || length < 4) { clear(); return; }
      if (closed) pts.pop();
      const mine = ++busy;
      const reach = REACH_PX / ed.camera.scale;
      const into = drawSettings.redraw && !closed && !p.mod && !start.mod && !g.layer && meets(ed.contours, pts[0], pts[pts.length - 1], reach);
      start = null;
      if (into) {
        ed.sel.clear();
        void api.run('path.redraw', { name: g.name, points: JSON.stringify(pts.map((q) => [round(q.x), round(q.y)])), reach, tolerance: Math.max(0.2, drawSettings.smooth / ed.camera.scale), corner: drawSettings.corner, master: g.master })
          .then(() => (ed.glyph === g ? ed.load(g.name) : undefined), noticeError)
          .finally(() => { if (mine === busy) clear(); });
        return;
      }
      void api.run('path.fit_points', { points: JSON.stringify(pts.map((q) => [round(q.x), round(q.y)])), closed, tolerance: Math.max(0.2, drawSettings.smooth / ed.camera.scale), corner: drawSettings.corner, extremes: true, name: g.name, master: g.master })
        .then(async (r) => {
          const out = (r as { result: { outline: Contour[] } }).result.outline;
          if (mine === busy && ed.glyph === g) await addDrawn(ed, out);
        }, noticeError)
        .finally(() => { if (mine === busy) clear(); });
    },
    cancel() { busy++; clear(); },
    paint(layer) { trail(layer, 'ui-pencil-trail', pts.length > 1 ? screenPath(ed, pts) : ''); },
  };
}

export function brushTool(ed: Editor): Tool {
  let pts: Array<[number, number, number]> = [];
  let start: Pointer | null = null;
  let busy = 0;
  const pressureOf = (p: Pointer, given?: number): number => (drawSettings.pressure && p.pen ? Math.max(0, Math.min(1, given ?? p.pressure ?? 0.5)) : 1);
  const clear = (): void => { pts = []; start = null; trail(ed.layers.tool, 'ui-brush-trail', ''); };
  return {
    id: 'brush',
    cursor: 'crosshair',
    down(p) { pts = [[round(p.x), round(p.y), pressureOf(p)]]; start = p; ed.tool.paint?.(ed.layers.tool); },
    move(p, held) {
      if (!held || !start) return;
      if (p.shift) { const e = constrain({ x: pts[0][0], y: pts[0][1] }, p); pts = [pts[0], [e.x, e.y, pressureOf(p)]]; }
      else for (const s of p.samples ?? [{ x: p.x, y: p.y, pressure: p.pressure }]) {
        const last = pts[pts.length - 1];
        if (Math.hypot(s.x - last[0], s.y - last[1]) * ed.camera.scale >= TRAIL_PX) pts.push([round(s.x), round(s.y), pressureOf(p, s.pressure)]);
      }
      ed.tool.paint?.(ed.layers.tool);
    },
    up() {
      const g = ed.glyph;
      if (!start || !g) { clear(); return; }
      start = null;
      const mine = ++busy;
      void api.run('path.brush_outline', { points: JSON.stringify(pts), nib: drawSettings.nib, angle: drawSettings.angle, roundness: drawSettings.roundness / 100, tolerance: Math.max(0.3, 1.2 / ed.camera.scale), name: g.name, master: g.master })
        .then(async (r) => {
          const out = (r as { result: { outline: Contour[] } }).result.outline;
          if (mine === busy && ed.glyph === g) await addDrawn(ed, out);
        }, noticeError)
        .finally(() => { if (mine === busy) clear(); });
    },
    cancel() { busy++; clear(); },
    paint(layer) {
      const d = pts.length ? (pts.length === 1 ? screenPath(ed, [{ x: pts[0][0], y: pts[0][1] }, { x: pts[0][0] + 0.01, y: pts[0][1] }]) : screenPath(ed, pts.map((q) => ({ x: q[0], y: q[1] })))) : '';
      trail(layer, 'ui-brush-trail', d, Math.max(1, drawSettings.nib * ed.camera.scale));
    },
  };
}

export function rapidTool(ed: Editor): Tool {
  let pts: RapidPoint[] = [];
  let base: Contour[] = [];
  let downAt: Pointer | null = null;
  let hover: { x: number; y: number } | null = null;
  const snap = snapper(ed);
  const preview = (): void => {
    if (!pts.length) return;
    ed.draft = [...base, pts.length > 1 ? rapidContour(pts, false) : [{ x: round(pts[0].x), y: round(pts[0].y), type: 'move' }]];
    ed.invalidate('glyph', 'overlay');
  };
  const finish = (closed: boolean): void => {
    const done = pts.length > (closed ? 2 : 1) ? rapidContour(pts, closed) : null;
    pts = []; downAt = null; hover = null;
    snap.end();
    ed.draft = null;
    ed.invalidate('glyph', 'overlay');
    ed.tool.paint?.(ed.layers.tool);
    if (done) void addDrawn(ed, [done]);
  };
  const place = (p: Pointer): { x: number; y: number } => {
    const s = snap.at(p);
    return p.shift && pts.length ? constrain(pts[pts.length - 1], s) : { x: round(s.x), y: round(s.y) };
  };
  return {
    id: 'rapid',
    cursor: 'crosshair',
    down(p) {
      if (pts.length > 2 && Math.hypot(pts[0].x - p.x, pts[0].y - p.y) <= ed.tol) { finish(true); return; }
      if (p.clicks === 2 && pts.length > 1) { finish(false); return; }
      if (!pts.length) base = copyContours(ed.contours);
      const at = place(p);
      pts.push({ x: at.x, y: at.y, smooth: false });
      downAt = p;
      preview();
    },
    move(p, held) {
      if (held && downAt && pts.length && Math.hypot(p.sx - downAt.sx, p.sy - downAt.sy) >= DRAG_PX) {
        const last = pts[pts.length - 1];
        last.smooth = true;
        last.t = unit(p.x - last.x, p.y - last.y);
        if (p.alt) last.t = undefined;
        preview();
        hover = null;
      } else if (!held && pts.length) hover = place(p);
      ed.tool.paint?.(ed.layers.tool);
    },
    up() { downAt = null; },
    key(e) {
      if ((e.key === 'Enter' || e.key === 'Escape') && pts.length) { finish(false); return true; }
      return false;
    },
    cancel() { if (pts.length) finish(false); },
    paint(layer) {
      const last = pts[pts.length - 1];
      trail(layer, 'ui-pen-rubber', last && hover ? screenPath(ed, [last, hover]) : '');
    },
  };
}

const PANEL = `<section class="ui-insp-section" data-part="draw"><h3 class="ui-insp-head">Drawing</h3>
<div class="ui-insp-grid">
<label class="ui-insp-field" title="How far the pencil's curves may stray from the stroke, in screen pixels"><span>Smoothness</span><input class="ui-input" name="dsmooth" inputmode="decimal" autocomplete="off"></label>
<label class="ui-insp-field" title="A turn sharper than this many degrees becomes a corner point"><span>Corner</span><input class="ui-input" name="dcorner" inputmode="decimal" autocomplete="off"></label>
<label class="ui-insp-field" title="The brush nib's width in units"><span>Nib</span><input class="ui-input" name="dnib" inputmode="decimal" autocomplete="off"></label>
<label class="ui-insp-field" title="The brush nib's angle in degrees"><span>Nib angle</span><input class="ui-input" name="dangle" inputmode="decimal" autocomplete="off"></label>
<label class="ui-insp-field" title="100 for a round nib, lower for a flatter one"><span>Roundness %</span><input class="ui-input" name="dround" inputmode="decimal" autocomplete="off"></label>
</div>
<label class="ui-check" title="A stylus's pressure sets the nib's size; a mouse draws at full size"><input type="checkbox" name="dpressure">Pen pressure</label>
<label class="ui-check" title="A pencil stroke that starts and ends on an outline replaces the part it runs along; one from the end of an open contour carries it on. Hold Ctrl (Cmd on a Mac) to draw a new contour there instead"><input type="checkbox" name="dredraw">Pencil redraws outlines</label>
<label class="ui-check" title="Drawn shapes go into every master, so the glyph stays compatible"><input type="checkbox" name="devery">Draw in every master</label>
<p class="ui-insp-note" data-read="draw"></p></section>`;

const FIELDS: Array<[string, keyof DrawSettings, number, number]> = [['dsmooth', 'smooth', 0.2, 50], ['dcorner', 'corner', 5, 175], ['dnib', 'nib', 1, 2000], ['dangle', 'angle', -360, 360], ['dround', 'roundness', 5, 100]];

export function mountDrawPanel(ed: Editor): void {
  const insp = q(ed.section, '.ui-insp');
  const section = el(PANEL);
  q(insp, '[data-part="shapes"]').after(section);
  const input = (n: string): HTMLInputElement => q<HTMLInputElement>(section, `[name="${n}"]`);
  const note = q(section, '[data-read="draw"]');
  const paint = (): void => {
    for (const [n, k] of FIELDS) { const i = input(n); if (document.activeElement !== i && i.value !== String(drawSettings[k])) i.value = String(drawSettings[k]); }
    input('dpressure').checked = drawSettings.pressure;
    input('devery').checked = drawSettings.everyMaster;
    input('dredraw').checked = drawSettings.redraw;
    setText(note, masters() > 1 && !drawSettings.everyMaster ? 'New shapes go into this master only.' : masters() > 1 ? 'New shapes go into every master.' : '');
  };
  for (const [n, k, lo, hi] of FIELDS) {
    const i = input(n);
    const go = (): void => { const v = Number(i.value.replace(',', '.')); if (Number.isFinite(v)) { (drawSettings[k] as number) = Math.max(lo, Math.min(hi, v)); saveSettings(); } paint(); };
    i.addEventListener('change', go);
    i.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); go(); ed.canvas.focus({ preventScroll: true }); } e.stopPropagation(); });
  }
  input('dpressure').addEventListener('change', () => { drawSettings.pressure = input('dpressure').checked; saveSettings(); });
  input('dredraw').addEventListener('change', () => { drawSettings.redraw = input('dredraw').checked; saveSettings(); });
  input('devery').addEventListener('change', () => { drawSettings.everyMaster = input('devery').checked; saveSettings(); paint(); });
  projectStore.onChange(({ kind }) => { if (kind === 'all' || kind === 'meta') paint(); });
  paint();
}
