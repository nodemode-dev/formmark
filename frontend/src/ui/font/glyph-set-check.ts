import { api } from '../../io/api';
import { commands } from '../commands';
import { Dialog } from '../dialogs';
import { el, patchList, q, setAttr, setDisabled, setText } from '../dom';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';
import { fillMasters, jumpTo } from './analysis-common';

type Source = 'set' | 'list' | 'text';
interface SetInfo { id: string; name: string; kind: 'block' | 'language'; count: number }
interface Item { name: string; unicode: string; character: string }
interface Result { total: number; present: number; missing: Item[]; extra: Array<{ glyph: string; unicode: string }>; extraCount: number }

const BODY = `<div class="ui-gset">
<div class="ui-seg" role="group" aria-label="Check against"><button class="ui-btn" type="button" data-src="set" aria-pressed="true">Built-in list</button><button class="ui-btn" type="button" data-src="list" aria-pressed="false">Your list</button><button class="ui-btn" type="button" data-src="text" aria-pressed="false">Sample text</button></div>
<div class="ui-gset-input">
<label class="ui-field ui-gset-pick">List<select class="ui-input" name="gset"><option value="">Loading the lists...</option></select><span class="ui-field-note">Unicode blocks, and the letters each language needs in both cases.</span></label>
<label class="ui-field ui-gset-own" hidden>Glyph names, characters or U+ values<textarea class="ui-input" name="glist" rows="5" spellcheck="false" placeholder="A B C eacute U+00E9 ß"></textarea><span class="ui-field-note ui-gset-hint">Separated by spaces, commas or new lines.</span></label>
</div>
<div class="ui-form-row ui-form-tight"><button class="ui-btn" type="button" data-file>Load Text File...</button><input type="file" accept=".txt,.csv,.lst,.enc,.nam,text/plain" hidden><label class="ui-field ui-gset-master">Master<select class="ui-input" name="gmaster"></select></label></div>
<p class="ui-note ui-gset-summary" aria-live="polite">Pick a list and check which of its characters the font is missing.</p>
<div class="ui-gset-cols">
<section class="ui-gset-col" aria-label="Missing"><h3 class="ui-gset-head">Missing <span data-n="missing">0</span></h3><ol class="ui-gset-list" data-list="missing"></ol></section>
<section class="ui-gset-col" aria-label="Not in the list"><h3 class="ui-gset-head">Not in the list <span data-n="extra">0</span></h3><ol class="ui-gset-list" data-list="extra"></ol></section>
</div>
</div>`;

class GlyphSetDialog extends Dialog {
  private source: Source = 'set';
  private readonly pick: HTMLSelectElement;
  private readonly own: HTMLTextAreaElement;
  private readonly master: HTMLSelectElement;
  private readonly summary: HTMLElement;
  private readonly add: HTMLButtonElement;
  private readonly go: HTMLButtonElement;
  private result: Result | null = null;
  private loaded = false;

  constructor() {
    super('Check Glyph Set', 'gset');
    this.body.append(el(BODY));
    this.pick = q<HTMLSelectElement>(this.body, '[name="gset"]');
    this.own = q<HTMLTextAreaElement>(this.body, '[name="glist"]');
    this.master = q<HTMLSelectElement>(this.body, '[name="gmaster"]');
    this.summary = q(this.body, '.ui-gset-summary');
    this.add = el<HTMLButtonElement>('<button class="ui-btn" type="button" disabled title="Add an empty glyph for each missing character, built from components where the parts exist">Add Missing Glyphs</button>');
    this.go = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Check</button>');
    this.foot.append(this.add, this.go);
    this.go.addEventListener('click', () => void this.check());
    this.add.addEventListener('click', () => void this.addMissing());
    q(this.body, '.ui-seg').addEventListener('click', (e) => { const b = (e.target as HTMLElement).closest<HTMLElement>('[data-src]'); if (b) this.setSource(b.dataset.src as Source); });
    const file = q<HTMLInputElement>(this.body, 'input[type="file"]');
    q(this.body, '[data-file]').addEventListener('click', () => file.click());
    file.addEventListener('change', () => void this.readFile(file));
    this.body.addEventListener('click', (e) => {
      const row = (e.target as HTMLElement).closest<HTMLElement>('[data-glyph]');
      if (row?.dataset.glyph) { const m = this.master.value; this.close(); jumpTo(row.dataset.glyph, m); }
    });
    this.body.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.target as HTMLElement).dataset?.glyph) { e.preventDefault(); (e.target as HTMLElement).click(); } });
  }

  async show(): Promise<void> {
    fillMasters(this.master);
    this.open(this.go);
    if (this.loaded) return;
    try {
      const r = await api.run('font.glyph_sets', {}) as { result: { sets: SetInfo[] } };
      const group = (label: string, kind: SetInfo['kind']): HTMLOptGroupElement => {
        const g = document.createElement('optgroup');
        g.label = label;
        for (const s of r.result.sets.filter((x) => x.kind === kind)) { const o = document.createElement('option'); o.value = s.id; o.textContent = `${s.name} (${s.count})`; g.append(o); }
        return g;
      };
      this.pick.replaceChildren(group('Languages', 'language'), group('Unicode blocks', 'block'));
      this.pick.value = 'lang:en';
      this.loaded = true;
    } catch (err) { noticeError(err); }
  }

  private setSource(src: Source): void {
    this.source = src;
    this.body.querySelectorAll<HTMLElement>('[data-src]').forEach((b) => setAttr(b, 'aria-pressed', String(b.dataset.src === src)));
    const pick = q(this.body, '.ui-gset-pick'), own = q(this.body, '.ui-gset-own');
    if (pick.hidden !== (src !== 'set')) pick.hidden = src !== 'set';
    if (own.hidden !== (src === 'set')) own.hidden = src === 'set';
    setText(q(own, '.ui-gset-hint'), src === 'text' ? 'Every character of the text is checked; spaces are skipped.' : 'Separated by spaces, commas or new lines.');
    this.own.placeholder = src === 'text' ? 'The quick brown fox jumps over the lazy dog' : 'A B C eacute U+00E9 ß';
  }

  private async readFile(input: HTMLInputElement): Promise<void> {
    const f = input.files?.[0];
    input.value = '';
    if (!f) return;
    if (f.size > 200000) { setText(this.summary, 'That file is larger than 200 KB; paste the part you need.'); return; }
    this.own.value = await f.text();
    if (this.source === 'set') this.setSource('list');
    setText(this.summary, `Loaded ${f.name}.`);
  }

  private async check(): Promise<void> {
    const params: Record<string, string> = { master: this.master.value };
    if (this.source === 'set') params.set = this.pick.value;
    else { params.list = this.own.value; params.mode = this.source === 'text' ? 'text' : 'auto'; }
    if (!params.set && !params.list?.trim()) { setText(this.summary, this.source === 'set' ? 'Pick a list first.' : 'Write or load a list first.'); return; }
    setDisabled(this.go, true);
    try {
      const r = await api.run('font.check_glyph_set', params) as { result: Result };
      this.result = r.result;
      this.paint();
    } catch (err) {
      setText(this.summary, err instanceof Error ? err.message : String(err));
    } finally { setDisabled(this.go, false); }
  }

  private paint(): void {
    const r = this.result;
    if (!r) return;
    const label = this.source === 'set' ? this.pick.selectedOptions[0]?.textContent ?? 'the list' : 'your list';
    setText(this.summary, r.missing.length ? `The font has ${r.present} of the ${r.total} characters and names in ${label}; ${r.missing.length} are missing.` : `The font has all ${r.total} characters and names in ${label}.`);
    setText(q(this.body, '[data-n="missing"]'), String(r.missing.length));
    setText(q(this.body, '[data-n="extra"]'), String(r.extraCount));
    patchList(q(this.body, '[data-list="missing"]'), r.missing.slice(0, 3000), {
      key: (x) => x.unicode || x.name,
      create: () => el('<li class="ui-gset-row"><span class="ui-gset-char"></span><span class="ui-gset-name"></span><span class="ui-gset-code"></span></li>'),
      update: (node, x) => { setText(q(node, '.ui-gset-char'), x.character); setText(q(node, '.ui-gset-name'), x.name); setText(q(node, '.ui-gset-code'), x.unicode ? `U+${x.unicode}` : ''); },
    });
    patchList(q(this.body, '[data-list="extra"]'), r.extra.slice(0, 3000), {
      key: (x) => x.glyph,
      create: () => el('<li class="ui-gset-row is-link" role="button" tabindex="0" title="Open this glyph"><span class="ui-gset-char"></span><span class="ui-gset-name"></span><span class="ui-gset-code"></span></li>'),
      update: (node, x) => { node.dataset.glyph = x.glyph; setText(q(node, '.ui-gset-name'), x.glyph); setText(q(node, '.ui-gset-code'), x.unicode ? `U+${x.unicode.split(' ')[0]}` : ''); },
    });
    setDisabled(this.add, !r.missing.some((x) => x.unicode || /^[A-Za-z0-9_.\-]+$/.test(x.name)));
  }

  private async addMissing(): Promise<void> {
    const names = (this.result?.missing ?? []).map((x) => x.name).filter((n) => /^[A-Za-z0-9_.\-]{1,63}$/.test(n));
    if (!names.length) return;
    setDisabled(this.add, true);
    try {
      const r = await api.run('font.add_glyphs', { names: names.join(' ') }) as { result: { added: number; built: string[] } };
      setText(this.summary, `Added ${r.result.added} glyphs${r.result.built.length ? `, ${r.result.built.length} built from components` : ''}.`);
      await this.check();
    } catch (err) { noticeError(err); setDisabled(this.add, false); }
  }
}

let dialog: GlyphSetDialog | null = null;
commands.add({
  id: 'font.glyph_set_dialog', title: 'Check Glyph Set...', summary: 'Check the font\'s glyphs against a list: a Unicode block, the letters a language needs, a pasted list of names and characters, a text file or a sample text. Shows what is missing and what the list does not name.', icon: 'glyph', group: 'Font',
  enabled: () => projectStore.doc.open, run: () => { dialog ??= new GlyphSetDialog(); void dialog.show(); },
});
