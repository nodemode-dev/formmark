import { api } from '../io/api';
import { glyphEditor } from './canvas';
import { commands } from './commands';
import { Dialog } from './dialogs';
import { el, patchList, q, setAttr, setHidden, setText } from './dom';
import { icon } from './icons';
import { notice, noticeError } from './notice';
import { projectStore } from './project-store';

interface Saved { name: string; glyph?: string; count: number; kind: 'glyphs' | 'nodes'; missing: number | boolean }
type Mode = 'glyphs' | 'nodes';

const BODY = `<div class="ui-sel">
<div class="ui-seg" data-group="selmode"><button class="ui-btn" type="button" data-selmode="glyphs" aria-pressed="true">Glyphs</button><button class="ui-btn" type="button" data-selmode="nodes" aria-pressed="false">Nodes in this glyph</button></div>
<div class="ui-sel-save"><input class="ui-input" name="selname" maxlength="60" autocomplete="off" spellcheck="false" placeholder="Name, like Round capitals" aria-label="Selection name">
<button class="ui-btn ui-btn-primary" type="button" data-sel="save">Save Current</button></div>
<label class="ui-field" data-selglyphs>Glyphs<textarea class="ui-input" name="selglyphs" rows="2" spellcheck="false" placeholder="The glyphs selected in the grid, or type names"></textarea></label>
<p class="ui-note" data-selnote aria-live="polite"></p>
<div class="ui-sel-list" role="list" aria-label="Saved selections"><p class="ui-note ui-sel-empty">Nothing saved yet.</p></div></div>`;

const ROW = `<div class="ui-sel-row" role="listitem"><span class="ui-sel-name"></span><span class="ui-sel-count"></span>
<button class="ui-btn" type="button" data-selact="recall">Recall</button>
<button class="ui-icon-btn" type="button" data-selact="delete" title="Delete this saved selection" aria-label="Delete this saved selection">${icon('delete')}</button></div>`;

function gridSelection(): string[] {
  return Array.from(document.querySelectorAll<HTMLElement>('.ui-grid .ui-cell.is-selected')).map((c) => c.dataset.key ?? '').filter(Boolean);
}

function openGlyph(): string {
  const ed = glyphEditor();
  return ed?.isOpen && ed.glyph ? ed.glyph.name : '';
}

class SelectionsDialog extends Dialog {
  private mode: Mode = 'glyphs';
  private items: Saved[] = [];
  private readonly list: HTMLElement;
  private readonly note: HTMLElement;

  constructor() {
    super('Saved Selections', 'small');
    this.body.append(el(BODY));
    this.list = q(this.body, '.ui-sel-list');
    this.note = q(this.body, '[data-selnote]');
    const close = el<HTMLButtonElement>('<button class="ui-btn" type="button">Close</button>');
    this.foot.append(close);
    close.addEventListener('click', () => this.close());
    this.body.addEventListener('click', (e) => void this.click(e));
    q(this.body, '[name="selname"]').addEventListener('keydown', (e) => { if ((e as KeyboardEvent).key === 'Enter') { e.preventDefault(); void this.save(); } });
  }

  show(): void {
    const glyph = openGlyph();
    this.setMode(glyph ? 'nodes' : 'glyphs');
    this.prefill();
    setText(this.note, '');
    this.open(q(this.body, '[name="selname"]'));
    void this.load();
  }

  private setMode(m: Mode): void {
    const glyph = openGlyph();
    this.mode = m === 'nodes' && !glyph ? 'glyphs' : m;
    for (const b of this.body.querySelectorAll<HTMLButtonElement>('[data-selmode]')) {
      setAttr(b, 'aria-pressed', String(b.dataset.selmode === this.mode));
      if (b.dataset.selmode === 'nodes') { b.disabled = !glyph; setText(b, glyph ? `Nodes in ${glyph}` : 'Nodes in this glyph'); }
    }
    setHidden(q(this.body, '[data-selglyphs]'), this.mode !== 'glyphs');
  }

  private prefill(): void {
    const area = q<HTMLTextAreaElement>(this.body, '[name="selglyphs"]');
    const picked = gridSelection();
    if (picked.length) area.value = picked.join(' ');
  }

  private async load(): Promise<void> {
    try {
      const r = await api.run('selection.list', {}) as { result: { selections: Saved[] } };
      this.items = r.result.selections;
      this.paint();
    } catch (err) { noticeError(err); }
  }

  private key(s: Saved): string { return `${s.glyph ?? ''}\u0000${s.name}`; }

  private paint(): void {
    const glyph = openGlyph();
    const shown = this.items.filter((s) => (this.mode === 'glyphs' ? s.kind === 'glyphs' : s.kind === 'nodes' && s.glyph === glyph));
    patchList(this.list, shown, {
      key: (s) => this.key(s),
      create: () => el(ROW),
      update: (node, s) => {
        setText(q(node, '.ui-sel-name'), s.name);
        const gone = typeof s.missing === 'number' && s.missing ? `, ${s.missing} gone` : '';
        setText(q(node, '.ui-sel-count'), `${s.count} ${s.kind === 'glyphs' ? (s.count === 1 ? 'glyph' : 'glyphs') : (s.count === 1 ? 'node' : 'nodes')}${gone}`);
      },
    });
    setHidden(q(this.body, '.ui-sel-empty'), shown.length > 0);
  }

  private async save(): Promise<void> {
    const name = q<HTMLInputElement>(this.body, '[name="selname"]').value.trim();
    if (!name) { setText(this.note, 'Give the selection a name.'); return; }
    const params: Record<string, unknown> = { name };
    if (this.mode === 'nodes') {
      const ed = glyphEditor();
      if (!ed?.glyph || !ed.sel.size) { setText(this.note, 'Select nodes in the glyph first.'); return; }
      params.glyph = ed.glyph.name;
      params.nodes = [...ed.sel].join(' ');
    } else {
      const names = q<HTMLTextAreaElement>(this.body, '[name="selglyphs"]').value.trim();
      if (!names) { setText(this.note, 'Select glyphs in the grid (Shift or Ctrl click adds), or type their names.'); return; }
      params.glyphs = names;
    }
    try {
      const r = await api.run('selection.save', params) as { result: { name: string; count: number; replaced: boolean } };
      setText(this.note, `${r.result.replaced ? 'Replaced' : 'Saved'} ${r.result.name}: ${r.result.count} ${this.mode === 'nodes' ? 'nodes' : 'glyphs'}.`);
      await this.load();
    } catch (err) { noticeError(err); }
  }

  private async click(e: Event): Promise<void> {
    const t = e.target as HTMLElement;
    const mode = t.closest<HTMLElement>('[data-selmode]')?.dataset.selmode as Mode | undefined;
    if (mode) { this.setMode(mode); this.paint(); return; }
    if (t.closest('[data-sel="save"]')) { void this.save(); return; }
    const act = t.closest<HTMLElement>('[data-selact]')?.dataset.selact;
    const key = t.closest<HTMLElement>('.ui-sel-row')?.dataset.key;
    const s = this.items.find((x) => this.key(x) === key);
    if (!act || !s) return;
    const params = s.glyph ? { name: s.name, glyph: s.glyph } : { name: s.name };
    try {
      if (act === 'delete') { await api.run('selection.delete', params); await this.load(); return; }
      if (s.kind === 'nodes') {
        const r = await api.run('selection.get', params) as { result: { nodes: string[]; gone: number } };
        const ed = glyphEditor();
        if (!ed?.glyph || ed.glyph.name !== s.glyph) return;
        ed.sel = new Set(r.result.nodes);
        ed.invalidate('overlay');
        if (r.result.gone) notice(`${r.result.gone} of the saved nodes are no longer in ${s.glyph}.`);
      } else {
        const r = await api.run('selection.get', params) as { result: { glyphs: string[]; gone: string[] } };
        document.dispatchEvent(new CustomEvent('formmark:select-glyphs', { detail: r.result.glyphs }));
        q<HTMLTextAreaElement>(this.body, '[name="selglyphs"]').value = r.result.glyphs.join(' ');
        if (r.result.gone.length) notice(`${r.result.gone.length} of the saved glyphs are no longer in the font.`);
      }
      this.close();
    } catch (err) { noticeError(err); }
  }
}

let dialog: SelectionsDialog | null = null;
commands.add({
  id: 'edit.saved_selections', title: 'Saved Selections...', summary: 'Name and keep the glyphs selected in the grid, or the nodes selected in a glyph, and recall them later from a list; they are kept in the project.',
  icon: 'search', group: 'Edit', keys: 'Mod+Alt+S',
  enabled: () => projectStore.doc.open, run: () => { dialog ??= new SelectionsDialog(); dialog.show(); },
});
