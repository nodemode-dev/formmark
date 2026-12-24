import { commands } from '../commands';
import { store, stored } from '../dom';
import { attrs, type Editor, svg } from './editor';
import { isOn, key, unkey } from './geometry';
import { spans, type XY } from './handles';
import { fmtUnits } from './measure';
import { Pills } from './measure-line';
import { onSnapSettings } from './snap-settings';

const KEY = 'formmark.lineMeasures';
const MOST_POINTS = 3;
const LEAST_PX = 26;
const LEG_PX = 18;

interface Line { near: XY; far: XY; first: boolean }

const slope = (l: Line): string => { const a = (Math.atan2(l.far.y - l.near.y, l.far.x - l.near.x) * 180) / Math.PI; const up = a > 90 ? a - 180 : a <= -90 ? a + 180 : a; return `${Math.round(up * 10) / 10}°`; };

export function mountSegmentMeasure(ed: Editor): void {
  let on = stored(KEY) !== 'off';
  let all = true;
  const layer = svg('g', { class: 'ui-segm', 'data-layer': 'segment-measure', visibility: 'hidden' });
  const legs = svg('path', { class: 'ui-segm-leg', d: 'M0 0' });
  const host = svg('g', { class: 'ui-mpills' });
  layer.append(legs, host);
  ed.canvas.appendChild(layer);
  const pills = new Pills(host);

  const lines = (): { nodes: XY[]; found: Line[] } => {
    const cs = ed.contours;
    const refs = [...ed.sel].map(unkey).filter((r) => cs[r.c]?.[r.i] && isOn(cs[r.c][r.i]));
    if (!refs.length || refs.length > MOST_POINTS) return { nodes: [], found: [] };
    const seen = new Set<string>();
    const found: Line[] = [];
    for (const r of refs) for (const sp of spans(cs[r.c])) {
      if (sp.offs.length || (sp.s !== r.i && sp.e !== r.i) || sp.s === sp.e) continue;
      const id = key({ c: r.c, i: sp.s });
      if (seen.has(id)) continue;
      seen.add(id);
      found.push({ near: cs[r.c][r.i], far: cs[r.c][sp.s === r.i ? sp.e : sp.s], first: sp.e === r.i });
    }
    return { nodes: refs.map((r) => cs[r.c][r.i]), found };
  };

  const paint = (): void => {
    const { nodes, found } = on && all && ed.tool.id === 'select' && ed.mode !== 'preview' && ed.glyph ? lines() : { nodes: [], found: [] };
    if (!found.length) { attrs(layer, { visibility: 'hidden' }); return; }
    attrs(layer, { visibility: 'visible' });
    const at = (p: XY): XY => ed.camera.toScreen(p.x, p.y);
    const taken = found.flatMap((l) => [at(l.near), at(l.far)]);
    let d = '';
    pills.begin(ed.camera.width, ed.camera.height);
    for (const l of found) {
      const a = at(l.near), b = at(l.far);
      const px = Math.hypot(b.x - a.x, b.y - a.y);
      if (px < LEAST_PX) continue;
      const dx = Math.abs(l.far.x - l.near.x), dy = Math.abs(l.far.y - l.near.y);
      const way = { x: (b.x - a.x) / px, y: (b.y - a.y) / px };
      const middle = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
      const level = dx < 0.005 || dy < 0.005;
      pills.add(level ? fmtUnits(Math.hypot(dx, dy)) : `${fmtUnits(Math.hypot(dx, dy))} · ${slope(l)}`, middle, way, taken, 'line');
      if (level) continue;
      const corner = l.first ? { x: b.x, y: a.y } : { x: a.x, y: b.y };
      d += `M${a.x} ${a.y}L${corner.x} ${corner.y}L${b.x} ${b.y}`;
      const flatEnd = l.first ? a : b, tallEnd = l.first ? b : a;
      if (Math.abs(a.x - b.x) >= LEG_PX) pills.add(fmtUnits(dx), { x: (corner.x + flatEnd.x) / 2, y: corner.y }, { x: 1, y: 0 }, taken, 'leg');
      if (Math.abs(a.y - b.y) >= LEG_PX) pills.add(fmtUnits(dy), { x: corner.x, y: (corner.y + tallEnd.y) / 2 }, { x: 0, y: 1 }, taken, 'leg');
    }
    if (nodes.length === 1) pills.add(`${fmtUnits(nodes[0].x)}, ${fmtUnits(nodes[0].y)}`, at(nodes[0]), { x: 1, y: 0 }, taken, 'node');
    pills.end();
    attrs(legs, { d: d || 'M0 0' });
  };

  ed.onRender((what) => { if (what.has('overlay') || what.has('glyph') || what.has('view')) paint(); });
  onSnapSettings((s) => { all = s.measure; ed.invalidate('overlay'); });
  commands.add({
    id: 'canvas.line_measures', title: 'Line Measurements', icon: 'toolMeasure', group: 'View', enabled: () => ed.isOpen && all, checked: () => on,
    summary: 'Show the length of the straight lines at the selected points, and for a sloping line its angle and how far it goes across and up. Curves are left out.',
    run: () => { on = !on; store(KEY, on ? 'on' : 'off'); ed.invalidate('overlay'); },
  });
}
