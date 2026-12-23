import { api } from '../../io/api';
import { notice, noticeError } from '../notice';
import type { Editor } from './editor';
import { about, allPoints, boundsOf, type Box, type Contour, isClosed, isOn, key, type Mat, rotate, scale, selected, skew, transformPoints } from './geometry';

export type Flip = 'horizontal' | 'vertical';
export type Shape = { flip: Flip } | { rotate: number } | { scale_x: number } | { slant: number; origin?: 'bottom' };

export const SLANT_MAX = 85;

export function matrixOf(s: Shape, b: Box): Mat {
  const x = (b.x0 + b.x1) / 2, y = (b.y0 + b.y1) / 2;
  if ('flip' in s) return about(s.flip === 'horizontal' ? scale(-1, 1) : scale(1, -1), x, y);
  if ('rotate' in s) return about(rotate(s.rotate), x, y);
  if ('scale_x' in s) return about(scale(s.scale_x / 100, s.scale_x / 100), x, y);
  return about(skew(s.slant, 0), x, s.origin === 'bottom' ? b.y0 : y);
}

function backwards(c: Contour): number[] {
  const first = Math.max(0, c.findIndex(isOn));
  return c.map((_, k) => (first - k + c.length) % c.length);
}

function turned(c: Contour, order: number[]): Contour {
  return order.map((from) => {
    const p = { ...c[from] };
    if (!isOn(p)) return p;
    let j = (from + 1) % c.length;
    while (!isOn(c[j])) j = (j + 1) % c.length;
    p.type = c[j].type;
    return p;
  });
}

export function reshape(cs: Contour[], sel: Set<string>, m: Mat): { contours: Contour[]; sel: Set<string> } {
  const next = transformPoints(cs, sel, m);
  if (m[0] * m[3] - m[1] * m[2] >= 0) return { contours: next, sel: new Set(sel) };
  const kept = new Set<string>();
  const contours = next.map((c, ci) => {
    const has = (i: number): boolean => sel.has(key({ c: ci, i }));
    const ends = c.some(isOn) ? c.flatMap((p, i) => (isOn(p) ? [i] : [])) : c.map((_, i) => i);
    const whole = isClosed(c) && (!sel.size || ends.every(has));
    const order = whole ? backwards(c) : c.map((_, i) => i);
    order.forEach((from, to) => { if (has(from)) kept.add(key({ c: ci, i: to })); });
    return whole ? turned(c, order) : c;
  });
  return { contours, sel: kept };
}

async function engine(ed: Editor, s: Shape, points: string, everywhere: boolean): Promise<void> {
  const g = ed.glyph;
  if (!g) return;
  const r = await api.run('path.transform', { name: g.name, ...s, ...(points ? { points } : {}), all_masters: everywhere, master: g.master }) as { result: { skipped: string[] } };
  if (r.result.skipped.length) notice(`Not changed in ${r.result.skipped.join(', ')}: the points there differ from this master's.`, 'info');
}

export function transformBox(ed: Editor): Box | null {
  return boundsOf(ed.sel.size ? selected(ed.contours, ed.sel) : allPoints(ed.contours));
}

export function transformSelection(ed: Editor, s: Shape): boolean {
  const g = ed.glyph;
  if (!g) return false;
  if ('scale_x' in s && !s.scale_x) { notice('A scale is a percentage other than 0.', 'info'); return false; }
  if ('slant' in s && Math.abs(s.slant) > SLANT_MAX) { notice(`A skew is at most ${SLANT_MAX} degrees either way.`, 'info'); return false; }
  if (!ed.sel.size && !g.layer && !g.stroke) {
    if (!g.contours.length && !g.components.length) { notice('This glyph is empty, so there is nothing to transform.', 'info'); return false; }
    void engine(ed, s, '', !!ed.matchAll?.()).then(() => ed.load(g.name), noticeError);
    return true;
  }
  const box = transformBox(ed);
  if (!box) { notice('There is no outline here to transform.', 'info'); return false; }
  const points = [...ed.sel].join(',');
  const next = reshape(ed.contours, ed.sel, matrixOf(s, box));
  ed.sel = next.sel;
  void ed.commit(next.contours, () => engine(ed, s, points, true));
  return true;
}
