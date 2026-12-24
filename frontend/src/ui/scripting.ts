import { onShellMounted } from '../app';
import { api } from '../io/api';
import { outbox } from '../io/device';
import { host, inDesktop } from '../io/host';
import { live } from '../io/live';
import { placeText, saveToDevice, systemPlaces } from './android';
import { glyphEditor } from './canvas/index';
import { commands } from './commands';
import { Dialog } from './dialogs';
import { el, escapeHtml, isMac, patchList, q, setAttr, setClass, setDisabled, setHidden, setText, setTitle, store, stored } from './dom';
import { icon } from './icons';
import { notice, noticeError } from './notice';
import { BLANK, EXAMPLES, type ScriptExample } from './scripting-examples';

type Kind = 'new' | 'saved' | 'file' | 'example' | 'review';
interface Saved { name: string; size: number; modified: number }
interface Review { key: string; name: string; code: string; client: string; fingerprint: string; args: string }
interface Status {
  id: string; name: string; state: string; output: string; error: string; traceback: string; changedGlyphs: string[]; seconds: number;
  progress: { fraction: number; text: string } | null; source: string;
}

const DRAFT = 'formmark.scriptDraft';
const OUT_MAX = 400000;
const POLL_MS = 1000;
const MOD = isMac ? 'Cmd' : 'Ctrl';
const KEYWORDS = new Set(['False', 'None', 'True', 'and', 'as', 'assert', 'async', 'await', 'break', 'class', 'continue', 'def', 'del', 'elif', 'else', 'except', 'finally', 'for', 'from', 'global', 'if', 'import', 'in', 'is', 'lambda', 'nonlocal', 'not', 'or', 'pass', 'raise', 'return', 'try', 'while', 'with', 'yield']);
const NAMES = new Set(['font', 'formmark', 'CurrentFont', 'CurrentGlyph', 'AllFonts', 'args', 'argv', 'print', 'len', 'range', 'enumerate', 'round', 'sorted', 'list', 'dict', 'set', 'str', 'int', 'float', 'zip', 'min', 'max', 'sum', 'abs', 'self']);

const VIEW = `<section class="ui-scripting" aria-label="Scripting" hidden>
<div class="ui-preview-bar ui-scr-bar"><strong class="ui-fea-title">Scripting</strong><span class="ui-scr-name" data-sv="name"></span>
<span class="ui-scr-status" data-sv="status" aria-live="polite">Ready</span><span class="ui-kern-spacer"></span>
<input class="ui-input ui-scr-args" name="sargs" autocomplete="off" spellcheck="false" placeholder="Arguments, like left=40 right=40" aria-label="Script arguments" title="Arguments for the script: key=value words become formmark.args, other words formmark.argv; or a JSON object">
<button class="ui-btn ui-btn-primary" type="button" data-sv="run" title="Run the script on the open project (${MOD}+Enter)">${icon('send')}<span>Run</span></button>
<button class="ui-btn" type="button" data-sv="cancel" disabled title="Stop the running script; nothing it changed is applied">Cancel</button>
<button class="ui-icon-btn" type="button" data-sv="close" title="Close Scripting" aria-label="Close Scripting">${icon('close')}</button></div>
<div class="ui-scr-body">
<aside class="ui-scr-side">
<div class="ui-scr-actions"><button class="ui-btn" type="button" data-sv="new" title="Start a new script">${icon('add')}<span>New</span></button><button class="ui-btn" type="button" data-sv="open" title="Open a .py file">${icon('open')}<span>Open...</span></button>
<button class="ui-btn" type="button" data-sv="save" title="Save in FormMark's scripts (${MOD}+S)">${icon('save')}<span>Save</span></button><button class="ui-btn" type="button" data-sv="export" title="Save as a .py file anywhere">Save as File...</button></div>
<h3 class="ui-insp-head">Saved scripts</h3>
<div class="ui-scr-list" data-sv="saved" role="listbox" aria-label="Saved scripts"></div>
<p class="ui-insp-note ui-scr-folder" data-sv="folder"></p>
<h3 class="ui-insp-head">Examples</h3>
<div class="ui-scr-examples" role="listbox" aria-label="Examples">${EXAMPLES.map((x) => `<button class="ui-scr-row" type="button" role="option" aria-selected="false" data-example="${x.name}"><span class="ui-scr-row-name">${escapeHtml(x.title)}</span><span class="ui-scr-row-meta">${escapeHtml(x.name)}</span></button>`).join('')}</div>
<h3 class="ui-insp-head">Sent by agents</h3>
<div class="ui-scr-review-box"><p class="ui-insp-note" data-sv="review-empty">Scripts an agent asks to run appear here, for you to read before you allow them.</p>
<div class="ui-scr-list ui-scr-review" data-sv="review" role="listbox" aria-label="Scripts sent by agents"></div></div>
</aside>
<div class="ui-scr-main">
<p class="ui-scr-banner" data-sv="banner"></p>
<div class="ui-fea-editor ui-scr-editor"><div class="ui-fea-gutter" aria-hidden="true"></div><div class="ui-fea-stack"><pre class="ui-fea-high" aria-hidden="true"></pre>
<textarea class="ui-fea-text" name="scode" spellcheck="false" autocomplete="off" autocapitalize="off" wrap="off" aria-label="Script"></textarea></div></div>
<div class="ui-scr-progress" aria-hidden="true"><div class="ui-scr-progress-bar"></div></div>
<div class="ui-scr-console"><div class="ui-scr-console-head"><span class="ui-insp-head">Output</span><span class="ui-scr-console-note" data-sv="note"></span><button class="ui-btn" type="button" data-sv="clear">Clear</button></div>
<pre class="ui-scr-out" data-sv="out" tabindex="0" aria-label="Script output"></pre></div>
</div></div></section>`;

function colour(lines: string[]): string[] {
  const out: string[] = [];
  let open: string | null = null;
  for (const line of lines) {
    let html = '';
    let i = 0;
    if (open) {
      const end = line.indexOf(open);
      if (end < 0) { out.push(`<span class="t-string">${escapeHtml(line)}</span>`); continue; }
      html += `<span class="t-string">${escapeHtml(line.slice(0, end + 3))}</span>`;
      i = end + 3;
      open = null;
    }
    const rest = line.slice(i);
    const re = /("""|''')|(#.*$)|("(?:\\.|[^"\\])*"?|'(?:\\.|[^'\\])*'?)|\b(\d[\d_]*(?:\.\d+)?)\b|\b([A-Za-z_][A-Za-z0-9_]*)\b|([^"'#A-Za-z0-9_]+)|([\s\S])/g;
    let m: RegExpExecArray | null;
    while ((m = re.exec(rest))) {
      const [all, triple, comment, str, num, word] = m;
      if (triple) {
        const end = rest.indexOf(triple, re.lastIndex);
        if (end < 0) { html += `<span class="t-string">${escapeHtml(rest.slice(m.index))}</span>`; open = triple; break; }
        html += `<span class="t-string">${escapeHtml(rest.slice(m.index, end + 3))}</span>`;
        re.lastIndex = end + 3;
      } else if (comment) html += `<span class="t-comment">${escapeHtml(comment)}</span>`;
      else if (str) html += `<span class="t-string">${escapeHtml(str)}</span>`;
      else if (num) html += `<span class="t-number">${escapeHtml(num)}</span>`;
      else if (word) html += KEYWORDS.has(word) ? `<span class="t-keyword">${word}</span>` : NAMES.has(word) ? `<span class="t-class">${word}</span>` : escapeHtml(word);
      else html += escapeHtml(all);
    }
    out.push(html);
  }
  return out;
}

class Ask {
  private readonly dialog: Dialog;
  private readonly text: HTMLElement;
  private readonly go: HTMLButtonElement;
  private then: (() => void) | null = null;

  constructor() {
    this.dialog = new Dialog('Scripting', 'narrow');
    this.text = el('<p class="ui-note ui-scr-ask"></p>');
    this.dialog.body.append(this.text);
    this.go = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button"></button>');
    const cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>');
    this.dialog.foot.append(cancel, this.go);
    cancel.addEventListener('click', () => this.dialog.close());
    this.go.addEventListener('click', () => { const t = this.then; this.dialog.close(); t?.(); });
  }

  open(title: string, text: string, action: string, then: () => void): void {
    this.dialog.setTitle(title);
    setText(this.text, text);
    setText(this.go, action);
    this.then = then;
    this.dialog.open(this.go);
  }
}

class NameDialog {
  private readonly dialog: Dialog;
  private readonly input: HTMLInputElement;
  private readonly note: HTMLElement;
  private readonly go: HTMLButtonElement;
  private submit: ((value: string) => Promise<boolean>) | null = null;

  constructor() {
    this.dialog = new Dialog('Save Script', 'narrow');
    const body = el(`<div class="ui-form"><label class="ui-field"><span data-label></span><input class="ui-input" name="sname" autocomplete="off" spellcheck="false"></label>
<div class="ui-form-row ui-form-tight" data-pick hidden><button class="ui-btn" type="button">Choose place...</button></div><p class="ui-note" data-note></p></div>`);
    this.dialog.body.append(body);
    this.input = q<HTMLInputElement>(body, 'input');
    this.note = q(body, '[data-note]');
    this.go = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Save</button>');
    const cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>');
    this.dialog.foot.append(cancel, this.go);
    cancel.addEventListener('click', () => this.dialog.close());
    this.go.addEventListener('click', () => void this.done());
    this.input.addEventListener('input', () => setDisabled(this.go, !this.input.value.trim()));
    body.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !this.go.disabled) { e.preventDefault(); void this.done(); } });
    q<HTMLButtonElement>(body, '[data-pick] button').addEventListener('click', () => void this.pick());
  }

  open(title: string, label: string, value: string, note: string, path: boolean, submit: (value: string) => Promise<boolean>): void {
    this.dialog.setTitle(title);
    setText(q(this.dialog.body, '[data-label]'), label);
    setText(this.note, note);
    setHidden(q(this.dialog.body, '[data-pick]'), !(path && inDesktop()));
    this.input.value = value;
    this.submit = submit;
    setDisabled(this.go, !value.trim());
    this.dialog.open(this.input);
  }

  private async pick(): Promise<void> {
    const got = await host.pickScriptSave(this.input.value.split(/[\\/]/).pop() || 'script.py');
    if (typeof got === 'string' && got) { this.input.value = got; setDisabled(this.go, false); }
  }

  private async done(): Promise<void> {
    if (!this.submit) return;
    setDisabled(this.go, true);
    const ok = await this.submit(this.input.value.trim());
    setDisabled(this.go, false);
    if (ok) this.dialog.close();
  }
}

class ScriptingView {
  readonly root: HTMLElement;
  private readonly text: HTMLTextAreaElement;
  private readonly high: HTMLElement;
  private readonly gutter: HTMLElement;
  private readonly out: HTMLElement;
  private readonly bar: HTMLElement;
  private readonly args: HTMLInputElement;
  private name = 'untitled.py';
  private kind: Kind = 'new';
  private baseline = '';
  private saved: Saved[] = [];
  private reviews: Review[] = [];
  private reviewKey = '';
  private runId = '';
  private mine = false;
  private finished = new Set<string>();
  private outSize = 0;
  private errorLine = -1;
  private poll = 0;
  private draftTimer = 0;
  private readonly ask = new Ask();
  private readonly names = new NameDialog();

  constructor(private readonly main: HTMLElement) {
    this.root = el(VIEW);
    main.append(this.root);
    this.text = q<HTMLTextAreaElement>(this.root, '.ui-fea-text');
    this.high = q(this.root, '.ui-fea-high');
    this.gutter = q(this.root, '.ui-fea-gutter');
    this.out = q(this.root, '[data-sv="out"]');
    this.bar = q(this.root, '.ui-scr-progress-bar');
    this.args = q<HTMLInputElement>(this.root, '[name="sargs"]');
    this.restore();
    this.text.addEventListener('input', () => { this.paint(); this.paintName(); this.keepDraft(); });
    this.text.addEventListener('scroll', () => this.sync());
    this.text.addEventListener('keydown', (e) => this.key(e));
    this.args.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); void this.run(); } });
    this.args.addEventListener('input', () => this.keepDraft());
    this.root.addEventListener('click', (e) => this.click(e));
    this.root.addEventListener('keydown', (e) => { if (e.key !== 'Escape') e.stopPropagation(); });
    document.addEventListener('formmark:view', (e) => { if ((e as CustomEvent).detail !== 'scripting' && this.isOpen) this.close(); });
    window.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && this.isOpen && !e.defaultPrevented) { this.close(); e.preventDefault(); }
    }, true);
    live.on('script', (m) => this.event(m));
    live.on('script_review', (m) => this.review(m));
    live.on('script_select', (m) => {
      const names = Array.isArray(m.glyphs) ? m.glyphs.filter((n): n is string => typeof n === 'string') : [];
      if (names.length) document.dispatchEvent(new CustomEvent('formmark:select-glyphs', { detail: names }));
    });
    live.on('script_open', (m) => { if (typeof m.glyph === 'string') void glyphEditor()?.open(m.glyph); });
    live.onState((s) => { if (s === 'open' && this.isOpen) void this.refresh(); });
  }

  get isOpen(): boolean { return !this.root.hidden; }

  open(): void {
    document.dispatchEvent(new CustomEvent('formmark:view', { detail: 'scripting' }));
    this.main.dataset.scripting = '';
    this.root.hidden = false;
    this.paint();
    void this.refresh();
    void this.follow();
  }

  close(): void {
    if (this.root.contains(document.activeElement)) (document.activeElement as HTMLElement).blur();
    this.root.hidden = true;
    delete this.main.dataset.scripting;
  }

  private restore(): void {
    type Draft = { name?: string; kind?: Kind; code?: string; baseline?: string; args?: string };
    let draft: Draft | null;
    try { draft = JSON.parse(stored(DRAFT) ?? 'null') as Draft | null; } catch { draft = null; }
    if (draft && typeof draft.code === 'string') {
      this.name = draft.name || 'untitled.py';
      this.kind = draft.kind === 'saved' || draft.kind === 'file' || draft.kind === 'example' ? draft.kind : 'new';
      this.baseline = typeof draft.baseline === 'string' ? draft.baseline : '';
      this.text.value = draft.code;
      this.args.value = draft.args ?? '';
    } else {
      this.text.value = BLANK;
      this.baseline = BLANK;
    }
    this.paintName();
  }

  private keepDraft(): void {
    window.clearTimeout(this.draftTimer);
    this.draftTimer = window.setTimeout(() => {
      if (this.kind === 'review') return;
      store(DRAFT, JSON.stringify({ name: this.name, kind: this.kind, code: this.text.value, baseline: this.baseline, args: this.args.value }));
    }, 400);
  }

  private get dirty(): boolean { return this.kind !== 'review' && this.text.value !== this.baseline; }

  private paintName(): void {
    const label = this.kind === 'review' ? `${this.name}, sent by an agent` : `${this.name}${this.dirty ? ' (edited)' : ''}`;
    setText(q(this.root, '[data-sv="name"]'), label);
    const banner = q(this.root, '[data-sv="banner"]');
    const r = this.reviews.find((x) => x.key === this.reviewKey);
    const review = this.kind === 'review' && !!r;
    const words = review && r ? `${r.client} asks to run this script (fingerprint ${r.fingerprint}${r.args ? `, arguments ${r.args}` : ''}). Read it, then allow or decline in the question from the agent; it runs exactly as shown.`
      : `${MOD}+Enter runs the script on the open project. Its changes land as one undo step when it ends without an error; print() writes below.`;
    setText(banner, words);
    setTitle(banner, words);
    setClass(banner, 'is-review', review);
    this.text.readOnly = this.kind === 'review';
    for (const b of this.root.querySelectorAll<HTMLElement>('[data-key], [data-example]')) {
      const on = b.dataset.example ? this.kind === 'example' && this.name === b.dataset.example : (b.dataset.key === `saved:${this.name}` && this.kind === 'saved') || (b.dataset.key === `review:${this.reviewKey}` && this.kind === 'review');
      setClass(b, 'is-on', on);
      setAttr(b, 'aria-selected', String(on));
    }
  }

  private lines(): string[] { return this.text.value.split('\n'); }

  private paint(): void {
    const lines = this.lines();
    const html = colour(lines);
    const high = this.high;
    while (high.children.length < lines.length) high.appendChild(document.createElement('div'));
    while (high.children.length > lines.length) high.lastElementChild!.remove();
    html.forEach((h, i) => {
      const node = high.children[i] as HTMLElement;
      if (node.dataset.src !== h) { node.dataset.src = h; node.innerHTML = h || ' '; }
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

  private key(e: KeyboardEvent): void {
    const mod = isMac ? e.metaKey : e.ctrlKey;
    if (mod && e.key === 'Enter') { e.preventDefault(); void this.run(); return; }
    if (mod && e.key.toLowerCase() === 's') { e.preventDefault(); void this.save(); return; }
    if (this.text.readOnly) return;
    if (e.key === 'Tab' && !e.shiftKey) { e.preventDefault(); document.execCommand('insertText', false, '    '); return; }
    if (e.key === 'Enter' && !e.shiftKey && !mod && !e.altKey) {
      const before = this.text.value.slice(0, this.text.selectionStart);
      const line = before.slice(before.lastIndexOf('\n') + 1);
      const indent = /^[ \t]*/.exec(line)?.[0] ?? '';
      e.preventDefault();
      document.execCommand('insertText', false, `\n${indent}${/:\s*(#.*)?$/.test(line) ? '    ' : ''}`);
    }
  }

  private async refresh(): Promise<void> {
    try {
      const r = await api.run('script.list', {}) as { result: { folder: string; scripts: Saved[] } };
      this.saved = r.result.scripts;
      const folder = q(this.root, '[data-sv="folder"]');
      const where = placeText(r.result.folder) || 'FormMark';
      setText(folder, this.saved.length ? `In ${where}` : `None yet. Save puts scripts in ${where}`);
      setTitle(folder, where);
      this.paintSaved();
    } catch (err) { noticeError(err); }
  }

  private paintSaved(): void {
    patchList(q(this.root, '[data-sv="saved"]'), this.saved, {
      key: (s) => `saved:${s.name}`,
      create: () => el(`<div class="ui-scr-row" role="option" aria-selected="false" tabindex="0"><span class="ui-scr-row-name"></span><span class="ui-scr-row-meta"></span><button class="ui-icon-btn ui-scr-row-del" type="button" data-del title="Delete this saved script" aria-label="Delete">${icon('delete')}</button></div>`),
      update: (node, s) => {
        setText(q(node, '.ui-scr-row-name'), s.name);
        setText(q(node, '.ui-scr-row-meta'), `${s.size < 1024 ? `${s.size} bytes` : `${Math.round(s.size / 1024)} KB`} · ${new Date(s.modified * 1000).toLocaleDateString()}`);
      },
    });
    this.paintName();
  }

  private paintReviews(): void {
    const list = q(this.root, '[data-sv="review"]');
    patchList(list, this.reviews, {
      key: (r) => `review:${r.key}`,
      create: () => el('<div class="ui-scr-row" role="option" aria-selected="false" tabindex="0"><span class="ui-scr-row-name"></span><span class="ui-scr-row-meta"></span><button class="ui-icon-btn ui-scr-row-del" type="button" data-del title="Remove from this list" aria-label="Remove">' + icon('close') + '</button></div>'),
      update: (node, r) => { setText(q(node, '.ui-scr-row-name'), r.name); setText(q(node, '.ui-scr-row-meta'), `${r.client} · ${r.fingerprint}`); },
    });
    setHidden(q(this.root, '[data-sv="review-empty"]'), this.reviews.length > 0);
    this.paintName();
  }

  private load(kind: Kind, name: string, code: string, reviewKey = ''): void {
    this.kind = kind;
    this.name = name;
    this.reviewKey = reviewKey;
    this.text.value = code;
    this.baseline = code;
    this.errorLine = -1;
    this.text.scrollTop = 0;
    this.text.scrollLeft = 0;
    this.paint();
    this.paintName();
    this.keepDraft();
  }

  private guard(then: () => void): void {
    if (!this.dirty) { then(); return; }
    this.ask.open('Unsaved script', `${this.name} has changes that are not saved. Discard them?`, 'Discard', then);
  }

  private async openSaved(name: string): Promise<void> {
    try {
      const r = await api.run('script.read', { name }) as { result: { name: string; code: string } };
      this.load('saved', r.result.name, r.result.code);
    } catch (err) { noticeError(err); }
  }

  private openFile(): void {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.py,text/x-python,text/plain';
    input.addEventListener('change', () => {
      const f = input.files?.[0];
      if (!f) return;
      if (f.size > 1_000_000) { notice('A script is at most 1 MB.', 'error'); return; }
      void f.text().then((code) => this.load('file', f.name.endsWith('.py') ? f.name : `${f.name}.py`, code));
    });
    input.click();
  }

  private async save(): Promise<void> {
    if (this.kind === 'saved') { await this.write(this.name); return; }
    const suggested = this.kind === 'review' ? `agent-${this.name}` : this.name;
    this.names.open('Save Script', 'Name', suggested, 'Saved scripts are kept in FormMark\'s data folder and listed here.', false, (v) => this.write(v));
  }

  private async write(name: string): Promise<boolean> {
    try {
      const r = await api.run('script.save', { name, source: this.text.value }) as { result: { name: string } };
      this.kind = 'saved';
      this.name = r.result.name;
      this.baseline = this.text.value;
      this.paintName();
      this.keepDraft();
      await this.refresh();
      notice(`Saved ${r.result.name}.`, 'ok');
      return true;
    } catch (err) { noticeError(err); return false; }
  }

  private async exportOnDevice(): Promise<void> {
    try {
      const r = await api.run('script.save', { path: await outbox(/\.py$/i.test(this.name) ? this.name : `${this.name}.py`), source: this.text.value }) as { result: { path: string } };
      await saveToDevice(r.result.path);
    } catch (err) { noticeError(err); }
  }

  private exportFile(): void {
    if (systemPlaces()) { void this.exportOnDevice(); return; }
    const where = inDesktop() ? this.name : `~/${this.name}`;
    this.names.open('Save as File', 'Path of the .py file', where, 'An absolute path, or one starting with ~ for your home folder. A file of that name is replaced.', true, async (path) => {
      try {
        const r = await api.run('script.save', { path, source: this.text.value }) as { result: { path: string } };
        notice(`Saved ${r.result.path}.`, 'ok');
        return true;
      } catch (err) { noticeError(err); return false; }
    });
  }

  private remove(name: string): void {
    this.ask.open('Delete Script', `Delete the saved script ${name}? This cannot be undone.`, 'Delete', () => {
      void api.run('script.delete', { name }).then(() => {
        if (this.kind === 'saved' && this.name === name) { this.kind = 'new'; this.paintName(); }
        return this.refresh();
      }).catch(noticeError);
    });
  }

  private click(e: Event): void {
    const t = e.target as HTMLElement;
    const act = t.closest<HTMLElement>('[data-sv]')?.dataset.sv;
    if (act === 'close') { this.close(); return; }
    if (act === 'run') { void this.run(); return; }
    if (act === 'cancel') { void this.cancel(); return; }
    if (act === 'clear') { this.clearOut(); return; }
    if (act === 'new') { this.guard(() => this.load('new', 'untitled.py', BLANK)); return; }
    if (act === 'open') { this.guard(() => this.openFile()); return; }
    if (act === 'save') { void this.save(); return; }
    if (act === 'export') { this.exportFile(); return; }
    const example = t.closest<HTMLElement>('[data-example]')?.dataset.example;
    if (example) {
      const x = EXAMPLES.find((ex: ScriptExample) => ex.name === example);
      if (x) this.guard(() => this.load('example', x.name, x.code));
      return;
    }
    const row = t.closest<HTMLElement>('.ui-scr-row[data-key]');
    const key = row?.dataset.key ?? '';
    if (key.startsWith('saved:')) {
      const name = key.slice(6);
      if (t.closest('[data-del]')) { this.remove(name); return; }
      this.guard(() => void this.openSaved(name));
    } else if (key.startsWith('review:')) {
      const id = key.slice(7);
      if (t.closest('[data-del]')) {
        this.reviews = this.reviews.filter((r) => r.key !== id);
        if (this.kind === 'review' && this.reviewKey === id) this.load('new', 'untitled.py', BLANK);
        this.paintReviews();
        return;
      }
      const r = this.reviews.find((x) => x.key === id);
      if (r) this.guard(() => this.load('review', r.name, r.code, r.key));
    }
  }

  private review(m: Record<string, unknown>): void {
    const code = typeof m.code === 'string' ? m.code : '';
    const fingerprint = typeof m.fingerprint === 'string' ? m.fingerprint : '';
    const r: Review = { key: `${fingerprint}-${Date.now().toString(36)}`, name: typeof m.name === 'string' ? m.name : 'script.py', code, client: typeof m.client === 'string' ? m.client : 'An agent', fingerprint, args: typeof m.args === 'string' ? m.args : '' };
    this.reviews = [...this.reviews.filter((x) => x.fingerprint !== fingerprint), r].slice(-12);
    this.paintReviews();
    const box = q(this.root, '.ui-scr-review-box');
    box.scrollTop = box.scrollHeight;
    if (!this.dirty) {
      this.load('review', r.name, r.code, r.key);
      if (!this.isOpen) this.open();
    } else notice(`${r.client} asks to run ${r.name}. Read it under Sent by agents in Scripting before you allow it.`, 'info');
  }

  private clearOut(): void {
    this.out.textContent = '';
    this.outSize = 0;
    setText(q(this.root, '[data-sv="note"]'), '');
  }

  private writeOut(text: string, cls = ''): void {
    if (!text) return;
    const node = cls ? el(`<span class="${cls}"></span>`) : document.createTextNode(text);
    if (cls) node.textContent = text;
    this.out.appendChild(node);
    this.outSize += text.length;
    while (this.outSize > OUT_MAX && this.out.firstChild) {
      this.outSize -= this.out.firstChild.textContent?.length ?? 0;
      this.out.firstChild.remove();
    }
    this.out.scrollTop = this.out.scrollHeight;
  }

  private setRunning(id: string, name: string, source: string): void {
    this.runId = id;
    setDisabled(q<HTMLButtonElement>(this.root, '[data-sv="run"]'), true);
    setDisabled(q<HTMLButtonElement>(this.root, '[data-sv="cancel"]'), false);
    setText(q(this.root, '[data-sv="status"]'), `Running ${name}${source && source !== 'window' ? `, from ${source}` : ''}`);
    setClass(q(this.root, '[data-sv="status"]'), 'is-error', false);
    setClass(this.root, 'is-running', true);
    this.bar.style.transform = 'scaleX(0)';
    window.clearInterval(this.poll);
    this.poll = window.setInterval(() => void this.check(), POLL_MS);
  }

  private async run(): Promise<void> {
    if (this.runId) return;
    this.errorLine = -1;
    this.paint();
    this.clearOut();
    try {
      this.mine = true;
      const r = await api.run('script.run', { code: this.text.value, name: this.name, args: this.args.value, wait: false }) as { result: { id: string; name: string } };
      if (this.runId !== r.result.id && !this.finished.has(r.result.id)) this.setRunning(r.result.id, r.result.name, 'window');
    } catch (err) { this.mine = false; noticeError(err); }
  }

  private async cancel(): Promise<void> {
    if (!this.runId) return;
    setText(q(this.root, '[data-sv="status"]'), 'Cancelling...');
    try { await api.run('script.cancel', { id: this.runId }); } catch (err) { noticeError(err); }
  }

  private async follow(): Promise<void> {
    try {
      const r = await api.run('script.status', {}) as { result: Status };
      const s = r.result;
      if (s.state === 'running' && s.id && this.runId !== s.id) {
        this.clearOut();
        this.setRunning(s.id, s.name, s.source);
        this.writeOut(s.output);
      }
    } catch { return; }
  }

  private async check(): Promise<void> {
    if (!this.runId) { window.clearInterval(this.poll); return; }
    try {
      const r = await api.run('script.status', { id: this.runId }) as { result: Status };
      const s = r.result;
      if (s.state !== 'running' && !this.finished.has(s.id)) {
        if (!this.outSize) this.writeOut(s.output);
        this.finish({ id: s.id, state: s.state, error: s.error, traceback: s.traceback, changed: s.changedGlyphs.length, seconds: s.seconds });
      }
    } catch { return; }
  }

  private event(m: Record<string, unknown>): void {
    const id = typeof m.id === 'string' ? m.id : '';
    if (!id || this.finished.has(id)) return;
    if (m.started && id !== this.runId) {
      if (!this.mine) this.clearOut();
      this.setRunning(id, typeof m.name === 'string' ? m.name : 'script', typeof m.source === 'string' ? m.source : '');
      return;
    }
    if (id !== this.runId) return;
    if (typeof m.out === 'string') this.writeOut(m.out);
    const p = m.progress as { fraction?: number; text?: string } | null;
    if (p && typeof p.fraction === 'number') {
      this.bar.style.transform = `scaleX(${Math.max(0, Math.min(1, p.fraction))})`;
      setText(q(this.root, '[data-sv="status"]'), `Running ${typeof m.name === 'string' ? m.name : ''}: ${Math.round(p.fraction * 100)}%${p.text ? ` ${p.text}` : ''}`);
    }
    if (m.done) this.finish(m);
  }

  private finish(m: Record<string, unknown>): void {
    const id = String(m.id ?? '');
    this.finished.add(id);
    window.clearInterval(this.poll);
    this.runId = '';
    this.mine = false;
    setDisabled(q<HTMLButtonElement>(this.root, '[data-sv="run"]'), false);
    setDisabled(q<HTMLButtonElement>(this.root, '[data-sv="cancel"]'), true);
    setClass(this.root, 'is-running', false);
    const state = String(m.state ?? '');
    const status = q(this.root, '[data-sv="status"]');
    const changed = Number(m.changed ?? 0);
    const seconds = Number(m.seconds ?? 0).toFixed(2);
    setClass(status, 'is-error', state === 'error');
    this.bar.style.transform = state === 'done' ? 'scaleX(1)' : 'scaleX(0)';
    const gap = this.outSize && !this.out.textContent?.endsWith('\n') ? '\n' : '';
    if (state === 'done') {
      setText(status, `Done in ${seconds} s${changed ? `, ${changed} glyph${changed === 1 ? '' : 's'} changed: one undo step` : ''}`);
      setText(q(this.root, '[data-sv="note"]'), changed ? `${MOD}+Z takes the whole run back` : '');
    } else if (state === 'cancelled') {
      setText(status, 'Cancelled: nothing was changed');
      this.writeOut(`${gap}Cancelled. Nothing from the script was applied.\n`, 'ui-scr-err');
    } else {
      const trace = String(m.traceback ?? '');
      const error = String(m.error ?? 'The script failed.');
      setText(status, error);
      setTitle(status, error);
      this.writeOut(trace ? `${gap}${trace}Nothing from the script was applied.\n` : `${gap}${error}\n`, 'ui-scr-err');
      const at = [...trace.matchAll(/File "([^"]+)", line (\d+)/g)].pop();
      this.errorLine = at && at[1] === (this.name.endsWith('.py') ? this.name : `${this.name}.py`) ? Number(at[2]) - 1 : -1;
      this.paint();
    }
  }
}

let view: ScriptingView | null = null;
onShellMounted(({ hosts }) => {
  view = new ScriptingView(hosts.main);
  commands.add({
    id: 'scripting.view', title: 'Scripting', summary: 'Write and run Python scripts on the open project with FormMark\'s scripting API, with their output, errors, progress and Cancel; keep scripts, open and save .py files. A run is one undo step.', icon: 'script', group: 'View', keys: 'Mod+Alt+R',
    run: () => { if (view?.isOpen) view.close(); else view?.open(); },
  });
});
