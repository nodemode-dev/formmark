import { setAttr, setClass } from './dom';

const MIN = 180;
const MAX = 420;
const FIRST = 232;
const FOLD = 120;
const NARROW = '(max-width: 900px)';
const root = document.documentElement;

export interface SideSeamParts { bar: HTMLElement; fold: HTMLElement; sideKey: string; widthKey: string }

const read = (key: string): string => { try { return localStorage.getItem(key) ?? ''; } catch { return ''; } };
const write = (key: string, value: string): void => { try { localStorage.setItem(key, value); } catch { return; } };

/** The side panel's edge: drag it from 180 to 420 px, below 120 it folds to icons; the arrow tab folds it and brings it back;
 * a double click or Enter puts the width back, the arrows, Home and End change it. The first script of index.html has already
 * put the kept width and state in place, so nothing moves here. */
export function sideSeam({ bar, fold, sideKey, widthKey }: SideSeamParts): void {
  let width = FIRST;
  const rail = (): boolean => root.dataset.side === 'rail';
  const paint = (w: number): void => {
    width = Math.round(Math.max(MIN, Math.min(MAX, w)));
    const px = `${width}px`;
    if (root.style.getPropertyValue('--side-w') !== px) root.style.setProperty('--side-w', px);
    setAttr(bar, 'aria-valuenow', String(width));
  };
  const show = (folded: boolean): void => {
    if (folded !== rail()) { if (folded) root.dataset.side = 'rail'; else delete root.dataset.side; }
    const label = folded ? 'Expand the side panel' : 'Collapse the side panel to icons';
    if (fold.title !== label) { fold.title = label; setAttr(fold, 'aria-label', label); }
    setAttr(fold, 'aria-expanded', String(!folded));
  };
  const save = (): void => { write(widthKey, `${width}px`); write(sideKey, rail() ? 'rail' : 'full'); };
  const kept = parseFloat(read(widthKey));
  paint(Number.isFinite(kept) ? kept : FIRST);
  show(rail());
  fold.addEventListener('click', () => { show(!rail()); save(); });
  const narrow = window.matchMedia(NARROW);
  narrow.addEventListener('change', () => show(narrow.matches || read(sideKey) === 'rail'));
  bar.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    const x0 = e.clientX;
    const from = bar.parentElement?.getBoundingClientRect().width ?? width;
    const before = width;
    setClass(bar, 'is-dragging', true);
    const move = (ev: PointerEvent): void => {
      const raw = from + ev.clientX - x0;
      show(raw < FOLD);
      paint(raw < FOLD ? before : raw);
    };
    const end = (): void => {
      setClass(bar, 'is-dragging', false);
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', end);
      window.removeEventListener('pointercancel', end);
      save();
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', end);
    window.addEventListener('pointercancel', end);
  });
  bar.addEventListener('dblclick', () => { show(false); paint(FIRST); save(); });
  bar.addEventListener('keydown', (e) => {
    const step = e.shiftKey ? 32 : 8;
    const to = e.key === 'ArrowRight' ? width + step : e.key === 'ArrowLeft' ? width - step : e.key === 'Home' ? MIN : e.key === 'End' ? MAX : e.key === 'Enter' ? FIRST : NaN;
    if (Number.isNaN(to)) return;
    e.preventDefault();
    show(false);
    paint(to);
    save();
  });
}
