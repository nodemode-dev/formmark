import { el, setHidden } from '../dom';
import { projectStore } from '../project-store';

export function masterSelect(label = 'Master'): HTMLSelectElement {
  const sel = el<HTMLSelectElement>(`<select class="ui-input ui-master-select" aria-label="${label}" title="The master you see and edit"></select>`);
  const paint = (): void => {
    const masters = projectStore.doc.masters ?? [];
    const key = masters.map((m) => m.name).join('\n');
    if (sel.dataset.key !== key) {
      sel.dataset.key = key;
      sel.replaceChildren(...masters.map((m) => { const o = document.createElement('option'); o.value = m.name; o.textContent = m.name; return o; }));
    }
    const want = projectStore.master || masters[0]?.name || '';
    if (sel.value !== want) sel.value = want;
    setHidden(sel, masters.length < 2);
  };
  sel.addEventListener('change', () => projectStore.setMaster(sel.value));
  projectStore.onChange(({ kind }) => { if (kind === 'all' || kind === 'meta') paint(); });
  paint();
  return sel;
}

export interface AxisInfo { name: string; tag: string; minimum: number; default: number; maximum: number; map?: number[][] }

export function axesOf(): AxisInfo[] { return ((projectStore.doc as { axes?: AxisInfo[] }).axes ?? []); }

export function userOf(axis: AxisInfo, design: number): number {
  const map = axis.map;
  if (!map?.length) return design;
  if (design <= map[0][1]) return map[0][0];
  for (let i = 1; i < map.length; i++) {
    const [u0, d0] = map[i - 1], [u1, d1] = map[i];
    if (design <= d1) return u0 + ((u1 - u0) * (design - d0)) / ((d1 - d0) || 1);
  }
  return map[map.length - 1][0];
}

export function locationText(loc: Record<string, number>): string {
  return Object.entries(loc).map(([k, v]) => `${k}=${Math.round(v * 100) / 100}`).join(', ');
}
