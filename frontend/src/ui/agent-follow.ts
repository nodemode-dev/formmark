import { call } from '../io/api';
import { live } from '../io/live';
import { glyphEditor } from './canvas/index';
import { commands } from './commands';
import { store, stored } from './dom';
import { notice } from './notice';
import { projectStore } from './project-store';

const KEY = 'formmark.followAgents';
const QUIET_MS = 2500;
const REPORT_MS = 800;
let follow = stored(KEY) !== 'off';
let touched = 0;
let last = '';

const visible = (sel: string): boolean => !!document.querySelector(`${sel}:not([hidden])`);

function state(): Record<string, string> {
  const ed = glyphEditor();
  const editing = !!ed?.isOpen && !!ed.glyph;
  const view = !projectStore.doc.open ? 'start' : editing ? 'glyph' : visible('.ui-kerning') ? 'kerning' : visible('.ui-features') ? 'features' : 'overview';
  const picked = Array.from(document.querySelectorAll<HTMLElement>('.ui-cell.is-selected')).map((c) => c.dataset.key ?? '').filter(Boolean);
  const master = projectStore.master || projectStore.doc.masters?.[0]?.name || '';
  return { glyph: editing && ed?.glyph ? ed.glyph.name : '', selection: picked.join(' '), master, view };
}

function report(): void {
  if (document.hidden) return;
  const now = state();
  const text = JSON.stringify(now);
  if (text === last) return;
  last = text;
  call('POST', '/api/window', now).catch(() => { last = ''; });
}

function cue(name: string): void {
  const cell = document.querySelector<HTMLElement>(`.ui-cell[data-key="${CSS.escape(name)}"]`);
  if (!cell) return;
  cell.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  cell.classList.remove('is-agent');
  void cell.offsetWidth;
  cell.classList.add('is-agent');
}

function arrive(m: Record<string, unknown>): void {
  if (!follow || Date.now() - touched < QUIET_MS) return;
  const names = Array.isArray(m.glyphs) ? m.glyphs.filter((n): n is string => typeof n === 'string') : [];
  const known = new Set((projectStore.doc.glyphs ?? []).map((g) => g.name));
  const first = names.find((n) => known.has(n));
  if (!first) return;
  const ed = glyphEditor();
  if (ed?.isOpen) {
    if (ed.glyph && !names.includes(ed.glyph.name)) void ed.open(first);
    return;
  }
  cue(first);
}

const working = (e: Event): void => {
  const t = e.target;
  if (t instanceof Element && t.closest('.ft-dock, .ft-consent')) return;
  touched = Date.now();
};
for (const kind of ['pointerdown', 'keydown', 'wheel']) window.addEventListener(kind, working, { capture: true, passive: true });
document.addEventListener('animationend', (e) => { const t = e.target as HTMLElement; if (t.classList?.contains('is-agent')) t.classList.remove('is-agent'); });
live.on('agent', arrive);
window.setInterval(report, REPORT_MS);

commands.add({
  id: 'view.follow_agents', title: 'Follow Agents', summary: 'Turn on or off whether the window shows each glyph an agent changes, when you are not working in it.', icon: 'terminal', group: 'View',
  checked: () => follow,
  run: () => {
    follow = !follow;
    store(KEY, follow ? 'on' : 'off');
    notice(follow ? 'The window follows agents to the glyphs they change.' : 'The window stays where you leave it while agents work.', 'info');
  },
});
