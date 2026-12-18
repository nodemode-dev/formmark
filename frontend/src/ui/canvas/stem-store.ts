import { store, stored } from '../dom';

export interface StandardStem { name: string; axis: 'x' | 'y'; width: number }
export interface StemListing { master: string; stems: StandardStem[]; automatic: boolean }

const KEY = 'formmark.stemSuggest';
let on = stored(KEY) !== 'off';
let listing: StemListing | null = null;
const listeners = new Set<() => void>();

export const stemSuggestOn = (): boolean => on;
export const stemListing = (): StemListing | null => listing;
export const onStemStore = (fn: () => void): void => { listeners.add(fn); };

export function emitStems(): void { for (const fn of listeners) fn(); }

export function setStemListing(next: StemListing | null): void {
  listing = next;
  emitStems();
}

export function setStemSuggest(v: boolean): boolean {
  if (v === on) return false;
  on = v;
  store(KEY, on ? 'on' : 'off');
  emitStems();
  return true;
}

export function standardStems(): StandardStem[] {
  return on && listing ? listing.stems : [];
}

export function stemSnapSize(d: number, axis: 'x' | 'y', radius: number): number {
  let best = d, gap = radius;
  for (const s of standardStems()) {
    if (s.axis !== axis) continue;
    const g = Math.abs(Math.abs(d) - s.width);
    if (g <= gap) { gap = g; best = Math.sign(d || 1) * s.width; }
  }
  return best;
}
