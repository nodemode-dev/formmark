import { glyphEditor } from '../canvas/index';
import { projectStore } from '../project-store';

export function jumpTo(name: string, master = ''): void {
  if (master && master !== (projectStore.master || projectStore.doc.masters?.[0]?.name)) projectStore.setMaster(master);
  const ed = glyphEditor();
  if (ed) void ed.open(name);
}

export function fillMasters(sel: HTMLSelectElement, withAll = ''): void {
  const names = (projectStore.doc.masters ?? []).map((m) => m.name);
  const key = `${withAll}\n${names.join('\n')}`;
  if (sel.dataset.key === key) return;
  sel.dataset.key = key;
  const opts = [...(withAll ? [['', withAll]] : []), ...names.map((n) => [n, n])].map(([v, t]) => { const o = document.createElement('option'); o.value = v; o.textContent = t; return o; });
  sel.replaceChildren(...opts);
  sel.value = withAll ? '' : projectStore.master || names[0] || '';
}

export const isFont = (): boolean => projectStore.doc.open && projectStore.doc.kind === 'font';
