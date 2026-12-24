import { commands } from '../commands';
import { el, q, setAttr, setTitle, store, stored } from '../dom';
import type { Editor } from './editor';
import { movePoints } from './geometry';
import { moveAdaptive } from './handles';

interface Mode { id: string; key: string; title: string; label: string; summary: string; icon: string; on: string; off: string; words: string }

const ICON = (body: string): string => `<span class="ui-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${body}</svg></span>`;

const ADAPTIVE: Mode = {
  id: 'canvas.adaptive_moves', key: 'formmark.adaptiveMoves', title: 'Adaptive Moves', label: 'Adaptive', words: 'Adaptive moves',
  summary: 'When you move a point, the smooth points and handles between it and the nearest corner move part of the way along, so a round shape stays round.',
  icon: ICON('<path d="M4 17c3-9 13-9 16 0"/><circle cx="12" cy="10.2" r="1.8"/><path d="M12 7V3M10 5l2-2 2 2"/>'),
  on: 'Adaptive moves are on: neighbouring smooth points move along. Click to move only what is selected.',
  off: 'Only what is selected moves. Click to let neighbouring smooth points move part of the way along.',
};
const SIDES: Mode = {
  id: 'canvas.keep_sidebearings', key: 'formmark.keepSidebearings', title: 'Keep Sidebearings', label: 'Sidebearings', words: 'Keep sidebearings',
  summary: 'When you change an outline, its left and right sidebearings stay and the advance width follows, in every master that Match Moves changes.',
  icon: ICON('<path d="M4 4v16M20 4v16M8 12h8M10.5 9.5 8 12l2.5 2.5M13.5 9.5 16 12l-2.5 2.5"/>'),
  on: 'Sidebearings stay: the width follows the outline. Click to keep the width instead.',
  off: 'The width stays when the outline changes. Click to keep the sidebearings instead.',
};

export interface EditModes { adaptive(): boolean }

export function mountEditModes(ed: Editor): EditModes {
  const state = new Map<Mode, boolean>([ADAPTIVE, SIDES].map((m) => [m, stored(m.key) === 'on']));
  const buttons = new Map<Mode, HTMLButtonElement>();
  const bar = q(ed.section, '.ui-editor-bar-inner');
  const apply = (): void => {
    ed.moveWith = state.get(ADAPTIVE) ? moveAdaptive : movePoints;
    ed.movesAll = !!state.get(ADAPTIVE);
    for (const [m, b] of buttons) { setAttr(b, 'aria-pressed', String(!!state.get(m))); setTitle(b, state.get(m) ? m.on : m.off); }
  };
  for (const m of [ADAPTIVE, SIDES]) {
    const b = el<HTMLButtonElement>(`<button class="ui-btn ui-stems-btn" type="button" aria-pressed="false" aria-label="${m.words}">${m.icon}<span>${m.label}</span></button>`);
    b.addEventListener('click', () => { flip(m); ed.canvas.focus({ preventScroll: true }); });
    bar.insertBefore(b, q(bar, '[data-act="fit"]'));
    buttons.set(m, b);
    commands.add({ id: m.id, title: m.title, summary: m.summary, icon: 'toolSelect', group: 'Glyph', enabled: () => ed.isOpen, checked: () => !!state.get(m), run: () => flip(m) });
  }
  const flip = (m: Mode): void => { const on = !state.get(m); state.set(m, on); store(m.key, on ? 'on' : 'off'); apply(); };
  ed.keepSidebearings = () => !!state.get(SIDES);
  apply();
  return { adaptive: () => !!state.get(ADAPTIVE) };
}
