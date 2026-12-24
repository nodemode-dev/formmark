import { type AxisInfo, axesOf } from '../font/masters';
import { projectStore } from '../project-store';
import type { Place } from './live-model';

const SWEEP_MS = 2600;
const BEYOND = 0.5;

export class Variation {
  at: Place = {};
  from: Place = {};
  to: Place = {};
  beyond = false;
  readonly playing = new Map<string, number>();
  private readonly listeners = new Set<(why: 'move' | 'play' | 'axes') => void>();
  private frame = 0;
  private last = 0;
  private known = '';

  constructor() { projectStore.onChange(({ kind }) => { if (kind === 'all' || kind === 'meta') this.sync(); }); this.sync(); }

  onChange(fn: (why: 'move' | 'play' | 'axes') => void): void { this.listeners.add(fn); }
  private tell(why: 'move' | 'play' | 'axes'): void { this.listeners.forEach((fn) => fn(why)); }

  sync(): void {
    const axes = axesOf();
    const key = axes.map((a) => `${a.name}:${a.minimum}:${a.default}:${a.maximum}`).join('|');
    if (key === this.known) return;
    this.known = key;
    for (const n of [...this.playing.keys()]) if (!axes.some((a) => a.name === n)) this.playing.delete(n);
    const keep = (was: Place, usual: (a: AxisInfo) => number): Place => Object.fromEntries(axes.map((a) => [a.name, was[a.name] !== undefined && was[a.name] >= a.minimum && was[a.name] <= a.maximum ? was[a.name] : usual(a)]));
    this.at = keep(this.at, (a) => a.default);
    this.from = keep({}, (a) => a.minimum);
    this.to = keep({}, (a) => a.maximum);
    if (axes.length > 1) for (const a of axes.slice(1)) { this.from[a.name] = a.default; this.to[a.name] = a.default; }
    this.tell('axes');
  }

  range(a: AxisInfo): [number, number] {
    const more = this.beyond ? (a.maximum - a.minimum) * BEYOND : 0;
    return [a.minimum - more, a.maximum + more];
  }

  set(change: Place, stop = true): void {
    if (stop) for (const n of Object.keys(change)) this.playing.delete(n);
    this.at = { ...this.at, ...change };
    this.tell('move');
    if (stop) this.tell('play');
  }

  setLine(end: 'from' | 'to', change: Place): void { this[end] = { ...this[end], ...change }; this.tell('move'); }

  setBeyond(on: boolean): void {
    this.beyond = on;
    if (!on) for (const a of axesOf()) this.at[a.name] = Math.max(a.minimum, Math.min(a.maximum, this.at[a.name]));
    this.tell('axes');
    this.tell('move');
  }

  play(names: string[], on: boolean): void {
    for (const n of names) {
      const a = axesOf().find((x) => x.name === n);
      if (!a) continue;
      if (!on) { this.playing.delete(n); continue; }
      const [lo, hi] = this.range(a);
      const share = hi > lo ? Math.max(0, Math.min(1, (this.at[n] - lo) / (hi - lo))) : 0;
      this.playing.set(n, Math.acos(1 - 2 * share) / Math.PI);
    }
    this.tell('play');
    if (this.playing.size && !this.frame) { this.last = performance.now(); this.frame = requestAnimationFrame(this.step); }
  }

  stop(): void { if (this.playing.size) this.play([...this.playing.keys()], false); }

  private readonly step = (now: number): void => {
    this.frame = 0;
    if (!this.playing.size) return;
    const by = Math.min(100, now - this.last) / SWEEP_MS;
    this.last = now;
    const change: Place = {};
    let k = 0;
    for (const [n, phase] of this.playing) {
      const a = axesOf().find((x) => x.name === n);
      if (!a) { this.playing.delete(n); continue; }
      const next = (phase + by * (1 - 0.13 * k++)) % 2;
      this.playing.set(n, next);
      const [lo, hi] = this.range(a);
      change[n] = lo + ((hi - lo) * (1 - Math.cos(next * Math.PI))) / 2;
    }
    this.set(change, false);
    this.frame = requestAnimationFrame(this.step);
  };
}
