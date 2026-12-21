import { call } from './io/api';

const FLAGS = '/api/window/flags';

interface TourDock { isOpen(): boolean; guide(): Promise<void> }

let place: { key: string; dock: () => TourDock | null; blocked: () => boolean } | null = null;
let seen: boolean | null = null;

function layout(key: string): Record<string, unknown> {
  try {
    const v: unknown = JSON.parse(localStorage.getItem(key) ?? 'null');
    return v && typeof v === 'object' ? v as Record<string, unknown> : {};
  } catch {
    return {};
  }
}

async function keep(on: boolean): Promise<void> {
  seen = on;
  await call('PUT', FLAGS, { dockTourSeen: on });
}

async function load(): Promise<void> {
  const got = await call<{ dockTourSeen: boolean }>('GET', FLAGS);
  seen = got.dockTourSeen;
  if (!seen && place && layout(place.key).seen === true) await keep(true);
}

/** Whether the dock may start its tour by itself now. It comes once: the engine keeps the mark in the data folder, not the
 * page, whose own storage belongs to one port. */
export function tourMayStart(): boolean {
  if (seen === null) void load().catch(() => undefined);
  return seen === false && !place?.blocked();
}

/** Called once, when the dock is there: reads the mark, and sets it when a tour ends, by Done, Skip, Esc or the dock closing. */
export function watchDockTour(key: string, dock: () => TourDock | null, blocked: () => boolean): void {
  place = { key, dock, blocked };
  void load().catch(() => undefined);
  let running = false;
  const look = (): void => {
    const on = document.querySelector<HTMLElement>('.ft-tour')?.hidden === false;
    if (running && !on) void keep(true).catch(() => undefined);
    running = on;
  };
  const each = new MutationObserver(look);
  const born = new MutationObserver(() => {
    const tour = document.querySelector('.ft-tour');
    if (!tour) return;
    born.disconnect();
    each.observe(tour, { attributes: true, attributeFilter: ['hidden'] });
    look();
  });
  born.observe(document.body, { childList: true });
}

/** Clears the mark, so the tour comes back at the next opening of the dock. */
export async function forgetDockTour(): Promise<void> {
  if (place) {
    const { seen: _old, ...rest } = layout(place.key);
    try { localStorage.setItem(place.key, JSON.stringify(rest)); } catch { void 0; }
  }
  await keep(false);
}

/** Shows the tour now when the dock is open and answers true; else it comes at the next opening. */
export async function showDockTourAgain(): Promise<boolean> {
  await forgetDockTour();
  const dock = place?.dock();
  if (!dock?.isOpen()) return false;
  void dock.guide();
  return true;
}
