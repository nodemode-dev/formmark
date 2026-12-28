import { onShellMounted } from '../../app';
import { api } from '../../io/api';
import { glyphEditor } from '../canvas';
import { commands } from '../commands';
import { Dialog } from '../dialogs';
import { el, escapeHtml, q, setAttr, setHidden, setText } from '../dom';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';
import { masterSelect } from './masters';

interface Row { name: string; unicodes: string[]; category: string; subCategory: string; script: string; width: number; lsb?: number | null; rsb?: number | null; components: string[]; mark: string; export: boolean }
interface Charset { id: string; name: string; count: number }

const BAR = `<div class="ui-fontbar" hidden>
<input class="ui-input" type="search" name="fsearch" placeholder="Filter by name" autocomplete="off" spellcheck="false" aria-label="Filter glyphs by name">
<select class="ui-input" name="fcat" aria-label="Category"><option value="">Any category</option></select>
<select class="ui-input" name="fscript" aria-label="Script"><option value="">Any script</option></select>
<select class="ui-input" name="fshow" aria-label="Show"><option value="">All glyphs</option><option value="marked">Colour marked</option><option value="components">Components only</option><option value="empty">Empty</option><option value="unexported">Not exported</option></select>
<label class="ui-row ui-fontbar-size">Size<input type="range" name="fsize" min="56" max="200" step="4" value="96" aria-label="Cell size"></label>
<div class="ui-seg" data-group="fview"><button class="ui-btn" type="button" data-fview="grid" aria-pressed="true">Grid</button><button class="ui-btn" type="button" data-fview="list" aria-pressed="false">List</button></div>
<button class="ui-btn" type="button" data-fact="charset">Character sets...</button><span class="ui-insp-note ui-fontbar-count" aria-live="polite"></span></div>
<div class="ui-fontlist" hidden><table class="ui-fontlist-table"><thead><tr><th>Name</th><th>Unicode</th><th>Category</th><th>Script</th><th>Width</th><th>Left</th><th>Right</th><th>Components</th></tr></thead><tbody></tbody></table></div>`;

class CharsetDialog extends Dialog {
  private readonly pick = el<HTMLSelectElement>('<select class="ui-input" aria-label="Character set"></select>');
  private readonly summary = el('<p class="ui-note"></p>');
  private readonly list = el('<div class="ui-charset-list"></div>');
  private readonly add = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Add the missing glyphs</button>');
  constructor() {
    super('Character sets');
    this.body.append(this.pick, this.summary, this.list);
    const close = el<HTMLButtonElement>('<button class="ui-btn" type="button">Close</button>');
    this.foot.append(close, this.add);
    close.addEventListener('click', () => this.close());
    this.pick.addEventListener('change', () => void this.report());
    this.add.addEventListener('click', () => void this.fill());
  }
  async show(): Promise<void> {
    if (!this.pick.options.length) {
      try {
        const r = await api.run('font.charsets', {}) as { result: { charsets: Charset[] } };
        this.pick.replaceChildren(...r.result.charsets.map((c) => { const o = document.createElement('option'); o.value = c.id; o.textContent = `${c.name} (${c.count})`; return o; }));
      } catch (err) { noticeError(err); return; }
    }
    this.open(this.pick);
    await this.report();
  }
  private async report(): Promise<void> {
    try {
      const r = await api.run('font.charset_report', { charset: this.pick.value }) as { result: { name: string; total: number; have: number; missing: Array<{ unicode: string; name: string; character: string }> } };
      const res = r.result;
      setText(this.summary, res.missing.length ? `${res.name}: the font has ${res.have} of ${res.total}; ${res.missing.length} missing.` : `${res.name}: the font has all ${res.total}.`);
      this.list.replaceChildren(...res.missing.slice(0, 600).map((m) => { const s = el('<span class="ui-charset-item"></span>'); s.title = `U+${m.unicode} ${m.name}`; setText(s, m.character || m.name); return s; }));
      this.add.disabled = !res.missing.length;
    } catch (err) { noticeError(err); }
  }
  private async fill(): Promise<void> {
    this.add.disabled = true;
    try {
      const r = await api.run('font.add_glyphs', { charset: this.pick.value, build: true }) as { result: { added: number; built: string[] } };
      notice(`Added ${r.result.added} glyphs; ${r.result.built.length} built from components.`, 'ok');
      await this.report();
    } catch (err) { noticeError(err); this.add.disabled = false; }
  }
}

onShellMounted(({ hosts }) => {
  const project = q(hosts.main, '.ui-project');
  const scroll = q(project, '.ui-grid-scroll');
  const grid = q(project, '.ui-grid');
  const parts = el(`<div>${BAR}</div>`);
  const bar = q(parts, '.ui-fontbar'), listBox = q(parts, '.ui-fontlist');
  q(bar, '[name="fshow"]').after(masterSelect());
  scroll.before(bar);
  scroll.after(listBox);
  const count = q(bar, '.ui-fontbar-count');
  const tbody = q(listBox, 'tbody');
  const field = <T extends HTMLElement>(n: string): T => q<T>(bar, `[name="${n}"]`);
  let view: 'grid' | 'list' = 'grid';
  let rows: Row[] = [];
  let shown = new Set<string>();
  let filtered = false;
  let seq = 0;
  let timer = 0;
  const charsetDialog = new CharsetDialog();

  const fill = (sel: HTMLSelectElement, label: string, values: string[]): void => {
    const want = values.join('|');
    if (sel.dataset.opts === want) return;
    sel.dataset.opts = want;
    const keep = sel.value;
    sel.replaceChildren(...['', ...values].map((v) => { const o = document.createElement('option'); o.value = v; o.textContent = v || label; return o; }));
    sel.value = values.includes(keep) ? keep : '';
  };

  const apply = (): void => {
    for (const cell of Array.from(grid.children) as HTMLElement[]) {
      const hide = filtered && !shown.has(cell.dataset.key ?? '');
      if (cell.hidden !== hide) cell.hidden = hide;
    }
    setText(count, filtered ? `${shown.size} of ${projectStore.doc.glyphs?.length ?? 0} glyphs` : `${projectStore.doc.glyphs?.length ?? 0} glyphs`);
    if (view === 'list') paintList();
  };

  const paintList = (): void => {
    const list = filtered ? rows.filter((r) => shown.has(r.name)) : rows;
    const html = list.slice(0, 3000).map((r) => `<tr data-key="${escapeHtml(r.name)}"${r.mark ? ` style="--mark:${escapeHtml(r.mark)}"` : ''}><td class="ui-fontlist-name">${escapeHtml(r.name)}</td><td>${r.unicodes.join(' ')}</td><td>${escapeHtml(r.category)}${r.subCategory ? ` · ${escapeHtml(r.subCategory)}` : ''}</td><td>${escapeHtml(r.script)}</td><td>${r.width}</td><td>${r.lsb ?? ''}</td><td>${r.rsb ?? ''}</td><td>${escapeHtml(r.components.join(' '))}</td></tr>`).join('');
    if (tbody.dataset.html !== String(html.length) + list.length) { tbody.innerHTML = html; tbody.dataset.html = String(html.length) + list.length; }
  };

  const load = async (): Promise<void> => {
    const doc = projectStore.doc;
    const isFont = doc.open && doc.kind === 'font';
    setHidden(bar, !isFont);
    if (!isFont) { setHidden(listBox, true); setHidden(scroll, false); return; }
    const mine = ++seq;
    const show = field<HTMLSelectElement>('fshow').value;
    const params: Record<string, unknown> = { category: field<HTMLSelectElement>('fcat').value, script: field<HTMLSelectElement>('fscript').value, search: field<HTMLInputElement>('fsearch').value.trim(), sides: view === 'list' };
    if (show === 'marked') params.mark = 'any';
    if (show === 'components') params.components = true;
    if (show === 'empty') params.empty = true;
    let res: { glyphs: Row[] };
    try { res = (await api.run('font.glyphs', params) as { result: typeof res }).result; } catch (err) { noticeError(err); return; }
    if (mine !== seq) return;
    rows = show === 'unexported' ? res.glyphs.filter((r) => !r.export) : res.glyphs;
    filtered = !!(params.category || params.script || params.search || show);
    shown = new Set(rows.map((r) => r.name));
    if (!filtered) {
      fill(field('fcat'), 'Any category', [...new Set(rows.map((r) => r.category).filter(Boolean))].sort());
      fill(field('fscript'), 'Any script', [...new Set(rows.map((r) => r.script).filter(Boolean))].sort());
    }
    apply();
  };
  const later = (): void => { window.clearTimeout(timer); timer = window.setTimeout(() => void load(), 150); };

  bar.addEventListener('input', (e) => {
    const t = e.target as HTMLInputElement;
    if (t.name === 'fsize') {
      const w = Number(t.value);
      grid.style.setProperty('--cell-w', `${w}px`);
      grid.style.setProperty('--cell-art', `${Math.round(w * 0.75)}px`);
      grid.style.setProperty('--cell-h', `${Math.round(w * 1.2)}px`);
      return;
    }
    later();
  });
  bar.addEventListener('change', (e) => { if ((e.target as HTMLElement).tagName === 'SELECT') later(); });
  bar.addEventListener('keydown', (e) => e.stopPropagation());
  bar.addEventListener('click', (e) => {
    const t = e.target as HTMLElement;
    const v = t.closest<HTMLElement>('[data-fview]');
    if (v) {
      view = v.dataset.fview === 'list' ? 'list' : 'grid';
      bar.querySelectorAll<HTMLElement>('[data-fview]').forEach((b) => setAttr(b, 'aria-pressed', String(b === v)));
      setHidden(listBox, view !== 'list');
      setHidden(scroll, view === 'list');
      void load();
      return;
    }
    if (t.closest('[data-fact="charset"]')) void charsetDialog.show();
  });
  tbody.addEventListener('dblclick', (e) => {
    const tr = (e.target as HTMLElement).closest<HTMLElement>('tr[data-key]');
    if (tr?.dataset.key) void glyphEditor()?.open(tr.dataset.key);
  });

  projectStore.onChange(({ kind, doc }) => { setHidden(bar, !(doc.open && doc.kind === 'font')); if (kind === 'all' || kind === 'glyphs') later(); });
  commands.add({ id: 'font.charset_dialog', title: 'Character Sets...', summary: 'See which characters of Latin, Greek, Cyrillic, Arabic and other sets the font lacks, and add them, building accented letters from components.', icon: 'glyph', group: 'Font', enabled: () => projectStore.doc.open && projectStore.doc.kind === 'font', run: () => void charsetDialog.show() });
});
