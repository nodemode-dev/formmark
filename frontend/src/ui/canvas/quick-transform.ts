import { commands } from '../commands';
import { notice } from '../notice';
import { attrs, type Editor, type Pointer, svg, type Tool } from './editor';
import { boundsOf, type Box, type Contour, copyContours, selected } from './geometry';
import { type Flip, matrixOf, reshape, type Shape, transformBox, transformSelection } from './reshape';

type Kind = 'turn' | 'scale' | 'lean';

const HOLD: Record<string, Kind> = { t: 'turn', s: 'scale', l: 'lean' };
const TAP: Record<string, Flip> = { w: 'horizontal', e: 'vertical' };
const STEP: Record<Kind, number> = { turn: 15, scale: 5, lean: 5 };
const HINT: Record<Kind, string> = {
  turn: 'Drag to turn the selection; Shift for steps of 15 degrees',
  scale: 'Drag away from the centre to grow the selection, towards it to shrink; Shift for steps of 5 percent',
  lean: 'Drag left or right to slant the selection; Shift for steps of 5 degrees',
};
const DRAG_PX = 3;
const REACH_PX = 40;
const LEAN_MAX = 75;
const PIVOT = 5;
const LABEL_DX = 16;
const LABEL_DY = 22;

const tenth = (v: number): number => Math.round(v * 10) / 10 + 0;
const words = (kind: Kind, v: number): string => (kind === 'scale' ? `${v}%` : `${v}°`);

function amount(ed: Editor, kind: Kind, box: Box, from: Pointer, to: Pointer): number {
  const c = ed.camera.toScreen((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2);
  let v: number;
  if (kind === 'turn') {
    const at = (p: Pointer): number => Math.atan2(c.y - p.sy, p.sx - c.x);
    v = ((at(to) - at(from)) * 180) / Math.PI;
    v = ((v + 540) % 360) - 180;
  } else if (kind === 'scale') {
    const near = Math.hypot(from.sx - c.x, from.sy - c.y);
    v = 100 * (1 + (Math.hypot(to.sx - c.x, to.sy - c.y) - near) / Math.max(near, REACH_PX));
  } else {
    const tall = Math.max((box.y1 - box.y0) * ed.camera.scale, REACH_PX);
    v = (Math.atan((to.sx - from.sx) / tall) * 180) / Math.PI;
  }
  v = to.shift ? Math.round(v / STEP[kind]) * STEP[kind] : tenth(v);
  if (kind === 'scale') return Math.max(1, v);
  return kind === 'lean' ? Math.max(-LEAN_MAX, Math.min(LEAN_MAX, v)) : v;
}

const shapeOf = (kind: Kind, v: number): Shape => (kind === 'turn' ? { rotate: v } : kind === 'scale' ? { scale_x: v } : { slant: v, origin: 'bottom' });

export interface QuickTransform { key(e: KeyboardEvent): boolean }

export function mountQuickTransform(ed: Editor, held: () => boolean, changed: () => void): QuickTransform {
  let down = '';
  let kind: Kind = 'turn';
  let start: Pointer | null = null;
  let now: Pointer | null = null;
  let box: Box | null = null;
  let base: Contour[] = [];
  let value: number | null = null;

  const view = svg('g', { class: 'ui-quick' });
  const frame = svg('rect', { class: 'ui-selbox-frame' });
  const arm = svg('path', { class: 'ui-pen-rubber' });
  const pivot = svg('circle', { class: 'ui-snap-ring', r: PIVOT });
  const label = svg('text', { class: 'ui-snap-label' });
  view.append(frame, arm, pivot, label);

  const drop = (): void => {
    start = null; now = null; value = null;
    if (ed.draft) { ed.draft = null; ed.invalidate('glyph', 'overlay'); }
  };
  const leave = (): void => { if (ed.tool === tool) { ed.useTool('select'); changed(); } };
  const aim = (): void => {
    if (!start || !now || !box) return;
    if (value === null && Math.hypot(now.sx - start.sx, now.sy - start.sy) < DRAG_PX) return;
    value = amount(ed, kind, box, start, now);
    ed.draft = reshape(base, ed.sel, matrixOf(shapeOf(kind, value), box)).contours;
    ed.invalidate('glyph', 'overlay');
  };

  const tool: Tool = {
    id: 'quick',
    rail: 'select',
    cursor: 'crosshair',
    down(p) {
      box = transformBox(ed);
      if (!down || !box) return;
      start = p; now = p; value = null;
      base = copyContours(ed.contours);
    },
    move(p) {
      if (!down && !start) { leave(); return; }
      if (!start) return;
      now = p;
      aim();
    },
    up() {
      const v = value;
      drop();
      if (v !== null && v !== (kind === 'scale' ? 100 : 0)) transformSelection(ed, shapeOf(kind, v));
      if (!down) leave();
    },
    key(e) {
      if (e.key === 'Escape' && start) { drop(); ed.status(HINT[kind]); return true; }
      if (e.key === 'Shift' && now) { now = { ...now, shift: true }; aim(); }
      return false;
    },
    cancel() { drop(); },
    paint(layer) {
      if (view.parentNode !== layer) layer.appendChild(view);
      const live = boundsOf(selected(ed.contours, ed.sel));
      if (!live) return;
      const a = ed.camera.toScreen(live.x0, live.y1), z = ed.camera.toScreen(live.x1, live.y0);
      attrs(frame, { x: a.x, y: a.y, width: z.x - a.x, height: z.y - a.y });
      const about = start && box ? box : live;
      const c = ed.camera.toScreen((about.x0 + about.x1) / 2, kind === 'lean' ? about.y0 : (about.y0 + about.y1) / 2);
      attrs(pivot, { cx: c.x, cy: c.y });
      attrs(arm, { d: start && now && kind !== 'lean' ? `M${c.x} ${c.y}L${now.sx} ${now.sy}` : 'M0 0' });
      const text = value === null ? '' : words(kind, value);
      if (label.textContent !== text) label.textContent = text;
      if (now) attrs(label, { x: now.sx + LABEL_DX, y: now.sy + LABEL_DY });
    },
  };
  ed.addTool(tool);

  const release = (): void => { down = ''; if (!start) leave(); };
  document.addEventListener('keyup', (e) => {
    if (e.key === 'Shift' && start && now) { now = { ...now, shift: false }; aim(); }
    if (down && e.key.toLowerCase() === down) release();
  }, true);
  window.addEventListener('blur', () => { if (down) { drop(); release(); } });

  const nothing = (): boolean => { notice('Select a contour or points first: double-click an outline to take the whole contour.', 'info'); return true; };
  const flip = (way: Flip): void => {
    if (!transformSelection(ed, { flip: way })) return;
    ed.status(way === 'horizontal' ? 'Flipped left to right' : 'Flipped top to bottom; Shift E is the Ellipse tool');
  };

  const editing = (): boolean => ed.isOpen && !!ed.glyph;
  const summary = 'about its centre, or the whole glyph with its components when nothing is selected.';
  commands.add(
    { id: 'path.flip_h', title: 'Flip Horizontal (Mirror)', summary: `Mirror the selection left to right ${summary} On the canvas: W.`, icon: 'flipH', group: 'Path', canvasKey: 'W', enabled: editing, run: () => flip('horizontal') },
    { id: 'path.flip_v', title: 'Flip Vertical (Mirror)', summary: `Mirror the selection top to bottom ${summary} On the canvas: E, while something is selected.`, icon: 'flipV', group: 'Path', canvasKey: 'E', enabled: editing, run: () => flip('vertical') },
    { id: 'path.turn_left', title: 'Rotate 90 Degrees Left', summary: `Turn the selection a quarter counter-clockwise ${summary} To any angle: hold T and drag on the canvas.`, icon: 'turnLeft', group: 'Path', enabled: editing, run: () => { transformSelection(ed, { rotate: 90 }); } },
    { id: 'path.turn_right', title: 'Rotate 90 Degrees Right', summary: `Turn the selection a quarter clockwise ${summary} To any angle: hold T and drag on the canvas.`, icon: 'turnRight', group: 'Path', enabled: editing, run: () => { transformSelection(ed, { rotate: -90 }); } },
  );

  return {
    key(e) {
      if (e.metaKey || e.ctrlKey || e.altKey) return false;
      if (down) return e.key !== 'Shift';
      if (ed.tool.id !== 'select' || held()) return false;
      const k = e.key.toLowerCase();
      if (TAP[k]) {
        if (k === 'e' && (e.shiftKey || !ed.sel.size)) return false;
        if (e.repeat) return true;
        if (!ed.sel.size) return nothing();
        flip(TAP[k]);
        return true;
      }
      if (!HOLD[k]) return false;
      if (e.repeat) return true;
      if (!ed.sel.size) return nothing();
      down = k;
      kind = HOLD[k];
      ed.useTool('quick');
      changed();
      ed.status(HINT[kind]);
      return true;
    },
  };
}
