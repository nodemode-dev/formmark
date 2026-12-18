import { api } from '../../io/api';
import { projectStore } from '../project-store';
import { attrs, type Component, type Editor } from './editor';
import { apply, type Contour, type Mat } from './geometry';
import { onSnapSettings, snapSettings } from './snap-settings';
import { standardStems } from './stem-store';
import { contoursFromPath, type SnapCandidate, snapCandidates, type SnapKind, snapMetrics, type SnapWorld } from './snap-suggest';

export const FORCE_KEYS: readonly SnapKind[] = ['grid', 'node', 'handle', 'extreme', 'stem', 'metric', 'guide', 'master', 'neighbour'];
const FORCE_NAMES: Record<SnapKind, string> = { grid: 'grid point', node: 'node', handle: 'handle', extreme: 'extreme', stem: 'stem', metric: 'metric line', guide: 'guide', master: 'point of another master', neighbour: 'neighbour alignment' };

export const SUGGEST_PX = 8;
const STRONG: ReadonlySet<SnapKind> = new Set(['node', 'handle', 'metric', 'guide']);
const HINT_TICK = 14;
const RING = 6;
const MAX_MASTERS = 8;
const MAX_NEIGHBOURS = 4;

interface Fetched { name: string; contours: Contour[]; full: Contour[]; width: number; bounds: number[] | null }
interface Cache { key: string; masters: Contour[][]; masterNames: string[]; neighbours: Fetched[]; bases: Map<string, Fetched> }

const related = (name: string): string[] => {
  const c = name.charAt(0);
  if (/[a-z]/.test(c)) return ['n', 'o', 'h', 'l', 'H', 'O'];
  if (/[A-Z]/.test(c)) return ['H', 'O', 'I', 'E', 'n', 'o'];
  if (/^(zero|one|two|three|four|five|six|seven|eight|nine)/.test(name)) return ['zero', 'one', 'H', 'O'];
  return ['n', 'o', 'H', 'O'];
};

async function fetchGlyph(name: string, master: string): Promise<Fetched | null> {
  try {
    const r = await api.run('glyph.get', master ? { name, master } : { name }) as { result?: { contours?: Contour[]; svgPath?: string; components?: unknown[]; width?: number; bounds?: number[] | null } };
    const g = r.result;
    if (!g) return null;
    const contours = g.contours ?? [];
    const full = g.components?.length && g.svgPath ? contoursFromPath(g.svgPath) : contours;
    return { name, contours, full, width: Number(g.width ?? 0), bounds: g.bounds ?? null };
  } catch { return null; }
}

export function componentMatrix(c: Component): Mat {
  const t = c.transform;
  return [t[0] ?? 1, t[1] ?? 0, t[2] ?? 0, t[3] ?? 1, t[4] ?? 0, t[5] ?? 0];
}

export function placed(contours: Contour[], m: Mat): Contour[] {
  return contours.map((c) => c.map((p) => ({ ...p, ...apply(m, p.x, p.y) })));
}

export class SnapDrag {
  private cache: Cache = { key: '', masters: [], masterNames: [], neighbours: [], bases: new Map() };
  private loading = '';
  private stale = true;
  private world: SnapWorld | null = null;
  private list: SnapCandidate[] = [];
  private chosen: SnapCandidate | null = null;
  private pinned: string | null = null;
  private force: SnapKind | null = null;
  private at: { x: number; y: number } | null = null;
  private readonly host: SVGGElement;
  private readonly hints: SVGPathElement;
  private readonly line: SVGPathElement;
  private readonly ring: SVGPathElement;
  private readonly label: SVGTextElement;

  constructor(private readonly ed: Editor) {
    this.host = ed.canvas.querySelector<SVGGElement>('[data-layer="snap"]')!;
    this.hints = this.host.querySelector<SVGPathElement>('.ui-snap-hints')!;
    this.line = this.host.querySelector<SVGPathElement>('.ui-snap-guide')!;
    this.ring = this.host.querySelector<SVGPathElement>('.ui-snap-ring')!;
    this.label = this.host.querySelector<SVGTextElement>('.ui-snap-label')!;
    ed.onRender((what) => { if (what.has('glyph')) this.ensure(); if (what.has('view') && this.world) this.paint(); });
    projectStore.onChange(({ kind, names }) => {
      if (kind === 'all') { this.stale = true; return; }
      if (kind !== 'glyphs') return;
      const c = this.cache;
      if ([...names].some((n) => c.bases.has(n) || c.neighbours.some((x) => x.name === n) || (c.masters.length > 0 && n === ed.glyph?.name))) this.stale = true;
    });
    onSnapSettings(() => this.ensure());
  }

  get on(): boolean { return snapSettings().suggest; }
  get active(): boolean { return this.world !== null; }

  bases(): Map<string, Fetched> { return this.cache.bases; }

  private ensure(): void {
    const g = this.ed.glyph;
    if (!g) return;
    const on = this.on;
    const k = `${g.name}|${g.master}|${g.components.map((c) => c.base).join(',')}|${on}`;
    if ((k === this.cache.key && !this.stale) || k === this.loading) return;
    this.loading = k;
    this.stale = false;
    void this.fill(k, g.name, g.master, [...new Set(g.components.map((c) => c.base))], on);
  }

  private async fill(k: string, name: string, master: string, bases: string[], on: boolean): Promise<void> {
    const others = on ? (projectStore.doc.masters ?? []).map((m) => m.name).filter((m) => m && m !== master).slice(0, MAX_MASTERS) : [];
    const have = new Set((projectStore.doc.glyphs ?? []).map((x) => x.name));
    const near = on ? related(name).filter((n) => n !== name && have.has(n)).slice(0, MAX_NEIGHBOURS) : [];
    const [ms, ns, bs] = await Promise.all([
      Promise.all(others.map((m) => fetchGlyph(name, m))),
      Promise.all(near.map((n) => fetchGlyph(n, master))),
      Promise.all(bases.map((b) => fetchGlyph(b, master))),
    ]);
    if (this.loading !== k) return;
    this.loading = '';
    const got = others.map((m, i) => [m, ms[i]] as const).filter((x): x is readonly [string, Fetched] => !!x[1]);
    this.cache = {
      key: k, masters: got.map((x) => x[1].contours), masterNames: got.map((x) => x[0]),
      neighbours: ns.filter((x): x is Fetched => !!x), bases: new Map(bs.filter((x): x is Fetched => !!x).map((x) => [x.name, x])),
    };
  }

  componentContours(skip = -1): Contour[] {
    const g = this.ed.glyph;
    if (!g) return [];
    return g.components.flatMap((c, i) => {
      const b = this.cache.bases.get(c.base);
      return i === skip || !b ? [] : placed(b.full, componentMatrix(c));
    });
  }

  begin(contours: Contour[], exclude: Set<string>, anchor?: string): void {
    this.ensure();
    const ed = this.ed, g = ed.glyph, doc = projectStore.doc;
    const guides: { x?: number; y?: number; name?: string }[] = [];
    for (const gl of g?.guidelines ?? []) { if (gl.angle % 180 === 0) guides.push({ y: gl.y, name: gl.name || undefined }); else if (gl.angle % 180 === 90) guides.push({ x: gl.x, name: gl.name || undefined }); }
    this.world = {
      grid: ed.showGrid ? ed.gridStep : 0,
      contours,
      exclude,
      guides,
      metrics: snapMetrics({ upm: ed.upm, ascender: ed.ascender, descender: ed.descender, xHeight: doc.xHeight, capHeight: doc.capHeight }),
      sidebearings: { left: 0, right: g?.width ?? 0 },
      otherMasters: this.cache.masters,
      neighbours: this.cache.neighbours.map((n) => ({ name: n.name, contours: n.full, advance: n.width })),
      masterNames: this.cache.masterNames,
      name: g?.name,
      upm: ed.upm,
      standard: standardStems(),
      ...(anchor ? { anchor } : {}),
    };
    this.list = []; this.chosen = null; this.pinned = null; this.force = null; this.at = null;
  }

  end(): void {
    this.world = null;
    this.list = []; this.chosen = null; this.pinned = null; this.force = null; this.at = null;
    attrs(this.host, { visibility: 'hidden' });
  }

  private id(c: SnapCandidate): string { return `${c.kind}|${c.x}|${c.y}|${c.label}`; }

  resolve(x: number, y: number, live: boolean): { x: number; y: number } {
    this.at = { x, y };
    if (!this.world || !live) { this.list = []; this.chosen = null; this.paint(); return { x: Math.round(x), y: Math.round(y) }; }
    const kinds = snapSettings().kinds;
    const enabled = new Set(FORCE_KEYS.filter((k) => kinds[k] !== false));
    this.list = snapCandidates(x, y, this.world, { enabled, radiusUnits: SUGGEST_PX / this.ed.camera.scale, force: this.force });
    const kept = this.pinned ? this.list.find((c) => this.id(c) === this.pinned) : undefined;
    if (!kept) this.pinned = null;
    this.chosen = kept ?? this.list[0] ?? null;
    const std = kept ? undefined : this.list.find((c) => (c.parts ?? [c]).some((p) => p.standard));
    if (std && std !== this.chosen) {
      const ax = (std.parts ?? [std]).find((p) => p.standard)!.x !== null ? 'x' : 'y';
      if (!(this.chosen?.parts ?? (this.chosen ? [this.chosen] : [])).some((p) => STRONG.has(p.kind) && p[ax] !== null)) this.chosen = std;
    }
    this.paint();
    const c = this.chosen;
    return { x: c?.x ?? Math.round(x), y: c?.y ?? Math.round(y) };
  }

  key(e: KeyboardEvent): boolean {
    if (!this.world) return false;
    if (e.key === 'Tab') {
      if (this.list.length > 1) {
        const at = this.chosen ? this.list.indexOf(this.chosen) : -1;
        const next = this.list[(at + (e.shiftKey ? this.list.length - 1 : 1)) % this.list.length];
        this.pinned = this.id(next);
      }
      return true;
    }
    const m = /^(?:Digit|Numpad)([0-9])$/.exec(e.code) ?? /^([0-9])$/.exec(e.key);
    if (m) {
      const n = Number(m[1]);
      const kind = n === 0 ? null : FORCE_KEYS[n - 1] ?? null;
      this.force = kind === this.force ? null : kind;
      this.pinned = null;
      return true;
    }
    return false;
  }

  get forced(): SnapKind | null { return this.force; }

  holds(): { x: boolean; y: boolean } {
    if (this.pinned !== null || this.force !== null) return { x: true, y: true };
    const out = { x: false, y: false };
    for (const part of this.chosen ? this.chosen.parts ?? [this.chosen] : []) {
      if (part.standard) return { x: true, y: true };
      if (!STRONG.has(part.kind)) continue;
      if (part.x !== null) out.x = true;
      if (part.y !== null) out.y = true;
    }
    return out;
  }

  cede(x: boolean, y: boolean): void {
    if ((this.chosen?.parts ?? (this.chosen ? [this.chosen] : [])).some((p) => (x && p.x !== null) || (y && p.y !== null))) attrs(this.host, { visibility: 'hidden' });
  }

  private paint(): void {
    const cam = this.ed.camera;
    const c = this.chosen, at = this.at;
    if (!this.world || !at || (!c && !this.list.length && !this.force)) { attrs(this.host, { visibility: 'hidden' }); return; }
    const land = cam.toScreen(c?.x ?? at.x, c?.y ?? at.y);
    let hint = '';
    for (const h of this.list) {
      if (h === c) continue;
      const s = cam.toScreen(h.x ?? at.x, h.y ?? at.y);
      if (h.x !== null && h.y !== null) hint += `M${s.x - 3} ${s.y - 3}l6 6m0 -6l-6 6`;
      else if (h.x !== null) hint += `M${s.x} ${s.y - HINT_TICK}v${HINT_TICK * 2}`;
      else hint += `M${s.x - HINT_TICK} ${s.y}h${HINT_TICK * 2}`;
    }
    let guide = '';
    for (const part of c ? c.parts ?? [c] : []) {
      if (part.x !== null && part.y === null) guide += `M${land.x} 0V${cam.height}`;
      else if (part.y !== null && part.x === null) guide += `M0 ${land.y}H${cam.width}`;
      if (part.from) { const f = cam.toScreen(part.from.x, part.from.y); if (Math.hypot(f.x - land.x, f.y - land.y) > 1) guide += `M${f.x} ${f.y}L${land.x} ${land.y}`; }
    }
    attrs(this.hints, { d: hint || 'M0 0' });
    attrs(this.line, { d: guide || 'M0 0' });
    attrs(this.ring, { d: c ? `M${land.x - RING} ${land.y}a${RING} ${RING} 0 1 0 ${RING * 2} 0a${RING} ${RING} 0 1 0 ${-RING * 2} 0Z` : 'M0 0' });
    const more = this.list.length > 1 ? ` (${this.list.indexOf(c!) + 1}/${this.list.length})` : '';
    const text = c ? `${c.label}${more}` : `no ${FORCE_NAMES[this.force ?? 'grid']} in reach`;
    const node = this.label.firstChild;
    if (node instanceof Text) { if (node.data !== text) node.data = text; } else this.label.textContent = text;
    attrs(this.label, { x: land.x + RING + 6, y: land.y - RING - 4 });
    attrs(this.host, { visibility: 'visible' });
  }
}
