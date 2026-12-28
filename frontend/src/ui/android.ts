import { onShellMounted } from '../app';
import { api } from '../io/api';
import { answer, ask, bridge, onAndroid, onDeviceTrouble, outbox, type Picked } from '../io/device';
import { live } from '../io/live';
import { mayReplace } from './keep-changes';
import { notice, noticeError } from './notice';
import { projectStore } from './project-store';
import { runCommand } from './run';

export { ask, bridge, onAndroid, systemPlaces } from '../io/device';

interface Shared extends Picked { svg?: string }
type Holder = { __FORM_PLATFORM__?: { os?: string; form?: string }; formmarkOpenFiles?: (items: Shared[]) => void };

const holder = window as unknown as Holder;
const PROJECT = /\.fmark$/i;
const FOLDER = /\.(ufo|glyphspackage|xcassets|appiconset|imageset)$/i;
const ROUNDS = 3;

const MIME: Record<string, string> = {
  otf: 'font/otf', ttf: 'font/ttf', woff: 'font/woff', woff2: 'font/woff2', svg: 'image/svg+xml', png: 'image/png', webp: 'image/webp', jpg: 'image/jpeg',
  ico: 'image/vnd.microsoft.icon', icns: 'image/icns', pdf: 'application/pdf', zip: 'application/zip', css: 'text/css', html: 'text/html', json: 'application/json',
};

const mimeOf = (path: string): string => MIME[path.toLowerCase().replace(/^.*\./, '')] ?? 'application/octet-stream';
export const nameOf = (path: string): string => path.split(/[\\/]/).filter(Boolean).pop() ?? path;

export const placeText = (path: string): string => (onAndroid() ? '' : path);

export function setPath(input: HTMLInputElement, path: string): void {
  input.dataset.path = path;
  input.value = onAndroid() ? nameOf(path) : path;
}

export function chooseOnly(input: HTMLInputElement, hint: string): void {
  if (!onAndroid()) return;
  input.readOnly = true;
  input.placeholder = hint;
}

export const pathOf = (input: HTMLInputElement): string => (onAndroid() && input.value.trim() ? input.dataset.path ?? '' : input.value.trim());

export async function saveToDevice(path: string): Promise<void> {
  const b = bridge();
  if (!b) return;
  if (FOLDER.test(path)) { await saveFolderToDevice(path); return; }
  const said = await ask((t) => b.save(t, path, nameOf(path), mimeOf(path)));
  if (said) notice(`Saved ${said} to this device.`, 'ok');
}

async function packed(name: string): Promise<{ path: string; revision: number }> {
  const reply = await api.run('project.pack', { path: await outbox(name) }) as { result: { path: string; revision: number } };
  return reply.result;
}

async function writeProject(id: string, name: string, project?: string): Promise<{ name: string; whole: boolean }> {
  const b = bridge();
  let whole = false;
  let said = '';
  for (let round = 0; b && !whole && round < ROUNDS; round++) {
    const file = await packed(name);
    const wrote = (await answer<{ name?: string }>((t) => b.write(t, id, file.path)))?.name;
    if (!wrote) break;
    said = wrote;
    const place = project && !round ? { path: project, replace: true } : {};
    const kept = await api.run(project && !round ? 'project.save_as' : 'project.save', { ...place, revision: file.revision }) as { result: { unsaved: boolean } };
    whole = !kept.result.unsaved;
  }
  return { name: said, whole };
}

function saved(text: string, whole: boolean): boolean {
  notice(whole ? text : `${text} Changes made while it was being saved are not in it yet. Save once more.`, whole ? 'ok' : 'info');
  return whole;
}

export async function saveProjectAs(): Promise<boolean> {
  const b = bridge();
  const doc = projectStore.doc;
  if (!b || !doc.open) return false;
  const place = await answer<Picked>((t) => b.pickSave(t, `${doc.name ?? 'Untitled'}.fmark`, 'application/octet-stream'));
  if (!place) return false;
  try {
    const { name, whole } = await writeProject(place.id, place.name, place.project);
    if (!name) { notice('The project could not be saved there. Choose another place.', 'error'); return false; }
    await ask((t) => b.link(t, place.id, place.project));
    return saved(`Saved ${name} to this device.`, whole);
  } catch (err) {
    noticeError(err);
    return false;
  }
}

export async function saveProject(): Promise<boolean> {
  const b = bridge();
  const path = projectStore.doc.path;
  if (!b) return false;
  const kept = path ? await answer<{ id: string; name: string }>((t) => b.linked(t, path)) : null;
  if (!path || !kept) return saveProjectAs();
  try {
    const { name, whole } = await writeProject(kept.id, kept.name);
    if (!name) {
      notice(`${kept.name} is no longer where it was saved. Choose a new place.`, 'info');
      return await saveProjectAs();
    }
    await ask((t) => b.link(t, kept.id, path));
    return saved(`Saved ${name}.`, whole);
  } catch (err) {
    noticeError(err);
    return false;
  }
}

export async function saveProjectCopy(): Promise<void> {
  try {
    await saveToDevice((await packed(`${projectStore.doc.name ?? 'Untitled'}.fmark`)).path);
  } catch (err) {
    noticeError(err);
  }
}

export async function openPicked(from: Picked, options: { cubic?: boolean; discard?: boolean } = {}): Promise<boolean> {
  const b = bridge();
  const project = PROJECT.test(from.name);
  if (!(await runCommand('project.open', { path: from.path, discard: options.discard === true, ...(project ? {} : { cubic: options.cubic === true }) }))) return false;
  if (b && project && (await runCommand('project.save_as', { path: from.project, replace: true })) && from.id) await ask((t) => b.link(t, from.id, from.project));
  return true;
}

export async function openKept(path: string, discard = false): Promise<boolean> {
  const b = bridge();
  const newer = b ? await answer<Picked>((t) => b.fresh(t, path)) : null;
  return newer ? openPicked(newer, { discard }) : runCommand('project.open', { path, discard });
}

export async function shareFromDevice(path: string): Promise<void> {
  const b = bridge();
  if (FOLDER.test(path)) { notice('A folder cannot be shared. Save it instead.', 'info'); return; }
  if (b) await ask((t) => b.share(t, path, nameOf(path), mimeOf(path)));
}

export async function saveFolderToDevice(folder: string): Promise<void> {
  const b = bridge();
  if (!b) return;
  const got = await answer<{ files: number; of: number; name: string }>((t) => b.saveFolder(t, folder));
  if (!got) return;
  if (got.files === got.of && got.of) notice(`Saved ${got.of} file${got.of === 1 ? '' : 's'} in ${got.name}.`, 'ok');
  else notice(got.files ? `Only ${got.files} of ${got.of} files could be saved in ${got.name}.` : 'The files could not be saved there. Choose another folder.', 'error');
}

async function openShared(items: Shared[]): Promise<void> {
  const fonts = items.filter((i) => /\.(otf|ttf|woff2?|fmark)$/i.test(i.name));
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
  const go = font ? await mayReplace(font.name, saveProject) : null;
  if (font && go) await openPicked(font, go);
}

export async function openKeptAsking(path: string): Promise<void> {
  const go = await mayReplace(nameOf(path), saveProject);
  if (go) await openKept(path, go.discard);
}

function paintForm(): void {
  const form = holder.__FORM_PLATFORM__?.form;
  const next = form === 'desktop' || form === 'tablet' ? form : 'phone';
  if (document.documentElement.dataset.form !== next) document.documentElement.dataset.form = next;
}

if (onAndroid()) {
  onDeviceTrouble((text) => notice(text, 'error'));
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
