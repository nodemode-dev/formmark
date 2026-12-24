import { api } from '../../io/api';
import { projectStore } from '../project-store';
import type { Contour, PointType } from './geometry';

export type Place = Record<string, number>;
export interface LiveAxis { name: string; tag: string; minimum: number; default: number; maximum: number; map: number[][]; design: [number, number, number] }
export interface LiveDrawing { name: string; width: number; points: number[][][] }
export interface LiveGlyph {
  live: boolean; why?: string; types: string[][]; drawings: LiveDrawing[]; own: number; order: number[];
  supports: Array<Record<string, [number, number, number]>>; weights: Array<Record<string, number>>; ranges: Record<string, [number, number]>;
}
export interface LiveMaster { name: string; location: Place }
export interface Drawn { contours: Contour[]; width: number }

interface Deltas { points: Float64Array[]; widths: number[] }
const deltas = new WeakMap<LiveGlyph, Deltas>();

function mapped(map: number[][], v: number): number {
  if (!map.length) return v;
  const last = map[map.length - 1];
  if (v <= map[0][0]) return v + map[0][1] - map[0][0];
  if (v >= last[0]) return v + last[1] - last[0];
  const i = map.findIndex(([u]) => u >= v);
  const [u0, d0] = map[i - 1], [u1, d1] = map[i];
  return d0 + ((d1 - d0) * (v - u0)) / ((u1 - u0) || 1);
}

export function normalised(axes: LiveAxis[], at: Place): Place {
  const out: Place = {};
  for (const a of axes) {
    const v = mapped(a.map, at[a.name] ?? a.default), [lo, mid, hi] = a.design;
    if (v === mid || lo === hi) continue;
    out[a.name] = (v < mid && lo !== mid) || (v > mid && hi === mid) ? (v - mid) / (mid - lo) : (v - mid) / (hi - mid);
  }
  return out;
}

function weight(at: Place, support: Record<string, [number, number, number]>, ranges: Record<string, [number, number]>): number {
  let out = 1;
  for (const [axis, [lower, peak, upper]] of Object.entries(support)) {
    if (peak === 0 || lower > peak || peak > upper || (lower < 0 && upper > 0)) continue;
    const v = at[axis] ?? 0;
    if (v === peak) continue;
    const [lo, hi] = ranges[axis] ?? [-1, 1];
    if (v < lo && lower <= lo) {
      if (peak <= lo && peak < upper) { out *= (v - upper) / (peak - upper); continue; }
      if (lo < peak) { out *= (v - lower) / (peak - lower); continue; }
    } else if (hi < v && hi <= upper) {
      if (hi <= peak && lower < peak) { out *= (v - lower) / (peak - lower); continue; }
      if (peak < hi) { out *= (v - upper) / (peak - upper); continue; }
    }
    if (v <= lower || upper <= v) return 0;
    out *= v < peak ? (v - lower) / (peak - lower) : (v - upper) / (peak - upper);
  }
  return out;
}

function deltasOf(g: LiveGlyph): Deltas {
  const have = deltas.get(g);
  if (have) return have;
  const flat = g.drawings.map((d) => Float64Array.from(d.points.flat(2)));
  const points: Float64Array[] = [], widths: number[] = [];
  g.order.forEach((from, i) => {
    const p = Float64Array.from(flat[from]);
    let w = g.drawings[from].width;
    for (const [j, k] of Object.entries(g.weights[i])) {
      const other = points[Number(j)];
      for (let n = 0; n < p.length; n++) p[n] -= other[n] * k;
      w -= widths[Number(j)] * k;
    }
    points.push(p);
    widths.push(w);
  });
  const made = { points, widths };
  deltas.set(g, made);
  return made;
}

export function drawnAt(g: LiveGlyph, at: Place): Drawn {
  const { points, widths } = deltasOf(g);
  const scale = g.supports.map((s) => weight(at, s, g.ranges));
  const sum = new Float64Array(points[0]?.length ?? 0);
  let width = 0;
  scale.forEach((k, i) => {
    if (!k) return;
    const p = points[i];
    for (let n = 0; n < sum.length; n++) sum[n] += p[n] * k;
    width += widths[i] * k;
  });
  let n = 0;
  const contours = g.types.map((c) => c.map((type) => { const p = { x: sum[n], y: sum[n + 1], ...(type ? { type: type as PointType } : {}) }; n += 2; return p; }));
  return { contours, width };
}

export function withOutline(g: LiveGlyph, master: string, contours: Contour[], width: number): LiveGlyph {
  const i = g.drawings.findIndex((d) => d.name === master);
  if (i < 0 || contours.length !== g.own || contours.some((c, k) => c.length !== g.types[k].length || c.some((p, j) => !!p.type !== !!g.types[k][j]))) return g;
  const points = [...contours.map((c) => c.map((p) => [p.x, p.y])), ...g.drawings[i].points.slice(g.own)];
  return { ...g, drawings: g.drawings.map((d, k) => (k === i ? { ...d, points, width } : d)) };
}

export class LiveModel {
  axes: LiveAxis[] = [];
  private readonly glyphs = new Map<string, LiveGlyph>();
  private readonly wanted = new Set<string>();
  private readonly listeners = new Set<() => void>();
  private timer = 0;
  private run = 0;

  constructor() {
    projectStore.onChange(({ kind, names }) => {
      if (kind === 'previews') return;
      const again = kind === 'glyphs' ? [...this.wanted].filter((n) => names.has(n)) : [...this.wanted];
      if (kind !== 'glyphs') this.run++;
      if (again.length) this.fetch(again);
    });
  }

  onChange(fn: () => void): void { this.listeners.add(fn); }

  get(name: string): LiveGlyph | undefined { return this.glyphs.get(name); }

  want(names: string[]): void {
    const fresh = names.filter((n) => !this.wanted.has(n));
    if (this.wanted.size > 200) { this.wanted.clear(); this.glyphs.clear(); }
    names.forEach((n) => this.wanted.add(n));
    if (fresh.length) this.fetch(fresh);
  }

  private readonly queue = new Set<string>();

  private fetch(names: string[]): void {
    names.forEach((n) => this.queue.add(n));
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.ask(), 15);
  }

  private async ask(): Promise<void> {
    const names = [...this.queue].slice(0, 80);
    names.forEach((n) => this.queue.delete(n));
    if (!names.length || !projectStore.doc.open || !(projectStore.doc as { axes?: unknown[] }).axes?.length) return;
    const run = this.run;
    try {
      const r = (await api.run('interp.model', { names: names.join(' ') })) as { result: { axes: LiveAxis[]; glyphs: Record<string, LiveGlyph> } };
      if (run !== this.run) return;
      this.axes = r.result.axes;
      for (const [n, g] of Object.entries(r.result.glyphs)) this.glyphs.set(n, g);
      this.listeners.forEach((fn) => fn());
    } catch {
      names.forEach((n) => this.wanted.delete(n));
    }
    if (this.queue.size) this.fetch([]);
  }
}
