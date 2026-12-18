import { attrs, svg } from './editor';
import { bez, type Contour, isClosed, isOn, type Pt } from './geometry';
import type { XY } from './measure';

export const MEASURE_LINE_STRINGS = {
  slant: 'Slant',
  segment: 'Segment angle',
  across: 'Across {n}',
  acrossValue: '{across} (along {along})',
  constrained: 'Constrained',
  italic: 'italic {angle}',
  segmentPill: 'segment {angle}',
  linePill: '{dist} at {angle}',
  quickPill: '{dist} at {angle}, stroke slant {slant}',
} as const;

export type MeasureLineKey = keyof typeof MEASURE_LINE_STRINGS;

export function sayLine(k: MeasureLineKey, vars: Record<string, string | number> = {}): string {
  return MEASURE_LINE_STRINGS[k].replace(/\{(\w+)\}/g, (_, v: string) => String(vars[v] ?? ''));
}

const STEPS = 16;
const EPS = 1e-9;
const BAND_SAMPLES = 20;
const PILL_CHAR_PX = 6.7;
const PILL_PAD_X = 5;
const PILL_H = 16;
const PILL_GAP = 8;
const KEEP_CLEAR_PX = 10;
const TANGENT_PX = 36;

export interface Edge { p: XY; q: XY; seg: number; poly: number }
interface Flat { polys: XY[][]; segOf: number[][]; edges: Edge[]; reach: number }
export interface Chord { a: XY; b: XY; width: number; angle: number }
export interface Run { from: XY; to: XY; along: number; across: Chord | null }
export interface Quick { chord: Chord; ends: Chord[]; band: Array<{ q0: XY; r0: XY; q1: XY; r1: XY; width: number }>; centre: XY[][]; min: number; max: number }

const cache = new WeakMap<Contour[], Flat>();

function flat(cs: Contour[]): Flat {
  const hit = cache.get(cs);
  if (hit) return hit;
  const polys: XY[][] = [], segOf: number[][] = [], edges: Edge[] = [];
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  let segId = 0;
  for (const c of cs) {
    if (!isClosed(c) || c.length < 2) continue;
    const start = c.findIndex(isOn);
    if (start < 0) continue;
    const n = c.length;
    const poly: XY[] = [{ x: c[start].x, y: c[start].y }];
    const segs: number[] = [];
    let from: Pt = c[start];
    let offs: Pt[] = [];
    for (let k = 1; k <= n; k++) {
      const p = c[(start + k) % n];
      if (!isOn(p)) { offs.push(p); continue; }
      const id = segId++;
      if (offs.length === 2 && p.type === 'curve') {
        for (let s = 1; s <= STEPS; s++) { poly.push(bez(from, offs[0], offs[1], p, s / STEPS)); segs.push(id); }
      } else if (offs.length) {
        let s0: XY = from;
        offs.forEach((o, j) => {
          const e: XY = j === offs.length - 1 ? p : { x: (o.x + offs[j + 1].x) / 2, y: (o.y + offs[j + 1].y) / 2 };
          for (let s = 1; s <= STEPS / 2; s++) {
            const t = s / (STEPS / 2), u = 1 - t;
            poly.push({ x: u * u * s0.x + 2 * u * t * o.x + t * t * e.x, y: u * u * s0.y + 2 * u * t * o.y + t * t * e.y });
            segs.push(id);
          }
          s0 = e;
        });
      } else { poly.push({ x: p.x, y: p.y }); segs.push(id); }
      from = p;
      offs = [];
    }
    poly.pop();
    const pi = polys.length;
    polys.push(poly);
    segOf.push(segs);
    for (let i = 0; i < poly.length; i++) {
      const p = poly[i], q = poly[(i + 1) % poly.length];
      x0 = Math.min(x0, p.x); y0 = Math.min(y0, p.y); x1 = Math.max(x1, p.x); y1 = Math.max(y1, p.y);
      if (p.x !== q.x || p.y !== q.y) edges.push({ p, q, seg: segs[i], poly: pi });
    }
  }
  const out: Flat = { polys, segOf, edges, reach: edges.length ? Math.hypot(x1 - x0, y1 - y0) + 1 : 0 };
  cache.set(cs, out);
  return out;
}

export function windingAt(cs: Contour[], x: number, y: number): number {
  let w = 0;
  for (const { p, q } of flat(cs).edges) {
    if (p.y <= y && q.y > y) { if (p.x + ((y - p.y) * (q.x - p.x)) / (q.y - p.y) > x) w++; }
    else if (q.y <= y && p.y > y) { if (p.x + ((y - p.y) * (q.x - p.x)) / (q.y - p.y) > x) w--; }
  }
  return w;
}

interface Hit { t: number; x: number; y: number; dw: number; e: Edge }

function hitsAlong(cs: Contour[], o: XY, d: XY, t0: number, t1: number): Hit[] {
  const out: Hit[] = [];
  for (const e of flat(cs).edges) {
    const ex = e.q.x - e.p.x, ey = e.q.y - e.p.y;
    const den = d.x * ey - d.y * ex;
    if (Math.abs(den) < EPS) continue;
    const wx = e.p.x - o.x, wy = e.p.y - o.y;
    const t = (wx * ey - wy * ex) / den;
    const u = (wx * d.y - wy * d.x) / den;
    if (u < 0 || u >= 1 || t <= t0 || t > t1) continue;
    out.push({ t, x: o.x + d.x * t, y: o.y + d.y * t, dw: den > 0 ? -1 : 1, e });
  }
  return out.sort((m, n) => m.t - n.t);
}

function exitAlong(cs: Contour[], o: XY, d: XY, w0: number): Hit | null {
  let w = w0;
  for (const h of hitsAlong(cs, o, d, 0, flat(cs).reach)) { w += h.dw; if (w === 0) return h; }
  return null;
}

const unit = (x: number, y: number): XY => { const l = Math.hypot(x, y) || 1; return { x: x / l, y: y / l }; };

export function lineAngle(a: XY, b: XY): number { return (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI; }

export function levelAngle(a: XY, b: XY): number {
  const d = lineAngle(a, b);
  return d > 90 ? d - 180 : d <= -90 ? d + 180 : d;
}

export function slantOf(a: XY, b: XY): number {
  let dx = b.x - a.x, dy = b.y - a.y;
  if (dy < 0 || (dy === 0 && dx < 0)) { dx = -dx; dy = -dy; }
  const s = (Math.atan2(dx, dy) * 180) / Math.PI;
  return s > 90 ? s - 180 : s;
}

export function chordThrough(cs: Contour[], p: XY, dir: XY): Chord | null {
  const w = windingAt(cs, p.x, p.y);
  if (!w) return null;
  const f = exitAlong(cs, p, dir, w), r = exitAlong(cs, p, { x: -dir.x, y: -dir.y }, w);
  if (!f || !r) return null;
  const a = { x: r.x, y: r.y }, b = { x: f.x, y: f.y };
  return { a, b, width: Math.hypot(b.x - a.x, b.y - a.y), angle: lineAngle(a, b) };
}

function nearestEdge(cs: Contour[], p: XY): { e: Edge; at: XY; d: number } | null {
  let best: { e: Edge; at: XY; d: number } | null = null;
  for (const e of flat(cs).edges) {
    const ex = e.q.x - e.p.x, ey = e.q.y - e.p.y;
    const t = Math.max(0, Math.min(1, ((p.x - e.p.x) * ex + (p.y - e.p.y) * ey) / (ex * ex + ey * ey)));
    const at = { x: e.p.x + ex * t, y: e.p.y + ey * t };
    const d = Math.hypot(p.x - at.x, p.y - at.y);
    if (!best || d < best.d) best = { e, at, d };
  }
  return best;
}

function inwardNormal(cs: Contour[], e: Edge, at: XY): XY | null {
  const n = unit(-(e.q.y - e.p.y), e.q.x - e.p.x);
  const step = Math.max(0.05, flat(cs).reach * 1e-5);
  if (windingAt(cs, at.x + n.x * step, at.y + n.y * step)) return n;
  if (windingAt(cs, at.x - n.x * step, at.y - n.y * step)) return { x: -n.x, y: -n.y };
  return null;
}

function chordFrom(cs: Contour[], e: Edge, at: XY): Chord | null {
  const n = inwardNormal(cs, e, at);
  if (!n) return null;
  const step = Math.max(0.05, flat(cs).reach * 1e-5);
  const o = { x: at.x + n.x * step, y: at.y + n.y * step };
  const h = exitAlong(cs, o, n, windingAt(cs, o.x, o.y));
  if (!h) return null;
  const b = { x: h.x, y: h.y };
  return { a: at, b, width: Math.hypot(b.x - at.x, b.y - at.y), angle: lineAngle(at, b) };
}

export function quickAt(cs: Contour[], p: XY): Quick | null {
  if (!flat(cs).edges.length || !windingAt(cs, p.x, p.y)) return null;
  const near = nearestEdge(cs, p);
  if (!near) return null;
  const n1 = near.d > EPS ? unit(p.x - near.at.x, p.y - near.at.y) : inwardNormal(cs, near.e, near.at);
  if (!n1) return null;
  const far = exitAlong(cs, p, n1, windingAt(cs, p.x, p.y));
  let dir = n1;
  if (far) {
    const n2 = inwardNormal(cs, far.e, far);
    if (n2) { const m = unit(n1.x - n2.x, n1.y - n2.y); if (m.x * n1.x + m.y * n1.y > 0.5) dir = m; }
  }
  const chord = chordThrough(cs, p, dir);
  if (!chord) return null;
  const { polys, segOf } = flat(cs);
  const poly = polys[near.e.poly], segs = segOf[near.e.poly];
  const pts: Array<{ at: XY; e: Edge }> = [];
  for (let i = 0; i < poly.length; i++) {
    if (segs[i] !== near.e.seg) continue;
    const q = poly[(i + 1) % poly.length];
    pts.push({ at: poly[i], e: { p: poly[i], q, seg: near.e.seg, poly: near.e.poly } });
  }
  const ordered = orderRun(pts, poly);
  const band: Quick['band'] = [];
  const centre: XY[][] = [];
  const ends: Chord[] = [];
  let min = chord.width, max = chord.width;
  if (ordered.length) {
    const lens = [0];
    for (let i = 1; i < ordered.length; i++) lens.push(lens[i - 1] + dist(ordered[i - 1].at, ordered[i].at));
    const last = ordered[ordered.length - 1];
    const total = lens[lens.length - 1] + dist(last.at, last.e.q);
    const samples: Array<Chord | null> = [];
    for (let k = 0; k <= BAND_SAMPLES; k++) {
      const s = (total * k) / BAND_SAMPLES;
      let j = 0;
      while (j + 1 < ordered.length && lens[j + 1] <= s) j++;
      const seg = ordered[j];
      const segLen = dist(seg.e.p, seg.e.q) || 1;
      const t = Math.min(1, Math.max(0, (s - lens[j]) / segLen));
      const at = { x: seg.e.p.x + (seg.e.q.x - seg.e.p.x) * t, y: seg.e.p.y + (seg.e.q.y - seg.e.p.y) * t };
      samples.push(chordFrom(cs, seg.e, at));
    }
    const step = total / BAND_SAMPLES;
    let line: XY[] = [];
    for (let k = 0; k < samples.length; k++) {
      const c = samples[k], prev = k ? samples[k - 1] : null;
      const joined = !!(c && prev && dist(c.b, prev.b) <= Math.max(3 * step, chord.width * 0.25));
      if (c) { min = Math.min(min, c.width); max = Math.max(max, c.width); }
      if (c && prev && joined) band.push({ q0: prev.a, r0: prev.b, q1: c.a, r1: c.b, width: (c.width + prev.width) / 2 });
      if (!c || !joined) { if (line.length > 1) centre.push(line); line = []; }
      if (c) line.push(mid(c.a, c.b));
    }
    if (line.length > 1) centre.push(line);
    const head = samples[0], tail = samples[samples.length - 1];
    if (head) ends.push(head);
    if (tail && (!head || dist(tail.a, head.a) > 0.5)) ends.push(tail);
  }
  return { chord, ends, band, centre, min, max };
}

function orderRun(pts: Array<{ at: XY; e: Edge }>, poly: XY[]): Array<{ at: XY; e: Edge }> {
  if (pts.length < 2) return pts;
  const idx = pts.map((p) => poly.indexOf(p.at));
  let start = 0;
  for (let k = 0; k < idx.length; k++) { const prev = (idx[k] - 1 + poly.length) % poly.length; if (!idx.includes(prev)) { start = k; break; } }
  return [...pts.slice(start), ...pts.slice(0, start)];
}

const dist = (a: XY, b: XY): number => Math.hypot(a.x - b.x, a.y - b.y);
const mid = (a: XY, b: XY): XY => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });

export function runsAlong(cs: Contour[], a: XY, b: XY): Run[] {
  const d = { x: b.x - a.x, y: b.y - a.y };
  const len = Math.hypot(d.x, d.y);
  if (len < EPS || !flat(cs).edges.length) return [];
  let w = windingAt(cs, a.x, a.y);
  let open: XY | null = w ? a : null;
  const out: Run[] = [];
  const close = (to: XY): void => {
    if (!open) return;
    const along = dist(open, to);
    if (along > 0.05) {
      const m = mid(open, to);
      const q = quickAt(cs, m);
      out.push({ from: open, to, along, across: q ? q.chord : null });
    }
    open = null;
  };
  for (const h of hitsAlong(cs, a, d, 0, 1)) {
    const was = w;
    w += h.dw;
    if (!was && w) open = { x: h.x, y: h.y };
    else if (was && !w) close({ x: h.x, y: h.y });
  }
  if (open) close(b);
  return out;
}

export interface Tangent { at: XY; angle: number }

export function segmentAngleAt(cs: Contour[], p: XY, tol: number): Tangent | null {
  let best: { at: XY; angle: number; d: number } | null = null;
  cs.forEach((c) => {
    if (c.length < 2) return;
    const n = c.length, closed = isClosed(c);
    for (let i = 0; i < n; i++) {
      const s = c[i];
      if (!isOn(s)) continue;
      const offs: Pt[] = [];
      let j = i + 1;
      while (j < i + n && !isOn(c[j % n])) { offs.push(c[j % n]); j++; }
      if (j >= i + n || (!closed && j >= n)) continue;
      const e = c[j % n];
      const curve = offs.length === 2 && e.type === 'curve';
      for (let k = 0; k <= 48; k++) {
        const t = k / 48;
        let at: XY, tx: number, ty: number;
        if (curve) {
          at = bez(s, offs[0], offs[1], e, t);
          const u = 1 - t;
          tx = 3 * u * u * (offs[0].x - s.x) + 6 * u * t * (offs[1].x - offs[0].x) + 3 * t * t * (e.x - offs[1].x);
          ty = 3 * u * u * (offs[0].y - s.y) + 6 * u * t * (offs[1].y - offs[0].y) + 3 * t * t * (e.y - offs[1].y);
          if (Math.hypot(tx, ty) < EPS) { tx = e.x - s.x; ty = e.y - s.y; }
        } else if (offs.length === 1) {
          const u = 1 - t, o = offs[0];
          at = { x: u * u * s.x + 2 * u * t * o.x + t * t * e.x, y: u * u * s.y + 2 * u * t * o.y + t * t * e.y };
          tx = 2 * u * (o.x - s.x) + 2 * t * (e.x - o.x); ty = 2 * u * (o.y - s.y) + 2 * t * (e.y - o.y);
        } else if (!offs.length) {
          at = { x: s.x + (e.x - s.x) * t, y: s.y + (e.y - s.y) * t };
          tx = e.x - s.x; ty = e.y - s.y;
        } else return;
        const d = dist(at, p);
        if (d <= tol && (!best || d < best.d)) best = { at, angle: (Math.atan2(ty, tx) * 180) / Math.PI, d };
      }
    }
  });
  const b = best as { at: XY; angle: number; d: number } | null;
  return b ? { at: b.at, angle: b.angle } : null;
}

export interface Constrained { b: XY; label: 'italic' | number }

export function constrain(a: XY, raw: XY, italicAngle: number | null | undefined): Constrained {
  const dx = raw.x - a.x, dy = raw.y - a.y;
  const len = Math.hypot(dx, dy);
  if (len < EPS) return { b: raw, label: 0 };
  const cands: Array<{ deg: number; label: 'italic' | number }> = [0, 45, 90, 135].map((deg) => ({ deg, label: deg }));
  if (italicAngle) cands.push({ deg: 90 + italicAngle, label: 'italic' });
  const raw180 = ((Math.atan2(dy, dx) * 180) / Math.PI + 360) % 180;
  let pick = cands[0], gap = Infinity;
  for (const c of cands) {
    const g = Math.abs(((raw180 - ((c.deg + 360) % 180)) % 180 + 270) % 180 - 90);
    if (g < gap) { gap = g; pick = c; }
  }
  const r = (pick.deg * Math.PI) / 180, ux = Math.cos(r), uy = Math.sin(r);
  const s = dx * ux + dy * uy;
  return { b: { x: a.x + ux * s, y: a.y + uy * s }, label: pick.label };
}

export function tangentPath(sx: number, sy: number, deg: number): string {
  const r = (deg * Math.PI) / 180, ux = Math.cos(r) * TANGENT_PX, uy = -Math.sin(r) * TANGENT_PX;
  return `M${sx - ux} ${sy - uy}L${sx + ux} ${sy + uy}`;
}

interface PillNode { g: SVGGElement; rect: SVGRectElement; text: Text }

export class Pills {
  private readonly nodes: PillNode[] = [];
  private used = 0;
  private placed: Array<{ x0: number; y0: number; x1: number; y1: number }> = [];
  private w = 0;
  private h = 0;
  constructor(private readonly host: SVGGElement) {}
  begin(w: number, h: number): void { this.used = 0; this.placed = []; this.w = w; this.h = h; }
  end(): void { for (let i = this.used; i < this.nodes.length; i++) if (this.nodes[i].g.style.display !== 'none') this.nodes[i].g.style.display = 'none'; }
  boxes(): ReadonlyArray<{ x0: number; y0: number; x1: number; y1: number }> { return this.placed; }
  add(text: string, at: XY, dir: XY, avoid: XY[], tone = ''): void {
    let n = this.nodes[this.used];
    if (!n) {
      const g = svg('g', { class: 'ui-mpill' });
      const rect = svg('rect', { class: 'ui-mpill-box', rx: 4, height: PILL_H, y: -PILL_H / 2 });
      const t = svg('text', { class: 'ui-mpill-text', 'dominant-baseline': 'central', 'text-anchor': 'middle' });
      const data = document.createTextNode('');
      t.appendChild(data);
      g.append(rect, t);
      this.host.appendChild(g);
      n = { g, rect, text: data };
      this.nodes.push(n);
    }
    this.used++;
    if (n.g.style.display) n.g.style.display = '';
    if (n.text.data !== text) n.text.data = text;
    const w = text.length * PILL_CHAR_PX + 2 * PILL_PAD_X;
    attrs(n.rect, { width: Math.round(w), x: Math.round(-w / 2) });
    attrs(n.g, { class: tone ? `ui-mpill is-${tone}` : 'ui-mpill' });
    const pos = this.spot(at, dir, w, avoid);
    attrs(n.g, { transform: `translate(${Math.round(pos.x)} ${Math.round(pos.y)})` });
  }
  private spot(at: XY, dir: XY, w: number, avoid: XY[]): XY {
    const nx = -dir.y, ny = dir.x;
    const off = PILL_GAP + PILL_H / 2 + Math.abs(nx) * (w / 2 - PILL_H / 2);
    const tries: XY[] = [];
    for (const k of [1, 1.8, 2.8]) for (const s of [1, -1]) tries.push({ x: at.x + nx * off * k * s, y: at.y + ny * off * k * s });
    tries.push({ x: at.x + dir.x * (w / 2 + PILL_GAP + KEEP_CLEAR_PX), y: at.y + dir.y * (PILL_H + PILL_GAP) });
    const box = (c: XY) => ({ x0: c.x - w / 2 - 2, y0: c.y - PILL_H / 2 - 2, x1: c.x + w / 2 + 2, y1: c.y + PILL_H / 2 + 2 });
    const clear = (c: XY): boolean => {
      const b = box(c);
      if (avoid.some((p) => p.x > b.x0 - KEEP_CLEAR_PX && p.x < b.x1 + KEEP_CLEAR_PX && p.y > b.y0 - KEEP_CLEAR_PX && p.y < b.y1 + KEEP_CLEAR_PX)) return false;
      return !this.placed.some((o) => b.x0 < o.x1 && b.x1 > o.x0 && b.y0 < o.y1 && b.y1 > o.y0);
    };
    const inside = (c: XY): XY => ({ x: Math.max(w / 2 + 2, Math.min(this.w - w / 2 - 2, c.x)), y: Math.max(PILL_H / 2 + 2, Math.min(this.h - PILL_H / 2 - 2, c.y)) });
    const pick = tries.map(inside).find(clear) ?? inside(tries[0]);
    this.placed.push(box(pick));
    return pick;
  }
}

export class BandPool {
  private readonly nodes: SVGPathElement[] = [];
  private readonly fills: number[] = [];
  private used = 0;
  constructor(private readonly host: SVGGElement) {}
  begin(): void { this.used = 0; }
  end(): void { for (let i = this.used; i < this.nodes.length; i++) if (this.nodes[i].style.display !== 'none') this.nodes[i].style.display = 'none'; }
  add(d: string, mix: number): void {
    let n = this.nodes[this.used];
    if (!n) { n = svg('path', { class: 'ui-mband' }); this.host.appendChild(n); this.nodes.push(n); this.fills.push(-1); }
    const i = this.used++;
    if (n.style.display) n.style.display = '';
    attrs(n, { d });
    const pct = Math.round(mix * 20) * 5;
    if (this.fills[i] !== pct) { this.fills[i] = pct; n.style.fill = `color-mix(in oklab, var(--measure-thick) ${pct}%, var(--measure-thin))`; }
  }
}
