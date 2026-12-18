import { commands } from '../commands';
import { store, stored } from '../dom';
import { notice } from '../notice';
import { attrs, type Editor, svg } from './editor';
import { type Box, type Contour, isClosed, isOn, key, nextIndex } from './geometry';

type XY = { x: number; y: number };
type Kind = 'stem' | 'angle' | 'gap' | 'align';
interface Mark { guides: Array<[XY, XY]>; refs: Array<[XY, XY]>; bars: Array<[XY, XY]>; label: string; at: XY }
interface Rule { nx: number; ny: number; c: number; kind: Kind; ok?(d: XY): boolean; mark(d: XY): Mark }
interface Line { a: XY; b: XY; ma: boolean; mb: boolean; ang: number; len: number; vert: boolean }
interface Width { w: number; bar: [XY, XY] }
interface Group { box: Box; others: Box[]; gx: Width[]; gy: Width[] }
export interface Matched { dx: number; dy: number; changedX: boolean; changedY: boolean }

const KEY = 'formmark.matchSnap';
export const MATCH_PX = 5;
const PARALLEL = 2;
const PARTNER = 15;
const EXTEND_PX = 40;
const TICK = 4;
const SAMPLES = 12;

const TEXT = {
  title: 'Match Measurements',
  summary: 'Turn on or off the guides that, while you drag a point, a handle or a contour, offer a stem width, an angle, a gap or an alignment already found elsewhere in the glyph.',
  on: 'Match measurements are on: a drag offers stem widths, angles, gaps and alignments found elsewhere in the glyph. Hold Ctrl or Cmd to place freely.',
  off: 'Match measurements are off: drags snap to the grid, guides, metrics and points only.',
  x0: 'align left edges', x1: 'align right edges', xc: 'align centres',
  y0: 'align bottoms', y1: 'align tops', yc: 'align middles',
  equal: '= {v} both sides',
} as const;

let on = stored(KEY) !== 'off';
export const matchOn = (): boolean => on;

commands.add({
  id: 'view.match_measurements',
  title: TEXT.title,
  summary: TEXT.summary,
  icon: 'distributeH',
  group: 'View',
  run: () => {
    on = !on;
    store(KEY, on ? 'on' : 'off');
    notice(on ? TEXT.on : TEXT.off, 'info');
  },
});

const num = (v: number): string => String(Math.round(v * 10) / 10);
const deg = (v: number): string => `${(Math.round(v * 10) / 10).toFixed(1)}°`;
const mod180 = (a: number): number => ((a % 180) + 180) % 180;
const angDiff = (a: number, b: number): number => { const d = Math.abs(mod180(a) - mod180(b)); return Math.min(d, 180 - d); };
const add = (p: XY, d: XY): XY => ({ x: p.x + d.x, y: p.y + d.y });
const shift = (b: Box, d: XY): Box => ({ x0: b.x0 + d.x, y0: b.y0 + d.y, x1: b.x1 + d.x, y1: b.y1 + d.y });

function walk(c: Contour): { poly: XY[]; lines: Array<[number, number]>; handles: Array<[number, number]> } {
  const poly: XY[] = [], lines: Array<[number, number]> = [], handles: Array<[number, number]> = [];
  const first = c.findIndex(isOn);
  if (first < 0) return { poly: c.map((p) => ({ x: p.x, y: p.y })), lines, handles };
  poly.push({ x: c[first].x, y: c[first].y });
  let i = first;
  for (let guard = 0; guard <= c.length; guard++) {
    const offs: number[] = [];
    let j = nextIndex(c, i);
    while (j !== null && j !== i && !isOn(c[j])) { offs.push(j); j = nextIndex(c, j); }
    if (j === null || (j === i && !offs.length)) break;
    const a = c[i], b = c[j];
    if (!offs.length) { lines.push([i, j]); poly.push({ x: b.x, y: b.y }); }
    else {
      handles.push([i, offs[0]], [j, offs[offs.length - 1]]);
      if (offs.length === 2 && b.type === 'curve') {
        const p1 = c[offs[0]], p2 = c[offs[1]];
        for (let k = 1; k <= SAMPLES; k++) {
          const t = k / SAMPLES, u = 1 - t;
          poly.push({ x: u * u * u * a.x + 3 * u * u * t * p1.x + 3 * u * t * t * p2.x + t * t * t * b.x, y: u * u * u * a.y + 3 * u * u * t * p1.y + 3 * u * t * t * p2.y + t * t * t * b.y });
        }
      } else { for (const o of offs) poly.push({ x: c[o].x, y: c[o].y }); poly.push({ x: b.x, y: b.y }); }
    }
    i = j;
    if (i === first) break;
  }
  return { poly, lines, handles };
}

function bounds(pts: XY[]): Box | null {
  if (!pts.length) return null;
  const b = { x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity };
  for (const p of pts) { b.x0 = Math.min(b.x0, p.x); b.y0 = Math.min(b.y0, p.y); b.x1 = Math.max(b.x1, p.x); b.y1 = Math.max(b.y1, p.y); }
  return b;
}

function filled(polys: XY[][], x: number, y: number): boolean {
  let wn = 0;
  for (const p of polys) {
    for (let i = 0; i < p.length; i++) {
      const a = p[i], b = p[(i + 1) % p.length];
      const side = (b.x - a.x) * (y - a.y) - (x - a.x) * (b.y - a.y);
      if (a.y <= y) { if (b.y > y && side > 0) wn++; } else if (b.y <= y && side < 0) wn--;
    }
  }
  return wn !== 0;
}

const across = (l: Line, t: number): number => (l.vert
  ? l.a.x + ((t - l.a.y) * (l.b.x - l.a.x)) / (l.b.y - l.a.y || 1e-9)
  : l.a.y + ((t - l.a.x) * (l.b.y - l.a.y)) / (l.b.x - l.a.x || 1e-9));
const span = (l: Line): [number, number] => (l.vert ? [Math.min(l.a.y, l.b.y), Math.max(l.a.y, l.b.y)] : [Math.min(l.a.x, l.b.x), Math.max(l.a.x, l.b.x)]);
const at = (l: Line, along: number, v: number): XY => (l.vert ? { x: v, y: along } : { x: along, y: v });

function stemBetween(A: Line, B: Line, polys: XY[][], minW: number, maxW: number, minOverlap: number): { w: number; t: number; va: number; vb: number } | null {
  if (A.vert !== B.vert) return null;
  const [a0, a1] = span(A), [b0, b1] = span(B);
  const lo = Math.max(a0, b0), hi = Math.min(a1, b1);
  if (hi - lo < minOverlap) return null;
  const t = (lo + hi) / 2;
  const va = across(A, t), vb = across(B, t);
  const w = Math.abs(vb - va);
  if (w < minW || w > maxW) return null;
  const m = at(A, t, (va + vb) / 2);
  return filled(polys, m.x, m.y) ? { w, t, va, vb } : null;
}

export class Matcher {
  private rules: Rule[] = [];
  private group: Group | null = null;
  private mark: Mark | null = null;
  private node: { g: SVGGElement; ref: SVGPathElement; guide: SVGPathElement; bar: SVGPathElement; label: SVGTextElement } | null = null;

  constructor(private readonly ed: Editor) {}

  begin(base: Contour[], moving: Set<string>): void {
    this.rules = []; this.group = null; this.mark = null;
    if (!on) return;
    const upm = this.ed.upm;
    const minLen = Math.max(8, upm * 0.02), minW = Math.max(2, upm * 0.01), maxW = upm * 0.4;
    const walks = base.map(walk);
    const polys = walks.filter((w, ci) => isClosed(base[ci]) && w.poly.length >= 3).map((w) => w.poly);
    const lines: Line[] = [], handles: Line[] = [];
    const make = (ci: number, i: number, j: number): Line => {
      const a = base[ci][i], b = base[ci][j];
      const dx = b.x - a.x, dy = b.y - a.y;
      return { a: { x: a.x, y: a.y }, b: { x: b.x, y: b.y }, ma: moving.has(key({ c: ci, i })), mb: moving.has(key({ c: ci, i: j })), ang: mod180((Math.atan2(dy, dx) * 180) / Math.PI), len: Math.hypot(dx, dy), vert: Math.abs(dy) >= Math.abs(dx) };
    };
    walks.forEach((w, ci) => { for (const [i, j] of w.lines) lines.push(make(ci, i, j)); for (const [i, j] of w.handles) handles.push(make(ci, i, j)); });
    const still = (l: Line): boolean => !l.ma && !l.mb;

    const angles = new Map<number, Line>();
    for (const l of [...lines, ...handles]) {
      if (!still(l) || l.len < minLen || angDiff(l.ang, 0) < 0.5 || angDiff(l.ang, 90) < 0.5) continue;
      const k = Math.round(l.ang * 10);
      const was = angles.get(k);
      if (!was || was.len < l.len) angles.set(k, l);
    }
    for (const l of [...lines, ...handles]) {
      if (l.ma === l.mb) continue;
      const M = l.ma ? l.a : l.b, F = l.ma ? l.b : l.a;
      for (const ref of angles.values()) {
        const r = (ref.ang * Math.PI) / 180, ux = Math.cos(r), uy = Math.sin(r);
        const nx = -uy, ny = ux;
        this.rules.push({
          nx, ny, c: nx * (F.x - M.x) + ny * (F.y - M.y), kind: 'angle',
          ok: (d) => Math.hypot(M.x + d.x - F.x, M.y + d.y - F.y) >= minLen * 2,
          mark: (d) => {
            const P = add(M, d), len = Math.hypot(P.x - F.x, P.y - F.y) || 1, ext = EXTEND_PX / this.ed.camera.scale;
            const far = { x: P.x + ((P.x - F.x) / len) * ext, y: P.y + ((P.y - F.y) / len) * ext };
            return { guides: [[F, far]], refs: [[ref.a, ref.b]], bars: [], label: `= ${deg(ref.ang)}`, at: P };
          },
        });
      }
    }

    const widths: Width[] = [];
    const statics = lines.filter((l) => still(l) && l.len >= minLen);
    for (const A of statics) {
      let best: { B: Line; s: NonNullable<ReturnType<typeof stemBetween>> } | null = null;
      for (const B of statics) {
        if (A === B || angDiff(A.ang, B.ang) > PARALLEL) continue;
        const s = stemBetween(A, B, polys, minW, maxW, minLen / 2);
        if (s && (!best || s.w < best.s.w)) best = { B, s };
      }
      if (!best) continue;
      const w = Math.round(best.s.w * 10) / 10;
      if (widths.some((x) => Math.abs(x.w - w) < 0.5)) continue;
      widths.push({ w, bar: [at(A, best.s.t, best.s.va), at(A, best.s.t, best.s.vb)] });
    }
    for (const E of lines) {
      if (!E.ma && !E.mb) continue;
      let P: Line | null = null, pw = Infinity;
      for (const Q of statics) {
        if (angDiff(E.ang, Q.ang) > PARTNER) continue;
        const s = stemBetween(E, Q, polys, minW, maxW, minLen / 2);
        if (s && s.w < pw) { P = Q; pw = s.w; }
      }
      if (!P) continue;
      const part = P;
      const M = E.ma && E.mb ? { x: (E.a.x + E.b.x) / 2, y: (E.a.y + E.b.y) / 2 } : E.ma ? E.a : E.b;
      const t0 = part.vert ? M.y : M.x;
      const side = Math.sign((part.vert ? M.x : M.y) - across(part, t0)) || 1;
      const ux = (part.b.x - part.a.x) / part.len, uy = (part.b.y - part.a.y) / part.len;
      const nx = -uy, ny = ux;
      for (const ref of widths) {
        const o = side * ref.w;
        const ox = part.vert ? part.a.x + o : part.a.x, oy = part.vert ? part.a.y : part.a.y + o;
        this.rules.push({
          nx, ny, c: nx * (ox - M.x) + ny * (oy - M.y), kind: 'stem',
          mark: (d) => {
            const Pm = add(M, d);
            const t = part.vert ? Pm.y : Pm.x;
            const from = at(part, t, across(part, t));
            const sx = part.vert ? o : 0, sy = part.vert ? 0 : o;
            const [s0, s1] = span(part);
            const lo = Math.min(s0, t), hi = Math.max(s1, t);
            const g0 = at(part, lo, across(part, lo)), g1 = at(part, hi, across(part, hi));
            return { guides: [[{ x: g0.x + sx, y: g0.y + sy }, { x: g1.x + sx, y: g1.y + sy }]], refs: [ref.bar], bars: [[from, Pm]], label: `= ${num(ref.w)}`, at: { x: (from.x + Pm.x) / 2, y: (from.y + Pm.y) / 2 } };
          },
        });
      }
    }

    const whole: number[] = [];
    let all = true;
    base.forEach((c, ci) => {
      const n = c.reduce((s, _, i) => s + (moving.has(key({ c: ci, i })) ? 1 : 0), 0);
      if (n === c.length && n > 0) whole.push(ci); else if (n > 0) all = false;
    });
    if (all && whole.length) {
      const box = bounds(whole.flatMap((ci) => walks[ci].poly));
      const others = walks.map((w, ci) => (whole.includes(ci) ? null : bounds(w.poly))).filter((b): b is Box => !!b);
      if (box) {
        const gaps = (vertical: boolean): Width[] => {
          const out: Width[] = [];
          for (const A of others) {
            let best: Box | null = null;
            for (const B of others) {
              if (A === B) continue;
              const overlap = vertical ? Math.min(A.x1, B.x1) - Math.max(A.x0, B.x0) : Math.min(A.y1, B.y1) - Math.max(A.y0, B.y0);
              const g = vertical ? B.y0 - A.y1 : B.x0 - A.x1;
              if (overlap <= 0 || g <= 0) continue;
              if (!best || g < (vertical ? best.y0 - A.y1 : best.x0 - A.x1)) best = B;
            }
            if (!best) continue;
            const g = Math.round((vertical ? best.y0 - A.y1 : best.x0 - A.x1) * 10) / 10;
            if (out.some((x) => Math.abs(x.w - g) < 0.5)) continue;
            const m = vertical ? (Math.max(A.x0, best.x0) + Math.min(A.x1, best.x1)) / 2 : (Math.max(A.y0, best.y0) + Math.min(A.y1, best.y1)) / 2;
            out.push({ w: g, bar: vertical ? [{ x: m, y: A.y1 }, { x: m, y: best.y0 }] : [{ x: A.x1, y: m }, { x: best.x0, y: m }] });
          }
          return out;
        };
        this.group = { box, others, gx: gaps(false), gy: gaps(true) };
      }
    }
  }

  private groupRules(d0: XY): Rule[] {
    const g = this.group;
    if (!g) return [];
    const out: Rule[] = [];
    const B = g.box;
    const keys: Array<['x' | 'y', 0 | 1 | 2]> = [['x', 0], ['x', 1], ['x', 2], ['y', 0], ['y', 1], ['y', 2]];
    const val = (b: Box, ax: 'x' | 'y', k: 0 | 1 | 2): number => (ax === 'x' ? [b.x0, b.x1, (b.x0 + b.x1) / 2][k] : [b.y0, b.y1, (b.y0 + b.y1) / 2][k]);
    const word = (ax: 'x' | 'y', k: 0 | 1 | 2): string => TEXT[`${ax}${(['0', '1', 'c'] as const)[k]}`];
    for (const S of g.others) for (const [ax, k] of keys) {
      const v = val(S, ax, k), c = v - val(B, ax, k);
      out.push({
        nx: ax === 'x' ? 1 : 0, ny: ax === 'y' ? 1 : 0, c, kind: 'align',
        mark: (d) => {
          const M = shift(B, d);
          const from: XY = ax === 'x' ? { x: v, y: Math.min(S.y0, M.y0) } : { x: Math.min(S.x0, M.x0), y: v };
          const to: XY = ax === 'x' ? { x: v, y: Math.max(S.y1, M.y1) } : { x: Math.max(S.x1, M.x1), y: v };
          return { guides: [[from, to]], refs: [], bars: [], label: word(ax, k), at: ax === 'x' ? { x: v, y: M.y1 } : { x: M.x1, y: v } };
        },
      });
    }
    const moved = shift(B, d0);
    for (const ax of ['x', 'y'] as const) {
      const refs = ax === 'x' ? g.gx : g.gy;
      const lo = (b: Box): number => (ax === 'x' ? b.x0 : b.y0), hi = (b: Box): number => (ax === 'x' ? b.x1 : b.y1);
      const olap = (b: Box): number => (ax === 'x' ? Math.min(b.y1, moved.y1) - Math.max(b.y0, moved.y0) : Math.min(b.x1, moved.x1) - Math.max(b.x0, moved.x0));
      const mid = (b: Box, M: Box): number => (ax === 'x' ? (Math.max(b.y0, M.y0) + Math.min(b.y1, M.y1)) / 2 : (Math.max(b.x0, M.x0) + Math.min(b.x1, M.x1)) / 2);
      const pt = (v: number, m: number): XY => (ax === 'x' ? { x: v, y: m } : { x: m, y: v });
      let L: Box | null = null, R: Box | null = null;
      for (const S of g.others) {
        if (olap(S) <= 0) continue;
        if (hi(S) <= lo(moved) + 1 && (!L || hi(S) > hi(L))) L = S;
        if (lo(S) >= hi(moved) - 1 && (!R || lo(S) < lo(R))) R = S;
      }
      const rule = (c: number, label: string, bars: (M: Box) => Array<[XY, XY]>, ref: [XY, XY] | null): Rule => ({
        nx: ax === 'x' ? 1 : 0, ny: ax === 'y' ? 1 : 0, c, kind: 'gap',
        mark: (d) => { const M = shift(B, d); const bs = bars(M); const b0 = bs[0]; return { guides: [], refs: ref ? [ref] : [], bars: bs, label, at: { x: (b0[0].x + b0[1].x) / 2, y: (b0[0].y + b0[1].y) / 2 } }; },
      });
      for (const r of refs) {
        if (L) { const S = L; out.push(rule(hi(S) + r.w - lo(B), `= ${num(r.w)}`, (M) => [[pt(hi(S), mid(S, M)), pt(lo(M), mid(S, M))]], r.bar)); }
        if (R) { const S = R; out.push(rule(lo(S) - r.w - hi(B), `= ${num(r.w)}`, (M) => [[pt(hi(M), mid(S, M)), pt(lo(S), mid(S, M))]], r.bar)); }
      }
      if (L && R) {
        const l = L, rr = R;
        const c = (hi(l) + lo(rr) - lo(B) - hi(B)) / 2;
        const gap = lo(B) + c - hi(l);
        if (gap > 0) out.push(rule(c, TEXT.equal.replace('{v}', num(gap)), (M) => [[pt(hi(l), mid(l, M)), pt(lo(M), mid(l, M))], [pt(hi(M), mid(rr, M)), pt(lo(rr), mid(rr, M))]], null));
      }
    }
    return out;
  }

  resolve(raw: XY, snapped: XY, lockX: boolean, lockY: boolean, live: boolean): Matched {
    const keep: Matched = { dx: snapped.x, dy: snapped.y, changedX: false, changedY: false };
    this.mark = null;
    if (!on || !live || (lockX && lockY)) return keep;
    const rules = [...this.rules, ...this.groupRules(raw)];
    if (!rules.length) return keep;
    const scale = this.ed.camera.scale, reach = MATCH_PX / scale;
    const solve = (r: Rule): { d: XY; dist: number; byY: boolean } | null => {
      const byY = lockX || (!lockY && Math.abs(r.ny) > Math.abs(r.nx));
      let d: XY, dist: number;
      if (byY) { if (Math.abs(r.ny) < 0.2) return null; d = { x: snapped.x, y: (r.c - r.nx * snapped.x) / r.ny }; dist = Math.abs(d.y - raw.y); }
      else { if (Math.abs(r.nx) < 0.2) return null; d = { x: (r.c - r.ny * snapped.y) / r.nx, y: snapped.y }; dist = Math.abs(d.x - raw.x); }
      if (dist > reach || (r.ok && !r.ok(d))) return null;
      return { d, dist, byY };
    };
    let first: { r: Rule; d: XY; dist: number; byY: boolean } | null = null;
    for (const r of rules) { const s = solve(r); if (s && (!first || s.dist < first.dist)) first = { r, ...s }; }
    if (!first) return keep;
    let d = first.d, both = false;
    const picked = [first.r];
    if (!lockX && !lockY) {
      let second: { r: Rule; d: XY; dist: number } | null = null;
      for (const r of rules) {
        const det = first.r.nx * r.ny - first.r.ny * r.nx;
        if (r === first.r || Math.abs(det) < 0.3) continue;
        const x = (first.r.c * r.ny - first.r.ny * r.c) / det, y = (first.r.nx * r.c - first.r.c * r.nx) / det;
        const dist = Math.hypot(x - raw.x, y - raw.y);
        if (dist > reach * 1.5 || (r.ok && !r.ok({ x, y })) || (first.r.ok && !first.r.ok({ x, y }))) continue;
        if (!second || dist < second.dist) second = { r, d: { x, y }, dist };
      }
      if (second) { d = second.d; both = true; picked.push(second.r); }
    }
    const rx = Math.round(d.x * 100) / 100, ry = Math.round(d.y * 100) / 100;
    const out: Matched = { dx: both || !first.byY ? rx : snapped.x, dy: both || first.byY ? ry : snapped.y, changedX: false, changedY: false };
    out.changedX = out.dx !== snapped.x;
    out.changedY = out.dy !== snapped.y;
    const fin = { x: out.dx, y: out.dy };
    const shown = picked.map((r) => r.mark(fin));
    this.mark = {
      guides: shown.flatMap((m) => m.guides), refs: shown.flatMap((m) => m.refs), bars: shown.flatMap((m) => m.bars),
      label: shown.map((m) => m.label).join('  ·  '), at: shown[0].at,
    };
    return out;
  }

  end(): void { this.rules = []; this.group = null; this.mark = null; if (this.node) attrs(this.node.g, { visibility: 'hidden' }); }

  paint(layer: SVGGElement): void {
    let n = this.node;
    if (!n) {
      const g = svg('g', { class: 'ui-match', visibility: 'hidden', 'aria-hidden': 'true' });
      n = { g, ref: svg('path', { class: 'ui-match-ref', d: 'M0 0' }), guide: svg('path', { class: 'ui-match-guide', d: 'M0 0' }), bar: svg('path', { class: 'ui-match-bar', d: 'M0 0' }), label: svg('text', { class: 'ui-match-label', x: 0, y: 0 }) };
      n.label.textContent = ' ';
      g.append(n.ref, n.guide, n.bar, n.label);
      this.node = n;
    }
    if (n.g.parentNode !== layer) layer.appendChild(n.g);
    const m = this.mark;
    if (!m) { attrs(n.g, { visibility: 'hidden' }); return; }
    const cam = this.ed.camera;
    const seg = (s: [XY, XY], ticks: boolean): string => {
      const a = cam.toScreen(s[0].x, s[0].y), b = cam.toScreen(s[1].x, s[1].y);
      let d = `M${a.x} ${a.y}L${b.x} ${b.y}`;
      const len = Math.hypot(b.x - a.x, b.y - a.y);
      if (ticks && len > 0.5) {
        const px = (-(b.y - a.y) / len) * TICK, py = ((b.x - a.x) / len) * TICK;
        d += `M${a.x - px} ${a.y - py}L${a.x + px} ${a.y + py}M${b.x - px} ${b.y - py}L${b.x + px} ${b.y + py}`;
      }
      return d;
    };
    attrs(n.ref, { d: m.refs.map((s) => seg(s, true)).join('') || 'M0 0' });
    attrs(n.guide, { d: m.guides.map((s) => seg(s, false)).join('') || 'M0 0' });
    attrs(n.bar, { d: m.bars.map((s) => seg(s, true)).join('') || 'M0 0' });
    const p = cam.toScreen(m.at.x, m.at.y);
    if (n.label.textContent !== m.label) n.label.textContent = m.label;
    attrs(n.label, { x: Math.round(p.x + 8), y: Math.round(p.y + 18) });
    attrs(n.g, { visibility: 'visible' });
  }
}
