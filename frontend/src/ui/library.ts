import { onShellMounted } from '../app';
import { api } from '../io/api';
import { outbox } from '../io/device';
import { host } from '../io/host';
import { saveFolderToDevice, systemPlaces } from './android';
import { glyphEditor } from './canvas';
import { commands } from './commands';
import { Dialog } from './dialogs';
import { el, q, setAttr, setHidden, setText } from './dom';
import { icon as glyph } from './icons';
import { notice, noticeError } from './notice';
import { projectStore } from './project-store';

interface LibIcon { id: number; set: string; setName: string; name: string; style: string; category: string; tags: string[]; starred: boolean; licence: string; credit: string; svg: string; codepoint: string; description?: string }
interface LibSet { id: string; name: string; kind: string; licence: string; licenceUrl: string; notes: string; credit: string; group: string; count: number }
interface Sets { groups: string[]; sets: LibSet[]; smart: Array<{ id: string; name: string; query: string }>; starred: number; recent: number; styles: string[]; categories: string[]; searches: string[] }

const SIZES = [24, 32, 48, 64];
const BACKGROUNDS: Array<[string, string]> = [['dark', 'Dark'], ['panel', 'Panel'], ['light', 'Light'], ['white', 'White'], ['accent', 'Accent'], ['check', 'Checker']];
const DEVICE_ACTS = new Set(['folder', 'font', 'sprite', 'export', 'backup']);
const PAGE = 200;
const GAP = 8;
const LABEL = 30;

const VIEW = `<section class="ui-library" aria-label="Icon library" hidden>
<aside class="ui-lib-side" aria-label="Sets"><div class="ui-lib-side-list"></div>
<div class="ui-lib-side-actions"><button class="ui-btn" type="button" data-lib="smart">${glyph('add')}<span>New smart set</span></button>
<button class="ui-btn" type="button" data-lib="folder">Import folder...</button><button class="ui-btn" type="button" data-lib="font">Import icon font...</button>
<button class="ui-btn" type="button" data-lib="sprite">Import sprite...</button><button class="ui-btn" type="button" data-lib="project">Add open project</button>
<button class="ui-btn" type="button" data-lib="export">Export these icons...</button><button class="ui-btn" type="button" data-lib="backup">Back up library</button><button class="ui-btn" type="button" data-lib="restore">Restore a backup...</button></div></aside>
<div class="ui-lib-main"><div class="ui-lib-bar">
<input class="ui-input ui-lib-search" type="search" name="q" placeholder="Search 38,971 icons: arrow left, &quot;exact words&quot;, -exclude, tag:arrow set:lucide" autocomplete="off" spellcheck="false" list="ui-lib-recent" aria-label="Search the library"><datalist id="ui-lib-recent"></datalist>
<select class="ui-input" name="style" aria-label="Style"><option value="">Any style</option></select>
<select class="ui-input" name="category" aria-label="Category"><option value="">Any category</option></select>
<select class="ui-input" name="licence" aria-label="Licence"><option value="">Any licence</option></select>
<div class="ui-seg" data-group="size"></div><div class="ui-seg ui-lib-bgs" data-group="bg"></div>
<span class="ui-lib-count" aria-live="polite"></span><button class="ui-icon-btn" type="button" data-lib="close" title="Close the library (Escape)" aria-label="Close the library">${glyph('close')}</button></div>
<div class="ui-lib-scroll" tabindex="0"><div class="ui-lib-grid" role="listbox" aria-label="Icons"></div><p class="ui-lib-empty" hidden>No icons match.</p></div></div>
<aside class="ui-lib-detail" aria-label="Icon" hidden><div class="ui-lib-big" data-bg="dark"></div><div class="ui-lib-name"></div><div class="ui-insp-note" data-d="set"></div>
<div class="ui-insp-note" data-d="licence"></div><div class="ui-insp-note ui-lib-credit" data-d="credit"></div>
<label class="ui-field">Tags<input class="ui-input" name="tags" autocomplete="off" spellcheck="false" placeholder="Words, separated by commas"></label>
<label class="ui-field">Description<input class="ui-input" name="desc" autocomplete="off" maxlength="500"></label>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-d="star" aria-pressed="false">Star</button><button class="ui-btn ui-btn-primary" type="button" data-d="place">Place in open set</button><button class="ui-btn" type="button" data-d="edit">Edit a copy</button><button class="ui-btn" type="button" data-d="basket" title="Collect icons from many sets for one export">Add to basket</button></div>
<div class="ui-seg" data-group="out"><button class="ui-btn" type="button" data-out="svg" aria-pressed="true">Drag as SVG</button><button class="ui-btn" type="button" data-out="png" aria-pressed="false">Drag as PNG</button></div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-copy="png">Copy PNG</button><button class="ui-btn" type="button" data-copy="svg">Copy SVG</button><button class="ui-btn" type="button" data-copy="jsx">Copy JSX</button><button class="ui-btn" type="button" data-copy="data_uri">Copy data URI</button><button class="ui-btn" type="button" data-copy="name">Copy name</button></div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-d="similar">Similar icons</button><button class="ui-btn" type="button" data-d="dups">Duplicates in this set</button></div></aside></section>`;

class Library {
  readonly root: HTMLElement;
  private readonly grid: HTMLElement;
  private readonly scroll: HTMLElement;
  private readonly side: HTMLElement;
  private readonly count: HTMLElement;
  private readonly search: HTMLInputElement;
  private readonly detail: HTMLElement;
  private readonly cells: HTMLElement[] = [];
  private items: Array<LibIcon | undefined> = [];
  private total = 0;
  private size = 48;
  private bg = 'dark';
  private query = '';
  private scope: { set?: string; smart?: string; starred?: boolean; recent?: boolean; special?: LibIcon[] } = {};
  private loading = new Set<number>();
  private seq = 0;
  private selected: LibIcon | null = null;
  private sets: Sets | null = null;
  private timer = 0;
  private frame = 0;
  private out: 'svg' | 'png' = 'svg';

  constructor(private readonly main: HTMLElement) {
    this.root = el(VIEW);
    main.append(this.root);
    document.addEventListener('formmark:view', (e) => { if ((e as CustomEvent).detail !== 'library') this.close(); });
    this.grid = q(this.root, '.ui-lib-grid');
    this.scroll = q(this.root, '.ui-lib-scroll');
    this.side = q(this.root, '.ui-lib-side-list');
    this.count = q(this.root, '.ui-lib-count');
    this.search = q<HTMLInputElement>(this.root, '[name="q"]');
    this.detail = q(this.root, '.ui-lib-detail');
    const sizeSeg = q(this.root, '[data-group="size"]');
    for (const s of SIZES) sizeSeg.append(el(`<button class="ui-btn" type="button" data-size="${s}" aria-pressed="${s === this.size}">${s}</button>`));
    const bgSeg = q(this.root, '[data-group="bg"]');
    for (const [id, label] of BACKGROUNDS) bgSeg.append(el(`<button class="ui-btn ui-lib-bg" type="button" data-bgset="${id}" aria-pressed="${id === this.bg}" title="${label} background" aria-label="${label} background"><span class="ui-lib-swatch" data-bg="${id}"></span></button>`));
    this.search.addEventListener('input', () => { window.clearTimeout(this.timer); this.timer = window.setTimeout(() => this.run(), 120); });
    this.search.addEventListener('keydown', (e) => { if (e.key === 'Enter') { window.clearTimeout(this.timer); this.run(); } e.stopPropagation(); });
    for (const n of ['style', 'category', 'licence']) q(this.root, `[name="${n}"]`).addEventListener('change', () => this.run());
    this.scroll.addEventListener('scroll', () => this.later(), { passive: true });
    new ResizeObserver(() => this.layout()).observe(this.scroll);
    this.root.addEventListener('click', (e) => void this.click(e));
    this.grid.addEventListener('dblclick', (e) => { const c = (e.target as HTMLElement).closest<HTMLElement>('.ui-lib-cell'); if (c) void this.place(true); });
    this.grid.addEventListener('dragstart', (e) => this.drag(e));
    this.side.addEventListener('dblclick', (e) => {
      const b = (e.target as HTMLElement).closest<HTMLElement>('.ui-lib-item');
      const set = b?.dataset.scopeSet !== undefined ? this.sets?.sets.find((s) => s.id === b.dataset.scopeSet) : undefined;
      if (set) setDialog.show(set, this.sets?.groups ?? []);
      const smart = b?.dataset.scopeSmart !== undefined ? this.sets?.smart.find((s) => s.id === b.dataset.scopeSmart) : undefined;
      if (smart) smartDialog.edit(smart);
    });
    this.side.addEventListener('dragstart', (e) => {
      const b = (e.target as HTMLElement).closest<HTMLElement>('[data-scope-set]');
      if (b && e.dataTransfer) { e.dataTransfer.setData('application/x-formmark-set', b.dataset.scopeSet!); e.dataTransfer.effectAllowed = 'move'; }
    });
    this.side.addEventListener('dragover', (e) => {
      if (!(e.target as HTMLElement).closest('[data-group]') || !e.dataTransfer?.types.includes('application/x-formmark-set')) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = 'move';
    });
    this.side.addEventListener('drop', (e) => {
      const head = (e.target as HTMLElement).closest<HTMLElement>('[data-group]');
      const set = e.dataTransfer?.getData('application/x-formmark-set');
      if (!head || !set) return;
      e.preventDefault();
      void api.run('library.set_info', { set, group: head.dataset.group }).then(() => this.loadSets(), noticeError);
    });
    this.root.addEventListener('keydown', (e) => this.key(e));
    const tags = q<HTMLInputElement>(this.detail, '[name="tags"]'), desc = q<HTMLInputElement>(this.detail, '[name="desc"]');
    tags.addEventListener('change', () => void this.saveTags(tags.value, null));
    desc.addEventListener('change', () => void this.saveTags(null, desc.value));
    for (const i of [tags, desc]) i.addEventListener('keydown', (e) => { if (e.key === 'Enter') i.blur(); e.stopPropagation(); });
  }

  get isOpen(): boolean { return !this.root.hidden; }

  open(): void {
    if (this.isOpen) return;
    document.dispatchEvent(new CustomEvent('formmark:view', { detail: 'library' }));
    this.main.dataset.library = '';
    this.root.hidden = false;
    void this.loadSets();
    if (!this.total && !this.items.length) this.run();
    this.search.focus();
  }

  close(): void {
    if (!this.isOpen) return;
    this.root.hidden = true;
    delete this.main.dataset.library;
  }

  async loadSets(): Promise<void> {
    try { this.sets = (await api.run('library.sets', {}) as { result: Sets }).result; } catch (err) { noticeError(err); return; }
    const s = this.sets;
    const groups = s.groups.map((g) => {
      const sets = s.sets.filter((x) => x.group === g);
      if (!sets.length) return '';
      return `<h3 class="ui-lib-group" data-group="${esc(g)}">${esc(g)}</h3>` + sets.map((x) => `<button class="ui-lib-item" type="button" draggable="true" data-scope-set="${esc(x.id)}" title="${esc(x.licence)}; double-click for its details"><span>${esc(x.name)}</span><span class="ui-lib-n">${x.count}</span></button>`).join('');
    }).join('');
    const empty = s.groups.filter((g) => !s.sets.some((x) => x.group === g)).map((g) => `<h3 class="ui-lib-group" data-group="${esc(g)}">${esc(g)}</h3>`).join('');
    const smart = s.smart.map((x) => `<button class="ui-lib-item" type="button" data-scope-smart="${esc(x.id)}" title="${esc(x.query)}; double-click to change it"><span>${esc(x.name)}</span></button>`).join('');
    this.side.innerHTML = `<button class="ui-lib-item" type="button" data-scope-all><span>All icons</span></button>`
      + `<button class="ui-lib-item" type="button" data-scope-starred><span>Starred</span><span class="ui-lib-n">${s.starred}</span></button>`
      + `<button class="ui-lib-item" type="button" data-scope-recent><span>Recently used</span><span class="ui-lib-n">${s.recent}</span></button>`
      + (smart ? `<h3 class="ui-lib-group">Smart sets</h3>${smart}` : '') + groups + empty;
    this.paintScope();
    fill(q(this.root, '[name="style"]'), 'Any style', s.styles);
    fill(q(this.root, '[name="category"]'), 'Any category', s.categories);
    fill(q(this.root, '[name="licence"]'), 'Any licence', [...new Set(s.sets.map((x) => x.licence).filter(Boolean))].sort());
    q(this.root, '#ui-lib-recent').replaceChildren(...s.searches.map((t) => { const o = document.createElement('option'); o.value = t; return o; }));
  }

  private paintScope(): void {
    this.side.querySelectorAll<HTMLElement>('.ui-lib-item').forEach((b) => {
      const on = (b.dataset.scopeSet !== undefined && b.dataset.scopeSet === this.scope.set) || (b.dataset.scopeSmart !== undefined && b.dataset.scopeSmart === this.scope.smart)
        || (b.hasAttribute('data-scope-starred') && !!this.scope.starred) || (b.hasAttribute('data-scope-recent') && !!this.scope.recent)
        || (b.hasAttribute('data-scope-all') && !this.scope.set && !this.scope.smart && !this.scope.starred && !this.scope.recent && !this.scope.special);
      setAttr(b, 'aria-current', String(on));
    });
  }

  run(): void {
    this.query = this.search.value.trim();
    this.seq++;
    this.items = [];
    this.total = 0;
    this.loading.clear();
    this.scroll.scrollTop = 0;
    if (this.scope.special) { this.items = this.scope.special; this.total = this.items.length; setText(this.count, `${this.total} icons`); this.layout(); return; }
    void this.fetch(0);
  }

  private params(offset: number): [string, Record<string, unknown>] {
    const v = (n: string): string => q<HTMLSelectElement>(this.root, `[name="${n}"]`).value;
    if (this.scope.recent) return ['library.recent', { limit: 500 }];
    const query = [this.scope.smart ? this.sets?.smart.find((s) => s.id === this.scope.smart)?.query ?? '' : '', this.query].filter(Boolean).join(' ');
    return ['library.search', { query, set: this.scope.set ?? '', style: v('style'), category: v('category'), licence: v('licence'), starred: this.scope.starred ? true : undefined, limit: PAGE, offset }];
  }

  private async fetch(offset: number): Promise<void> {
    const page = Math.floor(offset / PAGE);
    if (this.loading.has(page)) return;
    this.loading.add(page);
    const mine = this.seq;
    const [name, params] = this.params(page * PAGE);
    let res: { total?: number; ms?: number; icons: LibIcon[] };
    try { res = (await api.run(name, params) as { result: typeof res }).result; } catch (err) { this.loading.delete(page); noticeError(err); return; }
    if (mine !== this.seq) return;
    this.total = res.total ?? res.icons.length;
    res.icons.forEach((it, i) => { this.items[page * PAGE + i] = it; });
    setText(this.count, `${this.total.toLocaleString()} icons${res.ms !== undefined ? ` in ${res.ms} ms` : ''}`);
    setHidden(q(this.root, '.ui-lib-empty'), this.total > 0);
    this.layout();
  }

  private later(): void {
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => { this.frame = 0; this.paint(); });
  }

  private geometry(): { cols: number; cell: number; rowH: number } {
    const cell = Math.max(this.size + 36, 84);
    const width = this.scroll.clientWidth - GAP;
    const cols = Math.max(1, Math.floor(width / (cell + GAP)));
    return { cols, cell, rowH: cell + LABEL - 12 + GAP };
  }

  private layout(): void {
    const { cols, rowH } = this.geometry();
    const rows = Math.ceil(this.total / cols);
    const h = `${rows * rowH + GAP}px`;
    if (this.grid.style.height !== h) this.grid.style.height = h;
    this.paint();
  }

  private paint(): void {
    if (!this.isOpen) return;
    const { cols, cell, rowH } = this.geometry();
    const top = this.scroll.scrollTop, height = this.scroll.clientHeight;
    const first = Math.max(0, Math.floor(top / rowH) - 2) * cols;
    const last = Math.min(this.total, Math.ceil((top + height) / rowH + 2) * cols);
    let used = 0;
    for (let i = first; i < last; i++) {
      const it = this.items[i];
      if (!it && !this.scope.special) { void this.fetch(i); }
      let node = this.cells[used];
      if (!node) {
        node = el('<div class="ui-lib-cell" role="option" draggable="true" aria-selected="false"><div class="ui-lib-art"></div><span class="ui-lib-label"></span></div>');
        this.grid.append(node);
        this.cells.push(node);
      }
      used++;
      const x = GAP + (i % cols) * (cell + GAP), y = GAP + Math.floor(i / cols) * rowH;
      const t = `translate(${x}px, ${y}px)`;
      if (node.style.transform !== t) node.style.transform = t;
      const w = `${cell}px`;
      if (node.style.width !== w) node.style.width = w;
      if (node.hidden) node.hidden = false;
      const key = it ? String(it.id) : '';
      if (node.dataset.id !== key) {
        node.dataset.id = key;
        node.dataset.index = String(i);
        q(node, '.ui-lib-art').innerHTML = it ? it.svg : '';
        setText(q(node, '.ui-lib-label'), it ? it.name : '');
        node.title = it ? `${it.setName}: ${it.name} · ${it.licence || 'licence not given'}${it.credit ? ` · ${it.credit}` : ''}` : '';
      }
      node.dataset.index = String(i);
      const sel = String(!!it && this.selected?.id === it.id);
      if (node.getAttribute('aria-selected') !== sel) node.setAttribute('aria-selected', sel);
      node.dataset.bg = this.bg;
      node.style.setProperty('--lib-size', `${this.size}px`);
    }
    for (let k = used; k < this.cells.length; k++) if (!this.cells[k].hidden) this.cells[k].hidden = true;
  }

  private select(it: LibIcon | undefined): void {
    if (!it) return;
    this.selected = it;
    this.paint();
    this.paintDetail();
    if (this.out === 'png') void this.png(it).catch(() => undefined);
    void api.run('library.get', { icon: String(it.id) }).then((r) => {
      const full = (r as { result: LibIcon }).result;
      if (this.selected?.id === full.id) { this.selected = full; this.paintDetail(); }
    }, () => undefined);
  }

  private paintDetail(): void {
    const it = this.selected;
    const d = this.detail;
    setHidden(d, !it);
    if (!it) return;
    q(d, '.ui-lib-big').innerHTML = it.svg;
    setAttr(q(d, '.ui-lib-big'), 'data-bg', this.bg);
    setText(q(d, '.ui-lib-name'), it.name + (it.codepoint ? `  U+${it.codepoint}` : ''));
    setText(q(d, '[data-d="set"]'), `${it.setName} · ${it.category || 'no category'} · ${it.style}`);
    const set = this.sets?.sets.find((s) => s.id === it.set);
    setText(q(d, '[data-d="licence"]'), `Licence: ${it.licence || 'not given'}${set?.licenceUrl ? ` (${set.licenceUrl})` : ''}`);
    setText(q(d, '[data-d="credit"]'), it.credit ? `Credit required: ${it.credit}` : '');
    const tags = q<HTMLInputElement>(d, '[name="tags"]'), desc = q<HTMLInputElement>(d, '[name="desc"]');
    if (document.activeElement !== tags) tags.value = it.tags.join(', ');
    if (document.activeElement !== desc) desc.value = it.description ?? '';
    const star = q(d, '[data-d="star"]');
    setAttr(star, 'aria-pressed', String(it.starred));
    setText(star, it.starred ? 'Starred' : 'Star');
    const canPlace = projectStore.doc.open && projectStore.doc.kind === 'icons';
    (q<HTMLButtonElement>(d, '[data-d="place"]')).disabled = !canPlace;
    (q<HTMLButtonElement>(d, '[data-d="edit"]')).disabled = !canPlace;
  }

  private async saveTags(tags: string | null, desc: string | null): Promise<void> {
    const it = this.selected;
    if (!it) return;
    const want = tags === null ? it.tags : tags.split(',').map((t) => t.trim().toLowerCase()).filter(Boolean);
    const add = want.filter((t) => !it.tags.includes(t)), remove = it.tags.filter((t) => !want.includes(t));
    try {
      const r = await api.run('library.tag', { icon: String(it.id), add: add.join(','), remove: remove.join(','), ...(desc !== null ? { description: desc } : {}) }) as { result: LibIcon };
      this.replace(r.result);
    } catch (err) { noticeError(err); }
  }

  private replace(next: LibIcon): void {
    this.selected = next;
    const i = this.items.findIndex((x) => x?.id === next.id);
    if (i >= 0) this.items[i] = next;
    this.paintDetail();
  }

  private async place(edit = false): Promise<void> {
    const it = this.selected;
    if (!it) return;
    if (!(projectStore.doc.open && projectStore.doc.kind === 'icons')) { notice('Open an icon set to place icons in it.', 'info'); return; }
    try {
      const r = await api.run('library.add_to_set', { icon: String(it.id) }) as { result: { name: string; credit: string } };
      notice(`Placed ${r.result.name} in ${projectStore.doc.name}.${r.result.credit ? ` Credit: ${r.result.credit}.` : ''}`, 'ok');
      if (edit) { this.close(); await projectStore.load(); void glyphEditor()?.open(r.result.name); }
    } catch (err) { noticeError(err); }
  }

  private async png(it: LibIcon): Promise<string> {
    const key = `${it.id}:${this.size}:${this.bg}`;
    const hit = pngCache.get(key);
    if (hit) return hit;
    const ink = getComputedStyle(this.root).getPropertyValue(this.bg === 'light' || this.bg === 'white' || this.bg === 'check' ? '--sample-light-ink' : '--text-primary').trim() || '#000';
    const svg = it.svg.replace(/width="[^"]*" height="[^"]*"/, `width="${this.size * 2}" height="${this.size * 2}"`).replace(/currentColor/g, ink);
    const img = new Image();
    img.src = `data:image/svg+xml;base64,${btoa(unescape(encodeURIComponent(svg)))}`;
    await img.decode();
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = this.size * 2;
    canvas.getContext('2d')?.drawImage(img, 0, 0, canvas.width, canvas.height);
    const url = canvas.toDataURL('image/png');
    pngCache.set(key, url);
    if (pngCache.size > 200) pngCache.delete(pngCache.keys().next().value as string);
    return url;
  }

  private async copy(format: string): Promise<void> {
    const it = this.selected;
    if (!it) return;
    if (format === 'png') {
      try {
        const blob = await (await fetch(await this.png(it))).blob();
        await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]);
        notice(`Copied a ${this.size * 2} pixel PNG.`, 'ok');
      } catch (err) { noticeError(err); }
      return;
    }
    try {
      const r = await api.run('library.get_svg', { icon: String(it.id), format, size: this.size }) as { result: { text: string } };
      await navigator.clipboard.writeText(r.result.text);
      notice(`Copied ${format === 'data_uri' ? 'data URI' : format.toUpperCase()}.`, 'ok');
    } catch (err) { noticeError(err); }
  }

  private drag(e: DragEvent): void {
    const cell = (e.target as HTMLElement).closest<HTMLElement>('.ui-lib-cell');
    const it = cell ? this.items[Number(cell.dataset.index)] : undefined;
    if (!it || !e.dataTransfer) return;
    const svg = it.svg.replace(/width="[^"]*" height="[^"]*"/, `width="${this.size}" height="${this.size}"`);
    e.dataTransfer.effectAllowed = 'copy';
    e.dataTransfer.setData('image/svg+xml', svg);
    e.dataTransfer.setData('text/plain', svg);
    const png = this.out === 'png' ? pngCache.get(`${it.id}:${this.size}:${this.bg}`) : undefined;
    if (png) e.dataTransfer.setData('DownloadURL', `image/png:${it.name}.png:${png}`);
    else e.dataTransfer.setData('DownloadURL', `image/svg+xml:${it.name}.svg:data:image/svg+xml;base64,${btoa(unescape(encodeURIComponent(svg)))}`);
  }

  private key(e: KeyboardEvent): void {
    if (e.key === 'Escape' && !(e.target instanceof HTMLInputElement)) { e.preventDefault(); this.close(); return; }
    if (e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement) return;
    if (e.key === ' ' && this.selected) { e.preventDefault(); quick.show(this.selected); return; }
    const step: Record<string, number> = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: this.geometry().cols, ArrowUp: -this.geometry().cols };
    if (step[e.key] !== undefined) {
      e.preventDefault();
      const at = this.selected ? this.items.findIndex((x) => x?.id === this.selected!.id) : -1;
      const next = Math.max(0, Math.min(this.total - 1, at + step[e.key]));
      this.select(this.items[next]);
      const { cols, rowH } = this.geometry();
      const y = Math.floor(next / cols) * rowH;
      if (y < this.scroll.scrollTop) this.scroll.scrollTop = y;
      else if (y + rowH > this.scroll.scrollTop + this.scroll.clientHeight) this.scroll.scrollTop = y + rowH - this.scroll.clientHeight;
    }
    if (e.key === 'Enter' && this.selected) { e.preventDefault(); void this.place(); }
  }

  private async click(e: MouseEvent): Promise<void> {
    const t = e.target as HTMLElement;
    const cell = t.closest<HTMLElement>('.ui-lib-cell');
    if (cell) { this.select(this.items[Number(cell.dataset.index)]); this.scroll.focus({ preventScroll: true }); return; }
    const scope = t.closest<HTMLElement>('.ui-lib-item');
    if (scope) {
      this.scope = scope.dataset.scopeSet !== undefined ? { set: scope.dataset.scopeSet } : scope.dataset.scopeSmart !== undefined ? { smart: scope.dataset.scopeSmart }
        : scope.hasAttribute('data-scope-starred') ? { starred: true } : scope.hasAttribute('data-scope-recent') ? { recent: true } : {};
      this.paintScope();
      this.run();
      return;
    }
    const size = t.closest<HTMLElement>('[data-size]');
    if (size) { this.size = Number(size.dataset.size); this.root.querySelectorAll<HTMLElement>('[data-size]').forEach((b) => setAttr(b, 'aria-pressed', String(b === size))); this.layout(); return; }
    const bg = t.closest<HTMLElement>('[data-bgset]');
    if (bg) { this.bg = bg.dataset.bgset!; this.root.querySelectorAll<HTMLElement>('[data-bgset]').forEach((b) => setAttr(b, 'aria-pressed', String(b === bg))); this.paint(); this.paintDetail(); return; }
    const out = t.closest<HTMLElement>('[data-out]');
    if (out) {
      this.out = out.dataset.out === 'png' ? 'png' : 'svg';
      this.root.querySelectorAll<HTMLElement>('[data-out]').forEach((b) => setAttr(b, 'aria-pressed', String(b === out)));
      if (this.out === 'png' && this.selected) void this.png(this.selected).catch(() => undefined);
      return;
    }
    const copy = t.closest<HTMLElement>('[data-copy]');
    if (copy) { await this.copy(copy.dataset.copy!); return; }
    const d = t.closest<HTMLElement>('[data-d]')?.dataset.d;
    const it = this.selected;
    if (d === 'star' && it) { try { this.replace((await api.run('library.star', { icon: String(it.id), on: !it.starred }) as { result: LibIcon }).result); void this.loadSets(); } catch (err) { noticeError(err); } return; }
    if (d === 'place') { await this.place(); return; }
    if (d === 'edit') { await this.place(true); return; }
    if (d === 'basket' && it) {
      try { const r = await api.run('export.basket', { add: String(it.id) }) as { result: { count: number } }; notice(`In the export basket: ${r.result.count}. Export it from File, Export Icons.`); } catch (err) { noticeError(err); }
      return;
    }
    if (d === 'similar' && it) {
      try { const r = await api.run('library.similar', { icon: String(it.id), limit: 48 }) as { result: { icons: LibIcon[] } }; this.scope = { special: r.result.icons }; this.paintScope(); this.run(); setText(this.count, `${r.result.icons.length} icons shaped like ${it.name}`); } catch (err) { noticeError(err); }
      return;
    }
    if (d === 'dups' && it) {
      try {
        const r = await api.run('library.duplicates', { sets: it.set }) as { result: { groups: Array<Array<{ id: number }>> } };
        const ids = r.result.groups.flat().map((g) => g.id);
        const found = await Promise.all(ids.slice(0, 200).map((id) => api.run('library.get', { icon: String(id) }).then((x) => (x as { result: LibIcon }).result)));
        this.scope = { special: found }; this.paintScope(); this.run(); setText(this.count, `${r.result.groups.length} groups of duplicates in ${it.setName}`);
      } catch (err) { noticeError(err); }
      return;
    }
    const act = t.closest<HTMLElement>('[data-lib]')?.dataset.lib;
    if (act === 'close') this.close();
    else if (act === 'smart') smartDialog.show(this.query);
    else if (systemPlaces() && act && DEVICE_ACTS.has(act)) void this.onDevice(act);
    else if (act === 'folder') ask('Import an icon folder', 'The folder\'s path on this computer', (path) => this.importing('library.import_folder', { path }));
    else if (act === 'font') ask('Import an icon font', 'The font file\'s path (OTF, TTF, WOFF or WOFF2)', (path) => this.importing('library.import_font', { path }));
    else if (act === 'sprite') ask('Import a sprite', 'The SVG sprite or PNG sheet\'s path (for a PNG, add a space and the cell size)', (text) => { const [path, cell] = text.split(/\s+(?=\d+$)/); return this.importing('library.import_sprite', { path, cell: cell ? Number(cell) : 0 }); });
    else if (act === 'project') void this.importing('library.add_project', {});
    else if (act === 'restore') void restoreDialog.show();
    else if (act === 'export') {
      const query = this.exportQuery();
      if (!this.scope.set && !query) { notice('Choose a set, a smart set or a search to export.', 'info'); return; }
      ask('Export icons as SVG files', `A folder on this computer for the ${this.total.toLocaleString()} icons shown`, async (folder) => {
        try {
          const r = await api.run('library.export', { folder, set: this.scope.set ?? '', query, size: this.size }) as { result: { written: number; kept: number; folder: string } };
          notice(`Wrote ${r.result.written} SVG files to ${r.result.folder}${r.result.kept ? `; ${r.result.kept} already there were left alone` : ''}.`, 'ok');
        } catch (err) { noticeError(err); }
      });
    }
    else if (act === 'backup') { try { const r = await api.run('library.backup', {}) as { result: { path: string } }; notice(`Library backed up to ${r.result.path}.`, 'ok'); } catch (err) { noticeError(err); } }
  }

  private async onDevice(act: string): Promise<void> {
    if (act === 'folder') { const path = await host.pickFolder('Icon folder'); if (path) await this.importing('library.import_folder', { path }); return; }
    if (act === 'font') { const path = await host.pickImage(['otf', 'ttf', 'woff', 'woff2']); if (path) await this.importing('library.import_font', { path }); return; }
    if (act === 'sprite') {
      const path = await host.pickImage(['svg', 'png']);
      if (path && /\.png$/i.test(path)) ask('Import a sprite', 'The size of one icon in the picture, in pixels', (cell) => this.importing('library.import_sprite', { path, cell: Number(cell) || 0 }));
      else if (path) await this.importing('library.import_sprite', { path, cell: 0 });
      return;
    }
    if (act === 'backup') {
      try { await api.run('library.backup', {}); notice('Library backed up inside FormMark. Restore lists every backup.', 'ok'); } catch (err) { noticeError(err); }
      return;
    }
    const query = this.exportQuery();
    if (!this.scope.set && !query) { notice('Choose a set, a smart set or a search to export.', 'info'); return; }
    try {
      const folder = await outbox(`Icons ${this.scope.set ?? query}`.slice(0, 80));
      await api.run('library.export', { folder, set: this.scope.set ?? '', query, size: this.size });
      await saveFolderToDevice(folder);
    } catch (err) { noticeError(err); }
  }

  private exportQuery(): string {
    return [this.scope.smart ? this.sets?.smart.find((s) => s.id === this.scope.smart)?.query ?? '' : '', this.query, this.scope.starred ? 'starred:yes' : ''].filter(Boolean).join(' ');
  }

  async importing(name: string, params: Record<string, unknown>): Promise<void> {
    try {
      const r = await api.run(name, params) as { result: { set: string; added: number; skipped?: unknown[]; dropped?: Array<{ file: string }> } };
      const damaged = r.result.dropped ?? [];
      notice(`Added ${r.result.added} icons${r.result.skipped?.length ? `; ${r.result.skipped.length} could not be read` : ''}${damaged.length ? `; parts of ${damaged.length} could not be read (${damaged.slice(0, 3).map((d) => d.file).join(', ')}${damaged.length > 3 ? ' and others' : ''})` : ''}.`, 'ok');
      await this.loadSets();
      this.scope = { set: r.result.set };
      this.paintScope();
      this.run();
    } catch (err) { noticeError(err); }
  }
}

function esc(s: string): string { return s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]!)); }

function fill(sel: HTMLSelectElement, label: string, values: string[]): void {
  const want = ['', ...values].join('\n');
  if (sel.dataset.opts === want) return;
  sel.dataset.opts = want;
  const keep = sel.value;
  sel.replaceChildren(...['', ...values].map((v) => { const o = document.createElement('option'); o.value = v; o.textContent = v || label; return o; }));
  sel.value = values.includes(keep) ? keep : '';
}

class QuickLook extends Dialog {
  private readonly rows = el('<div class="ui-quick"></div>');
  constructor() { super('Quick preview', 'quick'); this.body.append(this.rows); }
  show(it: LibIcon): void {
    this.setTitle(`${it.setName}: ${it.name}`);
    const sizes = [16, 24, 32, 48, 64, 128];
    this.rows.innerHTML = ['dark', 'light'].map((bg) => `<div class="ui-quick-row" data-bg="${bg}">${sizes.map((s) => `<span class="ui-quick-cell" style="--lib-size:${s}px">${it.svg}</span>`).join('')}</div>`).join('');
    this.open();
  }
}

class SetDialog extends Dialog {
  private readonly fields: Record<string, HTMLInputElement> = {};
  private readonly groups = el<HTMLDataListElement>('<datalist id="ui-lib-groups"></datalist>');
  private readonly remove = el<HTMLButtonElement>('<button class="ui-btn ui-btn-danger" type="button">Remove from library</button>');
  private set: LibSet | null = null;
  constructor() {
    super('Set details');
    for (const [key, label, extra] of [['name', 'Name', ''], ['licence', 'Licence', ''], ['licence_url', 'Licence link', ''], ['credit', 'Credit to show', ''], ['notes', 'Notes', ''], ['group', 'Group', 'list="ui-lib-groups"']]) {
      const f = el(`<label class="ui-field">${label}<input class="ui-input" name="${key}" autocomplete="off" ${extra}></label>`);
      this.fields[key] = q<HTMLInputElement>(f, 'input');
      this.body.append(f);
    }
    this.body.append(this.groups);
    const cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>'), save = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Save</button>');
    this.foot.append(this.remove, cancel, save);
    cancel.addEventListener('click', () => this.close());
    save.addEventListener('click', () => void this.save());
    this.remove.addEventListener('click', () => void this.drop());
    this.body.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); void this.save(); } });
  }
  show(set: LibSet, groups: string[]): void {
    this.set = set;
    this.setTitle(`${set.name}: details`);
    const values: Record<string, string> = { name: set.name, licence: set.licence, licence_url: set.licenceUrl, credit: set.credit, notes: set.notes, group: set.group };
    for (const [k, i] of Object.entries(this.fields)) i.value = values[k] ?? '';
    this.groups.replaceChildren(...groups.map((g) => { const o = document.createElement('option'); o.value = g; return o; }));
    setHidden(this.remove, set.kind === 'corpus');
    this.open(this.fields.name);
  }
  private async save(): Promise<void> {
    if (!this.set) return;
    const params: Record<string, unknown> = { set: this.set.id };
    for (const [k, i] of Object.entries(this.fields)) params[k] = i.value.trim();
    try { await api.run('library.set_info', params); this.close(); await library?.loadSets(); } catch (err) { noticeError(err); }
  }
  private async drop(): Promise<void> {
    if (!this.set) return;
    try { await api.run('library.remove_set', { set: this.set.id }); notice(`Removed ${this.set.name} from the library; no files were touched.`, 'ok'); this.close(); await library?.loadSets(); library?.run(); } catch (err) { noticeError(err); }
  }
}

class SmartDialog extends Dialog {
  private readonly name = el<HTMLInputElement>('<input class="ui-input" maxlength="63" autocomplete="off">');
  private readonly query = el<HTMLInputElement>('<input class="ui-input" maxlength="500" autocomplete="off" spellcheck="false" placeholder="tag:arrow set:lucide">');
  private readonly remove = el<HTMLButtonElement>('<button class="ui-btn ui-btn-danger" type="button">Delete</button>');
  private id = '';
  constructor() {
    super('New smart set');
    const a = el('<label class="ui-field">Name</label>'), b = el('<label class="ui-field">Rules, in the search language</label>');
    a.append(this.name); b.append(this.query);
    this.body.append(a, b, el('<p class="ui-field-note">A smart set fills itself with every icon its rules match, now and later: set:, tag:, style:, category:, licence:, starred:yes, name:/regex/, words, "phrases" and -exclusions.</p>'));
    const cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>'), save = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Save</button>');
    this.foot.append(this.remove, cancel, save);
    cancel.addEventListener('click', () => this.close());
    save.addEventListener('click', () => void this.save());
    this.remove.addEventListener('click', () => void this.drop());
    this.body.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); void this.save(); } });
  }
  show(query: string): void { this.id = ''; this.setTitle('New smart set'); setHidden(this.remove, true); this.query.value = query; this.name.value = ''; this.open(this.name); }
  edit(s: { id: string; name: string; query: string }): void { this.id = s.id; this.setTitle(`${s.name}: rules`); setHidden(this.remove, false); this.name.value = s.name; this.query.value = s.query; this.open(this.query); }
  private async save(): Promise<void> {
    try {
      await api.run('library.smart_set', { name: this.name.value.trim(), query: this.query.value.trim(), ...(this.id ? { id: this.id } : {}) });
      this.close();
      await library?.loadSets();
      library?.run();
    } catch (err) { noticeError(err); }
  }
  private async drop(): Promise<void> {
    try { await api.run('library.delete_smart_set', { id: this.id }); this.close(); await library?.loadSets(); } catch (err) { noticeError(err); }
  }
}

class RestoreDialog extends Dialog {
  private readonly list = el('<ol class="ui-check-report"></ol>');
  constructor() {
    super('Restore the library');
    this.body.append(el('<p class="ui-field-note">Put a backup of the library back: sets, tags, stars, smart sets and imported icons as they were. The library as it is now is backed up first.</p>'), this.list);
    const done = el<HTMLButtonElement>('<button class="ui-btn" type="button">Close</button>');
    this.foot.append(done);
    done.addEventListener('click', () => this.close());
    this.list.addEventListener('click', (e) => {
      const b = (e.target as HTMLElement).closest<HTMLElement>('[data-path]');
      if (!b) return;
      void api.run('library.restore', { path: b.dataset.path }).then(async () => { notice('Library restored.', 'ok'); this.close(); await library?.loadSets(); library?.run(); }, noticeError);
    });
  }
  async show(): Promise<void> {
    let list: Array<{ path: string; bytes: number }> = [];
    try { list = (await api.run('library.backups', {}) as { result: { backups: typeof list } }).result.backups; } catch (err) { noticeError(err); return; }
    this.list.replaceChildren(...(list.length ? list.map((b) => {
      const li = el('<li><button class="ui-btn" type="button">Restore</button> <span class="ui-insp-note"></span></li>');
      q<HTMLElement>(li, 'button').dataset.path = b.path;
      setText(q(li, 'span'), `${b.path.split(/[\\/]/).pop()} · ${Math.round(b.bytes / 1024)} KB`);
      return li;
    }) : [el('<li class="ui-insp-note">No backups yet.</li>')]));
    this.open();
  }
}

class AskDialog extends Dialog {
  private readonly input = el<HTMLInputElement>('<input class="ui-input" autocomplete="off" spellcheck="false">');
  private readonly label = el('<span></span>');
  private then: ((v: string) => Promise<void>) | null = null;
  constructor() {
    super('Import');
    const field = el('<label class="ui-field"></label>');
    field.append(this.label, this.input);
    this.body.append(field);
    const cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>'), go = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Import</button>');
    this.foot.append(cancel, go);
    cancel.addEventListener('click', () => this.close());
    go.addEventListener('click', () => void this.go());
    this.body.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); void this.go(); } });
  }
  show(title: string, label: string, then: (v: string) => Promise<void>): void {
    this.setTitle(title);
    setText(this.label, label);
    this.then = then;
    this.input.value = '';
    this.open(this.input);
  }
  private async go(): Promise<void> {
    const v = this.input.value.trim();
    if (!v || !this.then) return;
    this.close();
    await this.then(v);
  }
}

let library: Library | null = null;
const pngCache = new Map<string, string>();
let quick: QuickLook;
let smartDialog: SmartDialog;
let setDialog: SetDialog;
let restoreDialog: RestoreDialog;
let askDialog: AskDialog;
const ask = (title: string, label: string, then: (v: string) => Promise<void>): void => askDialog.show(title, label, then);

onShellMounted(({ hosts }) => {
  quick = new QuickLook();
  smartDialog = new SmartDialog();
  setDialog = new SetDialog();
  restoreDialog = new RestoreDialog();
  askDialog = new AskDialog();
  library = new Library(hosts.main);
  commands.add({
    id: 'library.open_view', title: 'Icon Library', summary: 'Search and browse every icon you have: the bundled open sets, imported folders, fonts and sprites, and added projects.', icon: 'search', group: 'Window', keys: 'Mod+Shift+L',
    run: () => { if (library?.isOpen) library.close(); else { glyphEditor()?.isOpen && glyphEditor()?.close(); library?.open(); } },
  });
});
