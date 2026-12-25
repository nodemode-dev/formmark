import { api } from '../../io/api';
import { el, q, setText, store, stored } from '../dom';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';
import { Camera } from './camera';
import { allPoints, boundsOf, type Contour, copyContours, isClosed, isOn, key, movePoints, nextIndex, pathD, prevIndex, unkey } from './geometry';
import type { SnapSources } from './snap';

export type ViewMode = 'outline' | 'fill' | 'preview';
export type NodeSize = 'small' | 'medium' | 'large';
export type Layer = 'grid' | 'metrics' | 'context' | 'glyph' | 'overlay' | 'guides' | 'bg' | 'rulers' | 'view';
export interface Guide { x: number; y: number; angle: number; name: string; magnet?: boolean }
export interface Anchor { name: string; x: number; y: number }
export interface Component { base: string; transform: number[]; location?: Record<string, number>; parts?: Record<string, number> }
export interface LiveStroke { width?: number; cap?: string; join?: string }
export interface ColourLayer { glyph: string; palette: number; colour: string; svgPath: string; paint?: unknown }
export interface GlyphAxis { name: string; minimum: number; default: number; maximum: number }
export interface LocalMaster { name: string; location: Record<string, number>; width: number; contours: Contour[]; componentsPath?: string; skinPath?: string }
export interface SkinRef { contour: number; skin: string }
export interface GlyphState { name: string; master: string; width: number; contours: Contour[]; guidelines: Guide[]; componentsPath: string; unicodes: string[]; anchors: Anchor[]; components: Component[]; stroke: LiveStroke | null; layers: ColourLayer[]; ligature?: string; metricsKeys?: Record<string, string>; skins: SkinRef[]; skinPath: string; axes: GlyphAxis[]; localMasters: LocalMaster[]; layer: string; image?: GlyphImage | null; booleans: LiveBooleans }
export interface Pointer { x: number; y: number; sx: number; sy: number; shift: boolean; alt: boolean; mod: boolean; button: number; clicks: number; pen?: boolean; pressure?: number; samples?: Array<{ x: number; y: number; pressure?: number }> }
export interface GlyphImage { fileName: string; transformation: number[]; width?: number; height?: number; opacity?: number; locked?: boolean }
export interface BoolOp { op: string; operands: string[] }
export interface LiveBooleans { stack: BoolOp[]; path: string; notes: string[]; compatible: boolean; contours: number[]; components: number[] }
export interface Tool {
  id: string;
  rail?: string;
  cursor: string;
  down(p: Pointer): void;
  move(p: Pointer, held: boolean): void;
  up(p: Pointer): void;
  key?(e: KeyboardEvent): boolean;
  cancel?(): void;
  paint?(layer: SVGGElement): void;
}
export interface Grab {
  down(p: Pointer): boolean;
  move(p: Pointer): void;
  up(p: Pointer): void;
  cancel(): void;
  hover?(p: Pointer): string;
}
export interface CommitExtras { sidebearings?: boolean; guidelines?: string }
export interface Background { url: string; opacity: number; locked: boolean; x: number; y: number; scale: number; ratio: number; file?: string }

const NODE_PX: Record<NodeSize, number> = { small: 3, medium: 4.5, large: 6 };
const FINGER_PX = 20;
const VIEW_KEY = 'formmark.canvasView';
const SVG_NS = 'http://www.w3.org/2000/svg';
const STAGE = `<div class="ui-stage"><svg class="ui-ruler ui-ruler-top" aria-hidden="true"></svg><svg class="ui-ruler ui-ruler-left" aria-hidden="true"></svg><span class="ui-ruler-corner"></span>
<svg class="ui-canvas" role="img" aria-label="Glyph canvas" tabindex="0"><g class="ui-layer-font"><g data-layer="bg"></g><g data-layer="grid"></g><g data-layer="metrics"></g><g data-layer="context"></g><path data-layer="components"></path><g data-layer="colour"></g><path data-layer="live-stroke" class="ui-live-stroke" d="M0 0" visibility="hidden"></path><path data-layer="skin" class="ui-skin-path" d="M0 0" visibility="hidden"></path><path data-layer="boolean" class="ui-boolean-path" d="M0 0" visibility="hidden"></path><path data-layer="glyph"></path><path data-layer="skeleton" class="ui-skeleton-path" d="M0 0" visibility="hidden"></path><path data-layer="preview" class="ui-preview-path" d="M0 0" visibility="hidden"></path><g data-layer="guides"></g></g><g data-layer="overlay"><g data-part="anchors"></g><g data-part="anchor-labels"></g><g data-part="handles"></g><g data-part="points"></g><g data-part="labels"></g></g><g data-layer="tool"></g><g data-layer="snap" class="ui-snap" visibility="hidden" aria-hidden="true"><path class="ui-snap-hints" d="M0 0"></path><path class="ui-snap-guide" d="M0 0"></path><path class="ui-snap-ring" d="M0 0"></path><text class="ui-snap-label" x="0" y="0"> </text></g></svg></div>`;

export function svg<K extends keyof SVGElementTagNameMap>(tag: K, attrs: Record<string, string | number> = {}): SVGElementTagNameMap[K] {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  return node;
}

export class Pool<K extends keyof SVGElementTagNameMap> {
  private readonly nodes: SVGElementTagNameMap[K][] = [];
  private used = 0;
  constructor(private readonly host: SVGGElement, private readonly tag: K, private readonly cls = '') {}
  begin(): void { this.used = 0; }
  take(): SVGElementTagNameMap[K] {
    let n = this.nodes[this.used];
    if (!n) { n = svg(this.tag, this.cls ? { class: this.cls } : {}); this.nodes.push(n); this.host.appendChild(n); }
    if (n.style.display) n.style.display = '';
    this.used++;
    return n;
  }
  end(): void { for (let i = this.used; i < this.nodes.length; i++) if (this.nodes[i].style.display !== 'none') this.nodes[i].style.display = 'none'; }
}

function liveBooleans(g: Record<string, unknown>): LiveBooleans {
  const stack = ((g.booleans as BoolOp[] | undefined) ?? []).map((b) => ({ op: String(b.op), operands: (b.operands ?? []).map(String) }));
  const used = (g.booleanOperands as { contours?: number[]; components?: number[] } | undefined) ?? {};
  return {
    stack, path: stack.length ? String(g.svgPath ?? '') : '', notes: ((g.booleanNotes as string[] | undefined) ?? []).map(String),
    compatible: g.booleanCompatible !== false, contours: (used.contours ?? []).map(Number), components: (used.components ?? []).map(Number),
  };
}

export function attrs(node: Element, values: Record<string, string | number>): void {
  for (const [k, v] of Object.entries(values)) { const s = String(v); if (node.getAttribute(k) !== s) node.setAttribute(k, s); }
}

export class Editor {
  readonly section: HTMLElement;
  readonly stage: HTMLElement;
  readonly canvas: SVGSVGElement;
  readonly camera = new Camera();
  readonly fontLayer: SVGGElement;
  readonly layers: Record<'bg' | 'grid' | 'metrics' | 'context' | 'guides' | 'tool', SVGGElement>;
  readonly glyphPath: SVGPathElement;
  readonly componentsPath: SVGPathElement;
  readonly previewPath: SVGPathElement;
  readonly livePath: SVGPathElement;
  readonly skinPath: SVGPathElement;
  readonly skeletonPath: SVGPathElement;
  readonly booleanPath: SVGPathElement;
  readonly rulerTop: SVGSVGElement;
  readonly rulerLeft: SVGSVGElement;
  private readonly handlePool: Pool<'line'>;
  private readonly pointPool: Pool<'path'>;
  private readonly labelPool: Pool<'text'>;
  private readonly anchorPool: Pool<'path'>;
  readonly colourPool: Pool<'path'>;
  private readonly anchorLabels: Pool<'text'>;
  glyph: GlyphState | null = null;
  draft: Contour[] | null = null;
  sel = new Set<string>();
  tools = new Map<string, Tool>();
  tool!: Tool;
  mode: ViewMode = 'fill';
  nodeSize: NodeSize = 'medium';
  showGrid = true;
  snapOn = true;
  background: Background | null = null;
  context = '';
  shapeSides = 6;
  starInner = 0;
  cornerRadius = 0;
  hoverLine: { lineX: number | null; lineY: number | null } = { lineX: null, lineY: null };
  hover = '';
  colourFill: (l: ColourLayer, i: number) => string = (l) => l.colour;
  matchCommit: ((g: GlyphState, before: Contour[], after: Contour[], points: string, more: CommitExtras) => Promise<boolean>) | null = null;
  matchAll: (() => boolean) | null = null;
  readonly grabs: Grab[] = [];
  grab: Grab | null = null;
  moveWith: (cs: Contour[], sel: Set<string>, dx: number, dy: number) => Contour[] = movePoints;
  movesAll = false;
  keepSidebearings: () => boolean = () => false;
  layerName = '';
  componentsOverride: string | null = null;
  private skinDraft: string | null = null;
  private skinAsking = false;
  private skinAgain = false;
  private readonly listeners = new Set<(what: Set<Layer>) => void>();
  private loadToken = 0;
  private frame = 0;
  private pending = new Set<Layer>();
  private fitted = '';

  constructor(host: HTMLElement) {
    this.section = el(`<section class="ui-editor" aria-label="Glyph editor" hidden><div class="ui-editor-bar"></div><div class="ui-editor-body"><div class="ui-rail" role="toolbar" aria-label="Tools" aria-orientation="vertical"></div>${STAGE}<aside class="ui-inspector" aria-label="Inspector"></aside></div></section>`);
    host.appendChild(this.section);
    this.stage = q(this.section, '.ui-stage');
    this.canvas = q<SVGSVGElement>(this.section, '.ui-canvas');
    this.fontLayer = q<SVGGElement>(this.canvas, '.ui-layer-font');
    const layer = (n: string): SVGGElement => q<SVGGElement>(this.canvas, `[data-layer="${n}"]`);
    this.layers = { bg: layer('bg'), grid: layer('grid'), metrics: layer('metrics'), context: layer('context'), guides: layer('guides'), tool: layer('tool') };
    this.glyphPath = q<SVGPathElement>(this.canvas, '[data-layer="glyph"]');
    this.componentsPath = q<SVGPathElement>(this.canvas, '[data-layer="components"]');
    this.previewPath = q<SVGPathElement>(this.canvas, '[data-layer="preview"]');
    this.livePath = q<SVGPathElement>(this.canvas, '[data-layer="live-stroke"]');
    this.skinPath = q<SVGPathElement>(this.canvas, '[data-layer="skin"]');
    this.skeletonPath = q<SVGPathElement>(this.canvas, '[data-layer="skeleton"]');
    this.booleanPath = q<SVGPathElement>(this.canvas, '[data-layer="boolean"]');
    this.colourPool = new Pool(q<SVGGElement>(this.canvas, '[data-layer="colour"]'), 'path', 'ui-colour-layer');
    this.rulerTop = q<SVGSVGElement>(this.section, '.ui-ruler-top');
    this.rulerLeft = q<SVGSVGElement>(this.section, '.ui-ruler-left');
    const overlay = q<SVGGElement>(this.canvas, '[data-layer="overlay"]');
    this.handlePool = new Pool(q<SVGGElement>(overlay, '[data-part="handles"]'), 'line', 'ui-handle');
    this.pointPool = new Pool(q<SVGGElement>(overlay, '[data-part="points"]'), 'path');
    this.labelPool = new Pool(q<SVGGElement>(overlay, '[data-part="labels"]'), 'text', 'ui-metric-label');
    this.anchorPool = new Pool(q<SVGGElement>(overlay, '[data-part="anchors"]'), 'path', 'ui-anchor');
    this.anchorLabels = new Pool(q<SVGGElement>(overlay, '[data-part="anchor-labels"]'), 'text', 'ui-anchor-label');
    new ResizeObserver(() => this.sized()).observe(this.stage);
    try {
      const v = JSON.parse(stored(VIEW_KEY) ?? 'null') as Partial<{ mode: ViewMode; nodeSize: NodeSize; showGrid: boolean; snapOn: boolean }> | null;
      if (v?.mode && ['outline', 'fill', 'preview'].includes(v.mode)) this.mode = v.mode;
      if (v?.nodeSize && v.nodeSize in NODE_PX) this.nodeSize = v.nodeSize;
      if (typeof v?.showGrid === 'boolean') this.showGrid = v.showGrid;
      if (typeof v?.snapOn === 'boolean') this.snapOn = v.snapOn;
    } catch {
      return;
    }
  }

  saveView(): void { store(VIEW_KEY, JSON.stringify({ mode: this.mode, nodeSize: this.nodeSize, showGrid: this.showGrid, snapOn: this.snapOn })); }

  get isOpen(): boolean { return !this.section.hidden; }
  get contours(): Contour[] { return this.draft ?? this.glyph?.contours ?? []; }
  get doc() { return projectStore.doc; }
  get upm(): number { return this.doc.unitsPerEm ?? 1000; }
  get ascender(): number { return this.doc.ascender ?? this.upm; }
  get descender(): number { return this.doc.descender ?? 0; }
  get gridStep(): number { return this.doc.kind === 'icons' && this.doc.grid ? this.upm / this.doc.grid : 0; }
  finger = false;
  get tol(): number { return this.reach(NODE_PX[this.nodeSize] + 3, FINGER_PX) / this.camera.scale; }
  reach(mouse: number, finger: number): number { return this.finger ? Math.max(mouse, finger) : mouse; }

  onRender(fn: (what: Set<Layer>) => void): void { this.listeners.add(fn); }

  liveStroke(): { width: number; cap: string; join: string } | null {
    const s = this.glyph?.stroke;
    const style = this.doc.iconStyle;
    if (!s || !style) return null;
    return { width: (s.width ?? style.stroke.width) * style.cell, cap: s.cap ?? style.stroke.cap, join: s.join ?? style.stroke.join };
  }

  preview(d: string | null): void { attrs(this.previewPath, d ? { d, visibility: 'visible' } : { visibility: 'hidden' }); }

  addTool(t: Tool): void { this.tools.set(t.id, t); if (!this.tool) this.tool = t; }

  useTool(id: string): void {
    const t = this.tools.get(id);
    if (!t || t === this.tool) return;
    this.tool.cancel?.();
    this.tool = t;
    this.canvas.style.cursor = t.cursor;
    this.layers.tool.replaceChildren();
    this.invalidate('overlay', 'view');
  }

  async open(name: string): Promise<void> {
    const main = this.section.parentElement;
    if (this.glyph?.name !== name) { this.sel.clear(); this.draft = null; this.layerName = ''; this.componentsOverride = null; }
    const started = performance.now();
    const showing = this.section.hidden;
    await this.load(name);
    if (showing) {
      if (this.glyph?.name !== name) return;
      if (main && main.dataset.mode !== 'edit') main.dataset.mode = 'edit';
      this.section.hidden = false;
      this.sized();
      this.fitted = name;
      this.fit();
      this.renderNow('glyph', 'overlay', 'metrics', 'guides', 'context', 'view');
    }
    performance.measure('formmark:glyph-open', { start: started, detail: name });
    this.canvas.focus({ preventScroll: true });
  }

  close(): void {
    this.tool.cancel?.();
    const main = this.section.parentElement;
    if (main && main.dataset.mode === 'edit') delete main.dataset.mode;
    this.section.hidden = true;
    this.glyph = null;
    this.draft = null;
    this.sel.clear();
    this.fitted = '';
  }

  async load(name: string): Promise<void> {
    const token = ++this.loadToken;
    let r: unknown;
    try {
      r = await api.run('glyph.get', projectStore.master ? { name, master: projectStore.master } : { name });
    } catch (err) {
      noticeError(err);
      return;
    }
    if (token !== this.loadToken) return;
    const g = (r as { result?: Record<string, unknown> }).result;
    if (!g) return;
    const live = ((g.icon as { stroke?: LiveStroke & { source?: Contour[] } } | undefined)?.stroke) ?? null;
    let layers: ColourLayer[] = [];
    if ((g.icon as { layers?: unknown[] } | undefined)?.layers?.length) {
      try {
        const lr = await api.run('icon.layers', { name, master: String(g.master ?? '') }) as { result?: { layers: ColourLayer[] } };
        layers = lr.result?.layers ?? [];
      } catch { layers = []; }
      if (token !== this.loadToken) return;
    }
    const localMasters = ((g.localMasters as LocalMaster[] | undefined) ?? []).map((lm) => ({ name: String(lm.name), location: { ...(lm.location ?? {}) }, width: Number(lm.width ?? 0), contours: lm.contours ?? [], componentsPath: String(lm.componentsPath ?? ''), skinPath: String(lm.skinPath ?? '') }));
    if (this.layerName && !localMasters.some((lm) => lm.name === this.layerName)) this.layerName = '';
    const lm = localMasters.find((x) => x.name === this.layerName) ?? null;
    const fresh: GlyphState = {
      name, master: String(g.master ?? ''), width: lm ? lm.width : Number(g.width ?? 0), contours: lm ? lm.contours : live ? live.source ?? [] : (g.contours as Contour[]) ?? [],
      skins: ((g.skins as SkinRef[] | undefined) ?? []).map((s) => ({ contour: Number(s.contour), skin: String(s.skin) })),
      skinPath: lm ? lm.skinPath ?? '' : String(g.skinPath ?? ''), axes: ((g.axes as GlyphAxis[] | undefined) ?? []).map((a) => ({ name: String(a.name), minimum: Number(a.minimum), default: Number(a.default), maximum: Number(a.maximum) })),
      localMasters, layer: lm ? lm.name : '',
      stroke: live ? { width: live.width, cap: live.cap, join: live.join } : null,
      layers,
      ligature: String((g.icon as { ligature?: string } | undefined)?.ligature ?? ''),
      guidelines: ((g.guidelines as Guide[]) ?? []).map((x) => ({ x: x.x ?? 0, y: x.y ?? 0, angle: x.angle ?? 0, name: x.name ?? '', ...(x.magnet ? { magnet: true } : {}) })),
      componentsPath: lm ? lm.componentsPath ?? '' : String(g.componentsPath ?? ''), unicodes: (g.unicodes as string[]) ?? [],
      anchors: ((g.anchors as Anchor[]) ?? []).map((a) => ({ name: String(a.name ?? ''), x: Number(a.x ?? 0), y: Number(a.y ?? 0) })),
      components: ((g.components as Component[]) ?? []).map((c) => ({ base: String(c.base), transform: (c.transform ?? [1, 0, 0, 1, 0, 0]).map(Number), ...(c.location ? { location: { ...c.location } } : {}), ...(c.parts ? { parts: { ...c.parts } } : {}) })),
      metricsKeys: { ...((g.metricsKeys as Record<string, string> | undefined) ?? {}) },
      image: (g.image as GlyphImage | undefined) ?? null,
      booleans: liveBooleans(g),
    };
    const same = this.glyph && this.glyph.name === name && this.glyph.width === fresh.width && JSON.stringify(this.glyph.contours) === JSON.stringify(fresh.contours)
      && JSON.stringify(this.glyph.guidelines) === JSON.stringify(fresh.guidelines) && this.glyph.componentsPath === fresh.componentsPath
      && JSON.stringify(this.glyph.anchors) === JSON.stringify(fresh.anchors) && JSON.stringify(this.glyph.components) === JSON.stringify(fresh.components)
      && JSON.stringify(this.glyph.stroke) === JSON.stringify(fresh.stroke) && JSON.stringify(this.glyph.layers) === JSON.stringify(fresh.layers)
      && JSON.stringify(this.glyph.metricsKeys ?? {}) === JSON.stringify(fresh.metricsKeys) && JSON.stringify(this.glyph.image ?? null) === JSON.stringify(fresh.image)
      && this.glyph.skinPath === fresh.skinPath && JSON.stringify(this.glyph.skins) === JSON.stringify(fresh.skins) && this.glyph.layer === fresh.layer
      && JSON.stringify(this.glyph.axes) === JSON.stringify(fresh.axes) && JSON.stringify(this.glyph.localMasters) === JSON.stringify(fresh.localMasters)
      && JSON.stringify(this.glyph.booleans) === JSON.stringify(fresh.booleans);
    if (same) return;
    this.componentsOverride = null;
    this.skinDraft = null;
    const structure = (cs: Contour[]): string => cs.map((c) => c.length).join(',');
    if (this.glyph?.name !== name || structure(this.glyph.contours) !== structure(fresh.contours)) {
      for (const k of [...this.sel]) { const { c, i } = unkey(k); if (!fresh.contours[c]?.[i]) this.sel.delete(k); }
    }
    const first = this.glyph?.name !== name;
    this.glyph = fresh;
    if (!this.draft) this.invalidate('glyph', 'overlay', 'metrics', 'guides', 'context');
    if (first || this.fitted !== name) { this.fitted = name; this.fit(); }
    for (const fn of this.listeners) fn(new Set(['glyph']));
  }

  emBox() {
    const g = this.glyph;
    const pts = boundsOf(allPoints(this.contours));
    const x1 = Math.max(g?.width ?? 0, this.upm * 0.4, pts?.x1 ?? 0);
    return { x0: Math.min(0, pts?.x0 ?? 0), y0: Math.min(this.descender, pts?.y0 ?? 0), x1, y1: Math.max(this.ascender, pts?.y1 ?? 0) };
  }

  fit(): void { this.camera.fit(this.emBox()); this.invalidate('view'); }

  fitSelection(): void {
    const b = boundsOf(this.sel.size ? [...this.sel].map((k) => { const { c, i } = unkey(k); return this.contours[c][i]; }) : allPoints(this.contours));
    if (!b) { this.fit(); return; }
    const pad = 20 / this.camera.scale;
    this.camera.fit({ x0: b.x0 - pad, y0: b.y0 - pad, x1: b.x1 + pad, y1: b.y1 + pad });
    this.invalidate('view');
  }

  private sized(): void {
    const r = this.canvas.getBoundingClientRect();
    if (this.camera.resize(r.width, r.height)) {
      if (this.glyph && this.fitted === this.glyph.name && this.camera.width > 1) this.invalidate('view');
    }
  }

  snapSources(exclude: Set<string>): SnapSources {
    const g = this.glyph;
    const ys = [0, this.ascender, this.descender];
    if (this.doc.xHeight) ys.push(this.doc.xHeight);
    if (this.doc.capHeight) ys.push(this.doc.capHeight);
    const xs = [0, g?.width ?? 0];
    for (const gl of g?.guidelines ?? []) { if (gl.angle % 180 === 0) ys.push(gl.y); else if (gl.angle % 180 === 90) xs.push(gl.x); }
    return { grid: this.showGrid ? this.gridStep : 0, xs, ys, contours: this.contours, exclude };
  }

  invalidate(...what: Layer[]): void {
    for (const w of what) this.pending.add(w);
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => { this.frame = 0; const todo = this.pending; this.pending = new Set(); this.render(todo); });
  }

  renderNow(...what: Layer[]): void { for (const w of what) this.pending.add(w); if (this.frame) cancelAnimationFrame(this.frame); this.frame = 0; const todo = this.pending; this.pending = new Set(); this.render(todo); }

  private render(what: Set<Layer>): void {
    if (!this.isOpen || !this.glyph) return;
    if (what.has('view')) { ['grid', 'metrics', 'overlay', 'rulers', 'guides', 'context', 'bg'].forEach((l) => what.add(l as Layer)); attrs(this.fontLayer, { transform: this.camera.matrix() }); }
    if (what.has('glyph')) {
      const live = this.liveStroke();
      const skinned = new Set(this.glyph.skins.map((s) => s.contour));
      const own = skinned.size ? this.contours.filter((_, i) => !skinned.has(i)) : this.contours;
      const bool = this.glyph.booleans.stack.length > 0;
      attrs(this.glyphPath, { d: pathD(own) || 'M0 0', class: `ui-glyph-path is-${this.mode}${live ? ' is-centerline' : ''}${bool ? ' is-operand' : ''}` });
      attrs(this.booleanPath, bool ? { d: this.glyph.booleans.path || 'M0 0', visibility: 'visible', class: `ui-boolean-path is-${this.mode}${this.draft ? ' is-stale' : ''}` } : { visibility: 'hidden' });
      if (skinned.size) {
        attrs(this.skeletonPath, { d: pathD(this.contours.filter((_, i) => skinned.has(i))) || 'M0 0', visibility: this.mode === 'preview' ? 'hidden' : 'visible' });
        attrs(this.skinPath, { d: (this.skinDraft ?? this.glyph.skinPath) || 'M0 0', visibility: 'visible', class: `ui-skin-path is-${this.mode}` });
        if (this.draft) this.askSkin();
      } else {
        attrs(this.skeletonPath, { visibility: 'hidden' });
        attrs(this.skinPath, { visibility: 'hidden' });
      }
      if (live) attrs(this.livePath, { d: pathD(this.contours) || 'M0 0', 'stroke-width': live.width, 'stroke-linecap': live.cap, 'stroke-linejoin': live.join, visibility: 'visible', class: `ui-live-stroke is-${this.mode}` });
      else attrs(this.livePath, { visibility: 'hidden' });
      const coloured = this.glyph.layers.length > 0 && this.mode !== 'outline';
      attrs(this.componentsPath, { d: coloured ? 'M0 0' : (this.componentsOverride ?? this.glyph.componentsPath) || 'M0 0', class: `ui-components-path is-${this.mode}${bool ? ' is-operand' : ''}` });
      this.colourPool.begin();
      if (coloured) this.glyph.layers.forEach((l, i) => attrs(this.colourPool.take(), { d: l.svgPath || 'M0 0', fill: this.colourFill(l, i), 'data-glyph': l.glyph, class: `ui-colour-layer is-${this.mode}` }));
      this.colourPool.end();
    }
    if (what.has('grid')) this.paintGrid();
    if (what.has('metrics') || what.has('glyph')) this.paintMetrics();
    if (what.has('overlay') || what.has('glyph')) this.paintOverlay();
    if (what.has('bg')) this.paintBackground();
    this.tool.paint?.(this.layers.tool);
    for (const fn of this.listeners) fn(what);
  }

  private visible() {
    const a = this.camera.toFont(0, this.camera.height), b = this.camera.toFont(this.camera.width, 0);
    return { x0: a.x, y0: a.y, x1: b.x, y1: b.y };
  }

  private paintGrid(): void {
    const host = this.layers.grid;
    if (!this.showGrid) { if (host.childElementCount) host.replaceChildren(); return; }
    const v = this.visible();
    let step = this.gridStep;
    if (!step) {
      const target = 24 / this.camera.scale;
      const p = 10 ** Math.floor(Math.log10(target));
      step = [1, 2, 5, 10].map((m) => m * p).find((s) => s >= target) ?? 10 * p;
    }
    while (step * this.camera.scale < 6) step *= 2;
    const parts: string[] = [];
    const major: string[] = [];
    const startX = Math.floor(v.x0 / step) * step, startY = Math.floor(v.y0 / step) * step;
    let n = 0;
    for (let x = startX; x <= v.x1 && n < 400; x += step, n++) (Math.round(x / step) % 4 === 0 ? major : parts).push(`M${x} ${v.y0}V${v.y1}`);
    for (let y = startY; y <= v.y1 && n < 800; y += step, n++) (Math.round(y / step) % 4 === 0 ? major : parts).push(`M${v.x0} ${y}H${v.x1}`);
    let minor = host.querySelector<SVGPathElement>('.ui-grid-minor'), majorPath = host.querySelector<SVGPathElement>('.ui-grid-major');
    if (!minor) { minor = svg('path', { class: 'ui-grid-minor', 'vector-effect': 'non-scaling-stroke' }); host.appendChild(minor); }
    if (!majorPath) { majorPath = svg('path', { class: 'ui-grid-major', 'vector-effect': 'non-scaling-stroke' }); host.appendChild(majorPath); }
    attrs(minor, { d: parts.join('') || 'M0 0' });
    attrs(majorPath, { d: major.join('') || 'M0 0' });
  }

  private paintMetrics(): void {
    const host = this.layers.metrics;
    const v = this.visible();
    const w = this.glyph?.width ?? 0;
    const lines: Array<[string, number, boolean]> = [['descender', this.descender, false], ['baseline', 0, true], ['ascender', this.ascender, false]];
    if (this.doc.xHeight) lines.push(['x-height', this.doc.xHeight, false]);
    if (this.doc.capHeight) lines.push(['cap height', this.doc.capHeight, false]);
    const d = lines.map(([, y]) => `M${v.x0} ${y}H${v.x1}`).join('') + `M0 ${v.y0}V${v.y1}M${w} ${v.y0}V${v.y1}`;
    let path = host.querySelector<SVGPathElement>('.ui-metrics');
    let box = host.querySelector<SVGRectElement>('.ui-metrics-box');
    if (!box) { box = svg('rect', { class: 'ui-metrics-box' }); host.appendChild(box); }
    if (!path) { path = svg('path', { class: 'ui-metrics', 'vector-effect': 'non-scaling-stroke' }); host.appendChild(path); }
    attrs(path, { d });
    attrs(box, { x: 0, y: this.descender, width: Math.max(0, w), height: this.ascender - this.descender });
    this.labelPool.begin();
    const named = new Map<number, string[]>();
    for (const [name, y] of lines) named.set(y, [...(named.get(y) ?? []), name]);
    for (const [y, names] of named) {
      const s = this.camera.toScreen(0, y);
      const t = this.labelPool.take();
      const text = `${names.join(', ')} ${y}`;
      attrs(t, { x: 6, y: s.y - 4 });
      if (t.textContent !== text) t.textContent = text;
    }
    const ws = this.camera.toScreen(w, 0);
    const wl = this.labelPool.take();
    attrs(wl, { x: ws.x + 6, y: ws.y + 14 });
    if (wl.textContent !== `width ${w}`) wl.textContent = `width ${w}`;
    this.labelPool.end();
  }

  private paintOverlay(): void {
    const cs = this.contours;
    const r = NODE_PX[this.nodeSize];
    const showPoints = this.mode !== 'preview';
    this.handlePool.begin();
    this.pointPool.begin();
    if (showPoints) cs.forEach((c, ci) => {
      c.forEach((p, i) => {
        if (isOn(p)) return;
        for (const n of [prevIndex(c, i), nextIndex(c, i)]) {
          if (n === null || !isOn(c[n])) continue;
          const a = this.camera.toScreen(p.x, p.y), b = this.camera.toScreen(c[n].x, c[n].y);
          attrs(this.handlePool.take(), { x1: a.x, y1: a.y, x2: b.x, y2: b.y });
        }
      });
      c.forEach((p, i) => {
        const s = this.camera.toScreen(p.x, p.y);
        const k = key({ c: ci, i });
        const on = isOn(p);
        const rr = on ? r : r * 0.8;
        let d: string;
        if (!on) d = `M${s.x - rr} ${s.y}a${rr} ${rr} 0 1 0 ${rr * 2} 0a${rr} ${rr} 0 1 0 ${-rr * 2} 0Z`;
        else if (p.smooth) d = `M${s.x - rr} ${s.y}a${rr} ${rr} 0 1 0 ${rr * 2} 0a${rr} ${rr} 0 1 0 ${-rr * 2} 0Z`;
        else d = `M${s.x - rr} ${s.y - rr}h${rr * 2}v${rr * 2}h${-rr * 2}Z`;
        const start = i === (isClosed(c) ? c.findIndex(isOn) : 0) && on;
        const cls = `ui-node${on ? '' : ' is-off'}${p.smooth ? ' is-smooth' : ''}${this.sel.has(k) ? ' is-selected' : ''}${start ? ' is-start' : ''}${this.hover === k ? ' is-hover' : ''}`;
        attrs(this.pointPool.take(), { d, class: cls });
      });
    });
    this.handlePool.end();
    this.pointPool.end();
    this.anchorPool.begin();
    this.anchorLabels.begin();
    if (showPoints && this.glyph) for (const a of this.glyph.anchors) {
      const s = this.camera.toScreen(a.x, a.y);
      const rr = r + 1.5;
      attrs(this.anchorPool.take(), { d: `M${s.x} ${s.y - rr}l${rr} ${rr}l${-rr} ${rr}l${-rr} ${-rr}Z` });
      const t = this.anchorLabels.take();
      attrs(t, { x: s.x + rr + 3, y: s.y - rr - 2 });
      if (t.textContent !== a.name) t.textContent = a.name;
    }
    this.anchorPool.end();
    this.anchorLabels.end();
  }

  private paintBackground(): void {
    const host = this.layers.bg;
    const b = this.background;
    if (!b) { if (host.childElementCount) host.replaceChildren(); return; }
    let img = host.querySelector('image');
    if (!img) { img = svg('image', { preserveAspectRatio: 'none' }); host.appendChild(img); }
    const h = (this.ascender - this.descender) * b.scale;
    attrs(img, { href: b.url, x: b.x, y: -(b.y + h), width: h * b.ratio, height: h, opacity: b.opacity, transform: 'scale(1 -1)' });
  }

  async commit(contours: Contour[], everywhere?: (points: string, more: CommitExtras) => Promise<void>, guides?: Guide[]): Promise<void> {
    const g = this.glyph;
    if (!g) return;
    const before = g.contours, wereGuides = g.guidelines;
    const more: CommitExtras = { ...(this.keepSidebearings() ? { sidebearings: true } : {}), ...(guides ? { guidelines: JSON.stringify(guides) } : {}) };
    if (guides) g.guidelines = guides;
    g.contours = copyContours(contours);
    this.draft = null;
    this.invalidate('glyph', 'overlay');
    const points = JSON.stringify(contours.map((c) => c.map((p) => [p.x, p.y, p.type ?? null, !!p.smooth])));
    try {
      if (g.layer) await api.run('glyph.set_local_master', { name: g.name, layer: g.layer, points, master: g.master });
      else if (g.stroke) await api.run('icon.set_source', { name: g.name, points, master: g.master });
      else if (everywhere && this.matchAll?.()) await everywhere(points, more);
      else if (!(await this.matchCommit?.(g, before, contours, points, more))) await api.run('glyph.set_outline', { name: g.name, points, keep_components: true, master: g.master, ...more });
    } catch (err) {
      g.contours = before;
      g.guidelines = wereGuides;
      this.skinDraft = null;
      this.invalidate('glyph', 'overlay', 'guides');
      noticeError(err);
    }
  }

  commitMoves(contours: Contour[], guides?: Guide[]): Promise<void> {
    const was = this.movesAll;
    this.movesAll = true;
    const done = this.commit(contours, undefined, guides);
    this.movesAll = was;
    return done;
  }

  async commitWidth(width: number): Promise<void> {
    const g = this.glyph;
    if (!g) return;
    const was = g.width;
    g.width = Math.max(0, Math.round(width));
    this.invalidate('metrics', 'glyph');
    try {
      if (g.layer) await api.run('glyph.set_local_master', { name: g.name, layer: g.layer, width: g.width, master: g.master });
      else await api.run('glyph.set_width', { name: g.name, width: g.width, master: g.master });
    } catch (err) { g.width = was; this.invalidate('metrics'); noticeError(err); }
  }

  async editLayer(layer: string): Promise<void> {
    const g = this.glyph;
    if (!g || g.layer === layer) return;
    this.tool.cancel?.();
    this.draft = null;
    this.sel.clear();
    this.layerName = layer;
    await this.load(g.name);
  }

  private askSkin(): void {
    const g = this.glyph;
    const draft = this.draft;
    if (!g || !draft) return;
    if (this.skinAsking) { this.skinAgain = true; return; }
    this.skinAsking = true;
    const points = JSON.stringify(draft.map((c) => c.map((p) => [p.x, p.y, p.type ?? null, !!p.smooth])));
    void api.run('skin.preview', { name: g.name, points, master: g.master }).then((r) => {
      const path = (r as { result?: { path?: string } }).result?.path ?? '';
      if (this.glyph === g) { this.skinDraft = path; attrs(this.skinPath, { d: path || 'M0 0' }); }
    }, () => undefined).finally(() => {
      this.skinAsking = false;
      if (this.skinAgain) { this.skinAgain = false; if (this.draft) this.askSkin(); }
    });
  }

  async commitComponents(list: Component[]): Promise<void> {
    const g = this.glyph;
    if (!g) return;
    const was = g.components;
    g.components = list;
    try {
      await api.run('glyph.set_components', { name: g.name, components: JSON.stringify(list), master: g.master });
      await this.load(g.name);
    } catch (err) { g.components = was; noticeError(err); }
  }

  async commitGuides(list: Guide[]): Promise<void> {
    const g = this.glyph;
    if (!g) return;
    const was = g.guidelines;
    g.guidelines = list;
    this.invalidate('guides');
    try { await api.run('glyph.set_guidelines', { name: g.name, guidelines: JSON.stringify(list), master: g.master }); } catch (err) { g.guidelines = was; this.invalidate('guides'); noticeError(err); }
  }

  async commitBackground(change: Record<string, number | boolean>): Promise<void> {
    const g = this.glyph;
    if (!g || !g.image) return;
    try { await api.run('glyph.set_image', { name: g.name, master: g.master, ...change }); } catch (err) { noticeError(err); void this.load(g.name); }
  }

  status(text: string): void { const s = this.section.querySelector('.ui-editor-status'); if (s) setText(s, text); }
}
