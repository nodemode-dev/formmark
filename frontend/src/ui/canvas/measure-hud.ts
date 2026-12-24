import { api } from '../../io/api';
import { el, q, setText } from '../dom';
import { projectStore } from '../project-store';
import { contextGlyphs } from './context';
import { attrs, type Editor, svg } from './editor';
import { type Contour, copyContours, hitPoint, hitSegment, isOn, key, type Ref, selected, boundsOf, unkey } from './geometry';
import {
  controlGlyphs, fmtAngle, fmtDelta, fmtUnits, isInside, measure, sameShape, sampleHeight, sidebearingsOf, type Stem, stemsAcross, type Thickness, thicknessAt, type XY,
} from './measure';
import { BandPool, constrain, type Constrained, levelAngle, Pills, quickAt, runsAlong, sayLine, segmentAngleAt, slantOf, tangentPath } from './measure-line';
import { onSnapSettings, snapSettings } from './snap-settings';
import { contoursFromPath } from './snap-suggest';

export const MEASURE_STRINGS = {
  measure: 'Measure',
  dragging: 'Dragging',
  selection: 'Selection',
  units: 'font units',
  distance: 'Distance',
  angle: 'Angle',
  delta: 'dx, dy',
  offset: 'Offset',
  stem: 'Stem',
  bar: 'Bar',
  barIn: 'Bar in {master}',
  sidebearings: 'LSB, RSB',
  size: 'Width, height',
  toLine: 'To {line}',
  capToX: 'Cap height to x-height',
  toMaster: 'To {master}',
  stemIn: 'Stem in {master}',
  stemVs: 'Stem vs {glyph}',
  sbVs: 'LSB, RSB vs {glyph}',
  baseline: 'baseline',
  xHeight: 'x-height',
  capHeight: 'cap height',
  ascender: 'ascender',
  descender: 'descender',
} as const;

export type MeasureKey = keyof typeof MEASURE_STRINGS;

export function say(k: MeasureKey, vars: Record<string, string | number> = {}): string {
  return MEASURE_STRINGS[k].replace(/\{(\w+)\}/g, (_, v: string) => String(vars[v] ?? ''));
}

const ROWS = 16;
const GAP_PX = 14;
const MAX_MASTERS = 2;
const MAX_NEIGHBOURS = 2;
const LINE_REACH = 0.05;
const EDGE_PX = 4;

interface Far { width: number; contours: Contour[]; outline: Contour[] }
interface Pin { ref: Ref }
interface Drag { ref: Ref; base: Contour[]; width: number }
type Row = [string, string];

export function mountMeasureHud(ed: Editor): void {
  const hud = el(`<div class="ui-mhud" aria-hidden="true" hidden><div class="ui-mhud-head"><span data-f="title"></span><span data-f="units"></span></div>${'<div class="ui-mhud-row" hidden><span class="ui-mhud-k"></span><span class="ui-mhud-v"></span></div>'.repeat(ROWS)}</div>`);
  ed.stage.appendChild(hud);
  const title = q(hud, '[data-f="title"]');
  const units = q(hud, '[data-f="units"]');
  setText(units, say('units'));
  const rows = Array.from(hud.querySelectorAll<HTMLElement>('.ui-mhud-row')).map((r) => ({ r, k: q(r, '.ui-mhud-k'), v: q(r, '.ui-mhud-v') }));
  const layer = svg('g', { 'data-layer': 'measure', class: 'ui-mlayer', visibility: 'hidden' });
  const line = svg('path', { class: 'ui-mline', d: 'M0 0' });
  const stemLine = svg('path', { class: 'ui-mstem', d: 'M0 0' });
  const ticks = svg('path', { class: 'ui-mtick', d: 'M0 0' });
  const bandLayer = svg('g', { class: 'ui-mbands' });
  const centreLine = svg('path', { class: 'ui-mcentre', d: 'M0 0' });
  const endLines = svg('path', { class: 'ui-mend', d: 'M0 0' });
  const tanLine = svg('path', { class: 'ui-mtan', d: 'M0 0' });
  const pillLayer = svg('g', { class: 'ui-mpills' });
  layer.append(bandLayer, stemLine, endLines, centreLine, line, tanLine, ticks, pillLayer);
  const bands = new BandPool(bandLayer);
  const pills = new Pills(pillLayer);
  ed.canvas.appendChild(layer);
  let hudW = 280, hudH = 120;
  new ResizeObserver((es) => { for (const e of es) { hudW = e.contentRect.width || hudW; hudH = e.contentRect.height || hudH; } }).observe(hud);

  let on = snapSettings().measure;
  let hold = snapSettings().measureHold;
  let alt = false;
  let held = false;
  let at: { x: number; y: number; sx: number; sy: number } | null = null;
  let pinA: Pin | null = null;
  let pinB: Pin | null = null;
  let drag: Drag | null = null;
  let dragShown = false;
  let lastHit: Ref | null = null;
  let altUsed = false;
  let compPath = '';
  let compOutline: Contour[] = [];
  let rule: { a: XY; b: XY | null; raw: XY | null; fixed: Constrained | null } | null = null;
  let shift = false;
  let fillCs: Contour[] | null = null;
  let fillAll: Contour[] = [];
  const filled = (): Contour[] => {
    const cs = ed.contours, comp = ed.glyph?.componentsPath ?? '';
    if (cs !== fillCs || comp !== compPath) { fillCs = cs; fillAll = withComponents(cs); }
    return fillAll;
  };
  let glyphName = '';
  let frame = 0;

  const far = new Map<string, Far | null | 'loading'>();
  const farKey = (master: string, name: string): string => `${master}\u0000${name}`;
  const fetchFar = (master: string, name: string): Far | null => {
    const k = farKey(master, name);
    const v = far.get(k);
    if (v === 'loading') return null;
    if (v !== undefined) return v;
    far.set(k, 'loading');
    void api.run('glyph.get', { name, master }).then((r) => {
      const g = (r as { result?: { width?: number; contours?: Contour[]; svgPath?: string } }).result;
      const drawn = g?.svgPath ? contoursFromPath(g.svgPath) : [];
      far.set(k, g ? { width: Number(g.width ?? 0), contours: g.contours ?? [], outline: drawn.length ? drawn : g.contours ?? [] } : null);
      schedule();
    }, () => { far.set(k, null); });
    return null;
  };
  projectStore.onChange(({ kind, names }) => {
    if (kind === 'all') far.clear();
    else if (kind === 'glyphs') for (const k of [...far.keys()]) if (names.has(k.split('\u0000')[1])) far.delete(k);
  });

  const point = (r: Ref, cs = ed.contours): XY | null => cs[r.c]?.[r.i] ?? null;
  const pointKey = (r: Ref | null): string => (r ? key(r) : '');

  const metricLines = (): Array<[string, number]> => {
    const d = ed.doc;
    const out: Array<[string, number]> = [[say('baseline'), 0], [say('ascender'), ed.ascender], [say('descender'), ed.descender]];
    if (d.xHeight) out.push([say('xHeight'), d.xHeight]);
    if (d.capHeight) out.push([say('capHeight'), d.capHeight]);
    return out;
  };

  const otherMasters = (): Array<{ name: string; g: Far }> => {
    const g = ed.glyph;
    if (!g) return [];
    const out: Array<{ name: string; g: Far }> = [];
    for (const m of ed.doc.masters ?? []) {
      if (m.name === g.master || out.length >= MAX_MASTERS) continue;
      const f = fetchFar(m.name, g.name);
      if (f) out.push({ name: m.name, g: f });
    }
    return out;
  };

  const neighbours = (): Array<{ name: string; g: Far }> => {
    const g = ed.glyph;
    if (!g) return [];
    const have = new Set((ed.doc.glyphs ?? []).map((x) => x.name));
    const ctx = ed.context.trim() ? contextGlyphs(ed.context) : { before: [], after: [] };
    let names = [...new Set([...ctx.before, ...ctx.after])].filter((n) => n !== g.name && have.has(n));
    if (!names.length) names = controlGlyphs(g.name, g.unicodes, (n) => have.has(n));
    const out: Array<{ name: string; g: Far }> = [];
    for (const n of names.slice(0, MAX_NEIGHBOURS)) { const f = fetchFar(g.master, n); if (f) out.push({ name: n, g: f }); }
    return out;
  };

  const withComponents = (cs: Contour[]): Contour[] => {
    const comp = ed.glyph?.componentsPath ?? '';
    if (comp !== compPath) { compPath = comp; compOutline = comp ? contoursFromPath(comp) : []; }
    return compOutline.length ? [...cs, ...compOutline] : cs;
  };

  const across = (list: Row[], cs: Contour[], width: number, p: XY | null, ref: Ref | null): void => {
    if (p) {
      let best: [string, number] | null = null;
      for (const [n, y] of metricLines()) if (!best || Math.abs(p.y - y) < Math.abs(p.y - best[1])) best = [n, y];
      if (best && Math.abs(p.y - best[1]) <= ed.upm * LINE_REACH) list.push([say('toLine', { line: best[0] }), fmtDelta(p.y - best[1])]);
    }
    const d = ed.doc;
    if (d.xHeight && d.capHeight) list.push([say('capToX'), fmtUnits(d.capHeight - d.xHeight)]);
    if (p && ref) for (const m of otherMasters()) {
      if (!sameShape(cs, m.g.contours)) continue;
      const q2 = point(ref, m.g.contours);
      if (!q2) continue;
      const mm = measure(p, q2);
      list.push([say('toMaster', { master: m.name }), `${fmtDelta(mm.dx)}, ${fmtDelta(mm.dy)} (${fmtUnits(mm.dist)})`]);
      const here = thicknessAt(cs, ref), there = thicknessAt(m.g.contours, ref);
      if (here.stem && there.stem) list.push([say('stemIn', { master: m.name }), `${fmtUnits(there.stem.width)} (${fmtDelta(there.stem.width - here.stem.width)})`]);
      if (here.bar && there.bar) list.push([say('barIn', { master: m.name }), `${fmtUnits(there.bar.width)} (${fmtDelta(there.bar.width - here.bar.width)})`]);
    }
    const ns = neighbours();
    if (!ns.length) return;
    const whole = withComponents(cs);
    const h = sampleHeight(whole, d.xHeight ?? ed.upm / 2, d.capHeight ?? ed.upm * 0.7);
    const mine = stemsAcross(whole, h)[0];
    const sb = sidebearingsOf(whole, width);
    for (const n of ns) {
      const theirs = stemsAcross(n.g.outline, h)[0];
      if (mine !== undefined && theirs !== undefined) list.push([say('stemVs', { glyph: n.name }), `${fmtDelta(mine - theirs)} (${fmtUnits(theirs)})`]);
      const nsb = sidebearingsOf(n.g.outline, n.g.width);
      if (sb && nsb) list.push([say('sbVs', { glyph: n.name }), `${fmtDelta(sb.left - nsb.left)}, ${fmtDelta(sb.right - nsb.right)} (${fmtUnits(nsb.left)}, ${fmtUnits(nsb.right)})`]);
    }
  };

  const hide = (): void => {
    if (!hud.hidden) hud.hidden = true;
    attrs(layer, { visibility: 'hidden' });
  };

  const sc = (p: XY): XY => ed.camera.toScreen(p.x, p.y);
  const fmtSlant = (a: XY, b: XY): string => fmtAngle(slantOf(a, b));
  const seg = (ps: Array<[XY, XY]>): string => ps.map(([p, q]) => { const s = sc(p), t = sc(q); return `M${s.x} ${s.y}L${t.x} ${t.y}`; }).join('') || 'M0 0';
  const dirOf = (a: XY, b: XY): XY => { const s = sc(a), t = sc(b); const l = Math.hypot(t.x - s.x, t.y - s.y) || 1; return { x: (t.x - s.x) / l, y: (t.y - s.y) / l }; };
  let extraD = { centre: 'M0 0', ends: 'M0 0', tan: 'M0 0' };
  const extras = (): void => {
    attrs(centreLine, { d: extraD.centre });
    attrs(endLines, { d: extraD.ends });
    attrs(tanLine, { d: extraD.tan });
  };
  const thickBand = (cs: Contour[], p: XY, avoid: XY[]): { a: XY; b: XY; width: number; angle: number } | null => {
    const qk = quickAt(cs, p);
    if (!qk) return null;
    const span = qk.max - qk.min;
    for (const b of qk.band) {
      const q0 = sc(b.q0), r0 = sc(b.r0), q1 = sc(b.q1), r1 = sc(b.r1);
      bands.add(`M${q0.x} ${q0.y}L${r0.x} ${r0.y}L${r1.x} ${r1.y}L${q1.x} ${q1.y}Z`, span > 1 ? (b.width - qk.min) / span : 0);
    }
    extraD.centre = qk.centre.map((l) => l.map((v, i) => { const s = sc(v); return `${i ? 'L' : 'M'}${s.x} ${s.y}`; }).join('')).join('') || 'M0 0';
    extraD.ends = seg(qk.ends.map((c) => [c.a, c.b] as [XY, XY]));
    const c = qk.chord;
    const ca = sc(c.a), cb = sc(c.b);
    const keep = [...avoid, ca, cb];
    for (const e of qk.ends) { const ea = sc(e.a), eb = sc(e.b); pills.add(fmtUnits(e.width), { x: (ea.x + eb.x) / 2, y: (ea.y + eb.y) / 2 }, dirOf(e.a, e.b), [...keep, ea, eb], 'end'); }
    return c;
  };

  const thickRows = (list: Row[], now: Thickness, was?: Thickness): Stem[] => {
    const out: Stem[] = [];
    for (const [k, s, w] of [['stem', now.stem, was?.stem], ['bar', now.bar, was?.bar]] as const) {
      if (!s) continue;
      out.push(s);
      list.push([say(k), w ? `${fmtUnits(s.width)} (${fmtDelta(s.width - w.width)})` : fmtUnits(s.width)]);
    }
    return out;
  };

  const show = (head: string, list: Row[], anchor: XY, lines: { a?: XY; b?: XY; stems?: Stem[]; extra?: XY[] }): void => {
    setText(title, head);
    rows.forEach((row, i) => {
      const item = list[i];
      if (!item) { if (!row.r.hidden) row.r.hidden = true; return; }
      setText(row.k, item[0]);
      setText(row.v, item[1]);
      if (row.r.hidden) row.r.hidden = false;
    });
    const s = ed.camera.toScreen(anchor.x, anchor.y);
    const w = ed.camera.width, h = ed.camera.height;
    const fit = (cx: number, cy: number): [number, number] => [Math.max(0, Math.min(w - hudW, cx)), Math.max(0, Math.min(h - hudH, cy))];
    const keep: XY[] = [];
    if (lines.a && lines.b) { const a0 = sc(lines.a), b0 = sc(lines.b); const n = Math.min(64, Math.ceil(Math.hypot(b0.x - a0.x, b0.y - a0.y) / 16)); for (let i = 0; i <= n; i++) keep.push({ x: a0.x + ((b0.x - a0.x) * i) / (n || 1), y: a0.y + ((b0.y - a0.y) * i) / (n || 1) }); }
    const hits = ([cx, cy]: [number, number]): number => pills.boxes().filter((o) => cx < o.x1 && cx + hudW > o.x0 && cy < o.y1 && cy + hudH > o.y0).length * 4 + keep.filter((p) => p.x > cx && p.x < cx + hudW && p.y > cy && p.y < cy + hudH).length;
    const spots = [fit(s.x + GAP_PX, s.y + GAP_PX), fit(s.x - GAP_PX - hudW, s.y + GAP_PX), fit(s.x + GAP_PX, s.y - GAP_PX - hudH), fit(s.x - GAP_PX - hudW, s.y - GAP_PX - hudH)];
    let [x, y] = spots[0];
    let worst = hits(spots[0]);
    for (const sp of spots.slice(1)) { if (!worst) break; const v = hits(sp); if (v < worst) { worst = v; [x, y] = sp; } }
    const tf = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
    if (hud.style.transform !== tf) hud.style.transform = tf;
    if (hud.hidden) hud.hidden = false;
    const tick = (p: XY): string => { const t = sc(p); return `M${t.x - 3} ${t.y}a3 3 0 1 0 6 0a3 3 0 1 0 -6 0Z`; };
    let d = '', td = '';
    if (lines.a && lines.b) { const a = sc(lines.a), b = sc(lines.b); d = `M${a.x} ${a.y}L${b.x} ${b.y}`; td = tick(lines.a) + tick(lines.b); }
    else if (lines.a) td = tick(lines.a);
    for (const p of lines.extra ?? []) td += tick(p);
    const st = (lines.stems ?? []).map((s) => { const f = sc(s.from), t = sc(s.to); return `M${f.x} ${f.y}L${t.x} ${t.y}`; }).join('');
    attrs(line, { d: d || 'M0 0' });
    attrs(ticks, { d: td || 'M0 0' });
    attrs(stemLine, { d: st || 'M0 0' });
    extras();
    attrs(layer, { visibility: 'visible' });
  };

  const marksOnly = (lines: { a?: XY; b?: XY; extra?: XY[] }): void => {
    if (!hud.hidden) hud.hidden = true;
    const tick = (p: XY): string => { const t = sc(p); return `M${t.x - 3} ${t.y}a3 3 0 1 0 6 0a3 3 0 1 0 -6 0Z`; };
    attrs(line, { d: lines.a && lines.b ? seg([[lines.a, lines.b]]) : 'M0 0' });
    attrs(ticks, { d: [lines.a, lines.b, ...(lines.extra ?? [])].filter((p): p is XY => !!p).map(tick).join('') || 'M0 0' });
    attrs(stemLine, { d: 'M0 0' });
    extras();
    attrs(layer, { visibility: 'visible' });
  };

  const hoverView = (): boolean => {
    if (!pinA || !ed.glyph) return false;
    const cs = ed.contours;
    const a = point(pinA.ref);
    if (!a) { pinA = null; pinB = null; return false; }
    const b = pinB ? point(pinB.ref) : null;
    const list: Row[] = [];
    const tip = b ?? a;
    const tipRef = pinB && b ? pinB.ref : pinA.ref;
    if (b) {
      const m = measure(a, b);
      list.push([say('distance'), fmtUnits(m.dist)], [say('angle'), fmtAngle(m.angle)], [sayLine('slant'), fmtSlant(a, b)], [say('delta'), `${fmtDelta(m.dx)}, ${fmtDelta(m.dy)}`]);
    }
    const stems = thickRows(list, thicknessAt(cs, tipRef));
    across(list, cs, ed.glyph.width, tip, tipRef);
    show(say('measure'), list, tip, { a, b: b ?? undefined, stems });
    return true;
  };

  const dragView = (): boolean => {
    if (!drag || !held || !ed.draft || !ed.glyph || ed.grab || ed.tool.id !== 'select') return false;
    if (!alt && !(hold && dragShown)) return false;
    const p0 = point(drag.ref, drag.base), p1 = point(drag.ref, ed.draft);
    if (!p0 || !p1 || !sameShape(drag.base, ed.draft)) return false;
    dragShown = true;
    const list: Row[] = [];
    const m = measure(p0, p1);
    list.push([say('offset'), `${fmtDelta(m.dx)}, ${fmtDelta(m.dy)}`], [say('distance'), fmtUnits(m.dist)]);
    const stems = thickRows(list, thicknessAt(ed.draft, drag.ref), thicknessAt(drag.base, drag.ref));
    const sb0 = sidebearingsOf(withComponents(drag.base), drag.width), sb1 = sidebearingsOf(withComponents(ed.draft), ed.glyph.width);
    if (sb0 && sb1) list.push([say('sidebearings'), `${fmtUnits(sb1.left)}, ${fmtUnits(sb1.right)} (${fmtDelta(sb1.left - sb0.left)}, ${fmtDelta(sb1.right - sb0.right)})`]);
    across(list, ed.draft, ed.glyph.width, p1, drag.ref);
    show(say('dragging'), list, p1, { a: p0, b: p1, stems });
    return true;
  };

  const selectionView = (): boolean => {
    if (ed.sel.size < 2 || held || !ed.glyph) return false;
    const cs = ed.contours;
    const pts = selected(cs, ed.sel);
    const b = boundsOf(pts);
    if (!b) return false;
    const list: Row[] = [[say('size'), `${fmtUnits(b.x1 - b.x0)} × ${fmtUnits(b.y1 - b.y0)}`]];
    let a: XY | undefined, z: XY | undefined;
    const on = [...ed.sel].map(unkey).filter((r) => cs[r.c]?.[r.i] && isOn(cs[r.c][r.i]));
    if (ed.sel.size === 2 && on.length === 2) {
      a = cs[on[0].c][on[0].i]; z = cs[on[1].c][on[1].i];
      if (isInside(cs, (a.x + z.x) / 2, (a.y + z.y) / 2)) list.push([say('stem'), fmtUnits(measure(a, z).dist)]);
      else { a = undefined; z = undefined; }
    }
    show(say('selection'), list, { x: b.x0, y: b.y0 }, { a, b: z });
    return true;
  };

  const ruleView = (): boolean => {
    if (!rule?.b || ed.tool.id !== 'measure' || !ed.glyph) return false;
    const m = measure(rule.a, rule.b);
    if (m.dist < 0.5) return false;
    const a = rule.a, b = rule.b;
    const list: Row[] = [[say('distance'), fmtUnits(m.dist)], [say('angle'), fmtAngle(m.angle)], [sayLine('slant'), fmtSlant(a, b)], [say('delta'), `${fmtDelta(m.dx)}, ${fmtDelta(m.dy)}`]];
    if (rule.fixed) list.push([sayLine('constrained'), rule.fixed.label === 'italic' ? sayLine('italic', { angle: fmtAngle(italicAngle()) }) : fmtAngle(rule.fixed.label)]);
    const sa = sc(a), sb = sc(b);
    const dir = dirOf(a, b);
    const keep = [sa, sb];
    pills.add(sayLine('linePill', { dist: fmtUnits(m.dist), angle: fmtAngle(m.angle) }), sb, dir, keep, 'main');
    const runs = runsAlong(filled(), a, b);
    const crossTicks: XY[] = [];
    const acrossLines: Array<[XY, XY]> = [];
    runs.forEach((r, i) => {
      crossTicks.push(r.from, r.to);
      const f = sc(r.from), t = sc(r.to);
      const at = { x: (f.x + t.x) / 2, y: (f.y + t.y) / 2 };
      if (r.across) acrossLines.push([r.across.a, r.across.b]);
      pills.add(fmtUnits(r.across ? r.across.width : r.along), at, dir, [...keep, f, t]);
      if (i < ROWS - 8) list.push([sayLine('across', { n: i + 1 }), r.across ? sayLine('acrossValue', { across: fmtUnits(r.across.width), along: fmtUnits(r.along) }) : fmtUnits(r.along)]);
    });
    extraD.ends = seg(acrossLines);
    const tan = segmentAngleAt(ed.contours, b, ed.tol);
    if (tan) { list.push([sayLine('segment'), fmtAngle(tan.angle)]); const s = sc(tan.at); extraD.tan = tangentPath(s.x, s.y, tan.angle); }
    across(list, ed.contours, ed.glyph.width, null, null);
    show(say('measure'), list, b, { a, b, extra: crossTicks });
    return true;
  };

  const italicAngle = (): number => Number(ed.doc.italicAngle ?? 0) || 0;

  const quickView = (): boolean => {
    if (held || !at || !ed.glyph) return false;
    const inTool = ed.tool.id === 'measure';
    if (!inTool && !(alt && on && ed.tool.id !== 'hand')) return false;
    const p = { x: at.x, y: at.y }, sp = { x: at.sx, y: at.sy };
    const tan = segmentAngleAt(ed.contours, p, EDGE_PX / ed.camera.scale);
    if (tan) {
      const s = sc(tan.at);
      extraD.tan = tangentPath(s.x, s.y, tan.angle);
      const r = (tan.angle * Math.PI) / 180;
      pills.add(sayLine('segmentPill', { angle: fmtAngle(tan.angle) }), s, { x: Math.cos(r), y: -Math.sin(r) }, [s, sp], 'main');
      if (!inTool) altUsed = true;
      marksOnly({});
      return true;
    }
    const c = thickBand(filled(), p, [sp]);
    if (!c) return false;
    const ca = sc(c.a), cb = sc(c.b);
    const stroke = { x: c.a.x - (c.b.y - c.a.y), y: c.a.y + (c.b.x - c.a.x) };
    pills.add(sayLine('quickPill', { dist: fmtUnits(c.width), angle: fmtAngle(levelAngle(c.a, c.b)), slant: fmtSlant(c.a, stroke) }), sp, dirOf(c.a, c.b), [sp, ca, cb], 'main');
    if (!inTool) altUsed = true;
    marksOnly({ a: c.a, b: c.b });
    return true;
  };

  const update = (): void => {
    if (frame) { cancelAnimationFrame(frame); frame = 0; }
    const name = ed.isOpen && ed.glyph ? `${ed.glyph.master}\u0000${ed.glyph.name}` : '';
    if (name !== glyphName) { glyphName = name; clearPins(); lastHit = null; rule = null; drag = null; }
    if (!ed.isOpen || !ed.glyph) { hide(); return; }
    extraD = { centre: 'M0 0', ends: 'M0 0', tan: 'M0 0' };
    bands.begin();
    pills.begin(ed.camera.width, ed.camera.height);
    const shown = ruleView() || (on && (dragView() || hoverView())) || quickView() || (on && selectionView());
    bands.end();
    pills.end();
    if (!shown) hide();
  };
  const schedule = (): void => { if (!frame) frame = requestAnimationFrame(() => { frame = 0; update(); }); };

  const hitAt = (): Ref | null => (at ? hitPoint(ed.contours, at.x, at.y, ed.tol) : null);
  const hoverAt = (): void => {
    if (held || !at || ed.tool.id === 'hand') return;
    const hit = hitAt();
    if (alt) {
      if (!hit) return;
      altUsed = on;
      if (!pinA) pinA = { ref: hit };
      else if (key(hit) !== pointKey(pinA.ref)) pinB = { ref: hit };
      return;
    }
    if (!hit) { if (!hold) { pinA = null; pinB = null; } return; }
    if (lastHit && key(lastHit) !== key(hit)) { pinA = { ref: lastHit }; pinB = { ref: hit }; }
    lastHit = hit;
  };
  const clearPins = (): void => { pinA = null; pinB = null; };
  const snapEnd = (x: number, y: number): XY => { const h = hitPoint(ed.contours, x, y, ed.tol); const p = h ? point(h) : null; return p ? { x: p.x, y: p.y } : { x, y }; };
  const aimRule = (): void => {
    if (!rule?.raw) return;
    rule.fixed = shift ? constrain(rule.a, rule.raw, italicAngle()) : null;
    rule.b = rule.fixed ? rule.fixed.b : snapEnd(rule.raw.x, rule.raw.y);
  };

  ed.canvas.addEventListener('pointerdown', (e) => {
    clearPins();
    lastHit = null;
    if (e.button !== 0) return;
    held = true;
    dragShown = false;
    alt = e.altKey;
    const r = ed.canvas.getBoundingClientRect();
    const f = ed.camera.toFont(e.clientX - r.left, e.clientY - r.top);
    const base = ed.glyph?.contours ?? [];
    const hit = hitPoint(base, f.x, f.y, ed.tol);
    const seg = hit ? null : hitSegment(base, f.x, f.y, ed.tol);
    const ref = hit ?? (seg ? { c: seg.c, i: seg.from } : null);
    drag = ref && ed.tool.id === 'select' ? { ref, base: copyContours(base), width: ed.glyph?.width ?? 0 } : null;
    shift = e.shiftKey;
    rule = ed.tool.id === 'measure' ? { a: snapEnd(f.x, f.y), b: null, raw: null, fixed: null } : null;
    schedule();
  });
  ed.canvas.addEventListener('pointermove', (e) => {
    const r = ed.canvas.getBoundingClientRect();
    const sx = e.clientX - r.left, sy = e.clientY - r.top;
    const f = ed.camera.toFont(sx, sy);
    at = { x: f.x, y: f.y, sx, sy };
    alt = e.altKey;
    if (held && alt && drag && (on || ed.grab)) altUsed = true;
    shift = e.shiftKey;
    if (held && rule) { rule.raw = { x: f.x, y: f.y }; aimRule(); }
    hoverAt();
    schedule();
  });
  const lift = (): void => { if (!held) return; held = false; drag = null; dragShown = false; if (!hold) rule = null; schedule(); };
  ed.canvas.addEventListener('pointerup', lift);
  ed.canvas.addEventListener('pointercancel', lift);
  ed.canvas.addEventListener('pointerleave', () => { at = null; lastHit = null; if (!held && !hold) clearPins(); schedule(); });
  document.addEventListener('keydown', (e) => {
    if (!ed.isOpen) return;
    if (e.key === 'Alt') { if (!e.repeat) altUsed = false; if (!alt) { alt = true; clearPins(); hoverAt(); schedule(); } }
    else if (e.key === 'Shift' && !shift) { shift = true; if (held && rule) { aimRule(); schedule(); } }
    else if (e.key === 'Escape' && (pinA || pinB || rule)) { clearPins(); rule = null; schedule(); }
  }, true);
  window.addEventListener('keyup', (e) => {
    if (e.key === 'Shift' && shift) { shift = false; if (held && rule) { aimRule(); schedule(); } return; }
    if ((e.key !== 'Alt' && !e.code.startsWith('Alt')) || !ed.isOpen) return;
    alt = false;
    if (!hold) clearPins();
    schedule();
    if (!altUsed) return;
    altUsed = false;
    e.preventDefault();
    e.stopPropagation();
    document.documentElement.classList.remove('is-menu-mnemonics');
  }, true);
  window.addEventListener('blur', () => { alt = false; held = false; drag = null; if (!hold) clearPins(); schedule(); });
  ed.onRender(() => update());
  onSnapSettings((s) => { on = s.measure; hold = s.measureHold; if (!on) clearPins(); schedule(); });
}
