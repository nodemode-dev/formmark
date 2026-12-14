import { boundsOf, type Box, type Contour, copyContours } from './geometry';

export type AlignHow = 'left' | 'centerH' | 'right' | 'top' | 'centerV' | 'bottom';

const r2 = (v: number): number => Math.round(v * 100) / 100;

function shift(c: Contour, dx: number, dy: number): Contour {
  return c.map((p) => ({ ...p, x: r2(p.x + dx), y: r2(p.y + dy) }));
}

export function alignContours(contours: Contour[], which: number[], how: AlignHow, frame: Box): Contour[] {
  const cs = copyContours(contours);
  const target = which.length > 1 ? boundsOf(which.flatMap((i) => cs[i])) ?? frame : frame;
  for (const i of which) {
    const b = boundsOf(cs[i]);
    if (!b) continue;
    let dx = 0, dy = 0;
    if (how === 'left') dx = target.x0 - b.x0;
    else if (how === 'right') dx = target.x1 - b.x1;
    else if (how === 'centerH') dx = (target.x0 + target.x1) / 2 - (b.x0 + b.x1) / 2;
    else if (how === 'bottom') dy = target.y0 - b.y0;
    else if (how === 'top') dy = target.y1 - b.y1;
    else dy = (target.y0 + target.y1) / 2 - (b.y0 + b.y1) / 2;
    cs[i] = shift(cs[i], dx, dy);
  }
  return cs;
}

export function distributeContours(contours: Contour[], which: number[], axis: 'x' | 'y'): Contour[] | null {
  if (which.length < 3) return null;
  const cs = copyContours(contours);
  const boxes = which.map((i) => ({ i, b: boundsOf(cs[i])! })).filter((e) => e.b);
  const lo = (b: Box): number => (axis === 'x' ? b.x0 : b.y0);
  const size = (b: Box): number => (axis === 'x' ? b.x1 - b.x0 : b.y1 - b.y0);
  boxes.sort((a, b) => lo(a.b) - lo(b.b));
  const first = boxes[0].b, last = boxes[boxes.length - 1].b;
  const span = (axis === 'x' ? last.x1 : last.y1) - lo(first);
  const gap = (span - boxes.reduce((s, e) => s + size(e.b), 0)) / (boxes.length - 1);
  let at = lo(first);
  for (const e of boxes) {
    const d = at - lo(e.b);
    cs[e.i] = shift(cs[e.i], axis === 'x' ? d : 0, axis === 'y' ? d : 0);
    at += size(e.b) + gap;
  }
  return cs;
}
