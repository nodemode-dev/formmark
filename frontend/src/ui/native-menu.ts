import { onShellMounted } from '../app';
import { catalogue } from '../io/catalogue';
import { commands } from './commands';
import { anyDialogOpen } from './dialogs';
import { MENUS, rowOf, type MenuItem } from './menubar';

export const wantsNativeMenus = (): boolean => '__TAURI_INTERNALS__' in window && /Mac/.test(navigator.platform || navigator.userAgent);

const APP_ITEMS = new Set(['window:help.about', 'window:app.settings']);
const RESERVED = new Set(['Mod+C', 'Mod+V', 'Mod+X', 'Mod+A', 'Mod+Z', 'Mod+Shift+Z', 'Mod+H', 'Mod+Alt+H', 'Mod+Q', 'Mod+M']);
const HELD: Record<string, string> = { Mod: 'CmdOrCtrl', Other: 'Ctrl', Alt: 'Alt', Shift: 'Shift' };
const NAMED: Record<string, string> = { ArrowLeft: 'Left', ArrowRight: 'Right', ArrowUp: 'Up', ArrowDown: 'Down', Return: 'Enter' };
const WHOLE = new Set(['Delete', 'Backspace', 'Escape', 'Enter', 'Tab', 'Space', 'Home', 'End', 'PageUp', 'PageDown', 'Left', 'Right', 'Up', 'Down', '=', '-', '[', ']', ',', '.', '/', ';', "'", '`', '\\']);

export function accelerator(keys: string | undefined): string | null {
  if (!keys || RESERVED.has(keys)) return null;
  const parts = keys.split('+');
  const held = parts.slice(0, -1);
  if (!held.includes('Mod') && !held.includes('Other')) return null;
  const out: string[] = [];
  for (const h of held) {
    if (!HELD[h]) return null;
    out.push(HELD[h]);
  }
  const key = NAMED[parts[parts.length - 1]] ?? parts[parts.length - 1];
  if (/^[A-Za-z0-9]$/.test(key)) out.push(key.toUpperCase());
  else if (WHOLE.has(key) || /^F([1-9]|1[0-2])$/.test(key)) out.push(key);
  else return null;
  return out.join('+');
}

export function tidy(items: MenuItem[]): MenuItem[] {
  const out: MenuItem[] = [];
  for (const i of items) {
    if (typeof i === 'string' && APP_ITEMS.has(i)) continue;
    if (i === '-' && (!out.length || out[out.length - 1] === '-')) continue;
    out.push(i);
  }
  while (out[out.length - 1] === '-') out.pop();
  return out;
}

const shape = (items: MenuItem[]): unknown[] => items.map((i) => (typeof i === 'object' ? [i.label, shape(i.items)] : i === '-' ? i : [i, rowOf(i)?.label ?? null]));

type Api = typeof import('@tauri-apps/api/menu');
type Native = Awaited<ReturnType<Api['MenuItem']['new']>>;
interface Def { label: string; items: MenuItem[] }
interface Live { id: string; native: Native; enabled: boolean }

export class NativeMenus {
  private working = false;
  private again = false;
  private off = false;
  private timer = 0;
  private built = '';
  private rows: Live[] = [];

  start(): void {
    document.documentElement.classList.add('has-native-menus');
    catalogue.onChange(() => this.schedule(0));
    for (const type of ['pointerup', 'keyup'] as const) document.addEventListener(type, () => this.schedule(), { capture: true, passive: true });
    window.addEventListener('focus', () => this.schedule());
    this.schedule(0);
  }

  schedule(delay = 250): void {
    if (this.off) return;
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.sync(), delay);
  }

  private async sync(): Promise<void> {
    if (this.working) {
      this.again = true;
      return;
    }
    this.working = true;
    try {
      const defs: Def[] = MENUS.map((def) => ({ label: def.label, items: tidy(def.items()) }));
      const now = JSON.stringify(defs.map((d) => [d.label, shape(d.items)]));
      if (now !== this.built) {
        await this.build(defs);
        this.built = now;
      } else {
        for (const row of this.rows) {
          const enabled = rowOf(row.id)?.enabled ?? false;
          if (enabled === row.enabled) continue;
          await row.native.setEnabled(enabled);
          row.enabled = enabled;
        }
      }
      document.documentElement.classList.add('has-native-menus');
    } catch (err) {
      this.off = true;
      console.warn('[formmark] the macOS menu bar could not be built; on macOS no menu bar is drawn in the window, so Search Commands (Cmd+K) reaches every command', err);
    } finally {
      this.working = false;
      if (this.again) {
        this.again = false;
        this.schedule(0);
      }
    }
  }

  private async build(defs: Def[]): Promise<void> {
    const api: Api = await import('@tauri-apps/api/menu');
    const rows: Live[] = [];
    const sep = (): Promise<unknown> => api.PredefinedMenuItem.new({ item: 'Separator' });
    const item = (text: string, keys: string | undefined, enabled: boolean, run: () => void): Promise<Native> => {
      const acc = accelerator(keys);
      const base = { text, enabled, action: () => { if (!anyDialogOpen()) run(); } };
      return acc ? api.MenuItem.new({ ...base, accelerator: acc }).catch(() => api.MenuItem.new(base)) : api.MenuItem.new(base);
    };
    const from = async (items: MenuItem[]): Promise<unknown[]> => {
      const out: unknown[] = [];
      for (const i of items) {
        if (i === '-') out.push(await sep());
        else if (typeof i === 'object') {
          const kids = await from(i.items);
          if (kids.length) out.push(await api.Submenu.new({ text: i.label, items: kids as never[] }));
        } else {
          const row = rowOf(i);
          if (!row) continue;
          const keys = i.startsWith('window:') ? commands.get(i.slice(7))?.keys : undefined;
          const native = await item(row.label, keys, row.enabled, () => { const r = rowOf(i); if (r?.enabled) r.run(); });
          rows.push({ id: i, native, enabled: row.enabled });
          out.push(native);
        }
      }
      return out;
    };
    const top: unknown[] = [
      await api.Submenu.new({
        text: 'FormMark',
        items: [
          await item('About FormMark', undefined, true, () => { commands.run('help.about'); }),
          await sep(),
          await item('Settings...', 'Mod+,', true, () => { commands.run('app.settings'); }),
          await sep(),
          await api.PredefinedMenuItem.new({ item: 'Hide' }),
          await api.PredefinedMenuItem.new({ item: 'HideOthers' }),
          await api.PredefinedMenuItem.new({ item: 'ShowAll' }),
          await sep(),
          await api.PredefinedMenuItem.new({ item: 'Quit' }),
        ] as never[],
      }),
    ];
    for (const def of defs) {
      const kids = await from(def.items);
      if (def.label === 'Edit') {
        kids.push(await sep());
        for (const k of ['Cut', 'Copy', 'Paste', 'SelectAll'] as const) kids.push(await api.PredefinedMenuItem.new({ item: k }));
      }
      if (def.label === 'Window') kids.push(await sep(), await api.PredefinedMenuItem.new({ item: 'Minimize' }), await api.PredefinedMenuItem.new({ item: 'Fullscreen' }));
      if (kids.length) top.push(await api.Submenu.new({ text: def.label, items: kids as never[] }));
    }
    const menu = await api.Menu.new({ items: top as never[] });
    await menu.setAsAppMenu();
    this.rows = rows;
  }
}

onShellMounted(() => {
  if (wantsNativeMenus()) new NativeMenus().start();
});
