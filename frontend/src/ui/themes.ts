import { commands } from './commands';
import { store, stored } from './dom';
import { accentInk, THEMES } from './theme-list';

export type Theme = 'dark' | 'light';
export interface Look { theme: string; accent: string }

export const DEFAULT_THEME = 'form-dark';
export const DEFAULT_LIGHT = 'light';
export const DEFAULT_ACCENT = '#e8b546';
const LIGHT_PARTNER = '#7a5a0c';
const OLD_DEFAULT_ACCENT = '#99e05a';
const KEY = 'formmark.look';
const VARS_KEY = 'formmark.lookVars';
const OLD_KEY = 'formmark.theme';
const listeners = new Set<(theme: Theme) => void>();
const read = stored;

export function readLook(): Look {
  try {
    const saved = JSON.parse(read(KEY) ?? 'null') as Partial<Look> | null;
    if (saved && typeof saved.theme === 'string') return { theme: THEMES[saved.theme] ? saved.theme : DEFAULT_THEME, accent: /^#[0-9a-f]{6}$/i.test(saved.accent ?? '') && saved.accent!.toLowerCase() !== OLD_DEFAULT_ACCENT ? saved.accent! : DEFAULT_ACCENT };
  } catch {
    return { theme: DEFAULT_THEME, accent: DEFAULT_ACCENT };
  }
  return { theme: read(OLD_KEY) === 'light' ? DEFAULT_LIGHT : DEFAULT_THEME, accent: DEFAULT_ACCENT };
}

export function shownAccent(look: Look): string {
  return THEMES[look.theme]?.light && look.accent.toLowerCase() === DEFAULT_ACCENT ? LIGHT_PARTNER : look.accent;
}

function lookVars(look: Look): Record<string, string> {
  const profile = THEMES[look.theme] ?? THEMES[DEFAULT_THEME];
  const accent = shownAccent(look);
  return {
    ...profile.vars,
    '--surface-2': profile.vars['--bg-node'] ?? profile.vars['--bg-secondary'],
    '--bg-input': profile.vars['--bg-tertiary'],
    '--accent-color': accent,
    '--accent-color-dim': `${accent}33`,
    '--accent-contrast': accentInk(accent),
    '--text-on-accent': accentInk(accent),
  };
}

export function applyLook(look: Look = readLook()): void {
  const root = document.documentElement;
  const vars = lookVars(look);
  for (const [name, value] of Object.entries(vars)) if (root.style.getPropertyValue(name) !== value) root.style.setProperty(name, value);
  const mode: Theme = THEMES[look.theme]?.light ? 'light' : 'dark';
  const oled = THEMES[look.theme]?.oled ? 'black' : '';
  if (oled) { if (root.dataset.oled !== oled) root.dataset.oled = oled; } else if ('oled' in root.dataset) delete root.dataset.oled;
  const theme = THEMES[look.theme] ? look.theme : DEFAULT_THEME;
  if (root.dataset.look !== theme) root.dataset.look = theme;
  store(VARS_KEY, JSON.stringify({ mode, theme, oled: !!oled, vars }));
  if (root.dataset.theme === mode) return;
  root.dataset.theme = mode;
  for (const fn of listeners) fn(mode);
}

export function setLook(change: Partial<Look>): void {
  const look = { ...readLook(), ...change };
  store(KEY, JSON.stringify(look));
  applyLook(look);
  document.dispatchEvent(new CustomEvent('formmark:look', { detail: look }));
}

export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
}

export function onTheme(fn: (theme: Theme) => void): () => void {
  listeners.add(fn);
  return () => { listeners.delete(fn); };
}

export function setTheme(theme: Theme): void {
  setLook({ theme: theme === 'light' ? DEFAULT_LIGHT : DEFAULT_THEME });
}

applyLook();

commands.add({
  id: 'theme.toggle',
  title: 'Switch Theme',
  summary: 'Switch the window between the dark and the light theme. The choice is kept for the next start.',
  icon: 'sun',
  group: 'Window',
  run: () => setTheme(currentTheme() === 'dark' ? 'light' : 'dark'),
});
