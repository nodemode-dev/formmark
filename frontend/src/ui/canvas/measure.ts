import { boundsOf, type Contour, isClosed, isOn, type Pt } from './geometry';

export interface XY { x: number; y: number }
export interface Measure { dist: number; angle: number; dx: number; dy: number }
export interface Run { a: number; b: number }
export interface Stem { width: number; axis: 'x' | 'y'; from: XY; to: XY }
export interface Sidebearings { left: number; right: number }

const CURVE_STEPS = 16;
const EDGE_TOL = 1.5;
const RAY_NUDGE = 0.5;

export function measure(a: XY, b: XY): Measure {
  const dx = b.x - a.x, dy = b.y - a.y;
  return { dist: Math.hypot(dx, dy), angle: (Math.atan2(dy, dx) * 180) / Math.PI, dx, dy };
}

export function fmtUnits(v: number): string {
  const r = Math.round(v * 10) / 10;
  if (r === 0) return '0';
  return Number.isInteger(r) ? String(r) : r.toFixed(1);
}

export function fmtDelta(v: number): string {
  const s = fmtUnits(v);
  return s === '0' || s.startsWith('-') ? s : `+${s}`;
}

export function fmtAngle(deg: number): string { return `${(Math.round(deg * 10) / 10).toFixed(1)}°`; }

const flatCache = new WeakMap<Contour[], XY[][]>();

export function flatten(cs: Contour[]): XY[][] {
  const hit = flatCache.get(cs);
  if (hit) return hit;
  const out: XY[][] = [];
  for (const c of cs) {
    if (!isClosed(c) || c.length < 2) continue;
    const start = c.findIndex(isOn);
    if (start < 0) continue;
    const n = c.length;
    const poly: XY[] = [{ x: c[start].x, y: c[start].y }];
    let from: Pt = c[start];
    let offs: Pt[] = [];
    for (let k = 1; k <= n; k++) {
      const p = c[(start + k) % n];
      if (!isOn(p)) { offs.push(p); continue; }
      if (offs.length === 2 && p.type === 'curve') {
        for (let s = 1; s <= CURVE_STEPS; s++) {
          const t = s / CURVE_STEPS, u = 1 - t;
          poly.push({ x: u * u * u * from.x + 3 * u * u * t * offs[0].x + 3 * u * t * t * offs[1].x + t * t * t * p.x, y: u * u * u * from.y + 3 * u * u * t * offs[0].y + 3 * u * t * t * offs[1].y + t * t * t * p.y });
        }
      } else if (offs.length) {
        let s0: XY = from;
        offs.forEach((o, j) => {
          const e: XY = j === offs.length - 1 ? p : { x: (o.x + offs[j + 1].x) / 2, y: (o.y + offs[j + 1].y) / 2 };
          for (let s = 1; s <= CURVE_STEPS / 2; s++) {
            const t = s / (CURVE_STEPS / 2), u = 1 - t;
            poly.push({ x: u * u * s0.x + 2 * u * t * o.x + t * t * e.x, y: u * u * s0.y + 2 * u * t * o.y + t * t * e.y });
          }
          s0 = e;
        });
      } else poly.push({ x: p.x, y: p.y });
      from = p;
      offs = [];
    }
    out.push(poly);
  }
  flatCache.set(cs, out);
  return out;
}

export function insideRuns(cs: Contour[], axis: 'x' | 'y', at: number): Run[] {
  const hits: Array<{ v: number; w: number }> = [];
  for (const poly of flatten(cs)) {
    for (let i = 0; i < poly.length; i++) {
      const p = poly[i], q = poly[(i + 1) % poly.length];
      const pa = axis === 'x' ? p.y : p.x, qa = axis === 'x' ? q.y : q.x;
      const pb = axis === 'x' ? p.x : p.y, qb = axis === 'x' ? q.x : q.y;
      if (pa === qa || (at < Math.min(pa, qa)) || at >= Math.max(pa, qa)) continue;
      hits.push({ v: pb + ((at - pa) * (qb - pb)) / (qa - pa), w: qa > pa ? 1 : -1 });
    }
  }
  hits.sort((m, n) => m.v - n.v);
  const runs: Run[] = [];
  let wind = 0, open = 0;
  for (const h of hits) {
    const was = wind;
    wind += h.w;
    if (was === 0 && wind !== 0) open = h.v;
    else if (was !== 0 && wind === 0 && h.v > open) runs.push({ a: open, b: h.v });
  }
  return runs;
}

export function isInside(cs: Contour[], x: number, y: number): boolean {
  return insideRuns(cs, 'x', y).some((r) => x > r.a && x < r.b);
}

export function runThrough(cs: Contour[], axis: 'x' | 'y', x: number, y: number, tol = EDGE_TOL): Stem | null {
  const along = axis === 'x' ? x : y, at = axis === 'x' ? y : x;
  for (const nudge of [0, RAY_NUDGE, -RAY_NUDGE]) {
    for (const r of insideRuns(cs, axis, at + nudge)) {
      const near = Math.abs(r.a - along) <= tol ? r.b : Math.abs(r.b - along) <= tol ? r.a : null;
      if (near === null || r.b - r.a < RAY_NUDGE) continue;
      return { width: r.b - r.a, axis, from: { x, y }, to: axis === 'x' ? { x: near, y } : { x, y: near } };
    }
  }
  return null;
}

export interface Thickness { stem: Stem | null; bar: Stem | null }

export function thicknessAt(cs: Contour[], r: { c: number; i: number }): Thickness {
  const out: Thickness = { stem: null, bar: null };
  const c = cs[r.c], p = c?.[r.i];
  if (!p || !isOn(p) || !isClosed(c)) return out;
  const n = c.length;
  for (const step of [-1, 1]) {
    let q: Pt | null = null;
    for (let k = 1; k < n; k++) { const t = c[(r.i + step * k + n * k) % n]; if (t.x !== p.x || t.y !== p.y) { q = t; break; } }
    if (!q) continue;
    const dx = q.x - p.x, dy = q.y - p.y;
    const straight = isOn(q);
    const len = straight ? Math.hypot(dx, dy) : Infinity;
    const sx = straight ? p.x + dx / 2 : p.x, sy = straight ? p.y + dy / 2 : p.y;
    const vertical = Math.abs(dy) > Math.abs(dx);
    const s = runThrough(cs, vertical ? 'x' : 'y', sx, sy);
    if (!s || s.width >= len) continue;
    if (vertical) { if (!out.stem || s.width < out.stem.width) out.stem = s; }
    else if (!out.bar || s.width < out.bar.width) out.bar = s;
  }
  return out;
}

export function stemsAcross(cs: Contour[], y: number): number[] {
  return insideRuns(cs, 'x', y).map((r) => r.b - r.a);
}

export function sidebearingsOf(cs: Contour[], advance: number): Sidebearings | null {
  const b = boundsOf(flatten(cs).flat());
  return b ? { left: b.x0, right: advance - b.x1 } : null;
}

export function sampleHeight(cs: Contour[], xHeight: number, capHeight: number): number {
  const b = boundsOf(flatten(cs).flat());
  const tall = b && capHeight > xHeight && b.y1 > (xHeight + capHeight) / 2;
  return Math.round((tall ? capHeight : xHeight) / 2);
}

export function sameShape(a: Contour[], b: Contour[]): boolean {
  return a.length === b.length && a.every((c, i) => c.length === b[i].length);
}

export function controlGlyphs(name: string, unicodes: string[], have: (n: string) => boolean): string[] {
  const ch = unicodes.length ? String.fromCodePoint(parseInt(unicodes[0], 16)) : '';
  const upper = ch !== '' && ch !== ch.toLowerCase();
  const digit = /\p{Nd}/u.test(ch);
  const pick = digit ? ['zero', 'one'] : upper ? ['H', 'O'] : ['n', 'o'];
  return pick.filter((n) => n !== name && have(n));
}
