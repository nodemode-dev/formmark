import { api } from '../../io/api';
import { noticeError } from '../notice';
import { attrs, type Editor, type Pointer, svg, type Tool } from './editor';

const MIN_PX = 4;

function constrain(a: Pointer, b: Pointer): { x: number; y: number } {
  if (!b.shift) return { x: b.x, y: b.y };
  const dx = b.x - a.x, dy = b.y - a.y;
  const step = Math.PI / 4;
  const ang = Math.round(Math.atan2(dy, dx) / step) * step;
  const len = Math.hypot(dx, dy);
  return { x: a.x + Math.cos(ang) * len, y: a.y + Math.sin(ang) * len };
}

export function knifeTool(ed: Editor): Tool {
  let a: Pointer | null = null;
  let b: Pointer | null = null;
  const end = (): { x: number; y: number } | null => (a && b ? constrain(a, b) : null);
  return {
    id: 'knife',
    cursor: 'crosshair',
    down(p) { a = p; b = p; },
    move(p, held) { if (!held || !a) return; b = p; ed.tool.paint?.(ed.layers.tool); },
    up() {
      const from = a, to = end(), g = ed.glyph;
      a = null; b = null;
      ed.tool.paint?.(ed.layers.tool);
      if (!from || !to || !g) return;
      if (Math.hypot(to.x - from.x, to.y - from.y) * ed.camera.scale < MIN_PX) return;
      const r = (v: number): number => Math.round(v * 100) / 100;
      void api.run('path.knife', { name: g.name, master: g.master, x1: r(from.x), y1: r(from.y), x2: r(to.x), y2: r(to.y) })
        .then(() => { ed.sel.clear(); return ed.load(g.name); }, noticeError);
    },
    cancel() { a = null; b = null; ed.tool.paint?.(ed.layers.tool); },
    paint(layer) {
      let line = layer.querySelector<SVGPathElement>('.ui-knife');
      const to = end();
      if (!a || !to) { line?.remove(); return; }
      if (!line) { line = svg('path', { class: 'ui-knife' }); layer.appendChild(line); }
      const s = ed.camera.toScreen(to.x, to.y);
      attrs(line, { d: `M${a.sx} ${a.sy}L${s.x} ${s.y}` });
    },
  };
}
