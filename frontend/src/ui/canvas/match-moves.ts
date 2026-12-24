import { onShellMounted } from '../../app';
import { api } from '../../io/api';
import { commands } from '../commands';
import { el, q, setAttr, setHidden, setTitle, store, stored } from '../dom';
import { notice } from '../notice';
import { projectStore } from '../project-store';
import type { CommitExtras, Editor, GlyphState } from './editor';
import { type Contour, isOn, nextIndex, prevIndex, unkey } from './geometry';
import { glyphEditor } from './index';

type Mode = 'off' | 'same' | 'scaled';
const KEY = 'formmark.matchMoves';
const ORDER: Mode[] = ['off', 'same', 'scaled'];
const WORDS: Record<Mode, string> = { off: 'Match Moves: off', same: 'Match Moves: same', scaled: 'Match Moves: scaled' };
const TIPS: Record<Mode, string> = {
  off: 'Moves change only this master. Click to move the same points in every master too.',
  same: 'Moves apply the same distance to the same points in every other master. Click for scaled moves.',
  scaled: 'Moves apply to the same points in every other master, scaled by each contour\'s size there. Click to turn off.',
};
const ICON = '<span class="ui-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="3.5" y="4" width="8" height="8" rx="1"/><rect x="12.5" y="12" width="8" height="8" rx="1" stroke-dasharray="2 2"/><path d="M9 8h7.5v5M14.5 11l2 2 2-2"/></svg></span>';

let mode: Mode = ORDER.includes(stored(KEY) as Mode) ? stored(KEY) as Mode : 'off';
let button: HTMLButtonElement | null = null;

const masterCount = (): number => projectStore.doc.masters?.length ?? 0;
const shape = (cs: Contour[]): string => cs.map((c) => c.map((p) => (isOn(p) ? '1' : '0')).join('')).join('|');

function paint(): void {
  if (!button) return;
  setHidden(button, masterCount() < 2);
  setAttr(button, 'aria-pressed', String(mode !== 'off'));
  button.querySelectorAll<HTMLElement>('[data-mode]').forEach((s) => setAttr(s, 'aria-hidden', String(s.dataset.mode !== mode)));
  setTitle(button, TIPS[mode]);
}

function setMode(next: Mode): void {
  mode = next;
  store(KEY, mode);
  paint();
}

function nearSelection(cs: Contour[], sel: Set<string>, c: number, i: number): boolean {
  if (sel.has(`${c}:${i}`)) return true;
  for (const n of [prevIndex(cs[c], i), nextIndex(cs[c], i)]) if (n !== null && sel.has(`${c}:${n}`)) return true;
  return false;
}

async function matchCommit(ed: Editor, g: GlyphState, before: Contour[], after: Contour[], points: string, more: CommitExtras): Promise<boolean> {
  if (mode === 'off' || g.stroke || masterCount() < 2 || shape(before) !== shape(after)) return false;
  const sel = new Set([...ed.sel].map((k) => { const r = unkey(k); return `${r.c}:${r.i}`; }));
  let moved = 0;
  for (let c = 0; c < after.length; c++) {
    for (let i = 0; i < after[c].length; i++) {
      const a = before[c][i], b = after[c][i];
      if (a.x === b.x && a.y === b.y) continue;
      if (!ed.movesAll && !nearSelection(after, sel, c, i)) return false;
      moved++;
    }
  }
  if (!moved) return false;
  const r = await api.run('glyph.match_moves', { name: g.name, points, master: g.master, scaled: mode === 'scaled', ...more }) as { result: { skipped: string[] } };
  if (r.result.skipped.length) notice(`Moved in this master only for ${r.result.skipped.join(', ')}: the points there differ from this master's.`, 'info');
  return true;
}

function mount(): void {
  const ed = glyphEditor();
  if (!ed) return;
  ed.matchCommit = (g, before, after, points, more) => matchCommit(ed, g, before, after, points, more);
  ed.matchAll = () => mode !== 'off' && masterCount() > 1;
  const bar = q(ed.section, '.ui-editor-bar-inner');
  button = el<HTMLButtonElement>(`<button class="ui-btn ui-match-btn" type="button" data-act="match-moves" aria-pressed="false">${ICON}<span class="ui-match-words">${ORDER.map((m) => `<span class="ui-match-word" data-mode="${m}">${WORDS[m]}</span>`).join('')}</span></button>`);
  bar.insertBefore(button, q(bar, '[data-act="fit"]'));
  button.addEventListener('click', () => { setMode(ORDER[(ORDER.indexOf(mode) + 1) % ORDER.length]); ed.canvas.focus({ preventScroll: true }); });
  projectStore.onChange(({ kind }) => { if (kind === 'all' || kind === 'meta') paint(); });
  paint();
}

onShellMounted(() => mount());

const editing = (): boolean => !!glyphEditor()?.glyph && masterCount() > 1;
commands.add(
  { id: 'canvas.match_moves', title: 'Match Moves Across Masters', summary: 'Turn on or off moving the same points in every master when you move a point, handle or contour on the canvas.', icon: 'toolSelect', group: 'Glyph', enabled: editing, run: () => setMode(mode === 'off' ? 'same' : 'off') },
  { id: 'canvas.match_moves_scaled', title: 'Match Moves Scaled', summary: 'Move the same points in every master, each move scaled by the size of its contour in that master.', icon: 'toolSelect', group: 'Glyph', enabled: editing, run: () => setMode(mode === 'scaled' ? 'off' : 'scaled') },
);
