import { onShellMounted } from '../../app';
import { api } from '../../io/api';
import { commands } from '../commands';
import { el, escapeHtml, patchList, q, setAttr, setClass, setText } from '../dom';
import { icon } from '../icons';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';
import { openOverlay } from './overlay';

const KEYWORDS = ['feature', 'lookup', 'lookupflag', 'sub', 'substitute', 'pos', 'position', 'by', 'from', 'enum', 'ignore', 'languagesystem', 'script', 'language', 'markClass', 'mark', 'base', 'ligature', 'cursive', 'anchor', 'table', 'featureNames', 'name', 'include', 'exclude_dflt', 'include_dflt', 'useExtension', 'RightToLeft', 'IgnoreMarks', 'IgnoreBaseGlyphs', 'IgnoreLigatures', 'MarkAttachmentType', 'UseMarkFilteringSet', 'NULL'];
const WORD = /[@A-Za-z0-9_.\-]+$/;

interface Gen { tag: string; title: string; state: 'on' | 'off' | 'mine'; code: string }
interface Check { ok: boolean; error: { line: number | null; column: number | null; message: string; in: string } | null; generated: string[]; features: string[] }

const VIEW = `<section class="ui-features" aria-label="Features" hidden>
<div class="ui-preview-bar"><strong class="ui-fea-title">Features</strong><span class="ui-fea-status" data-fv="status" aria-live="polite"></span><span class="ui-kern-spacer"></span>
<button class="ui-btn" type="button" data-fv="revert" disabled>Revert</button><button class="ui-btn ui-btn-primary" type="button" data-fv="save" disabled title="Save the feature code (Ctrl or Command S)">Save</button>
<button class="ui-icon-btn" type="button" data-fv="close" title="Close features" aria-label="Close features">${icon('close')}</button></div>
<div class="ui-fea-body">
<aside class="ui-fea-gen"><h3 class="ui-insp-head">Generated</h3><p class="ui-insp-note">Made from glyph names, anchors, kerning and groups, and kept up to date. Lock one to copy it into your code and edit it.</p>
<div class="ui-fea-list" role="list"></div>
<label class="ui-field">Languages<input class="ui-input" name="flangs" placeholder="latn TRK, arab URD" autocomplete="off" spellcheck="false"></label></aside>
<div class="ui-fea-editor"><div class="ui-fea-gutter" aria-hidden="true"></div><div class="ui-fea-stack"><pre class="ui-fea-high" aria-hidden="true"></pre>
<textarea class="ui-fea-text" name="ftext" spellcheck="false" autocomplete="off" autocapitalize="off" wrap="off" aria-label="Feature code"></textarea>
<div class="ui-pop ui-fea-complete" role="listbox" aria-label="Completions" hidden></div></div></div></div></section>`;

class FeaturesView {
  readonly root: HTMLElement;
  private readonly text: HTMLTextAreaElement;
  private readonly high: HTMLElement;
  private readonly gutter: HTMLElement;
  private readonly pop: HTMLElement;
  private saved = '';
  private names: string[] = [];
  private classes: string[] = [];
  private timer = 0;
  private errorLine = -1;
  private choices: string[] = [];
  private choice = 0;

  constructor(private readonly main: HTMLElement) {
    this.root = el(VIEW);
    main.append(this.root);
    this.text = q<HTMLTextAreaElement>(this.root, '.ui-fea-text');
    this.high = q(this.root, '.ui-fea-high');
    this.gutter = q(this.root, '.ui-fea-gutter');
    this.pop = q(this.root, '.ui-fea-complete');
    this.text.addEventListener('input', () => { this.paint(); this.complete(); this.dirty(); this.later(); });
    this.text.addEventListener('scroll', () => this.sync());
    this.text.addEventListener('keydown', (e) => this.key(e));
    this.text.addEventListener('blur', () => window.setTimeout(() => this.hidePop(), 120));
    this.pop.addEventListener('mousedown', (e) => { const i = (e.target as HTMLElement).closest<HTMLElement>('[data-c]'); if (i) { e.preventDefault(); this.accept(Number(i.dataset.c)); } });
    this.root.addEventListener('click', (e) => this.click(e));
    this.root.addEventListener('change', (e) => this.change(e));
    this.root.addEventListener('keydown', (e) => { if (e.key !== 'Escape') e.stopPropagation(); });
    document.addEventListener('formmark:view', (e) => { if ((e as CustomEvent).detail !== 'features' && this.isOpen) this.close(); });
    window.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && this.isOpen && !e.defaultPrevented && this.pop.hidden && !openOverlay()) { this.close(); e.preventDefault(); }
    }, true);
    projectStore.onChange(({ kind, names }) => {
      if (!this.isOpen) return;
      if (kind === 'all' || (kind === 'type' && [...names].some((p) => p !== 'features'))) void this.load(false);
      if (kind === 'type' && names.has('features') && this.text.value === this.saved) void this.load(true);
    });
  }

  get isOpen(): boolean { return !this.root.hidden; }

  open(): void {
    document.dispatchEvent(new CustomEvent('formmark:view', { detail: 'features' }));
    this.main.dataset.features = '';
    this.root.hidden = false;
    void this.load(true);
  }

  close(): void {
    if (this.root.contains(document.activeElement)) (document.activeElement as HTMLElement).blur();
    this.hidePop();
    this.root.hidden = true;
    delete this.main.dataset.features;
  }

  private async load(withText: boolean): Promise<void> {
    try {
      const r = await api.run('features.get', {}) as { result: { text: string; generated: Gen[]; names: string[]; classes: string[]; settings: { languages: string[]; names: Record<string, string> } } };
      const res = r.result;
      this.names = res.names;
      this.classes = res.classes;
      if (withText) {
        this.saved = res.text;
        if (this.text.value !== res.text) this.text.value = res.text;
        this.paint();
        this.dirty();
      }
      const langs = q<HTMLInputElement>(this.root, '[name="flangs"]');
      if (document.activeElement !== langs) langs.value = res.settings.languages.join(', ');
      this.paintGenerated(res.generated, res.settings.names);
      void this.check();
    } catch (err) { noticeError(err); }
  }

  private paintGenerated(rows: Gen[], names: Record<string, string>): void {
    patchList(q(this.root, '.ui-fea-list'), rows, {
      key: (g) => g.tag,
      create: (g) => el(`<details class="ui-fea-item" role="listitem"><summary><code>${g.tag}</code><span class="ui-fea-name"></span>
<label class="ui-check" title="Generate this feature"><input type="checkbox" data-gen="${g.tag}">On</label><button class="ui-btn" type="button" data-lock="${g.tag}">Lock</button></summary>
${/^ss\d\d$/.test(g.tag) ? `<input class="ui-input" data-ssname="${g.tag}" placeholder="Name shown in apps" aria-label="Name of ${g.tag}">` : ''}<pre class="ui-fea-code"></pre></details>`),
      update: (node, g) => {
        setText(q(node, '.ui-fea-name'), g.state === 'mine' ? `${g.title}, in your code` : g.title);
        const box = q<HTMLInputElement>(node, '[data-gen]');
        box.checked = g.state !== 'off';
        box.disabled = g.state === 'mine';
        q<HTMLButtonElement>(node, '[data-lock]').disabled = g.state === 'mine';
        setText(q(node, '.ui-fea-code'), g.code);
        setClass(node, 'is-mine', g.state === 'mine');
        setClass(node, 'is-off', g.state === 'off');
        const n = node.querySelector<HTMLInputElement>('[data-ssname]');
        if (n && document.activeElement !== n) n.value = names[g.tag] ?? '';
      },
    });
  }

  private lines(): string[] { return this.text.value.split('\n'); }

  private paint(): void {
    const lines = this.lines();
    const high = this.high;
    while (high.children.length < lines.length) high.appendChild(document.createElement('div'));
    while (high.children.length > lines.length) high.lastElementChild!.remove();
    lines.forEach((line, i) => {
      const node = high.children[i] as HTMLElement;
      if (node.dataset.src !== line) { node.dataset.src = line; node.innerHTML = colour(line) || ' '; }
      setClass(node, 'is-error', i === this.errorLine);
    });
    const g = this.gutter;
    while (g.children.length < lines.length) { const d = document.createElement('div'); d.textContent = String(g.children.length + 1); g.appendChild(d); }
    while (g.children.length > lines.length) g.lastElementChild!.remove();
    Array.from(g.children).forEach((d, i) => setClass(d, 'is-error', i === this.errorLine));
    this.sync();
  }

  private sync(): void {
    const y = `translate(${-this.text.scrollLeft}px, ${-this.text.scrollTop}px)`;
    if (this.high.style.transform !== y) this.high.style.transform = y;
    const gy = `translateY(${-this.text.scrollTop}px)`;
    if (this.gutter.style.transform !== gy) this.gutter.style.transform = gy;
  }

  private dirty(): void {
    const changed = this.text.value !== this.saved;
    q<HTMLButtonElement>(this.root, '[data-fv="save"]').disabled = !changed;
    q<HTMLButtonElement>(this.root, '[data-fv="revert"]').disabled = !changed;
  }

  private later(): void {
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.check(), 400);
  }

  private async check(): Promise<void> {
    try {
      const r = await api.run('features.check', { text: this.text.value }) as { result: Check };
      this.show(r.result);
    } catch (err) { noticeError(err); }
  }

  private show(c: Check): void {
    const status = q(this.root, '[data-fv="status"]');
    this.errorLine = c.error?.line ? c.error.line - 1 : -1;
    setClass(status, 'is-error', !c.ok);
    if (c.ok) setText(status, `Compiles: ${c.features.join(', ') || 'no features'}`);
    else if (c.error?.in === 'features' && c.error.line) setText(status, `Line ${c.error.line}${c.error.column ? `, column ${c.error.column}` : ''}: ${c.error.message}`);
    else setText(status, `A generated feature does not compile: ${c.error?.message ?? ''}`);
    this.paint();
  }

  private async save(): Promise<void> {
    try {
      const r = await api.run('features.set', { text: this.text.value }) as { result: Check };
      this.saved = this.text.value;
      this.dirty();
      this.show(r.result);
    } catch (err) { noticeError(err); }
  }

  private click(e: Event): void {
    const t = e.target as HTMLElement;
    const act = t.closest<HTMLElement>('[data-fv]')?.dataset.fv;
    if (act === 'close') this.close();
    if (act === 'save') void this.save();
    if (act === 'revert') { this.text.value = this.saved; this.paint(); this.dirty(); void this.check(); }
    const lock = t.closest<HTMLElement>('[data-lock]')?.dataset.lock;
    if (lock) {
      e.preventDefault();
      if (this.text.value !== this.saved) { setText(q(this.root, '[data-fv="status"]'), 'Save or revert your changes before locking a feature.'); return; }
      void api.run('features.lock', { tag: lock }).catch(noticeError);
    }
  }

  private change(e: Event): void {
    const t = e.target as HTMLInputElement;
    if (t.dataset.gen) void api.run('features.set_generate', { tag: t.dataset.gen, on: t.checked }).catch(noticeError);
    if (t.dataset.ssname) void api.run('features.set_name', { tag: t.dataset.ssname, name: t.value }).catch(noticeError);
    if (t.name === 'flangs') void api.run('features.set_languages', { languages: t.value }).catch(noticeError);
  }

  private key(e: KeyboardEvent): void {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') { e.preventDefault(); void this.save(); return; }
    if (!this.pop.hidden) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); this.choice = (this.choice + (e.key === 'ArrowDown' ? 1 : -1) + this.choices.length) % this.choices.length; this.paintPop(); return; }
      if (e.key === 'Tab' || e.key === 'Enter') { e.preventDefault(); this.accept(this.choice); return; }
      if (e.key === 'Escape') { e.preventDefault(); this.hidePop(); return; }
    }
    if (e.key === 'Tab') { e.preventDefault(); document.execCommand('insertText', false, '  '); }
  }

  private complete(): void {
    const before = this.text.value.slice(0, this.text.selectionStart);
    const word = WORD.exec(before)?.[0] ?? '';
    if (word.length < 2) { this.hidePop(); return; }
    const pool = word.startsWith('@') ? this.classes : [...KEYWORDS, ...this.names];
    const low = word.toLowerCase();
    this.choices = pool.filter((n) => n.toLowerCase().startsWith(low) && n !== word).slice(0, 8);
    if (!this.choices.length) { this.hidePop(); return; }
    this.choice = 0;
    const lines = before.split('\n');
    const style = getComputedStyle(this.text);
    const lh = parseFloat(style.lineHeight) || 18;
    const cw = measure(style.font);
    const x = parseFloat(style.paddingLeft) + (lines[lines.length - 1].length) * cw - this.text.scrollLeft;
    const y = parseFloat(style.paddingTop) + lines.length * lh - this.text.scrollTop;
    this.pop.style.left = `${Math.max(0, x)}px`;
    this.pop.style.top = `${y + 2}px`;
    this.paintPop();
    if (this.pop.hidden) this.pop.hidden = false;
  }

  private paintPop(): void {
    patchList(this.pop, this.choices.map((c, i) => ({ c, i })), {
      key: (x) => x.c,
      create: (x) => el(`<div class="ui-pop-item" role="option" data-c="${x.i}">${escapeHtml(x.c)}</div>`),
      update: (node, x) => { node.dataset.c = String(x.i); setClass(node, 'is-active', x.i === this.choice); setAttr(node, 'aria-selected', String(x.i === this.choice)); },
    });
  }

  private hidePop(): void { if (!this.pop.hidden) this.pop.hidden = true; }

  private accept(i: number): void {
    const pick = this.choices[i];
    if (!pick) return;
    const before = this.text.value.slice(0, this.text.selectionStart);
    const word = WORD.exec(before)?.[0] ?? '';
    this.text.setSelectionRange(this.text.selectionStart - word.length, this.text.selectionStart);
    document.execCommand('insertText', false, pick);
    this.hidePop();
  }
}

let charWidth = 0;
function measure(font: string): number {
  if (charWidth) return charWidth;
  const c = document.createElement('canvas').getContext('2d');
  if (!c) return 8;
  c.font = font;
  charWidth = c.measureText('0000000000').width / 10 || 8;
  return charWidth;
}

function colour(line: string): string {
  const hash = line.indexOf('#');
  const code = hash >= 0 ? line.slice(0, hash) : line;
  const note = hash >= 0 ? `<span class="t-comment">${escapeHtml(line.slice(hash))}</span>` : '';
  const out = code.replace(/("[^"]*")|(@[A-Za-z0-9_.\-]+)|(<[^>]*>)|\b(-?\d+)\b|\b([A-Za-z][A-Za-z0-9_]*)\b|([^"@<A-Za-z0-9]+)|([\s\S])/g, (m, str, cls, anchor, num, word) => {
    if (str) return `<span class="t-string">${escapeHtml(str)}</span>`;
    if (cls) return `<span class="t-class">${escapeHtml(cls)}</span>`;
    if (anchor) return `<span class="t-anchor">${escapeHtml(anchor)}</span>`;
    if (num) return `<span class="t-number">${escapeHtml(num)}</span>`;
    if (word) return KEYWORDS.includes(word) ? `<span class="t-keyword">${word}</span>` : escapeHtml(word);
    return escapeHtml(m);
  });
  return out + note;
}

let view: FeaturesView | null = null;
onShellMounted(({ hosts }) => {
  view = new FeaturesView(hosts.main);
  commands.add({
    id: 'features.view', title: 'Feature Code', summary: 'Write OpenType features with colours and completion of glyph and class names, compiled as you type with errors on their line, beside the features FormMark generates from glyph names, anchors and kerning.', icon: 'note', group: 'Features', keys: 'Mod+Alt+F',
    enabled: () => projectStore.doc.open, run: () => { if (view?.isOpen) view.close(); else view?.open(); },
  });
});
