import { api } from '../../io/api';
import { el, escapeHtml, q, setAttr, setHidden, setText } from '../dom';
import { icon } from '../icons';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';
import { attrs, type ColourLayer, type Editor, svg } from './editor';

type PaintType = 'solid' | 'linear' | 'radial' | 'sweep';
type Pt = [number, number];
interface Stop { offset: number; palette: number; alpha: number }
interface Paint {
  type: PaintType; palette?: number; alpha?: number; stops?: Stop[]; extend?: string; start?: Pt; end?: Pt; startRadius?: number; endRadius?: number;
  centre?: Pt; startAngle?: number; endAngle?: number; transform?: number[]; composite?: string;
}
interface SvgElement { index: number; tag: string; id?: string; fill?: string; stroke?: string; 'stop-color'?: string }
interface Strike { size: number; width: number; height: number; png: string }
interface ColourRead { name: string; master: string; palette: string[]; layers: Array<ColourLayer & { paint?: Paint }>; varies: boolean; bitmaps: Strike[]; svg: { source: string; elements: SvgElement[]; viewBox: number[] | null } | null }

const TYPES: Array<[string, string, string]> = [['flat', 'Flat', 'paintFlat'], ['solid', 'Solid', 'paintSolid'], ['linear', 'Linear', 'paintLinear'], ['radial', 'Radial', 'paintRadial'], ['sweep', 'Sweep', 'paintSweep']];
const COMPOSITES = ['src_over', 'multiply', 'screen', 'overlay', 'darken', 'lighten', 'color_dodge', 'color_burn', 'hard_light', 'soft_light', 'difference', 'exclusion', 'hsl_hue', 'hsl_saturation', 'hsl_color', 'hsl_luminosity',
  'clear', 'src', 'dest', 'dest_over', 'src_in', 'dest_in', 'src_out', 'dest_out', 'src_atop', 'dest_atop', 'xor', 'plus'];
const BLEND: Record<string, string> = { multiply: 'multiply', screen: 'screen', overlay: 'overlay', darken: 'darken', lighten: 'lighten', color_dodge: 'color-dodge', color_burn: 'color-burn', hard_light: 'hard-light',
  soft_light: 'soft-light', difference: 'difference', exclusion: 'exclusion', hsl_hue: 'hue', hsl_saturation: 'saturation', hsl_color: 'color', hsl_luminosity: 'luminosity', plus: 'plus-lighter' };
const GEOMETRY: Record<string, string[]> = {
  linear: ['Start X', 'Start Y', 'End X', 'End Y', '', ''],
  radial: ['Start X', 'Start Y', 'End X', 'End Y', 'Start radius', 'End radius'],
  sweep: ['Centre X', 'Centre Y', 'Start angle', 'End angle', '', ''],
  none: ['X', 'Y', 'X', 'Y', 'Radius', 'Radius'],
};
const WEDGES = 90;
const SWEEP_REACH = 40000;
const HANDLE_REACH = [70, 96];
const SVG_NS = 'http://www.w3.org/2000/svg';
const PROPS = ['fill', 'stroke', 'stop-color'] as const;

const SECTION = `<section class="ui-insp-section ui-cp" data-part="paint"><h3 class="ui-insp-head">Paint</h3>
<div class="ui-swatches" data-cp="palette"></div>
<div class="ui-cp-layers" data-cp="layers" role="listbox" aria-label="Colour layers"><span class="ui-insp-note" data-cp="nolayers" title="Select contours, then make a colour layer">No colour layers yet</span></div>
<div class="ui-insp-buttons" data-cp="makebar"><button class="ui-btn" type="button" data-cp-do="layer">Make colour layer</button></div>
<div class="ui-seg ui-cp-types" data-cp="types">${TYPES.map(([id, label, ic]) => `<button class="ui-btn" type="button" data-ptype="${id}" title="${label}" aria-pressed="false">${icon(ic)}<span>${label}</span></button>`).join('')}</div>
<div class="ui-cp-bar" data-cp="bar" title="Click to add a stop; drag a stop to move it"><div class="ui-cp-bar-fill"></div></div>
<div class="ui-cp-stop is-head" aria-hidden="true"><span>Stop colour</span><span>Alpha %</span><span>At %</span><span></span></div>
<div class="ui-cp-stops" data-cp="stops"></div>
<div class="ui-insp-grid ui-cp-geo" data-cp="geo">${[0, 1, 2, 3, 4, 5].map((i) => `<label class="ui-insp-field"><span data-geo-label="${i}"></span><input class="ui-input" data-geo="${i}" inputmode="decimal" autocomplete="off"></label>`).join('')}</div>
<div class="ui-insp-grid"><label class="ui-insp-field"><span>Extend</span><select class="ui-input" data-cp="extend"><option value="pad">Pad</option><option value="repeat">Repeat</option><option value="reflect">Reflect</option></select></label>
<label class="ui-insp-field"><span>Composite</span><select class="ui-input" data-cp="composite">${COMPOSITES.map((c) => `<option value="${c}">${c === 'src_over' ? 'Normal' : c.replace(/_/g, ' ')}</option>`).join('')}</select></label></div>
<label class="ui-check" data-cp="scope-row"><input type="checkbox" data-cp="scope">This master only, so the paint varies over the axes</label>
<div class="ui-insp-note" data-cp="varies"></div>
<h3 class="ui-insp-head">Bitmap strikes</h3>
<div class="ui-cp-list" data-cp="strikes"><span class="ui-insp-note" data-cp="nostrikes">No bitmaps. A strike is a PNG for one size in pixels per em.</span></div>
<div class="ui-insp-grid"><label class="ui-insp-field"><span>Pixels per em</span><input class="ui-input" data-cp="ppem" inputmode="numeric" autocomplete="off" value="64"></label><button class="ui-btn" type="button" data-cp-do="png">${icon('bitmap')}<span>Import PNG</span></button></div>
<label class="ui-check"><input type="checkbox" data-cp="showbitmap" checked>Show the bitmap behind the outline</label>
<h3 class="ui-insp-head">SVG source</h3>
<div class="ui-cp-list" data-cp="svgels"><span class="ui-insp-note" data-cp="nosvg">No SVG source. Give the glyph one to build it into the SVG table.</span></div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-cp-do="svg">${icon('svgSource')}<span>Replace SVG</span></button><button class="ui-btn" type="button" data-cp-do="nosvg">Remove</button></div>
<label class="ui-check"><input type="checkbox" data-cp="showsvg" checked>Show the SVG as a layer on the canvas</label>
<input type="file" accept="image/png" hidden data-cp="pngfile"><input type="file" accept=".svg,image/svg+xml" hidden data-cp="svgfile"></section>`;

const clone = <T>(v: T): T => JSON.parse(JSON.stringify(v)) as T;
const isGradient = (p: Paint | null | undefined): boolean => !!p && p.type !== 'solid';
const hex2 = (n: number): string => Math.round(Math.max(0, Math.min(1, n)) * 255).toString(16).padStart(2, '0');

function apply(m: number[] | undefined, x: number, y: number): Pt {
  if (!m) return [x, y];
  return [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]];
}

function invert(m: number[] | undefined, x: number, y: number): Pt {
  if (!m) return [x, y];
  const det = m[0] * m[3] - m[1] * m[2];
  if (Math.abs(det) < 1e-9) return [x, y];
  const dx = x - m[4], dy = y - m[5];
  return [(m[3] * dx - m[2] * dy) / det, (-m[1] * dx + m[0] * dy) / det];
}

export function mountColourPanel(ed: Editor): void {
  const insp = q(ed.section, '.ui-insp');
  const section = el(SECTION);
  insp.append(section);
  const part = <T extends HTMLElement = HTMLElement>(n: string): T => q<T>(section, `[data-cp="${n}"]`);
  const paletteBox = part('palette');
  const layerBox = part('layers');
  const stopsBox = part('stops');
  const bar = part('bar');
  const barFill = q(bar, '.ui-cp-bar-fill');
  const geoInputs = [0, 1, 2, 3, 4, 5].map((i) => q<HTMLInputElement>(section, `[data-geo="${i}"]`));
  const geoLabels = [0, 1, 2, 3, 4, 5].map((i) => q(section, `[data-geo-label="${i}"]`));
  const extendSel = part<HTMLSelectElement>('extend');
  const compositeSel = part<HTMLSelectElement>('composite');
  const scope = part<HTMLInputElement>('scope');
  const strikesBox = part('strikes');
  const svgBox = part('svgels');
  const pngFile = part<HTMLInputElement>('pngfile');
  const svgFile = part<HTMLInputElement>('svgfile');

  const defs = svg('defs');
  ed.canvas.insertBefore(defs, ed.canvas.firstChild);
  const font = ed.fontLayer;
  const bitmapLayer = svg('g', { class: 'ui-cp-bitmap', 'data-layer': 'bitmap' });
  const bitmapImage = svg('image', { preserveAspectRatio: 'none', transform: 'scale(1 -1)', visibility: 'hidden' });
  bitmapLayer.appendChild(bitmapImage);
  font.insertBefore(bitmapLayer, q(font, '[data-layer="components"]'));
  const svgLayer = svg('g', { class: 'ui-cp-svg', 'data-layer': 'svg-source' });
  const svgImage = svg('image', { preserveAspectRatio: 'none', transform: 'scale(1 -1)', visibility: 'hidden' });
  svgLayer.appendChild(svgImage);
  q(font, '[data-layer="colour"]').after(svgLayer);
  const overlay = q<SVGGElement>(ed.canvas, '[data-layer="overlay"]');
  const handleLayer = svg('g', { class: 'ui-cp-handles', display: 'none' });
  const handleLine = svg('line', { class: 'ui-cp-handle-line' });
  const handleArc = svg('path', { class: 'ui-cp-handle-line', d: 'M0 0' });
  const handles = ['h0', 'h1', 'h2'].map((h) => svg('circle', { class: 'ui-cp-handle', r: 6, 'data-h': h }));
  handleLayer.append(handleLine, handleArc, ...handles);
  overlay.appendChild(handleLayer);

  let data: ColourRead | null = null;
  let loaded = '';
  let token = 0;
  let current = 0;
  let selStop = 0;
  let draft: { layer: number; paint: Paint } | null = null;
  let drag: { h: string; id: number } | null = null;
  let barDrag: { stop: number; id: number } | null = null;
  const swatches: HTMLInputElement[] = [];
  const layerButtons: HTMLButtonElement[] = [];
  const stopRows: Array<{ box: HTMLElement; pal: HTMLSelectElement; alpha: HTMLInputElement; offset: HTMLInputElement; remove: HTMLButtonElement }> = [];
  const markers: HTMLElement[] = [];
  const strikeRows: Array<{ box: HTMLElement; text: HTMLElement; remove: HTMLButtonElement }> = [];
  const svgRows: Array<{ box: HTMLElement; text: HTMLElement; inputs: HTMLInputElement[] }> = [];
  const gradients = new Map<string, SVGElement>();
  const probe = document.createElement('canvas').getContext('2d');

  const palette = (): string[] => (data?.palette.length ? data.palette : ed.doc.iconStyle?.palettes[0] ?? ['#000000']);
  const upToDate = (): boolean => !!data && !!ed.glyph && data.name === ed.glyph.name && data.master === ed.glyph.master;
  const colourOf = (k: number, alpha = 1): string => `${palette()[k] ?? '#000000'}${alpha < 1 ? hex2(alpha) : ''}`;
  const layers = (): Array<ColourLayer & { paint?: Paint }> => (ed.glyph?.layers ?? []) as Array<ColourLayer & { paint?: Paint }>;
  const paintOf = (i: number): Paint | null => (draft && draft.layer === i ? draft.paint : (layers()[i]?.paint ?? null));
  const asHex = (v: string): string => {
    if (/^#[0-9a-f]{6}$/i.test(v)) return v.toLowerCase();
    if (!probe || !v || v === 'inherit' || v === 'none' || v.startsWith('url(')) return '#000000';
    probe.fillStyle = '#000000';
    probe.fillStyle = v;
    return /^#[0-9a-f]{6}$/i.test(probe.fillStyle) ? probe.fillStyle : '#000000';
  };

  const gradientNode = (kind: 'linearGradient' | 'radialGradient' | 'pattern', i: number): SVGElement => {
    const id = `fm-paint-${kind}-${i}`;
    let n = gradients.get(id);
    if (!n) { n = svg(kind, { id }); defs.appendChild(n); gradients.set(id, n); }
    return n;
  };

  const setStops = (node: SVGElement, p: Paint): void => {
    const stops = p.stops ?? [];
    while (node.childElementCount > stops.length) node.lastElementChild?.remove();
    while (node.childElementCount < stops.length) node.appendChild(document.createElementNS(SVG_NS, 'stop'));
    stops.forEach((s, k) => attrs(node.children[k], { offset: s.offset, 'stop-color': colourOf(s.palette), 'stop-opacity': s.alpha }));
  };

  const sweepColour = (p: Paint, t: number): string => {
    const st = p.stops ?? [];
    if (!st.length) return '#000000';
    if (t <= st[0].offset) return colourOf(st[0].palette, st[0].alpha);
    for (let k = 1; k < st.length; k++) {
      if (t <= st[k].offset) {
        const a = st[k - 1], b = st[k];
        const u = b.offset > a.offset ? (t - a.offset) / (b.offset - a.offset) : 0;
        const ca = asHex(palette()[a.palette] ?? '#000000'), cb = asHex(palette()[b.palette] ?? '#000000');
        const mix = (o: number): string => hex2((parseInt(ca.slice(o, o + 2), 16) * (1 - u) + parseInt(cb.slice(o, o + 2), 16) * u) / 255);
        return `#${mix(1)}${mix(3)}${mix(5)}${hex2(a.alpha * (1 - u) + b.alpha * u)}`;
      }
    }
    const last = st[st.length - 1];
    return colourOf(last.palette, last.alpha);
  };

  const fillFor = (l: ColourLayer, i: number): string => {
    const p = paintOf(i);
    if (!p) return l.colour;
    if (p.type === 'solid') return colourOf(p.palette ?? 0, p.alpha ?? 1);
    const tr = p.transform ? `matrix(${p.transform.join(' ')})` : '';
    if (p.type === 'linear') {
      const n = gradientNode('linearGradient', i);
      attrs(n, { gradientUnits: 'userSpaceOnUse', spreadMethod: p.extend ?? 'pad', x1: p.start![0], y1: p.start![1], x2: p.end![0], y2: p.end![1], gradientTransform: tr });
      setStops(n, p);
      return `url(#${n.id})`;
    }
    if (p.type === 'radial') {
      const n = gradientNode('radialGradient', i);
      attrs(n, { gradientUnits: 'userSpaceOnUse', spreadMethod: p.extend ?? 'pad', fx: p.start![0], fy: p.start![1], fr: p.startRadius ?? 0, cx: p.end![0], cy: p.end![1], r: p.endRadius ?? 0, gradientTransform: tr });
      setStops(n, p);
      return `url(#${n.id})`;
    }
    const n = gradientNode('pattern', i);
    const [cx, cy] = p.centre ?? [0, 0];
    attrs(n, { patternUnits: 'userSpaceOnUse', x: cx - SWEEP_REACH, y: cy - SWEEP_REACH, width: SWEEP_REACH * 2, height: SWEEP_REACH * 2, patternTransform: tr });
    while (n.childElementCount < WEDGES) n.appendChild(document.createElementNS(SVG_NS, 'path'));
    const a0 = p.startAngle ?? 0, a1 = p.endAngle ?? 360;
    const span = a1 - a0;
    for (let k = 0; k < WEDGES; k++) {
      const s = (k / WEDGES) * 360, e = ((k + 1) / WEDGES) * 360 + 0.4;
      const mid = (k + 0.5) / WEDGES * 360;
      const t = span ? (mid - a0) / span : 0;
      const r = SWEEP_REACH;
      const ox = SWEEP_REACH, oy = SWEEP_REACH;
      const rad = (d: number): number => (d * Math.PI) / 180;
      attrs(n.children[k], { d: `M${ox} ${oy}L${ox + r * Math.cos(rad(s))} ${oy + r * Math.sin(rad(s))}L${ox + r * Math.cos(rad(e))} ${oy + r * Math.sin(rad(e))}Z`, fill: sweepColour(p, Math.max(0, Math.min(1, t))) });
    }
    return `url(#${n.id})`;
  };
  ed.colourFill = fillFor;

  const blendModes = (): void => {
    const nodes = q(ed.canvas, '[data-layer="colour"]').children;
    layers().forEach((_, i) => {
      const node = nodes[i] as SVGElement | undefined;
      if (!node) return;
      const mode = i > 0 ? BLEND[paintOf(i)?.composite ?? ''] ?? '' : '';
      if (node.style.mixBlendMode !== mode) node.style.mixBlendMode = mode;
    });
  };

  const paintSources = (): void => {
    const upm = ed.upm, asc = ed.ascender, desc = ed.descender;
    const strikes = upToDate() ? data!.bitmaps : [];
    const strike = strikes.length && part<HTMLInputElement>('showbitmap').checked ? strikes[strikes.length - 1] : null;
    if (strike) {
      const k = upm / strike.size;
      const h = strike.height * k;
      attrs(bitmapImage, { href: strike.png, x: 0, y: -(desc + h), width: strike.width * k, height: h, visibility: 'visible' });
    } else attrs(bitmapImage, { visibility: 'hidden' });
    const source = upToDate() ? data!.svg : null;
    const vb = source?.viewBox;
    if (source && vb && part<HTMLInputElement>('showsvg').checked) {
      const k = (asc - desc) / vb[3];
      attrs(svgImage, { href: `data:image/svg+xml;charset=utf-8,${encodeURIComponent(source.source)}`, x: 0, y: -asc, width: vb[2] * k, height: vb[3] * k, visibility: 'visible' });
    } else attrs(svgImage, { visibility: 'hidden' });
  };

  const handlePoints = (p: Paint): { pts: Pt[]; line: [Pt, Pt]; arc: string } => {
    const m = p.transform;
    const s = ed.camera.scale || 1;
    if (p.type === 'linear') {
      const a = apply(m, ...p.start!), b = apply(m, ...p.end!);
      return { pts: [a, b], line: [a, b], arc: '' };
    }
    if (p.type === 'radial') {
      const a = apply(m, ...p.start!), b = apply(m, ...p.end!), r = apply(m, p.end![0] + (p.endRadius ?? 0), p.end![1]);
      return { pts: [a, b, r], line: [a, b], arc: '' };
    }
    const c = p.centre ?? [0, 0];
    const at = (deg: number, reach: number): Pt => apply(m, c[0] + (reach / s) * Math.cos((deg * Math.PI) / 180), c[1] + (reach / s) * Math.sin((deg * Math.PI) / 180));
    const a0 = p.startAngle ?? 0, a1 = p.endAngle ?? 360;
    const arc: Pt[] = [];
    for (let k = 0; k <= 48; k++) arc.push(at(a0 + ((a1 - a0) * k) / 48, HANDLE_REACH[0]));
    const scr = arc.map(([x, y]) => ed.camera.toScreen(x, y));
    return { pts: [apply(m, c[0], c[1]), at(a0, HANDLE_REACH[0]), at(a1, HANDLE_REACH[1])], line: [apply(m, c[0], c[1]), at(a1, HANDLE_REACH[1])], arc: `M${scr.map((v) => `${v.x} ${v.y}`).join('L')}` };
  };

  const paintHandles = (): void => {
    const p = paintOf(current);
    if (!ed.isOpen || !isGradient(p) || ed.mode === 'preview') { attrs(handleLayer, { display: 'none' }); return; }
    const { pts, line, arc } = handlePoints(p!);
    const a = ed.camera.toScreen(...line[0]), b = ed.camera.toScreen(...line[1]);
    attrs(handleLine, { x1: a.x, y1: a.y, x2: b.x, y2: b.y });
    attrs(handleArc, { d: arc || 'M0 0' });
    handles.forEach((h, k) => {
      const pt = pts[k];
      if (!pt) { attrs(h, { visibility: 'hidden' }); return; }
      const s = ed.camera.toScreen(...pt);
      attrs(h, { cx: s.x, cy: s.y, visibility: 'visible', class: `ui-cp-handle${drag?.h === h.dataset.h ? ' is-active' : ''}` });
    });
    attrs(handleLayer, { display: 'inline' });
  };

  const geometry = (p: Paint | null): Array<number | null> => {
    if (!p || p.type === 'solid') return [null, null, null, null, null, null];
    if (p.type === 'linear') return [p.start![0], p.start![1], p.end![0], p.end![1], null, null];
    if (p.type === 'radial') return [p.start![0], p.start![1], p.end![0], p.end![1], p.startRadius ?? 0, p.endRadius ?? 0];
    return [p.centre![0], p.centre![1], p.startAngle ?? 0, p.endAngle ?? 360, null, null];
  };

  const setValue = (i: HTMLInputElement | HTMLSelectElement, v: string): void => { if (document.activeElement !== i && i.value !== v) i.value = v; };
  const options = (sel: HTMLSelectElement): void => {
    const pal = palette();
    const want = pal.join(',');
    if (sel.dataset.opts === want) return;
    sel.dataset.opts = want;
    sel.replaceChildren(...pal.map((c, k) => el<HTMLOptionElement>(`<option value="${k}">${k} ${escapeHtml(c)}</option>`)));
  };

  const paintPanel = (): void => {
    const g = ed.glyph;
    if (!g || !upToDate()) return;
    const icons = ed.doc.kind === 'icons';
    const ls = layers();
    if (current >= ls.length) current = Math.max(0, ls.length - 1);
    const pal = palette();
    setHidden(paletteBox, icons);
    setHidden(part('makebar'), icons);
    while (swatches.length < pal.length + 1) {
      const s = el<HTMLInputElement>('<input type="color" class="ui-swatch" aria-label="Palette colour">');
      paletteBox.append(s);
      swatches.push(s);
    }
    swatches.forEach((s, i) => {
      setHidden(s, i > pal.length);
      s.dataset.index = String(i);
      s.classList.toggle('is-add', i === pal.length);
      s.title = i === pal.length ? 'Add a colour' : `Colour ${i}: ${pal[i]}`;
      if (pal[i] && document.activeElement !== s && s.value !== pal[i]) s.value = pal[i];
    });
    setHidden(part('nolayers'), ls.length > 0);
    while (layerButtons.length < ls.length) {
      const b = el<HTMLButtonElement>('<button class="ui-cp-layer" type="button" role="option"><span class="ui-cp-chip"></span><span class="ui-cp-layer-name"></span></button>');
      layerBox.append(b);
      layerButtons.push(b);
    }
    layerButtons.forEach((b, i) => {
      const l = ls[i];
      setHidden(b, !l);
      if (!l) return;
      b.dataset.layer = String(i);
      setAttr(b, 'aria-selected', String(i === current));
      const p = paintOf(i);
      setText(q(b, '.ui-cp-layer-name'), `${i} ${p ? p.type : 'flat'}`);
      const chip = q(b, '.ui-cp-chip');
      const bg = p && p.stops ? `linear-gradient(90deg, ${p.stops.map((s) => `${colourOf(s.palette, s.alpha)} ${Math.round(s.offset * 100)}%`).join(', ')})` : p ? colourOf(p.palette ?? 0, p.alpha ?? 1) : l.colour;
      if (chip.style.background !== bg) chip.style.background = bg;
    });
    const p = paintOf(current);
    const have = ls.length > 0;
    const kind = p ? p.type : 'flat';
    part('types').querySelectorAll<HTMLButtonElement>('[data-ptype]').forEach((b) => { setAttr(b, 'aria-pressed', String(have && b.dataset.ptype === kind)); b.disabled = !have; });
    const stops = p?.stops ?? (p?.type === 'solid' ? [{ offset: 0, palette: p.palette ?? 0, alpha: p.alpha ?? 1 }] : []);
    if (selStop >= stops.length) selStop = 0;
    const grad = isGradient(p);
    bar.classList.toggle('is-off', !grad);
    const bg = stops.length ? `linear-gradient(90deg, ${(stops.length === 1 ? [stops[0], { ...stops[0], offset: 1 }] : stops).map((s) => `${colourOf(s.palette, s.alpha)} ${Math.round(s.offset * 1000) / 10}%`).join(', ')})` : 'none';
    if (barFill.style.backgroundImage !== bg) barFill.style.backgroundImage = bg;
    while (markers.length < stops.length) { const m = el('<span class="ui-cp-marker"></span>'); bar.append(m); markers.push(m); }
    markers.forEach((m, k) => {
      const s = stops[k];
      setHidden(m, !s || !grad);
      if (!s) return;
      m.dataset.stop = String(k);
      const left = `${s.offset * 100}%`;
      if (m.style.left !== left) m.style.left = left;
      m.classList.toggle('is-current', k === selStop);
      m.style.setProperty('--stop-colour', colourOf(s.palette));
    });
    while (stopRows.length < stops.length) {
      const box = el(`<div class="ui-cp-stop"><select class="ui-input" aria-label="Stop colour"></select><input class="ui-input" data-s="alpha" inputmode="decimal" autocomplete="off" aria-label="Alpha percent"><input class="ui-input" data-s="offset" inputmode="decimal" autocomplete="off" aria-label="Stop position percent"><button class="ui-icon-btn" type="button" title="Remove stop" aria-label="Remove stop">${icon('close')}</button></div>`);
      stopsBox.append(box);
      stopRows.push({ box, pal: q<HTMLSelectElement>(box, 'select'), alpha: q<HTMLInputElement>(box, '[data-s="alpha"]'), offset: q<HTMLInputElement>(box, '[data-s="offset"]'), remove: q<HTMLButtonElement>(box, 'button') });
    }
    stopRows.forEach((r, k) => {
      const s = stops[k];
      setHidden(r.box, !s);
      if (!s) return;
      r.box.dataset.stop = String(k);
      r.box.classList.toggle('is-current', grad && k === selStop);
      r.box.style.setProperty('--stop-colour', colourOf(s.palette));
      options(r.pal);
      setValue(r.pal, String(s.palette));
      setValue(r.alpha, String(Math.round(s.alpha * 1000) / 10));
      setValue(r.offset, String(Math.round(s.offset * 1000) / 10));
      r.offset.disabled = !grad;
      r.remove.disabled = !grad || stops.length <= 2;
    });
    const labels = GEOMETRY[grad ? p!.type : 'none'];
    const values = geometry(p);
    geoInputs.forEach((inp, k) => {
      setText(geoLabels[k], labels[k] || GEOMETRY.none[k]);
      inp.disabled = values[k] === null;
      setValue(inp, values[k] === null ? '' : String(Math.round((values[k] as number) * 100) / 100));
    });
    extendSel.disabled = !grad;
    setValue(extendSel, p?.extend ?? 'pad');
    compositeSel.disabled = !p || current === 0;
    setValue(compositeSel, p?.composite ?? 'src_over');
    const many = (ed.doc.masters?.length ?? 1) > 1;
    scope.disabled = !many || !p;
    setText(part('varies'), many ? (data?.varies ? 'Paints differ between masters: the build makes them variable (COLRv1).' : 'Paints are the same in every master.') : '');
    const strikes = data?.bitmaps ?? [];
    setHidden(part('nostrikes'), strikes.length > 0);
    while (strikeRows.length < strikes.length) {
      const box = el(`<div class="ui-cp-row"><span class="ui-insp-note"></span><button class="ui-icon-btn" type="button" title="Remove strike" aria-label="Remove strike">${icon('delete')}</button></div>`);
      strikesBox.append(box);
      strikeRows.push({ box, text: q(box, 'span'), remove: q<HTMLButtonElement>(box, 'button') });
    }
    strikeRows.forEach((r, k) => {
      const s = strikes[k];
      setHidden(r.box, !s);
      if (!s) return;
      r.remove.dataset.size = String(s.size);
      setText(r.text, `${s.size} px per em · ${s.width} × ${s.height}`);
    });
    const els = data?.svg?.elements ?? [];
    setHidden(part('nosvg'), !!data?.svg);
    while (svgRows.length < els.length) {
      const box = el(`<div class="ui-cp-row"><span class="ui-insp-note"></span>${PROPS.map((pr) => `<input type="color" class="ui-swatch" data-prop="${pr}" aria-label="${pr}">`).join('')}</div>`);
      svgBox.append(box);
      svgRows.push({ box, text: q(box, 'span'), inputs: [...box.querySelectorAll<HTMLInputElement>('input')] });
    }
    svgRows.forEach((r, k) => {
      const e = els[k];
      setHidden(r.box, !e);
      if (!e) return;
      r.box.dataset.element = String(e.index);
      setText(r.text, `${e.tag}${e.id ? ` #${e.id}` : ''}`);
      r.inputs.forEach((inp) => {
        const prop = inp.dataset.prop as (typeof PROPS)[number];
        const v = e[prop];
        const show = prop === 'stop-color' ? e.tag === 'stop' : prop === 'fill' ? e.tag !== 'stop' : !!v;
        setHidden(inp, !show);
        inp.title = `${prop}: ${v ?? 'not set'}`;
        if (show && document.activeElement !== inp) { const hx = asHex(v ?? ''); if (inp.value !== hx) inp.value = hx; }
      });
    });
  };

  const refresh = async (): Promise<void> => {
    const g = ed.glyph;
    if (!g) return;
    const mine = ++token;
    try {
      const r = (await api.run('colour.read', { name: g.name, master: g.master })) as { result?: ColourRead };
      if (mine !== token || !r.result) return;
      data = r.result;
      loaded = `${g.name}|${g.master}`;
    } catch {
      if (mine !== token) return;
      data = { name: g.name, master: g.master, palette: [], layers: [], varies: false, bitmaps: [], svg: null };
    }
    paintPanel();
    paintSources();
    ed.invalidate('glyph');
  };

  ed.onRender((what) => {
    const g = ed.glyph;
    if (!g) return;
    if (what.has('glyph') && loaded !== `${g.name}|${g.master}`) { loaded = `${g.name}|${g.master}`; draft = null; current = 0; void refresh(); }
    if (what.has('glyph')) { blendModes(); paintPanel(); }
    if (what.has('glyph') || what.has('view') || what.has('metrics')) paintSources();
    if (what.has('glyph') || what.has('overlay') || what.has('view')) paintHandles();
  });
  projectStore.onChange(({ kind, names }) => {
    const g = ed.glyph;
    if (!ed.isOpen || !g) return;
    if (kind === 'all' || (kind === 'glyphs' && names.has(g.name))) void refresh();
  });

  const commit = async (layer: number, p: Paint | null, keep = false): Promise<void> => {
    const g = ed.glyph;
    if (!g) return;
    draft = p ? { layer, paint: p } : null;
    ed.renderNow('glyph', 'overlay');
    try {
      await api.run('colour.set_paint', { name: g.name, layer, paint: p ? JSON.stringify(p) : '', master: scope.checked && !scope.disabled ? g.master : '' });
      await ed.load(g.name);
    } catch (err) { noticeError(err); }
    if (!keep) draft = null;
    ed.invalidate('glyph', 'overlay');
  };

  const box = (): { x0: number; y0: number; x1: number; y1: number } => {
    const g = ed.glyph;
    return { x0: 0, y0: ed.descender, x1: Math.max(1, g?.width ?? ed.upm), y1: ed.ascender };
  };

  const fresh = (type: PaintType, was: Paint | null): Paint => {
    const l = layers()[current];
    const base = l ? l.palette : 0;
    const stops = was?.stops ? clone(was.stops) : [{ offset: 0, palette: base, alpha: 1 }, { offset: 1, palette: (base + 1) % Math.max(1, palette().length), alpha: 1 }];
    const b = box();
    const cx = Math.round((b.x0 + b.x1) / 2), cy = Math.round((b.y0 + b.y1) / 2);
    const extra = { ...(was?.transform ? { transform: was.transform } : {}), ...(was?.composite ? { composite: was.composite } : {}) };
    if (type === 'solid') return { type, palette: was?.stops?.[0]?.palette ?? base, alpha: 1, ...extra };
    if (type === 'linear') return { type, stops, extend: was?.extend ?? 'pad', start: [Math.round(b.x0), Math.round(b.y0)], end: [Math.round(b.x1), Math.round(b.y1)], ...extra };
    if (type === 'radial') return { type, stops, extend: was?.extend ?? 'pad', start: [cx, cy], startRadius: 0, end: [cx, cy], endRadius: Math.round(Math.min(b.x1 - b.x0, b.y1 - b.y0) / 2), ...extra };
    return { type, stops, extend: was?.extend ?? 'pad', centre: [cx, cy], startAngle: 0, endAngle: 360, ...extra };
  };

  const edit = (fn: (p: Paint) => void): void => {
    const p = paintOf(current);
    if (!p) return;
    const next = clone(p);
    fn(next);
    if (next.stops) next.stops.sort((a, b) => a.offset - b.offset);
    void commit(current, next);
  };

  section.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target instanceof HTMLInputElement) { e.preventDefault(); e.target.blur(); } e.stopPropagation(); });
  section.addEventListener('click', (e) => {
    const t = e.target as HTMLElement;
    const layerBtn = t.closest<HTMLElement>('.ui-cp-layer');
    if (layerBtn?.dataset.layer) { current = Number(layerBtn.dataset.layer); selStop = 0; paintPanel(); paintHandles(); return; }
    const type = t.closest<HTMLButtonElement>('[data-ptype]');
    if (type && !type.disabled) {
      const was = paintOf(current);
      const want = type.dataset.ptype!;
      if ((was?.type ?? 'flat') === want) return;
      void commit(current, want === 'flat' ? null : fresh(want as PaintType, was));
      return;
    }
    const swatch = t.closest<HTMLInputElement>('.ui-swatch.is-add');
    if (swatch) return;
    const stopRow = t.closest<HTMLElement>('.ui-cp-stop');
    if (stopRow?.dataset.stop) {
      selStop = Number(stopRow.dataset.stop);
      if (t.closest('button')) { const k = selStop; selStop = 0; edit((p) => { if (p.stops && p.stops.length > 2) p.stops.splice(k, 1); }); return; }
      paintPanel();
      return;
    }
    const strike = t.closest<HTMLButtonElement>('[data-size]');
    if (strike && ed.glyph) { void api.run('colour.remove_bitmap', { name: ed.glyph.name, size: Number(strike.dataset.size) }).then(refresh, noticeError); return; }
    const act = t.closest<HTMLElement>('[data-cp-do]');
    if (!act || !ed.glyph) return;
    const g = ed.glyph;
    if (act.dataset.cpDo === 'png') pngFile.click();
    else if (act.dataset.cpDo === 'svg') svgFile.click();
    else if (act.dataset.cpDo === 'nosvg') void api.run('colour.remove_svg', { name: g.name }).then(refresh, noticeError);
    else if (act.dataset.cpDo === 'layer') {
      const which = [...new Set([...ed.sel].map((k) => Number(k.split(':')[0])))].sort((a, b) => a - b);
      void api.run('icon.add_layer', { name: g.name, contours: which.join(','), colour: '0', master: g.master }).then(() => { ed.sel.clear(); return ed.load(g.name); }, noticeError);
    }
  });

  section.addEventListener('change', (e) => {
    const t = e.target as HTMLInputElement | HTMLSelectElement;
    const g = ed.glyph;
    if (!g) return;
    const num = (v: string): number | null => { const n = Number(v.replace(',', '.')); return v.trim() && Number.isFinite(n) ? n : null; };
    if (t.classList.contains('ui-swatch') && t.parentElement === paletteBox) {
      const pal = [...palette()];
      const i = Number(t.dataset.index);
      if (i === pal.length) pal.push(t.value); else pal[i] = t.value;
      void api.run('icon.set_palette', { colours: JSON.stringify(pal), palette: 0 }).then(refresh, noticeError);
      return;
    }
    const svgRow = t.closest<HTMLElement>('[data-element]');
    if (svgRow && t instanceof HTMLInputElement && t.dataset.prop) {
      void api.run('colour.set_svg_colour', { name: g.name, element: Number(svgRow.dataset.element), colour: t.value, property: t.dataset.prop }).then(refresh, noticeError);
      return;
    }
    const stopRow = t.closest<HTMLElement>('.ui-cp-stop');
    if (stopRow?.dataset.stop) {
      const k = Number(stopRow.dataset.stop);
      selStop = k;
      edit((p) => {
        if (p.type === 'solid') {
          if (t instanceof HTMLSelectElement) p.palette = Number(t.value);
          else if (t.dataset.s === 'alpha') { const v = num(t.value); if (v !== null) p.alpha = Math.max(0, Math.min(1, v / 100)); }
          return;
        }
        const s = p.stops?.[k];
        if (!s) return;
        if (t instanceof HTMLSelectElement) s.palette = Number(t.value);
        else { const v = num(t.value); if (v !== null) { if (t.dataset.s === 'alpha') s.alpha = Math.max(0, Math.min(1, v / 100)); else s.offset = Math.max(0, Math.min(1, v / 100)); } }
      });
      return;
    }
    if (t.dataset.geo) {
      const k = Number(t.dataset.geo);
      const v = num(t.value);
      if (v === null) return;
      edit((p) => {
        if (p.type === 'linear') { if (k < 2) p.start![k] = Math.round(v); else if (k < 4) p.end![k - 2] = Math.round(v); }
        else if (p.type === 'radial') { if (k < 2) p.start![k] = Math.round(v); else if (k < 4) p.end![k - 2] = Math.round(v); else if (k === 4) p.startRadius = Math.max(0, Math.round(v)); else p.endRadius = Math.max(0, Math.round(v)); }
        else if (p.type === 'sweep') { if (k < 2) p.centre![k] = Math.round(v); else if (k === 2) p.startAngle = Math.max(-360, Math.min(360, v)); else if (k === 3) p.endAngle = Math.max(-360, Math.min(360, v)); }
      });
      return;
    }
    if (t === extendSel) { edit((p) => { p.extend = extendSel.value; }); return; }
    if (t === compositeSel) { edit((p) => { if (compositeSel.value === 'src_over') delete p.composite; else p.composite = compositeSel.value; }); return; }
    if (t.dataset.cp === 'showbitmap' || t.dataset.cp === 'showsvg') { paintSources(); return; }
    if (t === pngFile) {
      const file = pngFile.files?.[0];
      pngFile.value = '';
      const size = Math.round(num(part<HTMLInputElement>('ppem').value) ?? 64);
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => void api.run('colour.set_bitmap', { name: g.name, size, image: String(reader.result) }).then(refresh, noticeError);
      reader.readAsDataURL(file);
      return;
    }
    if (t === svgFile) {
      const file = svgFile.files?.[0];
      svgFile.value = '';
      if (file) void file.text().then((text) => api.run('colour.set_svg', { name: g.name, svg: text })).then(refresh, noticeError);
    }
  });

  const barOffset = (clientX: number): number => {
    const r = bar.getBoundingClientRect();
    return Math.max(0, Math.min(1, (clientX - r.left) / Math.max(1, r.width)));
  };
  bar.addEventListener('pointerdown', (e) => {
    const p = paintOf(current);
    if (!isGradient(p) || e.button !== 0) return;
    const m = (e.target as HTMLElement).closest<HTMLElement>('.ui-cp-marker');
    if (m?.dataset.stop) {
      selStop = Number(m.dataset.stop);
      draft = { layer: current, paint: clone(p!) };
      barDrag = { stop: selStop, id: e.pointerId };
      bar.setPointerCapture(e.pointerId);
      paintPanel();
      return;
    }
    const at = Math.round(barOffset(e.clientX) * 1000) / 1000;
    const st = p!.stops ?? [];
    if (st.length >= 32) return;
    const near = st.reduce((best, s) => (Math.abs(s.offset - at) < Math.abs(best.offset - at) ? s : best), st[0]);
    edit((x) => { x.stops!.push({ offset: at, palette: near.palette, alpha: near.alpha }); });
  });
  bar.addEventListener('pointermove', (e) => {
    if (!barDrag || !draft || e.pointerId !== barDrag.id) return;
    const s = draft.paint.stops?.[barDrag.stop];
    if (!s) return;
    s.offset = Math.round(barOffset(e.clientX) * 1000) / 1000;
    paintPanel();
    ed.renderNow('glyph');
  });
  const barUp = (e: PointerEvent): void => {
    if (!barDrag || e.pointerId !== barDrag.id) return;
    barDrag = null;
    if (draft) { const p = clone(draft.paint); p.stops?.sort((a, b) => a.offset - b.offset); void commit(current, p); }
  };
  bar.addEventListener('pointerup', barUp);
  bar.addEventListener('pointercancel', barUp);

  const fontPoint = (e: PointerEvent): Pt => {
    const r = ed.canvas.getBoundingClientRect();
    const f = ed.camera.toFont(e.clientX - r.left, e.clientY - r.top);
    return [f.x, f.y];
  };
  handleLayer.addEventListener('pointerdown', (e) => {
    const h = (e.target as Element).closest<SVGElement>('[data-h]');
    const p = paintOf(current);
    if (!h || !isGradient(p) || e.button !== 0) return;
    e.stopPropagation();
    e.preventDefault();
    h.setPointerCapture(e.pointerId);
    drag = { h: h.dataset.h!, id: e.pointerId };
    draft = { layer: current, paint: clone(p!) };
    paintHandles();
  });
  handleLayer.addEventListener('pointermove', (e) => {
    if (!drag || !draft || e.pointerId !== drag.id) return;
    e.stopPropagation();
    const p = draft.paint;
    const [fx, fy] = invert(p.transform, ...fontPoint(e));
    const x = Math.round(fx), y = Math.round(fy);
    if (p.type === 'linear') { if (drag.h === 'h0') p.start = [x, y]; else if (drag.h === 'h1') p.end = [x, y]; }
    else if (p.type === 'radial') {
      if (drag.h === 'h0') p.start = [x, y];
      else if (drag.h === 'h1') p.end = [x, y];
      else p.endRadius = Math.max(1, Math.round(Math.hypot(fx - p.end![0], fy - p.end![1])));
    } else {
      const c = p.centre!;
      if (drag.h === 'h0') p.centre = [x, y];
      else {
        let deg = (Math.atan2(fy - c[1], fx - c[0]) * 180) / Math.PI;
        if (deg < 0) deg += 360;
        deg = Math.round(deg);
        if (drag.h === 'h1') p.startAngle = deg; else p.endAngle = deg === 0 && (p.startAngle ?? 0) === 0 ? 360 : deg;
      }
    }
    ed.renderNow('glyph', 'overlay');
    ed.status(p.type === 'sweep' && drag.h !== 'h0' ? `${p.startAngle} to ${p.endAngle} degrees` : `${x}, ${y}`);
  });
  const handleUp = (e: PointerEvent): void => {
    if (!drag || e.pointerId !== drag.id) return;
    e.stopPropagation();
    drag = null;
    if (draft) void commit(current, clone(draft.paint));
  };
  handleLayer.addEventListener('pointerup', handleUp);
  handleLayer.addEventListener('pointercancel', handleUp);
}
