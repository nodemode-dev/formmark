import { commands } from '../commands';
import { notice } from '../notice';
import { attrs, type Editor, type Guide, type Pointer, svg } from './editor';
import { type Contour, copyContours, hitPoint, hitSegment, isOn, key, round, withHandles } from './geometry';
import { moveAdaptive } from './handles';

const REACH_PX = 4;
const FINGER_PX = 16;
const ON_GUIDE = 0.5;
const DRAG_PX = 3;
const MARK = 5;

const level = (g: Guide): boolean => g.angle % 180 === 0;
const upright = (g: Guide): boolean => Math.abs(g.angle % 180) === 90;

function normal(g: Guide): { x: number; y: number } {
  const a = (g.angle * Math.PI) / 180;
  return { x: -Math.sin(a), y: Math.cos(a) };
}

export function pointsOn(cs: Contour[], g: Guide): Set<string> {
  const n = normal(g);
  const out = new Set<string>();
  cs.forEach((c, ci) => c.forEach((p, i) => { if (Math.abs((p.x - g.x) * n.x + (p.y - g.y) * n.y) <= ON_GUIDE) out.add(key({ c: ci, i })); }));
  return out;
}

export function mountMagnetGuides(ed: Editor, adaptive: () => boolean): void {
  let from: Pointer | null = null;
  let index = -1;
  let base: Contour[] = [];
  let guides: Guide[] = [];
  let held = new Set<string>();
  let live = false;
  let last = -1;
  const marks = svg('path', { class: 'ui-guide-marks', d: 'M0 0' });
  const label = svg('text', { class: 'ui-snap-label', visibility: 'hidden' });
  ed.canvas.insertBefore(marks, ed.layers.tool);
  ed.canvas.insertBefore(label, ed.layers.tool);

  const guideAt = (p: Pointer): number => {
    const list = ed.glyph?.guidelines ?? [];
    let best = -1, bd = ed.reach(REACH_PX, FINGER_PX);
    list.forEach((g, i) => {
      const n = normal(g);
      const d = Math.abs((p.x - g.x) * n.x + (p.y - g.y) * n.y) * ed.camera.scale;
      if (d <= bd) { bd = d; best = i; }
    });
    return best;
  };
  const free = (p: Pointer): boolean => !hitPoint(ed.contours, p.x, p.y, ed.tol) && !hitSegment(ed.contours, p.x, p.y, ed.tol);

  const toggle = (i: number): void => {
    const g = ed.glyph;
    if (!g?.guidelines[i]) return;
    const on = !g.guidelines[i].magnet;
    const list = g.guidelines.map((x, k) => { if (k !== i) return x; const { magnet: _, ...rest } = x; return on ? { ...rest, magnet: true } : rest; });
    void ed.commitGuides(list);
    const n = pointsOn(ed.contours, g.guidelines[i]).size;
    notice(on ? `This guide now holds the points on it, ${n} so far: drag it and they come along.` : 'This guide lets its points go.', 'info');
  };

  const place = (p: Pointer): void => {
    if (!from || index < 0) return;
    const g = guides[index];
    const n = normal(g);
    let by = (p.x - from.x) * n.x + (p.y - from.y) * n.y;
    if (level(g)) by = Math.round(g.y + by * n.y) - g.y;
    else if (upright(g)) by = (Math.round(g.x + by * n.x) - g.x) * Math.sign(n.x || 1);
    const dx = level(g) ? 0 : by * n.x, dy = level(g) ? by : upright(g) ? 0 : by * n.y;
    const next = { ...g, x: round(g.x + dx), y: round(g.y + dy) };
    if (ed.glyph) ed.glyph.guidelines = guides.map((x, k) => (k === index ? next : x));
    const carry = g.magnet && !p.mod;
    if (carry && held.size) ed.draft = (adaptive() ? moveAdaptive : moveHeld)(base, held, dx, dy);
    else ed.draft = null;
    const text = level(g) ? `y ${next.y}` : upright(g) ? `x ${next.x}` : `${round(by)}`;
    if (label.textContent !== text) label.textContent = text;
    attrs(label, { x: p.sx + 12, y: p.sy - 10, visibility: 'visible' });
    ed.invalidate('guides', 'glyph', 'overlay');
  };

  const done = (): void => { from = null; index = -1; live = false; held = new Set(); attrs(label, { visibility: 'hidden' }); ed.invalidate('overlay'); };

  ed.grabs.push({
    down(p) {
      if (p.alt || p.shift || !ed.glyph) return false;
      const i = guideAt(p);
      const g = ed.glyph.guidelines[i];
      if (!g || !free(p)) return false;
      last = i;
      if (p.clicks === 2) { toggle(i); return true; }
      if (!g.magnet && (level(g) || upright(g))) return false;
      from = p; index = i; live = false;
      base = copyContours(ed.contours);
      guides = ed.glyph.guidelines.map((x) => ({ ...x }));
      held = pointsOn(base, g);
      return true;
    },
    move(p) {
      if (!from || (!live && Math.hypot(p.sx - from.sx, p.sy - from.sy) < DRAG_PX)) return;
      live = true;
      place(p);
    },
    up(p) {
      const g = ed.glyph;
      if (!live || !g) { done(); return; }
      const out = p.sx < 0 || p.sy < 0 || p.sx > ed.camera.width || p.sy > ed.camera.height;
      const list = out ? guides.filter((_, k) => k !== index) : g.guidelines;
      const moved = out ? null : ed.draft;
      g.guidelines = guides;
      ed.draft = null;
      if (moved) void ed.commitMoves(moved, list);
      else void ed.commitGuides(list);
      ed.invalidate('glyph');
      done();
    },
    cancel() {
      if (live && ed.glyph) ed.glyph.guidelines = guides;
      ed.draft = null;
      ed.invalidate('guides', 'glyph', 'overlay');
      done();
    },
  });

  ed.onRender((what) => {
    if (!what.has('guides') && !what.has('glyph') && !what.has('overlay') && !what.has('view')) return;
    let d = '';
    for (const g of ed.glyph?.guidelines ?? []) {
      if (!g.magnet || ed.mode === 'preview') continue;
      for (const k of pointsOn(ed.contours, g)) {
        const [c, i] = k.split(':').map(Number);
        const p = ed.contours[c][i], s = ed.camera.toScreen(p.x, p.y);
        const r = isOn(p) ? MARK + 2 : MARK;
        d += `M${s.x} ${s.y - r}l${r} ${r}l${-r} ${r}l${-r} ${-r}Z`;
      }
    }
    attrs(marks, { d: d || 'M0 0' });
  });

  commands.add({
    id: 'canvas.guide_magnet', title: 'Guide Holds Its Points', icon: 'toolSelect', group: 'Glyph', enabled: () => ed.isOpen && !!ed.glyph?.guidelines.length,
    checked: () => !!ed.glyph?.guidelines[last >= 0 ? last : 0]?.magnet,
    summary: 'Make the guide you last pressed (or the first one) hold every point and handle that lies on it, so dragging the guide moves them all; double-click a guide does the same. Hold Ctrl or Command to drag the guide alone.',
    run: () => {
      const n = ed.glyph?.guidelines.length ?? 0;
      if (!n) { notice('Drag a guide out of a ruler first.', 'info'); return; }
      toggle(last >= 0 && last < n ? last : 0);
    },
  });
}

function moveHeld(cs: Contour[], held: Set<string>, dx: number, dy: number): Contour[] {
  const next = copyContours(cs);
  for (const k of withHandles(cs, held)) {
    const [c, i] = k.split(':').map(Number);
    const p = next[c][i];
    p.x = round(p.x + dx);
    p.y = round(p.y + dy);
  }
  return next;
}
