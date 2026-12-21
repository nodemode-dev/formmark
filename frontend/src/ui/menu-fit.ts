const MENU_SHARE = 0.75;
export const MENU_PAD = 4;

export const menuCap = (top: number): number => Math.max(0, Math.min(Math.floor(window.innerHeight * MENU_SHARE), Math.floor(window.innerHeight - top - MENU_PAD)));

const barFloor = (): number => {
  const r = document.querySelector('.ui-menubar')?.getBoundingClientRect();
  return r && r.height > 0 ? r.bottom + MENU_PAD : MENU_PAD;
};

/** Shows a menu at the pointer: below and right of it when it fits, else above or to the left, so the pointer is at a
 * corner and never on a row; at most three quarters of the window tall and never over the menu bar. */
export function placeAt(panel: HTMLElement, x: number, y: number): void {
  const floor = barFloor();
  panel.style.visibility = 'hidden';
  panel.hidden = false;
  panel.style.maxHeight = `${menuCap(floor)}px`;
  const { width: w, height: h } = panel.getBoundingClientRect();
  const fitsRight = x + w <= window.innerWidth - MENU_PAD;
  const fitsBelow = y + h <= window.innerHeight - MENU_PAD;
  panel.style.left = `${Math.round(Math.max(MENU_PAD, Math.min(fitsRight ? x : x - w, window.innerWidth - w - MENU_PAD)))}px`;
  panel.style.top = `${Math.round(Math.max(floor, Math.min(fitsBelow ? y : y - h, window.innerHeight - h - MENU_PAD)))}px`;
  panel.style.visibility = '';
}
