import type { CatalogueCommand, CommandParam } from '../io/catalogue';
import { outbox, pickFile, pickFolderIn, systemPlaces } from '../io/device';
import type { Made } from './ready-files';

const ASKED = new Set(['project.open', 'project.save', 'project.save_as', 'project.pack', 'export.batch', 'export.profiles_save']);

export const windowAsks = (name: string): boolean => ASKED.has(name) && systemPlaces();

export interface Place { hidden: boolean; button: string; pick: () => Promise<string | null> }

const PICTURES = ['png', 'jpg', 'jpeg'];
const BUILT = ['otf', 'ttf', 'woff', 'woff2'];
const SOURCES = ['fmark', 'vfj', ...BUILT];
const MADE: Record<string, { param: string; name: string }> = {
  'actions.export': { param: 'path', name: 'FormMark actions.json' },
  'library.export': { param: 'folder', name: 'Icons' },
};
const FOLDERS_IN = new Set(['font.trace_folder folder', 'library.import_folder path']);
const FILES_IN: Record<string, string[]> = {
  'actions.import path': ['json'],
  'library.import_sprite path': ['svg', 'png'],
  'script.run path': ['py'],
  'library.import_font path': BUILT,
};
const KEPT = new Set(['library.restore path', 'script.save path', 'build.uninstall path']);

const HIDDEN: Place = { hidden: true, button: '', pick: () => Promise.resolve(null) };
const file = (endings: string[]): Place => ({ hidden: false, button: 'Choose file...', pick: async () => (await pickFile(endings))?.path ?? null });

export function placeOf(cmd: CatalogueCommand, p: CommandParam): Place | null {
  const at = `${cmd.name} ${p.name}`;
  if (MADE[cmd.name]?.param === p.name || at === 'script.save path') return HIDDEN;
  if (FOLDERS_IN.has(at)) return { hidden: false, button: 'Choose folder...', pick: async () => (await pickFolderIn())?.path ?? null };
  if (p.name === 'folder' || (p.name === 'overwrite' && /^(build|export)\./.test(cmd.name))) return HIDDEN;
  if (KEPT.has(at)) return null;
  if (FILES_IN[at]) return file(FILES_IN[at]);
  if (p.name === 'image') return file(PICTURES);
  return p.name === 'path' || p.name === 'paths' ? file(cmd.name.startsWith('build.') ? BUILT : SOURCES) : null;
}

export async function madeBy(cmd: CatalogueCommand, params: Record<string, unknown>): Promise<Made | null> {
  const out = MADE[cmd.name];
  if (!out) return null;
  const at = await outbox(out.name);
  params[out.param] = at;
  if (out.param === 'folder') return { folder: at };
  return { path: at };
}
