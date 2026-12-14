import type { Contour } from './geometry';
import { key } from './geometry';

export interface SnapSources { grid: number; xs: number[]; ys: number[]; contours: Contour[]; exclude: Set<string> }
export interface Snapped { x: number; y: number; lineX: number | null; lineY: number | null }

export const SNAP_PX = 6;

export function snapPoint(x: number, y: number, s: SnapSources, scale: number, on: boolean): Snapped {
  if (!on) return { x: Math.round(x), y: Math.round(y), lineX: null, lineY: null };
  const reach = SNAP_PX / scale;
  let bx = Math.round(x), by = Math.round(y);
  let dx = Infinity, dy = Infinity;
  let lineX: number | null = null, lineY: number | null = null;
  const tryX = (v: number, line: boolean): void => { const d = Math.abs(v - x); if (d <= reach && d < dx) { dx = d; bx = v; lineX = line ? v : null; } };
  const tryY = (v: number, line: boolean): void => { const d = Math.abs(v - y); if (d <= reach && d < dy) { dy = d; by = v; lineY = line ? v : null; } };
  for (const v of s.xs) tryX(v, true);
  for (const v of s.ys) tryY(v, true);
  s.contours.forEach((c, ci) => c.forEach((p, i) => {
    if (s.exclude.has(key({ c: ci, i }))) return;
    tryX(p.x, true);
    tryY(p.y, true);
  }));
  if (s.grid > 0) {
    if (dx === Infinity) { const g = Math.round(x / s.grid) * s.grid; if (Math.abs(g - x) <= reach) { bx = Math.round(g * 100) / 100; } }
    if (dy === Infinity) { const g = Math.round(y / s.grid) * s.grid; if (Math.abs(g - y) <= reach) { by = Math.round(g * 100) / 100; } }
  }
  return { x: bx, y: by, lineX, lineY };
}
