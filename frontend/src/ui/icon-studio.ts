import { onShellMounted } from '../app';
import { api } from '../io/api';
import { glyphEditor } from './canvas';
import { commands } from './commands';
import { Dialog } from './dialogs';
import { el } from './dom';
import { notice, noticeError } from './notice';
import { projectStore } from './project-store';

const SVG_MAX = 2_000_000;
const WHITE = 'white shapes';
const PARTS: Record<string, string> = {
  clipPath: 'clip paths', mask: 'masks', pattern: 'patterns', filter: 'filters', linearGradient: 'gradients', radialGradient: 'gradients',
  style: 'some style rules', 'broken path': 'damaged paths', 'broken shape': 'damaged shapes',
};

const isIcons = (): boolean => projectStore.doc.open && projectStore.doc.kind === 'icons';

async function importFiles(list: FileList | File[]): Promise<void> {
  const files = [...list].filter((f) => /\.svg$/i.test(f.name) || f.type === 'image/svg+xml');
  if (!files.length) { notice('Drop or choose SVG files.', 'info'); return; }
  const big = files.filter((f) => f.size > SVG_MAX);
  const read = await Promise.all(files.filter((f) => f.size <= SVG_MAX).map(async (f) => ({ name: f.name, svg: await f.text() })));
  if (!read.length) { notice('Each SVG must be under 2 MB.', 'error'); return; }
  try {
    const r = await api.run('icon.import_svg', { files: JSON.stringify(read), fit: true }) as { result?: { added: Array<{ name: string; dropped: string[] }>; skipped: Array<{ name: string; reason: string }> } };
    const res = r.result;
    if (!res) return;
    const lost = res.skipped.length + big.length;
    const without = res.added.filter((a) => a.dropped.some((part) => part !== WHITE));
    const parts = [...new Set(without.flatMap((a) => a.dropped).filter((part) => part !== WHITE).map((part) => PARTS[part] ?? part))].join(', ');
    const white = res.added.filter((a) => a.dropped.includes(WHITE)).length;
    notice(`Imported ${res.added.length} icon${res.added.length === 1 ? '' : 's'}${lost ? `; ${lost} could not be read` : ''}${without.length ? `; ${without.length} had parts FormMark leaves out (${parts})` : ''}${white ? `; ${white} had white shapes, which came in as solid shapes` : ''}.`, lost ? 'info' : 'ok');
  } catch (err) {
    noticeError(err);
  }
}

function pickFiles(accept: string, multiple: boolean, then: (files: FileList) => void): void {
  const input = document.createElement('input');
  input.type = 'file';
  input.accept = accept;
  input.multiple = multiple;
  input.addEventListener('change', () => { if (input.files?.length) then(input.files); });
  input.click();
}

const TRACE_MAX = 320;

function currentIcon(): string {
  const ed = glyphEditor();
  if (ed?.isOpen && ed.glyph) return ed.glyph.name;
  return document.querySelector<HTMLElement>('.ui-cell.is-selected')?.dataset.key ?? '';
}

function base64(bytes: Uint8ClampedArray): string {
  let out = '';
  for (let i = 0; i < bytes.length; i += 0x8000) out += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(out);
}

async function traceFile(file: File, colours: number): Promise<void> {
  let bitmap: ImageBitmap;
  try { bitmap = await createImageBitmap(file); } catch { notice('That image could not be opened.', 'error'); return; }
  const k = Math.min(1, TRACE_MAX / Math.max(bitmap.width, bitmap.height));
  const w = Math.max(1, Math.round(bitmap.width * k)), h = Math.max(1, Math.round(bitmap.height * k));
  const canvas = document.createElement('canvas');
  canvas.width = w; canvas.height = h;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.drawImage(bitmap, 0, 0, w, h);
  const pixels = base64(ctx.getImageData(0, 0, w, h).data);
  const name = currentIcon() || file.name.replace(/\.[^.]+$/, '').toLowerCase().replace(/[^a-z0-9_.-]+/g, '-').replace(/^[-.]+|[-.]+$/g, '') || 'traced';
  try {
    await api.run('icon.trace', { name, pixels, width: w, height: h, colours });
    notice(`Traced into ${name}.`, 'ok');
    const ed = glyphEditor();
    if (ed?.isOpen && ed.glyph?.name === name) void ed.load(name);
  } catch (err) { noticeError(err); }
}

class TextDialog extends Dialog {
  private readonly text = el<HTMLInputElement>('<input class="ui-input" name="text" maxlength="64" autocomplete="off" spellcheck="false">');
  private readonly font = el<HTMLInputElement>('<input class="ui-input" name="font" list="ui-font-list" autocomplete="off" spellcheck="false" placeholder="A font name or file path">');
  private readonly list = el<HTMLDataListElement>('<datalist id="ui-font-list"></datalist>');
  private readonly go = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Draw</button>');
  constructor() {
    super('Text to Outlines');
    const f1 = el('<label class="ui-field">Text</label>'), f2 = el('<label class="ui-field">Font</label>');
    f1.append(this.text); f2.append(this.font, this.list);
    this.body.append(f1, f2);
    const cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>');
    this.foot.append(cancel, this.go);
    cancel.addEventListener('click', () => this.close());
    this.go.addEventListener('click', () => void this.submit());
    this.body.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); void this.submit(); } });
  }
  show(): void {
    this.open(this.text);
    if (!this.list.childElementCount) {
      void api.run('icon.fonts', {}).then((r) => {
        const fonts = (r as { result?: { fonts: string[] } }).result?.fonts ?? [];
        this.list.replaceChildren(...fonts.map((n) => { const o = document.createElement('option'); o.value = n; return o; }));
      }, () => undefined);
    }
  }
  private async submit(): Promise<void> {
    const text = this.text.value.trim(), font = this.font.value.trim();
    if (!text || !font) { notice('Give the text and a font.', 'info'); return; }
    const name = currentIcon() || text.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'text';
    this.go.disabled = true;
    try {
      await api.run('icon.text', { name, text, font });
      this.close();
      const ed = glyphEditor();
      if (ed?.isOpen && ed.glyph?.name === name) void ed.load(name);
    } catch (err) { noticeError(err); }
    this.go.disabled = false;
  }
}

interface Issue { code: string; text: string }

class CheckDialog extends Dialog {
  private readonly summary = el('<p class="ui-note"></p>');
  private readonly list = el('<ol class="ui-check-report"></ol>');
  constructor() {
    super('Check Icon Set');
    this.body.append(this.summary, this.list);
    const close = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Done</button>');
    this.foot.append(close);
    close.addEventListener('click', () => this.close());
    this.list.addEventListener('click', (e) => {
      const b = (e.target as HTMLElement).closest<HTMLElement>('[data-open]');
      if (!b?.dataset.open) return;
      this.close();
      void glyphEditor()?.open(b.dataset.open);
    });
  }
  async show(): Promise<void> {
    let res: { icons: number; withIssues: number; report: Array<{ name: string; issues: Issue[] }> } | undefined;
    try { res = (await api.run('icon.check_set', {}) as { result?: typeof res }).result; } catch (err) { noticeError(err); return; }
    if (!res) return;
    this.summary.textContent = res.withIssues ? `${res.withIssues} of ${res.icons} icons need a look.` : `All ${res.icons} icons are consistent with the set.`;
    this.list.replaceChildren(...res.report.map((r) => {
      const li = el(`<li><button class="ui-btn" type="button"></button><ul></ul></li>`);
      const b = li.querySelector('button')!;
      b.textContent = r.name;
      b.dataset.open = r.name;
      li.querySelector('ul')!.append(...r.issues.map((i) => { const x = document.createElement('li'); x.textContent = i.text; x.dataset.code = i.code; return x; }));
      return li;
    }));
    this.open();
  }
}

onShellMounted(({ hosts }) => {
  const main = hosts.main;
  main.addEventListener('dragover', (e) => {
    if (!isIcons() || !e.dataTransfer?.types.includes('Files')) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'copy';
  });
  main.addEventListener('drop', (e) => {
    if (!isIcons() || !e.dataTransfer?.files.length) return;
    e.preventDefault();
    void importFiles(e.dataTransfer.files);
  });
  commands.add({
    id: 'icon.import_svg_files', title: 'Import SVG Icons...', summary: 'Add icons from SVG files, one icon per file; or drop SVG files on the window.', icon: 'open', group: 'Icon',
    enabled: isIcons, run: () => pickFiles('.svg,image/svg+xml', true, (files) => void importFiles(files)),
  });
  let textDialog: TextDialog | null = null;
  let checkDialog: CheckDialog | null = null;
  const variant = (kind: string): void => {
    const name = currentIcon();
    if (!name) { notice('Select or open an icon first.', 'info'); return; }
    void api.run('icon.variant', { name, kind }).then((r) => notice(`Made ${(r as { result?: { name: string } }).result?.name ?? 'the variant'}.`, 'ok'), noticeError);
  };
  commands.add(
    { id: 'icon.trace_mono', title: 'Trace Image...', summary: 'Trace a picture into the open or selected icon (or a new one named after the file), in one colour.', icon: 'glyph', group: 'Icon', enabled: isIcons, run: () => pickFiles('image/*', false, (f) => void traceFile(f[0], 1)) },
    { id: 'icon.trace_colour', title: 'Trace Image in Colour...', summary: 'Trace a picture into colour layers, up to four colours plus the background.', icon: 'glyph', group: 'Icon', enabled: isIcons, run: () => pickFiles('image/*', false, (f) => void traceFile(f[0], 4)) },
    { id: 'icon.text_here', title: 'Text to Outlines...', summary: 'Draw text from an installed font into the open or selected icon, fitted inside the padding.', icon: 'glyph', group: 'Icon', enabled: isIcons, run: () => { textDialog ??= new TextDialog(); textDialog.show(); } },
    { id: 'icon.variant_outline', title: 'Make Outline Variant', summary: 'Duplicate the open or selected icon as its linked .outline variant.', icon: 'add', group: 'Icon', enabled: isIcons, run: () => variant('outline') },
    { id: 'icon.variant_filled', title: 'Make Filled Variant', summary: 'Duplicate the open or selected icon as its linked .filled variant.', icon: 'add', group: 'Icon', enabled: isIcons, run: () => variant('filled') },
    { id: 'icon.check_here', title: 'Check Icon Set', summary: 'List icons whose stroke width, padding or grid fit differ from the set, and empty icons.', icon: 'glyph', group: 'Icon', enabled: isIcons, run: () => { checkDialog ??= new CheckDialog(); void checkDialog.show(); } },
  );
});
