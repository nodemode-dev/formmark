import { onShellMounted } from '../app';
import { api } from '../io/api';
import { commands } from './commands';
import { notice, noticeError } from './notice';
import { projectStore } from './project-store';

const SVG_MAX = 2_000_000;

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
    const dropped = res.added.filter((a) => a.dropped.length).length;
    notice(`Imported ${res.added.length} icon${res.added.length === 1 ? '' : 's'}${lost ? `; ${lost} could not be read` : ''}${dropped ? `; ${dropped} had parts FormMark leaves out (clip paths, masks, text)` : ''}.`, lost ? 'info' : 'ok');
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
});
