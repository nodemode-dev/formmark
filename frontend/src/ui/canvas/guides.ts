import type { Editor } from './editor';
import { attrs, svg } from './editor';

type Render = (w: number, h: number, pad: number) => string;

const IOS_R = 0.2237;
const line = (x1: number, y1: number, x2: number, y2: number, soft = false): string => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" class="ui-keyline${soft ? ' is-soft' : ''}"/>`;
const circle = (cx: number, cy: number, r: number, soft = false): string => `<circle cx="${cx}" cy="${cy}" r="${r}" class="ui-keyline${soft ? ' is-soft' : ''}"/>`;
const rrect = (x: number, y: number, w: number, h: number, rx: number, soft = false): string => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${rx}" class="ui-keyline${soft ? ' is-soft' : ''}"/>`;
const cross = (w: number, h: number): string => line(w / 2, 0, w / 2, h, true) + line(0, h / 2, w, h / 2, true);
const diagonals = (w: number, h: number, soft = true): string => line(0, 0, w, h, soft) + line(w, 0, 0, h, soft);

export const GUIDES: Array<{ id: string; title: string; render: Render }> = [
  {
    id: 'keylines', title: 'Keylines',
    render: (w, h, pad) => {
      const live = Math.min(w, h) - pad * 2, cx = w / 2, cy = h / 2;
      return rrect(pad, pad, w - pad * 2, h - pad * 2, 0) + circle(cx, cy, live / 2) + rrect(cx - live * 0.44, cy - live * 0.44, live * 0.88, live * 0.88, live * 0.04, true)
        + rrect(cx - live * 0.4, cy - live / 2, live * 0.8, live, live * 0.04, true) + rrect(cx - live / 2, cy - live * 0.4, live, live * 0.8, live * 0.04, true) + cross(w, h) + diagonals(w, h);
    },
  },
  {
    id: 'ios-grid', title: 'Apple app icon grid',
    render: (w, h) => {
      const s = Math.min(w, h), cx = w / 2, cy = h / 2, inset = s * 0.1;
      let out = rrect(0, 0, w, h, s * IOS_R) + rrect(inset, inset, w - inset * 2, h - inset * 2, (s - inset * 2) * IOS_R, true);
      out += circle(cx, cy, (s - inset * 2) / 2) + circle(cx, cy, s * 0.3095, true) + circle(cx, cy, s * 0.19, true);
      out += line(cx, 0, cx, h) + line(0, cy, w, cy);
      for (const f of [0.19, 0.3095]) out += line(cx - s * f, 0, cx - s * f, h, true) + line(cx + s * f, 0, cx + s * f, h, true) + line(0, cy - s * f, w, cy - s * f, true) + line(0, cy + s * f, w, cy + s * f, true);
      return out + diagonals(w, h);
    },
  },
  {
    id: 'ios-mask', title: 'Apple squircle mask',
    render: (w, h) => {
      const r = Math.min(w, h) * IOS_R;
      return `<path class="ui-keyline-mask" fill-rule="evenodd" d="M0 0H${w}V${h}H0Z M${r} 0H${w - r}A${r} ${r} 0 0 1 ${w} ${r}V${h - r}A${r} ${r} 0 0 1 ${w - r} ${h}H${r}A${r} ${r} 0 0 1 0 ${h - r}V${r}A${r} ${r} 0 0 1 ${r} 0Z"/>` + rrect(0, 0, w, h, r);
    },
  },
  {
    id: 'material', title: 'Material keylines',
    render: (w, h) => {
      const u = Math.min(w, h) / 24, cx = w / 2, cy = h / 2;
      return rrect(cx - 10 * u, cy - 10 * u, 20 * u, 20 * u, u) + circle(cx, cy, 10 * u) + rrect(cx - 9 * u, cy - 9 * u, 18 * u, 18 * u, u, true)
        + rrect(cx - 8 * u, cy - 10 * u, 16 * u, 20 * u, u, true) + rrect(cx - 10 * u, cy - 8 * u, 20 * u, 16 * u, u, true) + cross(w, h) + diagonals(w, h);
    },
  },
  {
    id: 'play', title: 'Google Play keylines',
    render: (w, h) => {
      const s = Math.min(w, h), cx = w / 2, cy = h / 2, sq = s * (72 / 108), vr = s * (64 / 108), hr = s * (80 / 108);
      return rrect(0, 0, w, h, 0, true) + circle(cx, cy, s * (33 / 108)) + circle(cx, cy, s * (36 / 108), true) + rrect(cx - sq / 2, cy - sq / 2, sq, sq, sq * 0.09)
        + rrect(cx - vr / 2, cy - hr / 2, vr, hr, vr * 0.08, true) + rrect(cx - hr / 2, cy - vr / 2, hr, vr, vr * 0.08, true) + cross(w, h) + diagonals(w, h);
    },
  },
  {
    id: 'golden', title: 'Golden circles',
    render: (w, h) => {
      let r = Math.min(w, h) * 0.48, out = '';
      for (let i = 0; i < 4; i++) { out += circle(w / 2, h / 2, r, i > 0); r /= 1.618; }
      return out + cross(w, h);
    },
  },
  { id: 'thirds', title: 'Rule of thirds', render: (w, h) => line(w / 3, 0, w / 3, h) + line((2 * w) / 3, 0, (2 * w) / 3, h) + line(0, h / 3, w, h / 3) + line(0, (2 * h) / 3, w, (2 * h) / 3) + cross(w, h) },
  { id: 'diagonals', title: 'Diagonals', render: (w, h) => diagonals(w, h, false) + cross(w, h) },
];

export function mountGuides(ed: Editor): void {
  const host = svg('g', { class: 'ui-keylines', 'data-layer': 'keylines' });
  ed.fontLayer.insertBefore(host, ed.fontLayer.querySelector('[data-layer="metrics"]'));
  const groups = new Map<string, SVGGElement>();
  let built = '';
  ed.onRender((what) => {
    if (!what.has('grid') && !what.has('glyph')) return;
    const style = ed.doc.iconStyle;
    const shown = new Set(ed.doc.kind === 'icons' && style ? style.guides : []);
    if (style && ed.doc.kind === 'icons') {
      const w = ed.upm, h = ed.ascender - ed.descender, pad = style.padding * style.cell;
      const key = `${w}:${h}:${pad}`;
      if (key !== built) {
        built = key;
        attrs(host, { transform: `translate(0 ${ed.ascender}) scale(1 -1)` });
        for (const g of GUIDES) {
          let node = groups.get(g.id);
          if (!node) { node = svg('g', { 'data-guide': g.id }); groups.set(g.id, node); host.appendChild(node); }
          node.innerHTML = g.render(w, h, pad);
        }
      }
    }
    for (const [id, node] of groups) attrs(node, { visibility: shown.has(id) ? 'visible' : 'hidden' });
  });
}
