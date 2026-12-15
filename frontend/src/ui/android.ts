import { onShellMounted } from '../app';
import { api } from '../io/api';
import { live } from '../io/live';
import { notice, noticeError } from './notice';
import { projectStore } from './project-store';
import { runCommand } from './run';

export interface AndroidBridge {
  save(token: string, path: string, name: string, mime: string): void;
  saveFolder(token: string, path: string): void;
  share(token: string, path: string, name: string, mime: string): void;
  home(token: string): void;
  termuxProbe(token: string): void;
  termuxAllow(token: string): void;
  termuxStart(token: string, id: string): void;
}

interface Shared { path: string; name: string; svg?: string }
type Holder = { FormmarkAndroid?: AndroidBridge; __formmarkAndroidDone?: (token: string, said: string) => void; __FORM_PLATFORM__?: { os?: string; form?: string }; formmarkOpenFiles?: (items: Shared[]) => void };

const holder = window as unknown as Holder;
const waiting = new Map<string, (said: string) => void>();
let serial = 0;

const MIME: Record<string, string> = {
  otf: 'font/otf', ttf: 'font/ttf', woff: 'font/woff', woff2: 'font/woff2', svg: 'image/svg+xml', png: 'image/png', webp: 'image/webp', jpg: 'image/jpeg',
  ico: 'image/vnd.microsoft.icon', icns: 'image/icns', pdf: 'application/pdf', zip: 'application/zip', css: 'text/css', html: 'text/html', json: 'application/json',
};

export const onAndroid = (): boolean => document.documentElement.dataset.platform === 'android';

export function bridge(): AndroidBridge | null {
  return onAndroid() ? holder.FormmarkAndroid ?? null : null;
}

holder.__formmarkAndroidDone = (token: string, said: string): void => {
  const fn = waiting.get(token);
  waiting.delete(token);
  fn?.(said);
};

export function ask(start: (token: string) => void): Promise<string> {
  serial += 1;
  const token = `fm-${serial}-${Date.now()}`;
  return new Promise((done) => {
    waiting.set(token, done);
    start(token);
  });
}

const mimeOf = (path: string): string => MIME[path.toLowerCase().replace(/^.*\./, '')] ?? 'application/octet-stream';
const nameOf = (path: string): string => path.replace(/^.*[\\/]/, '');

export async function saveToDevice(path: string): Promise<void> {
  const b = bridge();
  if (!b) return;
  const said = await ask((t) => b.save(t, path, nameOf(path), mimeOf(path)));
  if (said) notice(`Saved ${said} to this device.`, 'ok');
}

export async function shareFromDevice(path: string): Promise<void> {
  const b = bridge();
  if (b) await ask((t) => b.share(t, path, nameOf(path), mimeOf(path)));
}

export async function saveFolderToDevice(folder: string): Promise<void> {
  const b = bridge();
  if (!b) return;
  const said = await ask((t) => b.saveFolder(t, folder));
  if (said) notice(`Saved ${said} file${said === '1' ? '' : 's'} to the folder you chose.`, 'ok');
}

async function openShared(items: Shared[]): Promise<void> {
  const fonts = items.filter((i) => /\.(otf|ttf|woff2?)$/i.test(i.name));
  const svgs = items.filter((i) => /\.svg$/i.test(i.name) && i.svg);
  if (svgs.length) {
    if (!(projectStore.doc.open && projectStore.doc.kind === 'icons')) notice('Open or make an icon set first, then share the SVG with FormMark again.', 'info');
    else {
      try {
        await api.run('icon.import_svg', { files: JSON.stringify(svgs.map((s) => ({ name: s.name.replace(/\.svg$/i, ''), svg: s.svg }))), fit: true });
        notice(`Imported ${svgs.length} icon${svgs.length === 1 ? '' : 's'} from another app.`, 'ok');
      } catch (err) {
        noticeError(err);
      }
    }
  }
  const font = fonts[fonts.length - 1];
  if (font) await runCommand('project.open', { path: font.path });
}

function paintForm(): void {
  const form = holder.__FORM_PLATFORM__?.form;
  const next = form === 'desktop' || form === 'tablet' ? form : 'phone';
  if (document.documentElement.dataset.form !== next) document.documentElement.dataset.form = next;
}

if (onAndroid()) {
  window.addEventListener('form-platform', paintForm);
  onShellMounted(() => {
    const queue: Shared[][] = [];
    const drain = (): void => {
      while (live.state === 'open' && queue.length) void openShared(queue.shift() ?? []);
    };
    holder.formmarkOpenFiles = (items: Shared[]): void => {
      queue.push(Array.isArray(items) ? items : []);
      drain();
    };
    live.onState((s) => { if (s === 'open') drain(); });
  });
}
