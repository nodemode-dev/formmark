import { catalogue } from '../io/catalogue';
import { pickFile, pickFolderIn, type Picked } from '../io/device';
import { canAsk, host, inDesktop } from '../io/host';
import { nameOf, onAndroid, openKept, openKeptAsking, openPicked, placeText, saveProject, saveProjectAs, saveProjectCopy } from './android';
import { askFirst } from './ask';
import { commands } from './commands';
import { Dialog } from './dialogs';
import { el, patchList, q, setAttr, setDisabled, setHidden, setText } from './dom';
import { mayClose, mayReplace, type Go } from './keep-changes';
import { notice } from './notice';
import { projectStore } from './project-store';
import { invoke, runCommand } from './run';

const MASK = '<span class="ui-field-note" data-discard hidden></span>';

function discardLine(node: HTMLElement): boolean {
  const doc = projectStore.doc;
  const dirty = !!(doc.open && doc.dirty);
  setText(node, dirty ? `${doc.name ?? 'The open project'} has unsaved changes; this drops them.` : '');
  setHidden(node, !dirty);
  return dirty;
}

class NewProjectDialog {
  private readonly dialog = new Dialog('New Project', 'project');
  private kind: 'icons' | 'font' = 'icons';
  private readonly kinds: HTMLButtonElement[];
  private readonly name: HTMLInputElement;
  private readonly upm: HTMLInputElement;
  private readonly grid: HTMLInputElement;
  private readonly gridRow: HTMLElement;
  private readonly warn: HTMLElement;
  private readonly create: HTMLButtonElement;

  constructor() {
    this.dialog.body.append(el(
      `<div class="ui-form">` +
      `<div class="ui-seg" role="radiogroup" aria-label="Kind"><button class="ui-btn" type="button" data-kind="icons" aria-pressed="true">Icon set</button><button class="ui-btn" type="button" data-kind="font" aria-pressed="false">Font</button></div>` +
      `<label class="ui-field">Name<input class="ui-input" name="name" maxlength="63" autocomplete="off" spellcheck="false"></label>` +
      `<div class="ui-form-row"><label class="ui-field">Units per em<input class="ui-input" name="upm" type="number" min="16" max="16384" step="1" value="1000"></label>` +
      `<label class="ui-field" data-grid>Grid cells across<input class="ui-input" name="grid" type="number" min="4" max="512" step="1" value="24"></label></div>` +
      MASK + `</div>`));
    const body = this.dialog.body;
    this.kinds = Array.from(body.querySelectorAll<HTMLButtonElement>('[data-kind]'));
    for (const b of this.kinds) b.addEventListener('click', () => this.setKind(b.dataset.kind as 'icons' | 'font'));
    this.name = q<HTMLInputElement>(body, '[name="name"]');
    this.upm = q<HTMLInputElement>(body, '[name="upm"]');
    this.grid = q<HTMLInputElement>(body, '[name="grid"]');
    this.gridRow = q(body, '[data-grid]');
    this.warn = q(body, '[data-discard]');
    this.create = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Create</button>');
    const cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>');
    this.dialog.foot.append(cancel, this.create);
    cancel.addEventListener('click', () => this.dialog.close());
    this.create.addEventListener('click', () => void this.submit());
    this.name.addEventListener('input', () => setDisabled(this.create, !this.name.value.trim()));
    body.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !this.create.disabled) { e.preventDefault(); void this.submit(); } });
  }

  open(kind: 'icons' | 'font'): void {
    this.setKind(kind);
    if (!this.name.value) this.name.value = kind === 'icons' ? 'My Icons' : 'My Font';
    setDisabled(this.create, !this.name.value.trim());
    const dirty = discardLine(this.warn);
    setText(this.create, dirty ? 'Discard and Create' : 'Create');
    this.dialog.open(this.name);
    this.name.select();
  }

  private setKind(kind: 'icons' | 'font'): void {
    this.kind = kind;
    for (const b of this.kinds) setAttr(b, 'aria-pressed', String(b.dataset.kind === kind));
    setHidden(this.gridRow, kind !== 'icons');
  }

  private async submit(): Promise<void> {
    const params: Record<string, unknown> = { kind: this.kind, name: this.name.value.trim(), units_per_em: Number(this.upm.value) || 1000, discard: true };
    if (this.kind === 'icons') params.grid = Number(this.grid.value) || 24;
    setDisabled(this.create, true);
    const ok = await runCommand('project.new', params);
    setDisabled(this.create, false);
    if (ok) this.dialog.close();
  }
}

class OpenDialog {
  private readonly dialog = new Dialog('Open or Import', 'project');
  private readonly path: HTMLInputElement;
  private readonly cubic: HTMLInputElement;
  private readonly recent: HTMLElement;
  private readonly recentHead: HTMLElement;
  private readonly warn: HTMLElement;
  private readonly go: HTMLButtonElement;

  constructor() {
    const browse = canAsk()
      ? '<div class="ui-form-row ui-form-tight"><button class="ui-btn" type="button" data-pick="folder">Choose folder...</button><button class="ui-btn" type="button" data-pick="file">Choose file...</button></div>'
      : '';
    this.dialog.body.append(el(
      `<div class="ui-form">` +
      `<label class="ui-field"${onAndroid() ? ' hidden' : ''}>Path<input class="ui-input" name="path" maxlength="4096" autocomplete="off" spellcheck="false" placeholder="~/Projects/My Icons.fmark"></label>` + browse +
      `<span class="ui-field-note">${onAndroid()
        ? 'A .fmark file opens, and Save writes back to it. A .fmark folder from a computer, a UFO folder, VFJ, OTF, TTF, WOFF or WOFF2 opens as a new project, and Save asks where to put it.'
        : 'A .fmark project folder opens as it is. A packed .fmark file, UFO, designspace, .glyphs, .glyphspackage, VFJ, OTF, TTF, WOFF or WOFF2 is imported as a new project, not saved until you save it.'}</span>` +
      `<label class="ui-check"><input type="checkbox" name="cubic">Turn TrueType outlines into cubic curves</label>` +
      `<span class="ui-settings-head" data-recent-head>Recent</span><ol class="ui-recent" aria-label="Recent projects"></ol>` + MASK + `</div>`));
    const body = this.dialog.body;
    this.path = q<HTMLInputElement>(body, '[name="path"]');
    this.cubic = q<HTMLInputElement>(body, '[name="cubic"]');
    this.recent = q(body, '.ui-recent');
    this.recentHead = q(body, '[data-recent-head]');
    this.warn = q(body, '[data-discard]');
    this.go = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Open</button>');
    const cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>');
    this.dialog.foot.append(cancel, this.go);
    setHidden(this.go, onAndroid());
    cancel.addEventListener('click', () => this.dialog.close());
    this.go.addEventListener('click', () => void this.submit(this.path.value));
    this.path.addEventListener('input', () => setDisabled(this.go, !this.path.value.trim()));
    body.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target === this.path && !this.go.disabled) { e.preventDefault(); void this.submit(this.path.value); } });
    body.querySelectorAll<HTMLButtonElement>('[data-pick]').forEach((b) => b.addEventListener('click', () => void this.pick(b.dataset.pick === 'folder')));
    this.recent.addEventListener('click', (e) => {
      const row = (e.target as HTMLElement).closest<HTMLElement>('.ui-recent-row');
      if (!row?.dataset.key) return;
      if (onAndroid()) void this.settle(openKept(row.dataset.key, true)); else void this.submit(row.dataset.key);
    });
  }

  open(): void {
    const recent = projectStore.doc.recent ?? [];
    patchList(this.recent, recent, {
      key: (p) => p,
      create: () => el('<li class="ui-recent-row" role="button" tabindex="0"><span class="ui-recent-name"></span><span class="ui-recent-path"></span></li>'),
      update: (node, p) => { setText(q(node, '.ui-recent-name'), nameOf(p)); setText(q(node, '.ui-recent-path'), placeText(p)); },
    });
    setHidden(this.recentHead, !recent.length);
    setHidden(this.recent, !recent.length);
    setDisabled(this.go, !this.path.value.trim());
    const dirty = discardLine(this.warn);
    setText(this.go, dirty ? 'Discard and Open' : 'Open');
    this.dialog.open(onAndroid() ? undefined : this.path);
  }

  private async settle(opening: Promise<boolean>): Promise<void> {
    if (await opening) this.dialog.close();
  }

  private async pickOnDevice(folder: boolean): Promise<void> {
    const got: Picked | null = folder ? await pickFolderIn() : await pickFile(['fmark', 'vfj', 'otf', 'ttf', 'woff', 'woff2']);
    if (got) await this.settle(openPicked(got, { cubic: this.cubic.checked, discard: true }));
  }

  private async pick(folder: boolean): Promise<void> {
    if (onAndroid()) { await this.pickOnDevice(folder); return; }
    const got = folder ? await host.pickProject() : await host.pickFont();
    if (typeof got === 'string' && got) { this.path.value = got; setDisabled(this.go, false); }
  }

  private async submit(path: string): Promise<void> {
    const where = path.trim();
    if (!where) return;
    setDisabled(this.go, true);
    const ok = await runCommand('project.open', { path: where, cubic: this.cubic.checked, discard: true });
    setDisabled(this.go, false);
    if (ok) this.dialog.close();
  }
}

class SaveAsDialog {
  private readonly dialog = new Dialog('Save Project As', 'project');
  private readonly path: HTMLInputElement;
  private readonly go: HTMLButtonElement;
  private settle: ((saved: boolean) => void) | null = null;

  constructor() {
    const browse = inDesktop() ? '<div class="ui-form-row ui-form-tight"><button class="ui-btn" type="button" data-pick>Choose place...</button></div>' : '';
    this.dialog.body.append(el(
      `<div class="ui-form"><label class="ui-field">Save as<input class="ui-input" name="path" maxlength="4096" autocomplete="off" spellcheck="false"></label>` + browse +
      `<span class="ui-field-note">A .fmark folder holds a UFO for each master and a designspace, which other font tools open too. .fmark is added when it is missing.</span></div>`));
    const body = this.dialog.body;
    this.path = q<HTMLInputElement>(body, '[name="path"]');
    this.go = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Save</button>');
    const cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>');
    this.dialog.foot.append(cancel, this.go);
    cancel.addEventListener('click', () => this.dialog.close());
    this.go.addEventListener('click', () => void this.submit());
    this.path.addEventListener('input', () => setDisabled(this.go, !this.path.value.trim()));
    body.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !this.go.disabled) { e.preventDefault(); void this.submit(); } });
    body.querySelector<HTMLButtonElement>('[data-pick]')?.addEventListener('click', () => void this.pick());
    this.dialog.onClose = () => this.finish(false);
  }

  ask(): Promise<boolean> {
    this.finish(false);
    this.open();
    return new Promise((done) => { this.settle = done; });
  }

  private finish(saved: boolean): void {
    const done = this.settle;
    this.settle = null;
    this.dialog.close();
    done?.(saved);
  }

  open(): void {
    const doc = projectStore.doc;
    this.path.value = doc.path ?? `~/${doc.name ?? 'Untitled'}.fmark`;
    setDisabled(this.go, !this.path.value.trim());
    this.dialog.open(this.path);
  }

  private async pick(): Promise<void> {
    const got = await host.pickSave(projectStore.doc.name ?? 'Untitled');
    if (typeof got === 'string' && got) { this.path.value = got; setDisabled(this.go, false); }
  }

  private async submit(): Promise<void> {
    setDisabled(this.go, true);
    const ok = await runCommand('project.save_as', { path: this.path.value.trim() });
    setDisabled(this.go, false);
    if (ok) this.finish(true);
  }
}

let newer: NewProjectDialog | null = null;
let opener: OpenDialog | null = null;
let saver: SaveAsDialog | null = null;

export const openNew = (kind: 'icons' | 'font'): void => { newer ??= new NewProjectDialog(); newer.open(kind); };
export const openOpen = (): void => { opener ??= new OpenDialog(); opener.open(); };
export const openSaveAs = (): void => { if (onAndroid()) { void saveProjectAs(); return; } saver ??= new SaveAsDialog(); saver.open(); };

function saveOpen(): Promise<boolean> {
  if (onAndroid()) return saveProject();
  if (projectStore.doc.path) return runCommand('project.save');
  saver ??= new SaveAsDialog();
  return saver.ask();
}

export const mayOpen = (opening: string): Promise<Go | null> => mayReplace(opening, saveOpen);

export async function openAsking(path: string): Promise<boolean> {
  const go = await mayOpen(nameOf(path));
  return go ? runCommand('project.open', { path, discard: go.discard }) : false;
}

export const openRecent = (path: string): void => { void (onAndroid() ? openKeptAsking(path) : openAsking(path)); };

export const mayShut = (): Promise<Go | null> => mayClose(saveOpen);

async function closeAsking(): Promise<void> {
  const go = await mayShut();
  if (go) await runCommand('project.close', { discard: go.discard });
}

export async function revertAsking(): Promise<boolean> {
  const doc = projectStore.doc;
  const text = `Throw away the changes to ${doc.name ?? 'the open project'} since its last save? This cannot be undone.`;
  return !doc.path || (await askFirst('Revert to Saved', text, 'Revert')) ? runCommand('project.revert') : false;
}

async function savePacked(): Promise<void> {
  if (onAndroid()) { await saveProjectCopy(); return; }
  const path = inDesktop() ? await host.pickPacked(projectStore.doc.name ?? 'Untitled') : null;
  if (path) { if (await runCommand('project.pack', { path })) notice(`Saved a packed copy, ${nameOf(path)}.`, 'ok'); return; }
  const cmd = inDesktop() ? undefined : catalogue.find('project.pack');
  if (cmd) invoke(cmd);
}

const isOpen = (): boolean => projectStore.doc.open;

commands.add(
  { id: 'file.new_icons', title: 'New Icon Set', summary: 'Make a new icon set on a square grid.', icon: 'add', group: 'File', keys: 'Mod+N', run: () => openNew('icons') },
  { id: 'file.new_font', title: 'New Font', summary: 'Make a new font with .notdef and space.', icon: 'add', group: 'File', keys: 'Mod+Shift+N', run: () => openNew('font') },
  { id: 'file.open', title: 'Open or Import', summary: 'Open a .fmark project, or import a UFO, designspace, Glyphs file or font file.', icon: 'open', group: 'File', keys: 'Mod+O', run: openOpen },
  {
    id: 'file.save', title: 'Save', summary: 'Save the open project; a project never saved asks where.', icon: 'save', group: 'File', keys: 'Mod+S', enabled: isOpen,
    run: () => { void saveOpen(); },
  },
  { id: 'file.save_as', title: 'Save As', summary: onAndroid() ? 'Save the open project as a new .fmark file in a place you choose.' : 'Save the open project as a new .fmark folder.', icon: 'save', group: 'File', keys: 'Mod+Shift+S', enabled: isOpen, run: openSaveAs },
  { id: 'file.save_packed', title: 'Save Packed Copy...', summary: 'Save a copy of the open project as one .fmark file, to send or to open on another computer, tablet or phone.', icon: 'save', group: 'File', enabled: isOpen, run: () => { void savePacked(); } },
  { id: 'file.revert', title: 'Revert to Saved', summary: 'Throw away unsaved changes and reopen the last save.', icon: 'undo', group: 'File', enabled: () => isOpen() && !!projectStore.doc.path && !!projectStore.doc.dirty, run: () => { void revertAsking(); } },
  { id: 'file.close', title: 'Close Project', summary: 'Close the open project. FormMark asks first when it has unsaved changes.', icon: 'close', group: 'File', enabled: isOpen, run: () => { void closeAsking(); } },
);

export const SHADOWED_ENGINE = new Set(['project.new', 'project.open', 'project.save', 'project.save_as', 'project.pack', 'project.close', 'project.revert',
  'actions.save', 'actions.preview', 'actions.record', 'actions.commands', 'export.batch', 'export.batch_status', 'export.batch_cancel', 'export.profiles_save',
  'audit.glyph', 'audit.font', 'audit.fix', 'interp.match', 'interp.model', 'instance.from_axes', 'master.add_variation', 'master.adjust', 'master.import_font', 'glyph.move_guide']);
