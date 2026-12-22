import { api } from '../../io/api';
import { commands, type WindowCommand } from '../commands';
import { Dialog } from '../dialogs';
import { el, q, setText } from '../dom';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';
import { type AlignHow, alignContours, distributeContours } from './align';
import type { Editor } from './editor';
import { isOn, unkey } from './geometry';
import { selectedContours } from './tools';

type Field =
  | { name: string; label: string; kind: 'number'; value: number; min?: number; max?: number; step?: number }
  | { name: string; label: string; kind: 'choice'; value: string; options: string[]; from?: () => string[] }
  | { name: string; label: string; kind: 'check'; value: boolean };

interface PathOp { op: string; command?: string; title: string; summary: string; icon: string; keys?: string; fields?: Field[]; uses?: 'contours' | 'points' | 'chosen' }

const OPS: PathOp[] = [
  { op: 'remove_overlap', title: 'Remove Overlap', summary: 'Merge overlapping contours (the selected ones, or all) into clean outlines, keeping curves.', icon: 'pathOverlap', keys: 'Mod+Shift+O', uses: 'contours' },
  { op: 'union', title: 'Union', summary: 'Join the selected contours with the others into one outline.', icon: 'pathUnion', uses: 'chosen' },
  { op: 'subtract', title: 'Subtract', summary: 'Cut the selected contours out of the others.', icon: 'pathSubtract', uses: 'chosen' },
  { op: 'intersect', title: 'Intersect', summary: 'Keep only where the selected contours overlap the others.', icon: 'pathIntersect', uses: 'chosen' },
  { op: 'exclude', title: 'Exclude', summary: 'Keep where either the selected contours or the others are, but not both.', icon: 'pathExclude', uses: 'chosen' },
  { op: 'correct_direction', title: 'Correct Path Direction', summary: 'Turn outer contours counter-clockwise and counters clockwise, without moving a point.', icon: 'redo', keys: 'Mod+Shift+R' },
  { op: 'add_extremes', title: 'Add Extremes', summary: 'Add points where curves of the selected contours, or all, reach their furthest left, right, top and bottom.', icon: 'glyph', uses: 'contours' },
  { op: 'remove_redundant', title: 'Remove Redundant Points', summary: 'Remove points on a straight line between their neighbours, or on top of the point before.', icon: 'delete' },
  {
    op: 'simplify', title: 'Simplify...', summary: 'Merge neighbouring curves across smooth points where one curve stays within the tolerance.', icon: 'toolCurve', uses: 'contours',
    fields: [{ name: 'tolerance', label: 'Tolerance (units)', kind: 'number', value: 2, min: 0.1, max: 50, step: 0.5 }],
  },
  {
    op: 'offset', title: 'Offset Outline...', summary: 'Grow the selected contours, or all, outward; a negative distance shrinks them.', icon: 'pathOffset', uses: 'contours',
    fields: [{ name: 'distance', label: 'Distance (units)', kind: 'number', value: 10, min: -500, max: 500, step: 1 }, { name: 'join', label: 'Corners', kind: 'choice', value: 'round', options: ['round', 'miter', 'bevel'] }],
  },
  {
    op: 'stroke', title: 'Outline Stroke...', summary: 'Turn the selected contours, or all, into the outline of a stroke; open contours too.', icon: 'pathStroke', uses: 'contours',
    fields: [
      { name: 'width', label: 'Width (units)', kind: 'number', value: 40, min: 1, max: 1000, step: 1 },
      { name: 'cap', label: 'Ends', kind: 'choice', value: 'round', options: ['butt', 'round', 'square'] },
      { name: 'join', label: 'Corners', kind: 'choice', value: 'round', options: ['miter', 'round', 'bevel'] },
      { name: 'miter', label: 'Miter limit', kind: 'number', value: 4, min: 1, max: 20, step: 0.5 },
      { name: 'dash', label: 'Dashes (like 40 20)', kind: 'choice', value: '', options: ['', '40 20', '20 20', '10 30', '60 20 10 20'] },
      { name: 'keep_original', label: 'Keep the original contours', kind: 'check', value: false },
    ],
  },
  {
    op: 'round_corners', title: 'Round Corners...', summary: 'Round the selected corner points, or every corner between straight lines.', icon: 'pathCorner', uses: 'points',
    fields: [{ name: 'radius', label: 'Radius (units)', kind: 'number', value: 20, min: 1, max: 1000, step: 1 }, { name: 'smooth', label: 'Smooth fillet (softer, continuous curvature)', kind: 'check', value: false }],
  },
  {
    op: 'ink_trap', title: 'Ink Trap...', summary: 'Cut a notch into the selected corner points, so spreading ink does not fill them at small sizes.', icon: 'pathCorner', uses: 'points',
    fields: [{ name: 'depth', label: 'Depth (units)', kind: 'number', value: 30, min: 1, max: 300, step: 1 }, { name: 'width', label: 'Width (units)', kind: 'number', value: 20, min: 1, max: 300, step: 1 }],
  },
  {
    op: 'corner', command: 'path.apply_corner', title: 'Apply Corner Component...', summary: 'Place a corner glyph (named like _corner.notch) at the selected corners, added to the outline or cut from it.', icon: 'pathCorner', uses: 'points',
    fields: [
      { name: 'corner', label: 'Corner glyph', kind: 'choice', value: '', options: [], from: () => (projectStore.doc.glyphs ?? []).map((g) => g.name).filter((n) => n.startsWith('_corner')) },
      { name: 'mode', label: 'Add or cut', kind: 'choice', value: 'add', options: ['add', 'cut'] },
      { name: 'scale', label: 'Scale', kind: 'number', value: 1, min: 0.1, max: 10, step: 0.1 },
    ],
  },
  {
    op: 'slant', title: 'Slant...', summary: 'Lean the glyph about the baseline for an oblique.', icon: 'pathSlant',
    fields: [{ name: 'angle', label: 'Angle (degrees)', kind: 'number', value: 10, min: -45, max: 45, step: 0.5 }, { name: 'correct', label: 'Rotation correction (keeps stems and horizontals)', kind: 'check', value: true }],
  },
];

const PREVIEW_MS = 120;

function target(ed: Editor, op: PathOp): Record<string, unknown> | null {
  const g = ed.glyph!;
  const base: Record<string, unknown> = { name: g.name, master: g.master };
  if (op.uses === 'contours') base.contours = selectedContours(ed).join(',');
  if (op.uses === 'chosen') {
    const which = selectedContours(ed);
    if (!which.length || which.length === ed.contours.length) { notice('Select a point on each contour to combine with the others.', 'info'); return null; }
    base.contours = which.join(',');
  }
  if (op.uses === 'points') {
    const picks = [...ed.sel].map(unkey).filter((r) => { const p = ed.contours[r.c]?.[r.i]; return !!p && isOn(p); });
    base.points = picks.map((r) => `${r.c}:${r.i}`).join(',');
    if (op.op === 'ink_trap' && !picks.length) { notice('Select the corner points for ink traps.', 'info'); return null; }
  }
  return base;
}

async function runOp(ed: Editor, name: string, params: Record<string, unknown>): Promise<boolean> {
  const g = ed.glyph;
  if (!g) return false;
  try {
    await api.run(name, params);
  } catch (err) {
    noticeError(err);
    return false;
  }
  ed.sel.clear();
  await ed.load(g.name);
  return true;
}

class OpDialog extends Dialog {
  private readonly form = el<HTMLFormElement>('<form class="ui-form ui-path-form"></form>');
  private readonly count = el('<p class="ui-insp-note ui-path-count" aria-live="polite"></p>');
  private readonly apply = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Apply</button>');
  private op: PathOp | null = null;
  private base: Record<string, unknown> = {};
  private timer = 0;
  private seq = 0;

  constructor(private readonly ed: Editor) {
    super('Path', 'path');
    const cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>');
    this.body.append(this.form, this.count);
    this.foot.append(cancel, this.apply);
    cancel.addEventListener('click', () => this.close());
    this.apply.addEventListener('click', () => void this.go());
    this.form.addEventListener('input', () => this.later());
    this.form.addEventListener('change', () => this.later());
    this.form.addEventListener('submit', (e) => { e.preventDefault(); void this.go(); });
    this.form.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !(e.target instanceof HTMLButtonElement && !e.target.matches('.ui-dd-btn'))) { e.preventDefault(); void this.go(); } });
  }

  show(op: PathOp, base: Record<string, unknown>): void {
    this.op = op;
    this.base = base;
    this.setTitle(op.title.replace('...', ''));
    this.form.replaceChildren(...(op.fields ?? []).map((f) => this.field(f)));
    setText(this.count, '');
    this.open(this.form.querySelector<HTMLElement>('input, select') ?? undefined);
    this.later();
  }

  override close(): void {
    window.clearTimeout(this.timer);
    this.seq++;
    this.ed.preview(null);
    super.close();
  }

  private field(f: Field): HTMLElement {
    if (f.kind === 'check') return el(`<label class="ui-check"><input type="checkbox" name="${f.name}"${f.value ? ' checked' : ''}>${f.label}</label>`);
    if (f.kind === 'choice') {
      const list = f.from ? f.from() : f.options;
      const opts = list.map((o) => `<option value="${o}"${o === f.value ? ' selected' : ''}>${o || 'solid'}</option>`).join('');
      return el(`<label class="ui-field">${f.label}<select class="ui-input" name="${f.name}">${opts}</select></label>`);
    }
    return el(`<label class="ui-field">${f.label}<input class="ui-input" type="number" name="${f.name}" value="${f.value}"${f.min !== undefined ? ` min="${f.min}"` : ''}${f.max !== undefined ? ` max="${f.max}"` : ''}${f.step ? ` step="${f.step}"` : ''}></label>`);
  }

  private values(): Record<string, unknown> {
    const out: Record<string, unknown> = {};
    for (const f of this.op?.fields ?? []) {
      const input = q<HTMLInputElement>(this.form, `[name="${f.name}"]`);
      if (f.kind === 'check') out[f.name] = input.checked;
      else if (f.kind === 'number') out[f.name] = Number(input.value);
      else out[f.name] = input.value;
    }
    return out;
  }

  private later(): void {
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.preview(), PREVIEW_MS);
  }

  private async preview(): Promise<void> {
    const op = this.op;
    if (!op || !this.isOpen) return;
    const mine = ++this.seq;
    const { name, master, ...rest } = this.base;
    try {
      const r = await api.run('path.preview', { name, master, op: op.op, params: JSON.stringify({ ...rest, ...this.values() }) });
      if (mine !== this.seq || !this.isOpen) return;
      const res = (r as { result?: { svgPath: string; contours: number; points: number } }).result ?? (r as unknown as { svgPath: string; contours: number; points: number });
      this.ed.preview(res.svgPath || 'M0 0');
      setText(this.count, `Makes ${res.contours} contour${res.contours === 1 ? '' : 's'}, ${res.points} points.`);
    } catch (err) {
      if (mine !== this.seq) return;
      this.ed.preview(null);
      setText(this.count, err instanceof Error ? err.message : String(err));
    }
  }

  private async go(): Promise<void> {
    const op = this.op;
    if (!op) return;
    this.apply.disabled = true;
    const ok = await runOp(this.ed, op.command ?? `path.${op.op}`, { ...this.base, ...this.values() });
    this.apply.disabled = false;
    if (ok) this.close();
  }
}

export function mountPathMenu(ed: Editor): void {
  let dialog: OpDialog | null = null;
  const editing = (): boolean => ed.isOpen && !!ed.glyph;
  const start = (op: PathOp): void => {
    if (!ed.glyph) return;
    const base = target(ed, op);
    if (!base) return;
    if (['union', 'subtract', 'intersect', 'exclude'].includes(op.op)) { void runOp(ed, 'path.boolean', { ...base, op: op.op }); return; }
    if (!op.fields) { void runOp(ed, `path.${op.op}`, base); return; }
    dialog ??= new OpDialog(ed);
    dialog.show(op, base);
  };
  const list: WindowCommand[] = OPS.map((op) => ({ id: `path.${op.op}_here`, title: op.title, summary: op.summary, icon: op.icon, group: 'Path', keys: op.keys, enabled: editing, run: () => start(op) }));
  const box = (): { x0: number; y0: number; x1: number; y1: number } => ({ x0: 0, y0: ed.descender, x1: ed.glyph?.width ?? ed.upm, y1: ed.ascender });
  const align = (how: AlignHow): void => {
    const which = selectedContours(ed);
    if (!which.length) { notice('Select a point on each contour to align.', 'info'); return; }
    void ed.commit(alignContours(ed.contours, which, how, box()));
  };
  const spread = (axis: 'x' | 'y'): void => {
    const next = distributeContours(ed.contours, selectedContours(ed), axis);
    if (!next) { notice('Select a point on three or more contours to distribute.', 'info'); return; }
    void ed.commit(next);
  };
  const aligns: Array<[AlignHow, string, string]> = [['left', 'Align Left', 'alignLeft'], ['centerH', 'Align Centres Horizontally', 'alignCenterH'], ['right', 'Align Right', 'alignRight'], ['top', 'Align Top', 'alignTop'], ['centerV', 'Align Centres Vertically', 'alignCenterV'], ['bottom', 'Align Bottom', 'alignBottom']];
  for (const [how, title, iconName] of aligns) {
    list.push({ id: `path.align_${how}`, title, summary: `${title.replace('Align', 'Line up')} the selected contours, or one contour within the advance width and the ascender and descender.`, icon: iconName, group: 'Path', enabled: editing, run: () => align(how) });
  }
  list.push(
    { id: 'path.distribute_h', title: 'Distribute Horizontally', summary: 'Space three or more selected contours evenly from left to right.', icon: 'distributeH', group: 'Path', enabled: editing, run: () => spread('x') },
    { id: 'path.distribute_v', title: 'Distribute Vertically', summary: 'Space three or more selected contours evenly from bottom to top.', icon: 'distributeV', group: 'Path', enabled: editing, run: () => spread('y') },
  );
  commands.add(...list);
}
