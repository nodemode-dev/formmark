import { pickFile, pickFolderIn, systemPlaces } from './device';

export interface DesktopEntryStatus{ outcome: 'none' | 'added' | 'updated' | 'kept' | 'off' | 'failed'; appimage: boolean; enabled: boolean; path: string }

type Invoke = (cmd: string, args?: Record<string, unknown>) => Promise<unknown>;

export const inDesktop = (): boolean => '__TAURI_INTERNALS__' in window;

async function invoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T | null> {
  const internals = (window as unknown as { __TAURI_INTERNALS__?: { invoke?: Invoke } }).__TAURI_INTERNALS__;
  if (typeof internals?.invoke !== 'function') return null;
  try {
    return await internals.invoke(cmd, args) as T;
  } catch {
    return null;
  }
}

const FONT_FILES = { name: 'Fonts and font sources', extensions: ['fmark', 'ufo', 'designspace', 'glyphs', 'glyphspackage', 'vfj', 'otf', 'ttf', 'woff', 'woff2'] };
const DEVICE_FONTS = ['fmark', 'vfj', 'otf', 'ttf', 'woff', 'woff2'];

export const canAsk = (): boolean => inDesktop() || systemPlaces();

const onDevice = async (endings: string[]): Promise<string | null> => (await pickFile(endings))?.path ?? null;
const folderOnDevice = async (): Promise<string | null> => (await pickFolderIn())?.path ?? null;

export const host = {
  desktopEntryStatus: () => invoke<DesktopEntryStatus>('desktop_entry_status'),
  desktopEntrySet: (on: boolean) => invoke<unknown>('desktop_entry_set', { on }),
  takeOpenPaths: () => invoke<string[]>('take_open_paths'),
  pickProject: () => systemPlaces() ? folderOnDevice() : invoke<string | null>('plugin:dialog|open', { options: { title: 'Open a FormMark project (.fmark)', directory: true, multiple: false } }),
  pickFont: () => systemPlaces() ? onDevice(DEVICE_FONTS) : invoke<string | null>('plugin:dialog|open', { options: { title: 'Import a font or font source', directory: false, multiple: false, filters: [FONT_FILES] } }),
  pickImage: (endings: string[]) => systemPlaces() ? onDevice(endings) : invoke<string | null>('plugin:dialog|open', { options: { title: 'Choose a file', directory: false, multiple: false, filters: [{ name: 'Files', extensions: endings }] } }),
  pickPacked: (name: string) => invoke<string | null>('plugin:dialog|save', { options: { title: 'Save a packed copy', defaultPath: `${name}.fmark`, filters: [{ name: 'Packed FormMark project', extensions: ['fmark'] }] } }),
  pickSave: (name: string) => invoke<string | null>('plugin:dialog|save', { options: { title: 'Save the project as', defaultPath: `${name}.fmark` } }),
  pickScriptSave: (name: string) => invoke<string | null>('plugin:dialog|save', { options: { title: 'Save the script as', defaultPath: name, filters: [{ name: 'Python script', extensions: ['py'] }] } }),
  pickSources: () => systemPlaces() ? onDevice(DEVICE_FONTS) : invoke<string[] | string | null>('plugin:dialog|open', { options: { title: 'Choose font projects and sources to export', directory: false, multiple: true, filters: [{ name: 'Font projects and sources', extensions: ['fmark', ...FONT_FILES.extensions] }] } }),
  pickFolder: (title: string) => systemPlaces() ? folderOnDevice() : invoke<string | null>('plugin:dialog|open', { options: { title, directory: true, multiple: false } }),
  pickJson: (title: string) => systemPlaces() ? onDevice(['json']) : invoke<string | null>('plugin:dialog|open', { options: { title, directory: false, multiple: false, filters: [{ name: 'JSON', extensions: ['json'] }] } }),
  pickJsonSave: (title: string, name: string) => invoke<string | null>('plugin:dialog|save', { options: { title, defaultPath: name, filters: [{ name: 'JSON', extensions: ['json'] }] } }),
};
