import type { Contour, Pt } from './geometry';
import { key, round } from './geometry';

export type SnapKind = 'grid' | 'node' | 'handle' | 'extreme' | 'stem' | 'metric' | 'guide' | 'master' | 'neighbour';
export interface SnapCandidate {
  kind: SnapKind;
  x: number | null;
  y: number | null;
  dist: number;
  label: string;
  from?: { x: number; y: number };
  parts?: SnapCandidate[];
  standard?: true;
}
export interface SnapWorld {
  grid: number;
  contours: Contour[];
  exclude: Set<string>;
  guides: { x?: number; y?: number; name?: string }[];
  metrics: { name: string; y: number }[];
  sidebearings: { left: number; right: number };
  otherMasters: Contour[][];
  neighbours: { name: string; contours: Contour[]; advance: number }[];
  anchor?: string;
  masterNames?: string[];
  name?: string;
  upm?: number;
  standard?: { name: string; axis: 'x' | 'y'; width: number }[];
}
export interface SnapOptions { enabled: Set<SnapKind>; radiusUnits: number; force?: SnapKind | null; max?: number }

type XY = { x: number; y: number };
interface Line { v: number; kind: SnapKind; rank: number; label: string; from?: XY; standard?: true }
interface Spot { x: number; y: number; kind: SnapKind; rank: number; label: string }
export interface PreparedSnap { grid: number; xs: Line[]; ys: Line[]; xv: Float64Array; yv: Float64Array; spots: Spot[]; sx: Float64Array; masters: Spot[] }

const RANK: Record<SnapKind, number> = { node: 0, handle: 1, metric: 2, guide: 3, stem: 4, extreme: 5, master: 6, neighbour: 7, grid: 8 };
const ALONG = 6;
const MAX = 24;

const TEXT: Record<string, string> = {
  grid: 'grid',
  'grid.x': 'x = grid',
  'grid.y': 'y = grid',
  node: 'node',
  handle: 'handle',
  'master.point': 'point in {m}',
  'master.other': 'point in other master',
  'extreme.x': 'x = extreme',
  'extreme.y': 'y = extreme',
  'stem.edge.x': 'x = stem edge',
  'stem.edge.y': 'y = stem edge',
  'stem.width.x': 'x = stem {w} of {g}',
  'stem.width.y': 'y = stem {w} of {g}',
  'stem.standard.x': 'x = standard stem {n} {w}',
  'stem.standard.y': 'y = standard stem {n} {w}',
  'neighbour.stem.x': 'x = stem of {g}',
  'neighbour.stem.y': 'y = stem of {g}',
  'neighbour.extreme.x': 'x = extreme of {g}',
  'neighbour.extreme.y': 'y = extreme of {g}',
  'neighbour.left': 'x = left side of {g}',
  'neighbour.right': 'x = right side of {g}',
  'side.left': 'left sidebearing',
  'side.right': 'advance',
  guide: 'guide',
  'this.glyph': 'this glyph',
  baseline: 'baseline',
  'x-height': 'x-height',
  'cap height': 'cap height',
  ascender: 'ascender',
  descender: 'descender',
  overshoot: '{m} overshoot',
};

export function snapText(id: string, vars: Record<string, string | number> = {}): string {
  return (TEXT[id] ?? id).replace(/\{(\w+)\}/g, (_, k: string) => String(vars[k] ?? ''));
}

export function snapMetrics(m: { upm: number; ascender: number; descender: number; xHeight?: number | null; capHeight?: number | null }): { name: string; y: number }[] {
  const over = Math.max(1, Math.round(m.upm * 0.012));
  const out: { name: string; y: number }[] = [];
  const add = (id: string, y: number, dir: number): void => {
    out.push({ name: snapText(id), y });
    out.push({ name: snapText('overshoot', { m: snapText(id) }), y: y + dir * over });
  };
  add('baseline', 0, -1);
  if (m.xHeight) add('x-height', m.xHeight, 1);
  if (m.capHeight) add('cap height', m.capHeight, 1);
  add('ascender', m.ascender, 1);
  add('descender', m.descender, -1);
  return out;
}

export function contoursFromPath(d: string): Contour[] {
  const tokens = d.match(/[MLHVCQZmlhvcqz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?/g) ?? [];
  const out: Contour[] = [];
  let cur: Contour | null = null;
  let cx = 0, cy = 0, sx = 0, sy = 0, cmd = '', k = 0;
  const num = (): number => Number(tokens[k++]);
  const finish = (closed: boolean): void => {
    if (!cur) return;
    if (closed && cur.length > 1) {
      const a = cur[0], b = cur[cur.length - 1];
      if (b.type && Math.abs(a.x - b.x) < 1e-6 && Math.abs(a.y - b.y) < 1e-6) { a.type = b.type; cur.pop(); } else a.type = 'line';
    } else cur[0].type = 'move';
    if (cur.length > 1) out.push(cur);
    cur = null;
  };
  while (k < tokens.length) {
    const t = tokens[k];
    if (/^[A-Za-z]$/.test(t)) { cmd = t; k++; if (cmd === 'Z' || cmd === 'z') { finish(true); cx = sx; cy = sy; continue; } }
    else if (!cmd) { k++; continue; }
    const rel = cmd === cmd.toLowerCase();
    const ox = rel ? cx : 0, oy = rel ? cy : 0;
    const C = cmd.toUpperCase();
    if (C === 'M') {
      finish(false);
      cx = num() + ox; cy = num() + oy; sx = cx; sy = cy;
      cur = [{ x: cx, y: cy, type: 'line' }];
      cmd = rel ? 'l' : 'L';
    } else if (C === 'L' || C === 'H' || C === 'V') {
      if (C !== 'V') cx = num() + ox;
      if (C !== 'H') cy = num() + (C === 'V' ? (rel ? cy : 0) : oy);
      cur?.push({ x: cx, y: cy, type: 'line' });
    } else if (C === 'C') {
      const x1 = num() + ox, y1 = num() + oy, x2 = num() + ox, y2 = num() + oy;
      cx = num() + ox; cy = num() + oy;
      cur?.push({ x: x1, y: y1 }, { x: x2, y: y2 }, { x: cx, y: cy, type: 'curve' });
    } else if (C === 'Q') {
      const x1 = num() + ox, y1 = num() + oy;
      cx = num() + ox; cy = num() + oy;
      cur?.push({ x: x1, y: y1 }, { x: cx, y: cy, type: 'qcurve' });
    } else k++;
  }
  finish(false);
  return out;
}

interface Seg { c: XY[]; idx: number[]; implied?: boolean }

function segments(contour: Contour): Seg[] {
  const n = contour.length;
  if (n < 2) return [];
  const closed = contour[0].type !== 'move';
  const start = closed ? contour.findIndex((p) => !!p.type) : 0;
  if (start < 0) return [];
  const out: Seg[] = [];
  let prev = start;
  let offs: number[] = [];
  const steps = closed ? n : n - 1;
  for (let s = 1; s <= steps; s++) {
    const i = (start + s) % n;
    const p = contour[i];
    if (!p.type) { offs.push(i); continue; }
    const a = contour[prev];
    const idx = [prev, ...offs, i];
    if (offs.length && p.type === 'qcurve') {
      const o = offs.map((j) => contour[j]);
      for (let j = 0; j < o.length; j++) {
        const q0 = j === 0 ? a : mid(o[j - 1], o[j]);
        const q2 = j === o.length - 1 ? p : mid(o[j], o[j + 1]);
        out.push({ c: [q0, lerp(q0, o[j], 2 / 3), lerp(q2, o[j], 2 / 3), q2], idx, implied: j > 0 });
      }
    } else if (offs.length >= 2) out.push({ c: [a, contour[offs[0]], contour[offs[offs.length - 1]], p], idx });
    else if (offs.length === 1) { const o = contour[offs[0]]; out.push({ c: [a, lerp(a, o, 2 / 3), lerp(p, o, 2 / 3), p], idx }); }
    else out.push({ c: [a, p], idx });
    prev = i;
    offs = [];
  }
  return out;
}

const mid = (a: XY, b: XY): XY => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });
const lerp = (a: XY, b: XY, t: number): XY => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t });

function cubicAt(c: XY[], t: number): XY {
  const u = 1 - t;
  return {
    x: u * u * u * c[0].x + 3 * u * u * t * c[1].x + 3 * u * t * t * c[2].x + t * t * t * c[3].x,
    y: u * u * u * c[0].y + 3 * u * u * t * c[1].y + 3 * u * t * t * c[2].y + t * t * t * c[3].y,
  };
}

function roots(p0: number, p1: number, p2: number, p3: number, from0 = false): number[] {
  const a = -p0 + 3 * p1 - 3 * p2 + p3, b = 2 * (p0 - 2 * p1 + p2), c = p1 - p0;
  const ok = (t: number): boolean => (from0 ? t >= 0 : t > 1e-3) && t < 1 - 1e-3;
  if (Math.abs(a) < 1e-9) return Math.abs(b) < 1e-9 ? [] : [-c / b].filter(ok);
  const disc = b * b - 4 * a * c;
  if (disc < 0) return [];
  const s = Math.sqrt(disc);
  return [(-b + s) / (2 * a), (-b - s) / (2 * a)].filter(ok);
}

interface Edge { at: number; lo: number; hi: number; moving: boolean; keys: string[]; mid: XY }
interface Stem { a: Edge; b: Edge; w: number }
interface Ext { v: number; from: XY; moving: boolean }
interface Poly { pts: Float64Array; x0: number; y0: number; x1: number; y1: number }
interface Analysis { v: Edge[]; h: Edge[]; vStems: Stem[]; hStems: Stem[]; xExt: Ext[]; yExt: Ext[]; polys: Poly[]; x0: number; x1: number }

function filled(polys: Poly[], px: number, py: number): boolean {
  let wn = 0;
  for (const p of polys) {
    if (px < p.x0 || px > p.x1 || py < p.y0 || py > p.y1) continue;
    const a = p.pts, n = a.length;
    for (let i = 0; i < n; i += 2) {
      const x0 = a[i], y0 = a[i + 1], j = (i + 2) % n, x1 = a[j], y1 = a[j + 1];
      const side = (x1 - x0) * (py - y0) - (px - x0) * (y1 - y0);
      if (y0 <= py) { if (y1 > py && side > 0) wn++; } else if (y1 <= py && side < 0) wn--;
    }
  }
  return wn !== 0;
}

function analyse(contours: Contour[], exclude: Set<string> | null, span: number): Analysis {
  const res: Analysis = { v: [], h: [], vStems: [], hStems: [], xExt: [], yExt: [], polys: [], x0: Infinity, x1: -Infinity };
  const minLen = Math.max(4, span * 0.02);
  const pad = Math.max(4, span * 0.03);
  const moves = (ci: number, idx: number[]): boolean => !!exclude && exclude.size > 0 && idx.some((i) => exclude.has(key({ c: ci, i })));
  const keysOf = (ci: number, idx: number[]): string[] => idx.map((i) => key({ c: ci, i }));
  contours.forEach((contour, ci) => {
    const segs = segments(contour);
    const flat: number[] = [];
    for (const s of segs) {
      const c = s.c;
      const moving = moves(ci, s.idx);
      if (c.length === 2) flat.push(c[1].x, c[1].y);
      else for (let t = 1; t <= 8; t++) { const q = cubicAt(c, t / 8); flat.push(q.x, q.y); }
      const a = c[0], b = c[c.length - 1];
      const dx = b.x - a.x, dy = b.y - a.y;
      const straight = (along: 'x' | 'y', tol: number, at: number): boolean => c.length === 2 || (Math.abs(c[1][along] - at) <= tol && Math.abs(c[2][along] - at) <= tol);
      if (Math.abs(dy) >= minLen && Math.abs(dx) <= Math.max(1.5, Math.abs(dy) * 0.14)) {
        const at = (a.x + b.x) / 2;
        if (straight('x', Math.max(1.5, Math.abs(dy) * 0.1), at)) res.v.push({ at, lo: Math.min(a.y, b.y), hi: Math.max(a.y, b.y), moving, keys: keysOf(ci, s.idx), mid: mid(a, b) });
      }
      if (Math.abs(dx) >= minLen && Math.abs(dy) <= Math.max(1.5, Math.abs(dx) * 0.14)) {
        const at = (a.y + b.y) / 2;
        if (straight('y', Math.max(1.5, Math.abs(dx) * 0.1), at)) res.h.push({ at, lo: Math.min(a.x, b.x), hi: Math.max(a.x, b.x), moving, keys: keysOf(ci, s.idx), mid: mid(a, b) });
      }
      if (c.length === 4) {
        for (const t of roots(c[0].x, c[1].x, c[2].x, c[3].x, s.implied)) {
          const q = cubicAt(c, t);
          res.xExt.push({ v: q.x, from: q, moving });
          res.v.push({ at: q.x, lo: q.y - pad, hi: q.y + pad, moving, keys: keysOf(ci, s.idx), mid: q });
        }
        for (const t of roots(c[0].y, c[1].y, c[2].y, c[3].y, s.implied)) {
          const q = cubicAt(c, t);
          res.yExt.push({ v: q.y, from: q, moving });
          res.h.push({ at: q.y, lo: q.x - pad, hi: q.x + pad, moving, keys: keysOf(ci, s.idx), mid: q });
        }
      }
    }
    if (flat.length >= 6) {
      const pts = Float64Array.from(flat);
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (let i = 0; i < pts.length; i += 2) { x0 = Math.min(x0, pts[i]); x1 = Math.max(x1, pts[i]); y0 = Math.min(y0, pts[i + 1]); y1 = Math.max(y1, pts[i + 1]); }
      res.polys.push({ pts, x0, y0, x1, y1 });
      res.x0 = Math.min(res.x0, x0);
      res.x1 = Math.max(res.x1, x1);
    }
    const n = contour.length;
    const closed = n > 0 && contour[0].type !== 'move';
    contour.forEach((p, i) => {
      if (!p.type) return;
      const qi = i > 0 ? i - 1 : closed ? n - 1 : -1;
      const ri = i < n - 1 ? i + 1 : closed ? 0 : -1;
      const q: Pt | undefined = contour[qi], r: Pt | undefined = contour[ri];
      const idx = [i, qi, ri].filter((j) => j >= 0);
      const moving = moves(ci, idx);
      const from = { x: p.x, y: p.y };
      if (!q || !r || (q.y - p.y) * (r.y - p.y) >= 0) res.yExt.push({ v: p.y, from, moving });
      if (!q || !r || (q.x - p.x) * (r.x - p.x) >= 0) res.xExt.push({ v: p.x, from, moving });
      if (!q || !r || (q.type && r.type)) return;
      const tolX = Math.max(1, 0.1 * Math.max(Math.abs(q.y - p.y), Math.abs(r.y - p.y)));
      if (Math.abs(q.x - p.x) <= tolX && Math.abs(r.x - p.x) <= tolX && (q.y - p.y) * (r.y - p.y) < 0) res.v.push({ at: p.x, lo: p.y - pad, hi: p.y + pad, moving, keys: keysOf(ci, idx), mid: from });
      const tolY = Math.max(1, 0.1 * Math.max(Math.abs(q.x - p.x), Math.abs(r.x - p.x)));
      if (Math.abs(q.y - p.y) <= tolY && Math.abs(r.y - p.y) <= tolY && (q.x - p.x) * (r.x - p.x) < 0) res.h.push({ at: p.y, lo: p.x - pad, hi: p.x + pad, moving, keys: keysOf(ci, idx), mid: from });
    });
  });
  const minW = Math.max(2, span * 0.01), maxW = span * 0.4;
  res.vStems = pairStems(res.v, (u, w) => filled(res.polys, u, w), minW, maxW);
  res.hStems = pairStems(res.h, (u, w) => filled(res.polys, w, u), minW, maxW);
  return res;
}

function pairStems(edges: Edge[], fill: (at: number, along: number) => boolean, minW: number, maxW: number): Stem[] {
  const e = [...edges].sort((a, b) => a.at - b.at);
  const out: Stem[] = [];
  for (let i = 0; i < e.length; i++) {
    const A = e[i];
    for (let j = i + 1; j < e.length; j++) {
      const B = e[j], d = B.at - A.at;
      if (d < minW) continue;
      if (d > maxW) break;
      const lo = Math.max(A.lo, B.lo), hi = Math.min(A.hi, B.hi);
      if (hi <= lo) continue;
      if (fill((A.at + B.at) / 2, (lo + hi) / 2)) out.push({ a: A, b: B, w: Math.round(d) });
      break;
    }
  }
  return out;
}

function partner(edges: Edge[], own: Edge, fill: (at: number, along: number) => boolean, minW: number, maxW: number): Edge | null {
  let best: Edge | null = null, bestD = Infinity;
  for (const P of edges) {
    if (P.moving) continue;
    const d = Math.abs(P.at - own.at);
    if (d < minW || d > maxW || d >= bestD) continue;
    const lo = Math.max(P.lo, own.lo), hi = Math.min(P.hi, own.hi);
    if (hi <= lo) continue;
    if (fill((P.at + own.at) / 2, (lo + hi) / 2)) { best = P; bestD = d; }
  }
  return best;
}

function family(list: { w: number; g: string }[]): { w: number; g: string }[] {
  const by = new Map<number, { w: number; g: string; n: number }>();
  for (const s of list) {
    const hit = by.get(s.w) ?? by.get(s.w - 1) ?? by.get(s.w + 1);
    if (hit) hit.n++; else by.set(s.w, { w: s.w, g: s.g, n: 1 });
  }
  return [...by.values()].sort((a, b) => b.n - a.n || a.w - b.w).slice(0, 12);
}

const neighbourCache = new WeakMap<Contour[], { span: number; a: Analysis }>();

function analyseNeighbour(contours: Contour[], span: number): Analysis {
  const hit = neighbourCache.get(contours);
  if (hit && hit.span === span) return hit.a;
  const a = analyse(contours, null, span);
  neighbourCache.set(contours, { span, a });
  return a;
}

const prepared = new WeakMap<SnapWorld, PreparedSnap>();

export function prepareSnapWorld(world: SnapWorld): PreparedSnap {
  const hit = prepared.get(world);
  if (hit) return hit;
  const ys = world.metrics.map((m) => m.y);
  const span = world.upm ?? (ys.length ? Math.max(...ys) - Math.min(...ys) : 0);
  const em = span > 0 ? span : 1000;
  const xs: Line[] = [], yl: Line[] = [];
  const line = (into: Line[], v: number, kind: SnapKind, label: string, from?: XY): void => { if (Number.isFinite(v)) into.push({ v: round(v), kind, rank: RANK[kind], label, from }); };
  for (const m of world.metrics) line(yl, m.y, 'metric', m.name);
  line(xs, world.sidebearings.left, 'metric', snapText('side.left'));
  line(xs, world.sidebearings.right, 'metric', snapText('side.right'));
  for (const g of world.guides) {
    if (g.x !== undefined) line(xs, g.x, 'guide', g.name || snapText('guide'));
    if (g.y !== undefined) line(yl, g.y, 'guide', g.name || snapText('guide'));
  }
  const own = analyse(world.contours, world.exclude, em);
  for (const e of own.xExt) if (!e.moving) line(xs, e.v, 'extreme', snapText('extreme.x'), e.from);
  for (const e of own.yExt) if (!e.moving) line(yl, e.v, 'extreme', snapText('extreme.y'), e.from);
  const here = world.name || snapText('this.glyph');
  const vw: { w: number; g: string }[] = [], hw: { w: number; g: string }[] = [];
  for (const s of own.vStems) {
    for (const e of [s.a, s.b]) if (!e.moving) line(xs, e.at, 'stem', snapText('stem.edge.x'), e.mid);
    if (!s.a.moving && !s.b.moving) vw.push({ w: s.w, g: here });
  }
  for (const s of own.hStems) {
    for (const e of [s.a, s.b]) if (!e.moving) line(yl, e.at, 'stem', snapText('stem.edge.y'), e.mid);
    if (!s.a.moving && !s.b.moving) hw.push({ w: s.w, g: here });
  }
  for (const nb of world.neighbours) {
    const a = analyseNeighbour(nb.contours, em);
    const g = nb.name;
    for (const s of a.vStems) { vw.push({ w: s.w, g }); for (const e of [s.a, s.b]) line(xs, e.at, 'neighbour', snapText('neighbour.stem.x', { g }), e.mid); }
    for (const s of a.hStems) { hw.push({ w: s.w, g }); for (const e of [s.a, s.b]) line(yl, e.at, 'neighbour', snapText('neighbour.stem.y', { g }), e.mid); }
    for (const e of a.xExt) line(xs, e.v, 'neighbour', snapText('neighbour.extreme.x', { g }), e.from);
    for (const e of a.yExt) line(yl, e.v, 'neighbour', snapText('neighbour.extreme.y', { g }), e.from);
    if (Number.isFinite(a.x0)) {
      line(xs, a.x0, 'neighbour', snapText('neighbour.left', { g }));
      line(xs, world.sidebearings.right - (nb.advance - a.x1), 'neighbour', snapText('neighbour.right', { g }));
    }
  }
  const anchor = world.anchor ?? (world.exclude.size === 1 ? [...world.exclude][0] : undefined);
  const at = anchor ? anchor.split(':').map(Number) : null;
  const masters: Spot[] = [];
  if (at) {
    const [c, i] = at;
    const minW = Math.max(2, em * 0.01), maxW = em * 0.4;
    const fv = (u: number, w: number): boolean => filled(own.polys, u, w), fh = (u: number, w: number): boolean => filled(own.polys, w, u);
    const vf = family(vw), hf = family(hw);
    const onCurve = !!world.contours[c]?.[i]?.type;
    if (onCurve) for (const [edges, fill, fam, into, id] of [[own.v, fv, vf, xs, 'stem.width.x'], [own.h, fh, hf, yl, 'stem.width.y']] as const) {
      const seen = new Set<Edge>();
      for (const e of edges) {
        if (!e.keys.includes(anchor!)) continue;
        const p = partner(edges, e, fill, minW, maxW);
        if (!p || seen.has(p)) continue;
        seen.add(p);
        const side = e.at >= p.at ? 1 : -1;
        for (const s of world.standard ?? []) if (id.endsWith(s.axis)) into.push({ v: round(p.at + side * s.width), kind: 'stem', rank: RANK.stem, label: snapText(`stem.standard.${s.axis}`, { n: s.name, w: s.width }), from: p.mid, standard: true });
        for (const f of fam) line(into, p.at + side * f.w, 'stem', snapText(id, { w: f.w, g: f.g }), p.mid);
      }
    }
    world.otherMasters.forEach((m, mi) => {
      const p = m[c]?.[i];
      if (!p) return;
      const name = world.masterNames?.[mi];
      masters.push({ x: round(p.x), y: round(p.y), kind: 'master', rank: RANK.master, label: name ? snapText('master.point', { m: name }) : snapText('master.other') });
    });
  }
  const spots: Spot[] = [];
  world.contours.forEach((c, ci) => c.forEach((p, i) => {
    if (world.exclude.has(key({ c: ci, i }))) return;
    const kind: SnapKind = p.type ? 'node' : 'handle';
    spots.push({ x: p.x, y: p.y, kind, rank: RANK[kind], label: snapText(kind) });
  }));
  spots.sort((a, b) => a.x - b.x || a.y - b.y || a.rank - b.rank);
  const byV = (a: Line, b: Line): number => a.v - b.v || a.rank - b.rank || (a.label < b.label ? -1 : a.label > b.label ? 1 : 0);
  xs.sort(byV);
  yl.sort(byV);
  const out: PreparedSnap = {
    grid: world.grid, xs, ys: yl, xv: Float64Array.from(xs, (l) => l.v), yv: Float64Array.from(yl, (l) => l.v),
    spots, sx: Float64Array.from(spots, (s) => s.x), masters,
  };
  prepared.set(world, out);
  return out;
}

function lower(a: Float64Array, v: number): number {
  let lo = 0, hi = a.length;
  while (lo < hi) { const m = (lo + hi) >> 1; if (a[m] < v) lo = m + 1; else hi = m; }
  return lo;
}

interface Hit { line: Line; d: number }

function near(lines: Line[], vals: Float64Array, at: number, r: number, ok: (k: SnapKind) => boolean): Hit[] {
  const out: Hit[] = [];
  let last = NaN;
  for (let k = lower(vals, at - r); k < vals.length && vals[k] <= at + r; k++) {
    const l = lines[k];
    if (l.v === last || !ok(l.kind)) continue;
    last = l.v;
    out.push({ line: l, d: Math.abs(l.v - at) });
  }
  return out.sort((a, b) => a.d - b.d || a.line.rank - b.line.rank).slice(0, ALONG);
}

const num = (v: number | null): number => (v === null ? -Infinity : v);

function order(a: SnapCandidate, b: SnapCandidate): number {
  if (Math.abs(a.dist - b.dist) > 1e-9) return a.dist - b.dist;
  const r = RANK[a.kind] - RANK[b.kind];
  if (r) return r;
  if (num(a.x) !== num(b.x)) return num(a.x) < num(b.x) ? -1 : 1;
  if (num(a.y) !== num(b.y)) return num(a.y) < num(b.y) ? -1 : 1;
  return a.label < b.label ? -1 : a.label > b.label ? 1 : 0;
}

export function snapCandidatesIn(x: number, y: number, prep: PreparedSnap, opts: SnapOptions): SnapCandidate[] {
  const r = opts.radiusUnits;
  if (!(r > 0) || !Number.isFinite(x) || !Number.isFinite(y)) return [];
  const ok = (k: SnapKind): boolean => (opts.force ? opts.force === k : opts.enabled.has(k));
  const hx = near(prep.xs, prep.xv, x, r, ok);
  const hy = near(prep.ys, prep.yv, y, r, ok);
  if (prep.grid > 0 && ok('grid')) {
    const gx = round(Math.round(x / prep.grid) * prep.grid), gy = round(Math.round(y / prep.grid) * prep.grid);
    if (Math.abs(gx - x) <= r && !hx.some((h) => h.line.v === gx)) hx.push({ line: { v: gx, kind: 'grid', rank: RANK.grid, label: snapText('grid.x') }, d: Math.abs(gx - x) });
    if (Math.abs(gy - y) <= r && !hy.some((h) => h.line.v === gy)) hy.push({ line: { v: gy, kind: 'grid', rank: RANK.grid, label: snapText('grid.y') }, d: Math.abs(gy - y) });
  }
  const out: SnapCandidate[] = [];
  const spot = (s: Spot): void => {
    if (!ok(s.kind)) return;
    const d = Math.hypot(s.x - x, s.y - y);
    if (d <= r) out.push({ kind: s.kind, x: s.x, y: s.y, dist: d, label: s.label, from: { x: s.x, y: s.y } });
  };
  for (let k = lower(prep.sx, x - r); k < prep.sx.length && prep.sx[k] <= x + r; k++) spot(prep.spots[k]);
  for (const m of prep.masters) spot(m);
  const single = (h: Hit, axis: 'x' | 'y'): SnapCandidate => ({
    kind: h.line.kind, x: axis === 'x' ? h.line.v : null, y: axis === 'y' ? h.line.v : null, dist: h.d, label: h.line.label, ...(h.line.from ? { from: h.line.from } : {}), ...(h.line.standard ? { standard: true as const } : {}),
  });
  const singles: SnapCandidate[] = [...hx.map((a) => single(a, 'x')), ...hy.map((b) => single(b, 'y'))];
  if (hx.length && hy.length) {
    for (const a of hx) for (const b of hy) {
      const kind = a.line.rank <= b.line.rank ? a.line.kind : b.line.kind;
      const label = a.line.kind === 'grid' && b.line.kind === 'grid' ? snapText('grid') : `${a.line.label} · ${b.line.label}`;
      out.push({ kind, x: a.line.v, y: b.line.v, dist: Math.hypot(a.d, b.d), label, parts: [single(a, 'x'), single(b, 'y')] });
    }
    out.sort(order);
    out.push(...singles.sort(order));
  } else {
    out.push(...singles);
    out.sort(order);
  }
  const seen = new Set<string>();
  const res: SnapCandidate[] = [];
  const max = opts.max ?? MAX;
  for (const c of out) {
    const k = `${c.x ?? '_'}|${c.y ?? '_'}`;
    if (seen.has(k)) continue;
    seen.add(k);
    res.push(c);
    if (res.length >= max) break;
  }
  return res;
}

export function snapCandidates(x: number, y: number, world: SnapWorld, opts: SnapOptions): SnapCandidate[] {
  return snapCandidatesIn(x, y, prepareSnapWorld(world), opts);
}

export interface FoundStem { axis: 'x' | 'y'; a: number; b: number; lo: number; hi: number; aKeys: string[]; bKeys: string[] }

export function findStems(contours: Contour[], span: number): FoundStem[] {
  const r = analyse(contours, null, span);
  const map = (s: Stem, axis: 'x' | 'y'): FoundStem => ({ axis, a: s.a.at, b: s.b.at, lo: Math.max(s.a.lo, s.b.lo), hi: Math.min(s.a.hi, s.b.hi), aKeys: s.a.keys, bKeys: s.b.keys });
  return [...r.vStems.map((s) => map(s, 'x')), ...r.hStems.map((s) => map(s, 'y'))];
}
