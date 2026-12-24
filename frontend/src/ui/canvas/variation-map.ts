import { el, escapeHtml, q, setAttr, setHidden, setText } from '../dom';
import { type AxisInfo, axesOf, userOf } from '../font/masters';
import { projectStore } from '../project-store';
import { attrs, svg } from './editor';
import type { LiveMaster, Place } from './live-model';
import type { Variation } from './variation-state';

const WIDE = 224;
const TALL = 150;
const FLAT = 64;
const PAD = 22;
const DOT = 5;
const GRIP = 9;
const EXTRA = 0.3;

const MARKUP = `<div class="ui-var-map"><div class="ui-insp-grid ui-var-pick"><label class="ui-insp-field"><span>Across</span><select class="ui-input" name="vx"></select></label><label class="ui-insp-field"><span>Up</span><select class="ui-input" name="vy"></select></label></div>
<svg class="ui-var-svg" width="${WIDE}" height="${TALL}" viewBox="0 0 ${WIDE} ${TALL}" role="application" aria-label="Design space map"><rect class="ui-var-box"></rect><path class="ui-var-line" d="M0 0"></path><g data-g="masters"></g><g data-g="ends"></g><circle class="ui-var-here" r="${DOT + 1}"></circle></svg></div>`;

type Spot = { x: number; y: number };

function mastersAt(): LiveMaster[] {
  const axes = axesOf();
  return ((projectStore.doc.masters ?? []) as LiveMaster[]).map((m) => ({ name: m.name, location: Object.fromEntries(axes.map((a) => [a.name, m.location?.[a.name] === undefined ? a.default : userOf(a, m.location[a.name])])) }));
}

export function mountVariationMap(host: HTMLElement, variation: Variation, steps: () => boolean): { paint(): void } {
  const root = el(MARKUP);
  host.append(root);
  const picks = q(root, '.ui-var-pick');
  const chart = q<SVGSVGElement>(root, '.ui-var-svg');
  const box = q<SVGRectElement>(chart, '.ui-var-box');
  const line = q<SVGPathElement>(chart, '.ui-var-line');
  const here = q<SVGCircleElement>(chart, '.ui-var-here');
  const masters = q<SVGGElement>(chart, '[data-g="masters"]');
  const ends = q<SVGGElement>(chart, '[data-g="ends"]');
  const select = (n: string): HTMLSelectElement => q<HTMLSelectElement>(root, `[name="${n}"]`);
  const grips = (['from', 'to'] as const).map((end) => { const c = svg('rect', { class: 'ui-var-end', width: DOT * 2, height: DOT * 2, 'data-end': end }); ends.append(c); return c; });
  let across = '', up = '';
  let drag: 'here' | 'from' | 'to' | null = null;

  const axis = (n: string): AxisInfo | undefined => axesOf().find((a) => a.name === n);
  const tall = (): number => (up ? TALL : FLAT);
  const span = (a: AxisInfo): [number, number] => { const [lo, hi] = [a.minimum, a.maximum], more = (hi - lo || 1) * (variation.beyond ? 0.5 : EXTRA / 2); return [lo - more, hi + more]; };
  const px = (a: AxisInfo | undefined, v: number, size: number, flip: boolean): number => {
    if (!a) return size / 2;
    const [lo, hi] = span(a), t = (v - lo) / (hi - lo || 1);
    return PAD + (flip ? 1 - t : t) * (size - PAD * 2);
  };
  const spot = (at: Place): Spot => {
    const ax = axis(across), ay = axis(up);
    return { x: px(ax, at[across] ?? ax?.default ?? 0, WIDE, false), y: up ? px(ay, at[up] ?? ay?.default ?? 0, tall(), true) : FLAT / 2 };
  };
  const place = (s: Spot, round: boolean): Place => {
    const out: Place = {};
    const read = (a: AxisInfo | undefined, v: number, size: number, flip: boolean): void => {
      if (!a) return;
      const [lo, hi] = span(a), t = (v - PAD) / (size - PAD * 2);
      const [low, high] = variation.range(a);
      const raw = Math.max(low, Math.min(high, lo + (flip ? 1 - t : t) * (hi - lo)));
      const near = [a.minimum, a.default, a.maximum].find((k) => Math.abs(k - raw) < (hi - lo) * 0.02);
      out[a.name] = round && near !== undefined ? near : Math.round(raw * 10) / 10;
    };
    read(axis(across), s.x, WIDE, false);
    if (up) read(axis(up), s.y, tall(), true);
    return out;
  };

  const choose = (): void => {
    const axes = axesOf();
    const names = axes.map((a) => a.name);
    if (!names.includes(across)) across = names[0] ?? '';
    if (!names.includes(up) || up === across) up = names.find((n) => n !== across) ?? '';
    const key = names.join('|');
    for (const [n, v] of [['vx', across], ['vy', up]] as const) {
      const s = select(n);
      if (s.dataset.key !== key) { s.dataset.key = key; s.replaceChildren(...axes.map((a) => el<HTMLOptionElement>(`<option value="${escapeHtml(a.name)}">${escapeHtml(a.name)}</option>`))); }
      if (s.value !== v) s.value = v;
    }
    setHidden(picks, names.length < 2);
  };

  const paint = (): void => {
    choose();
    const h = tall();
    if (chart.getAttribute('height') !== String(h)) { setAttr(chart, 'height', String(h)); setAttr(chart, 'viewBox', `0 0 ${WIDE} ${h}`); }
    const ax = axis(across), ay = axis(up);
    if (!ax) return;
    const x0 = px(ax, ax.minimum, WIDE, false), x1 = px(ax, ax.maximum, WIDE, false);
    const y0 = ay ? px(ay, ay.maximum, h, true) : FLAT / 2 - 0.5, y1 = ay ? px(ay, ay.minimum, h, true) : FLAT / 2 + 0.5;
    attrs(box, { x: x0, y: y0, width: Math.max(1, x1 - x0), height: Math.max(1, y1 - y0) });
    const shown = mastersAt();
    const nodes = Array.from(masters.querySelectorAll<SVGGElement>('g'));
    shown.forEach((m, i) => {
      let n = nodes[i];
      if (!n) { n = svg('g', { class: 'ui-var-master' }); n.append(svg('path', { d: `M0 ${-DOT}l${DOT} ${DOT}l${-DOT} ${DOT}l${-DOT} ${-DOT}Z` }), svg('text', { y: -DOT - 4, 'text-anchor': 'middle' }), svg('title')); masters.append(n); }
      const s = spot(m.location);
      attrs(n, { transform: `translate(${s.x} ${s.y})`, class: `ui-var-master${m.name === (projectStore.master || shown[0].name) ? ' is-current' : ''}`, 'data-master': m.name });
      const t = m.name.length > 11 ? `${m.name.slice(0, 10)}.` : m.name;
      const label = n.querySelector('text') as SVGTextElement;
      setText(label, t);
      attrs(label, { 'text-anchor': s.x < PAD * 1.6 ? 'start' : s.x > WIDE - PAD * 1.6 ? 'end' : 'middle', x: s.x < PAD * 1.6 ? -DOT : s.x > WIDE - PAD * 1.6 ? DOT : 0 });
      setText(n.querySelector('title'), `${m.name}: click to edit this master`);
      if (n.style.display) n.style.display = '';
    });
    for (let i = shown.length; i < nodes.length; i++) if (nodes[i].style.display !== 'none') nodes[i].style.display = 'none';
    const at = spot(variation.at);
    attrs(here, { cx: at.x, cy: at.y });
    const a = spot(variation.from), b = spot(variation.to);
    attrs(line, { d: steps() ? `M${a.x} ${a.y}L${b.x} ${b.y}` : 'M0 0' });
    [a, b].forEach((s, k) => attrs(grips[k], { x: s.x - DOT, y: s.y - DOT, visibility: steps() ? 'visible' : 'hidden' }));
  };

  const at = (e: PointerEvent): Spot => { const r = chart.getBoundingClientRect(); return { x: ((e.clientX - r.left) / r.width) * WIDE, y: ((e.clientY - r.top) / r.height) * tall() }; };
  const near = (a: Spot, b: Spot): boolean => Math.hypot(a.x - b.x, a.y - b.y) <= GRIP;
  const go = (e: PointerEvent): void => {
    const to = place(at(e), !e.ctrlKey && !e.metaKey);
    if (drag === 'here') variation.set(to);
    else if (drag) variation.setLine(drag, to);
  };
  chart.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    const s = at(e);
    drag = near(s, spot(variation.at)) ? 'here' : steps() && near(s, spot(variation.to)) ? 'to' : steps() && near(s, spot(variation.from)) ? 'from' : null;
    if (!drag) {
      const m = mastersAt().find((x) => near(s, spot(x.location)));
      if (m) { projectStore.setMaster(m.name); variation.set(m.location); return; }
      drag = 'here';
    }
    chart.setPointerCapture(e.pointerId);
    go(e);
  });
  chart.addEventListener('pointermove', (e) => { if (drag) go(e); });
  chart.addEventListener('pointerup', () => { drag = null; });
  chart.addEventListener('pointercancel', () => { drag = null; });
  for (const n of ['vx', 'vy']) select(n).addEventListener('change', () => {
    const v = select(n).value;
    if (n === 'vx') { if (v === up) up = across; across = v; } else { if (v === across) across = up; up = v; }
    paint();
  });
  variation.onChange(() => paint());
  projectStore.onChange(({ kind }) => { if (kind === 'all' || kind === 'meta') paint(); });
  paint();
  return { paint };
}
