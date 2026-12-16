export interface DesktopEntryStatus { outcome: 'none' | 'added' | 'updated' | 'kept' | 'off' | 'failed'; appimage: boolean; enabled: boolean; path: string }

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

const FONT_FILES = { name: 'Fonts and font sources', extensions: ['ufo', 'designspace', 'glyphs', 'glyphspackage', 'vfj', 'otf', 'ttf', 'woff', 'woff2'] };

export const host = {
  desktopEntryStatus: () => invoke<DesktopEntryStatus>('desktop_entry_status'),
  desktopEntrySet: (on: boolean) => invoke<unknown>('desktop_entry_set', { on }),
  takeOpenPaths: () => invoke<string[]>('take_open_paths'),
  pickProject: () => invoke<string | null>('plugin:dialog|open', { options: { title: 'Open a FormMark project (.fmark)', directory: true, multiple: false } }),
  pickFont: () => invoke<string | null>('plugin:dialog|open', { options: { title: 'Import a font or font source', directory: false, multiple: false, filters: [FONT_FILES] } }),
  pickSave: (name: string) => invoke<string | null>('plugin:dialog|save', { options: { title: 'Save the project as', defaultPath: `${name}.fmark` } }),
  pickScriptSave: (name: string) => invoke<string | null>('plugin:dialog|save', { options: { title: 'Save the script as', defaultPath: name, filters: [{ name: 'Python script', extensions: ['py'] }] } }),
  pickSources: () => invoke<string[] | string | null>('plugin:dialog|open', { options: { title: 'Choose font projects and sources to export', directory: false, multiple: true, filters: [{ name: 'Font projects and sources', extensions: ['fmark', ...FONT_FILES.extensions] }] } }),
  pickFolder: (title: string) => invoke<string | null>('plugin:dialog|open', { options: { title, directory: true, multiple: false } }),
  pickJson: (title: string) => invoke<string | null>('plugin:dialog|open', { options: { title, directory: false, multiple: false, filters: [{ name: 'JSON', extensions: ['json'] }] } }),
  pickJsonSave: (title: string, name: string) => invoke<string | null>('plugin:dialog|save', { options: { title, defaultPath: name, filters: [{ name: 'JSON', extensions: ['json'] }] } }),
};
