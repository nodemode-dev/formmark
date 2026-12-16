import { onShellMounted } from '../app';
import { commands } from './commands';
import { q, setAttr, setHtml } from './dom';
import { icon } from './icons';

export type TitlebarMode = 'own' | 'desktop' | 'mac' | 'none';
type Edge = 'North' | 'South' | 'East' | 'West' | 'NorthEast' | 'NorthWest' | 'SouthEast' | 'SouthWest';

const EDGES: Edge[] = ['North', 'South', 'East', 'West', 'NorthEast', 'NorthWest', 'SouthEast', 'SouthWest'];
const T = { minimize: 'Minimise', maximize: 'Maximise', restore: 'Restore', close: 'Close' };
const listeners = new Set<(mode: TitlebarMode) => void>();
let mode: TitlebarMode = 'none';
let api: typeof import('@tauri-apps/api/window') | null = null;

export function titlebarMode(): TitlebarMode {
  const root = document.documentElement;
  if (root.classList.contains('has-own-titlebar')) return 'own';
  if (root.classList.contains('has-desktop-titlebar')) return 'desktop';
  if ('__TAURI_INTERNALS__' in window && root.dataset.shell === 'mac') return 'mac';
  return 'none';
}

export function watchTitlebar(fn: (mode: TitlebarMode) => void): () => void {
  listeners.add(fn);
  fn(mode);
  return () => { listeners.delete(fn); };
}

function paintMode(next: TitlebarMode): void {
  mode = next;
  const root = document.documentElement;
  root.classList.toggle('has-own-titlebar', next === 'own');
  root.classList.toggle('has-desktop-titlebar', next === 'desktop');
  for (const fn of listeners) fn(next);
}

async function win() {
  api ??= await import('@tauri-apps/api/window');
  return api.getCurrentWindow();
}

export const linuxSetting = (): boolean => (mode === 'own' || mode === 'desktop') && /Linux/.test(navigator.userAgent) && !/Android/.test(navigator.userAgent);

export async function useDesktopTitlebar(on: boolean): Promise<void> {
  const { invoke } = await import('@tauri-apps/api/core');
  const got = await invoke<{ mode: TitlebarMode }>('titlebar_set', { desktop: on });
  paintMode(got.mode);
}

onShellMounted(({ hosts }) => {
  mode = titlebarMode();
  if (mode !== 'own' && mode !== 'desktop') return;
  const box = q(hosts.topbar, '.ui-caption');
  const min = q<HTMLButtonElement>(box, '[data-caption="min"]');
  const max = q<HTMLButtonElement>(box, '[data-caption="max"]');
  const close = q<HTMLButtonElement>(box, '[data-caption="close"]');
  for (const [b, glyph, label] of [[min, 'minimize', T.minimize], [close, 'close', T.close]] as const) {
    setHtml(b, icon(glyph), glyph);
    setAttr(b, 'aria-label', label);
    b.title = label;
  }
  let wide: boolean | null = null;
  const paintMax = async (): Promise<void> => {
    const now = await win().then((w) => w.isMaximized()).catch(() => false);
    if (now === wide) return;
    wide = now;
    setHtml(max, icon(now ? 'restore' : 'winMax'), now ? 'restore' : 'winMax');
    setAttr(max, 'aria-label', now ? T.restore : T.maximize);
    max.title = now ? T.restore : T.maximize;
  };
  min.addEventListener('click', () => { void win().then((w) => w.minimize()).catch(() => undefined); });
  max.addEventListener('click', () => { void win().then((w) => w.toggleMaximize()).catch(() => undefined); });
  close.addEventListener('click', () => { void win().then((w) => w.close()).catch(() => undefined); });
  window.addEventListener('resize', () => { void paintMax(); });
  void paintMax();
  for (const grip of Array.from(hosts.root.querySelectorAll<HTMLElement>('.ui-edges .ui-edge'))) {
    const edge = grip.dataset.edge as Edge | undefined;
    if (!edge || !EDGES.includes(edge)) continue;
    grip.addEventListener('mousedown', (e) => {
      if (e.button !== 0 || mode !== 'own' || wide) return;
      e.preventDefault();
      void win().then((w) => w.startResizeDragging(edge as never)).catch(() => undefined);
    });
  }
  commands.add({
    id: 'window.minimize',
    title: 'Minimise',
    summary: 'Minimise the FormMark window.',
    icon: 'minimize',
    group: 'Window',
    run: () => { void win().then((w) => w.minimize()).catch(() => undefined); },
  }, {
    id: 'window.maximize',
    title: 'Maximise or Restore',
    summary: 'Fill the screen with the FormMark window, or put it back to its size.',
    icon: 'winMax',
    group: 'Window',
    run: () => { void win().then((w) => w.toggleMaximize()).catch(() => undefined); },
  });
});
