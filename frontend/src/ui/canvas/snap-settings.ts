import { commands } from '../commands';
import { store, stored } from '../dom';
import { notice } from '../notice';
import type { SnapKind } from './snap-suggest';

export interface SnapSettings { suggest: boolean; kinds: Record<SnapKind, boolean>; measure: boolean; measureHold: boolean }

const KEY = 'formmark.snapSettings';
export const SNAP_KINDS: readonly SnapKind[] = ['grid', 'node', 'handle', 'extreme', 'stem', 'metric', 'guide', 'master', 'neighbour'];

const allKinds = (): Record<SnapKind, boolean> => Object.fromEntries(SNAP_KINDS.map((k) => [k, true])) as Record<SnapKind, boolean>;

function load(): SnapSettings {
  const s: SnapSettings = { suggest: true, kinds: allKinds(), measure: true, measureHold: false };
  try {
    const v = JSON.parse(stored(KEY) ?? 'null') as Partial<SnapSettings> | null;
    if (!v || typeof v !== 'object') return s;
    if (typeof v.suggest === 'boolean') s.suggest = v.suggest;
    if (typeof v.measure === 'boolean') s.measure = v.measure;
    if (typeof v.measureHold === 'boolean') s.measureHold = v.measureHold;
    if (v.kinds && typeof v.kinds === 'object') for (const k of SNAP_KINDS) if (typeof v.kinds[k] === 'boolean') s.kinds[k] = v.kinds[k];
  } catch { return s; }
  return s;
}

let current = load();
const listeners = new Set<(s: SnapSettings) => void>();

export function snapSettings(): SnapSettings {
  return { ...current, kinds: { ...current.kinds } };
}

export function onSnapSettings(cb: (s: SnapSettings) => void): () => void {
  listeners.add(cb);
  return () => { listeners.delete(cb); };
}

export function setSnapSettings(patch: Partial<SnapSettings>): void {
  const next: SnapSettings = { ...current, ...patch, kinds: { ...current.kinds, ...(patch.kinds ?? {}) } };
  const same = next.suggest === current.suggest && next.measure === current.measure && next.measureHold === current.measureHold && SNAP_KINDS.every((k) => next.kinds[k] === current.kinds[k]);
  if (same) return;
  current = next;
  store(KEY, JSON.stringify(current));
  for (const cb of listeners) cb(snapSettings());
}

commands.add({
  id: 'view.snap_suggestions',
  title: 'Snap Suggestions',
  summary: 'Turn on or off the snap candidates shown while you drag a point, a handle, a contour or a component; off, points snap as they did before.',
  icon: 'toolSelect',
  group: 'View',
  keys: 'Mod+Shift+;',
  checked: () => current.suggest,
  run: () => {
    const on = !current.suggest;
    setSnapSettings({ suggest: on });
    notice(on ? 'Snap suggestions are on: dragging shows where a point can land.' : 'Snap suggestions are off: points snap to the grid, guides, metrics and other points only.', 'info');
  },
}, {
  id: 'view.quick_measurements',
  title: 'Quick Measurements',
  summary: 'Turn on or off the distance, angle and offset readouts shown on the canvas as you point at and drag points.',
  icon: 'toolMeasure',
  group: 'View',
  keys: 'Mod+Shift+M',
  checked: () => current.measure,
  run: () => {
    const on = !current.measure;
    setSnapSettings({ measure: on });
    notice(on ? 'Quick measurements are on.' : 'Quick measurements are off.', 'info');
  },
});
