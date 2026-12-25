import { nameOf, saveFolderToDevice, saveToDevice, shareFromDevice, systemPlaces } from './android';
import { Dialog } from './dialogs';
import { el, patchList, q, setHidden, setText } from './dom';

export interface Made { folder?: string; files?: string[]; path?: string; notes?: string[]; notCarried?: string[] }

const SHOWN = 80;
const ROW = `<div class="ui-build-file" role="listitem"><span></span><span class="ui-build-file-acts"><button class="ui-btn" type="button" data-save>Save...</button><button class="ui-btn" type="button" data-share>Share...</button></span></div>`;

class ReadyFiles extends Dialog {
  private folder = '';
  private readonly note = el<HTMLParagraphElement>('<p class="ui-note" aria-live="polite"></p>');
  private readonly rows = el('<div class="ui-build-files" role="list"></div>');
  private readonly all = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Save All...</button>');

  constructor() {
    super('Files', 'export');
    const form = el('<div class="ui-metrics-form"></div>');
    form.append(this.note, this.rows);
    this.body.append(form);
    const close = el<HTMLButtonElement>('<button class="ui-btn" type="button">Close</button>');
    this.foot.append(close, this.all);
    close.addEventListener('click', () => this.close());
    this.all.addEventListener('click', () => void saveFolderToDevice(this.folder));
    this.rows.addEventListener('click', (e) => {
      const t = e.target as HTMLElement;
      const path = t.closest<HTMLElement>('.ui-build-file')?.dataset.key;
      if (!path) return;
      if (t.closest('[data-save]')) void saveToDevice(path);
      else if (t.closest('[data-share]')) void shareFromDevice(path);
    });
  }

  show(title: string, made: Made): void {
    const files = made.files?.length ? made.files : made.path ? [made.path] : [];
    this.folder = made.folder ?? '';
    this.setTitle(title);
    const count = `${files.length} file${files.length === 1 ? '' : 's'} ready. Choose where ${files.length === 1 ? 'it goes' : 'they go'}; until then only FormMark can see ${files.length === 1 ? 'it' : 'them'}.`;
    setText(this.note, [files.length ? count : 'The files are ready. Choose a folder for them.', ...[...new Set([...(made.notes ?? []), ...(made.notCarried ?? [])])].slice(0, 6)].join(' '));
    patchList(this.rows, files.slice(0, SHOWN), {
      key: (f) => f,
      create: (f) => { const row = el(ROW); setText(q(row, 'span'), nameOf(f)); return row; },
      update: () => undefined,
    });
    setHidden(this.all, !this.folder);
    this.open(this.folder ? this.all : undefined);
  }
}

let ready: ReadyFiles | null = null;

export function showReady(title: string, made: Made): void { ready ??= new ReadyFiles(); ready.show(title, made); }

export function offerFiles(title: string, reply: unknown): boolean {
  const made = (reply as { result?: Made } | null)?.result;
  if (!systemPlaces() || !made || typeof made !== 'object' || !(Array.isArray(made.files) && made.files.length && made.files.every((f) => typeof f === 'string'))) return false;
  showReady(title, made);
  return true;
}
