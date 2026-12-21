import { setAttr } from './dom';

const REACH = 48;
const HEAD = 44;
const FOCUSABLE = 'button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), a[href], [tabindex="0"]';

interface Spot { x: number; y: number }

function kept(key: string): Spot {
  try {
    const v = JSON.parse(localStorage.getItem(key) ?? 'null') as Partial<Spot> | null;
    return { x: Number.isFinite(v?.x) ? Number(v?.x) : 0, y: Number.isFinite(v?.y) ? Number(v?.y) : 0 };
  } catch {
    return { x: 0, y: 0 };
  }
}

/** Lets the Preferences window be dragged by its head, remembers where it was left, and keeps Tab inside it. The rail, the
 * wire and the port are the window's children, so they move with it. Returns the call that puts it in place when it opens. */
export function movableFrame(frame: HTMLElement, head: HTMLElement, key: string): () => void {
  let offset: Spot = { x: 0, y: 0 };
  const move = (x: number, y: number): void => {
    const r = frame.getBoundingClientRect();
    if (!r.width) return;
    const left = r.left - offset.x;
    const top = r.top - offset.y;
    offset = {
      x: Math.min(Math.max(x, REACH - r.width - left), window.innerWidth - REACH - left),
      y: Math.min(Math.max(y, -top), window.innerHeight - HEAD - top),
    };
    frame.style.translate = offset.x || offset.y ? `${offset.x}px ${offset.y}px` : '';
  };
  head.addEventListener('pointerdown', (e) => {
    if (e.button !== 0 || (e.target instanceof Element && e.target.closest('button, input, label'))) return;
    const from = { ...offset };
    const sx = e.clientX;
    const sy = e.clientY;
    head.setPointerCapture(e.pointerId);
    const drag = (ev: PointerEvent): void => move(from.x + ev.clientX - sx, from.y + ev.clientY - sy);
    const end = (): void => {
      head.removeEventListener('pointermove', drag);
      head.removeEventListener('pointerup', end);
      head.removeEventListener('pointercancel', end);
      try { localStorage.setItem(key, JSON.stringify(offset)); } catch { return; }
    };
    head.addEventListener('pointermove', drag);
    head.addEventListener('pointerup', end);
    head.addEventListener('pointercancel', end);
  });
  frame.addEventListener('keydown', (e) => {
    if (e.key !== 'Tab') return;
    const all = Array.from(frame.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((n) => n.tabIndex >= 0 && n.getClientRects().length > 0);
    const first = all[0];
    const last = all[all.length - 1];
    if (!first || !last) return;
    const at = document.activeElement;
    if (e.shiftKey ? at === first || at === frame : at === last) {
      e.preventDefault();
      (e.shiftKey ? last : first).focus();
    }
  });
  return () => {
    offset = { x: 0, y: 0 };
    frame.style.translate = '';
    const at = kept(key);
    if (at.x || at.y) move(at.x, at.y);
  };
}

/** The rail is one tab stop: Up, Down, Home and End choose a section and focus it. */
export function railKeys(nav: HTMLElement): void {
  nav.addEventListener('keydown', (e) => {
    const tabs = Array.from(nav.querySelectorAll<HTMLElement>('[role="tab"]')).filter((t) => !t.hidden);
    const at = tabs.indexOf(document.activeElement as HTMLElement);
    const step = e.key === 'ArrowDown' ? 1 : e.key === 'ArrowUp' ? -1 : 0;
    const to = e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : step && at >= 0 ? (at + step + tabs.length) % tabs.length : -1;
    const tab = tabs[to];
    if (!tab) return;
    e.preventDefault();
    tab.focus({ preventScroll: true });
    tab.click();
  });
}

export const markTab = (tab: HTMLElement, on: boolean): void => {
  setAttr(tab, 'aria-selected', String(on));
  setAttr(tab, 'tabindex', on ? '0' : '-1');
};

export const expandGears = (on: boolean): void => {
  for (const b of Array.from(document.querySelectorAll<HTMLElement>('[data-prefs-open]'))) setAttr(b, 'aria-expanded', String(on));
};
