import { api } from '../io/api';
import { outbox } from '../io/device';
import { canAsk, host } from '../io/host';
import { live } from '../io/live';
import { saveToDevice, systemPlaces } from './android';
import { glyphEditor } from './canvas';
import { commands } from './commands';
import { Dialog } from './dialogs';
import { el, escapeHtml, patchList, q, setAttr, setDisabled, setHidden, setText } from './dom';
import { icon } from './icons';
import { notice, noticeError } from './notice';
import { projectStore } from './project-store';

interface StepParam { name: string; type: string; summary: string; required: boolean; maxLength?: number }
interface StepCommand { name: string; title: string; summary: string; slot: 'glyph' | 'glyphs' | 'font'; masters: boolean; params: StepParam[] }
interface Step { command: string; params: Record<string, unknown>; off?: boolean }
interface ActionSet { name: string; note: string; steps: Step[] }
interface EditStep extends Step { uid: string }
interface Outcome { set: string; targets: number; changed: number; masters: string[]; other: string[]; steps: Array<{ step: number; title: string; runs: number; failed: number }>; errors: Array<{ step: number; glyph: string; master: string; error: string }> }

const SLOT_WORDS: Record<string, string> = { glyph: 'each glyph', glyphs: 'the glyphs together', font: 'once' };
const FAVOURITES = ['path.remove_overlap', 'path.correct_direction', 'path.add_extremes', 'path.round', 'glyph.set_metrics', 'glyph.transform', 'path.slant',
  'font.apply_metrics_keys', 'glyph.decompose', 'font.set_hinting', 'glyph.rename_pattern'];
const OTHER_WORDS: Record<string, string> = { hinting: 'the autohint setting', kerning: 'kerning', info: 'font info', selections: 'saved selections', glyphOrder: 'the glyph order', groups: 'groups', fea: 'feature settings', icons: 'icon settings', features: 'feature code' };
const PREVIEW_WAIT_MS = 500;

const BODY = `<div class="ui-act">
<div class="ui-act-side">
<div class="ui-act-head">Saved action sets</div>
<div class="ui-act-sets" role="listbox" aria-label="Saved action sets"><p class="ui-note ui-act-empty" data-empty="sets">No action sets yet. Build one on the right, or record one.</p></div>
<div class="ui-act-tools"><button class="ui-btn" type="button" data-act="new">New</button><button class="ui-btn" type="button" data-act="import">Import...</button><button class="ui-btn" type="button" data-act="export">Export...</button></div>
<div class="ui-act-file" hidden><input class="ui-input" name="afile" spellcheck="false" autocomplete="off" aria-label="JSON file path"><button class="ui-btn" type="button" data-act="file-go">Go</button></div>
</div>
<div class="ui-act-main">
<div class="ui-act-namerow"><input class="ui-input" name="aname" maxlength="60" autocomplete="off" spellcheck="false" placeholder="Name, like Clean outlines" aria-label="Action set name">
<button class="ui-btn" type="button" data-act="save">Save Set</button>
<button class="ui-icon-btn" type="button" data-act="delete" title="Delete this action set" aria-label="Delete this action set">${icon('delete')}</button></div>
<div class="ui-act-steps" role="list" aria-label="Steps"><p class="ui-note ui-act-empty" data-empty="steps">Add a step below, or press Record and run commands in the window.</p></div>
<div class="ui-act-add"><select class="ui-input" name="astep" aria-label="Step to add"></select><button class="ui-btn" type="button" data-act="add">${icon('add')}<span>Add Step</span></button>
<button class="ui-btn" type="button" data-act="record">${icon('record')}<span>Record</span></button></div>
<div class="ui-act-scope">
<label class="ui-field">Apply to<select class="ui-input" name="atarget"><option value="selected">Selected glyphs</option><option value="current">Current glyph</option><option value="all">All glyphs</option><option value="selection">Saved selection</option></select></label>
<label class="ui-field">Saved selection<select class="ui-input" name="aselection"></select></label>
<label class="ui-field">Masters<select class="ui-input" name="amasters"><option value="current">Current master</option><option value="all">All masters</option></select></label>
</div>
<p class="ui-note ui-act-preview" aria-live="polite"></p>
</div></div>`;

const STEP = `<div class="ui-act-step" role="listitem">
<input type="checkbox" data-on title="Run this step" aria-label="Run this step">
<span class="ui-act-num"></span>
<span class="ui-act-title"></span>
<span class="ui-act-slot"></span>
<span class="ui-act-moves"><button class="ui-icon-btn" type="button" data-move="-1" title="Move up" aria-label="Move up">${icon('arrowUp')}</button><button class="ui-icon-btn" type="button" data-move="1" title="Move down" aria-label="Move down">${icon('arrowDown')}</button><button class="ui-icon-btn" type="button" data-remove title="Remove this step" aria-label="Remove this step">${icon('delete')}</button></span>
<div class="ui-act-params"></div></div>`;

let uidCounter = 0;
const uid = (): string => `s${++uidCounter}`;
const NUMERIC = new Set(['number', 'integer']);

function gridSelection(): string[] {
  return Array.from(document.querySelectorAll<HTMLElement>('.ui-grid .ui-cell.is-selected')).map((c) => c.dataset.key ?? '').filter(Boolean);
}

function openGlyph(): string {
  const ed = glyphEditor();
  return ed?.isOpen && ed.glyph ? ed.glyph.name : '';
}

function currentMaster(): string {
  return projectStore.master || projectStore.doc.masters?.[0]?.name || '';
}

class ActionsDialog extends Dialog {
  private sets: ActionSet[] = [];
  private catalogue: StepCommand[] = [];
  private steps: EditStep[] = [];
  private chosen = '';
  private fileMode: 'import' | 'export' | '' = '';
  private timer = 0;
  private asked = 0;
  private readonly setList: HTMLElement;
  private readonly stepList: HTMLElement;
  private readonly preview: HTMLElement;
  private readonly runBtn: HTMLButtonElement;
  private readonly previewBtn: HTMLButtonElement;

  constructor() {
    super('Actions', 'actions');
    this.body.append(el(BODY));
    this.setList = q(this.body, '.ui-act-sets');
    this.stepList = q(this.body, '.ui-act-steps');
    this.preview = q(this.body, '.ui-act-preview');
    const close = el<HTMLButtonElement>('<button class="ui-btn" type="button">Close</button>');
    this.previewBtn = el<HTMLButtonElement>('<button class="ui-btn" type="button">Preview</button>');
    this.runBtn = el<HTMLButtonElement>(`<button class="ui-btn ui-btn-primary" type="button">${icon('play')}<span>Run</span></button>`);
    this.foot.append(close, this.previewBtn, this.runBtn);
    close.addEventListener('click', () => this.close());
    this.previewBtn.addEventListener('click', () => void this.check(true));
    this.runBtn.addEventListener('click', () => void this.run());
    this.body.addEventListener('click', (e) => void this.click(e));
    this.body.addEventListener('change', (e) => this.edit(e));
    this.body.addEventListener('input', (e) => { if ((e.target as HTMLElement).closest('.ui-act-params')) this.edit(e); });
    this.body.addEventListener('keydown', (e) => {
      const t = e.target as HTMLElement;
      if ((e as KeyboardEvent).key !== 'Enter') return;
      if (t.matches('[name="afile"]')) { e.preventDefault(); void this.file(); }
      const row = t.closest<HTMLElement>('.ui-act-set');
      if (row) { e.preventDefault(); this.pick(row.dataset.key ?? ''); }
    });
  }

  async show(extra: Step[] = []): Promise<void> {
    this.open(q(this.body, '[name="aname"]'));
    this.paintScope();
    await Promise.all([this.loadSets(), this.loadCatalogue(), this.loadSelections()]);
    if (extra.length) {
      if (!this.steps.length && !this.chosen) q<HTMLInputElement>(this.body, '[name="aname"]').value = 'Recorded action';
      this.steps.push(...extra.map((s) => ({ ...s, params: { ...s.params }, uid: uid() })));
      this.paintSteps();
      notice(`${extra.length} recorded step${extra.length === 1 ? '' : 's'} added; save the set to keep them.`, 'ok');
    }
    this.soon();
  }

  private async loadSets(): Promise<void> {
    try {
      const r = await api.run('actions.list', {}) as { result: { sets: ActionSet[] } };
      this.sets = r.result.sets;
      this.paintSets();
    } catch (err) { noticeError(err); }
  }

  private async loadCatalogue(): Promise<void> {
    if (this.catalogue.length) return;
    try {
      const r = await api.run('actions.commands', {}) as { result: { commands: StepCommand[] } };
      this.catalogue = r.result.commands;
      const sel = q<HTMLSelectElement>(this.body, '[name="astep"]');
      const fav = FAVOURITES.map((n) => this.catalogue.find((c) => c.name === n)).filter((c): c is StepCommand => !!c);
      const rest = this.catalogue.filter((c) => !FAVOURITES.includes(c.name)).sort((a, b) => a.title.localeCompare(b.title));
      const opt = (c: StepCommand): string => `<option value="${escapeHtml(c.name)}" title="${escapeHtml(c.summary)}">${escapeHtml(c.title)}</option>`;
      sel.innerHTML = `<optgroup label="Common steps">${fav.map(opt).join('')}</optgroup><optgroup label="Every other step">${rest.map(opt).join('')}</optgroup>`;
      this.paintSteps();
    } catch (err) { noticeError(err); }
  }

  private async loadSelections(): Promise<void> {
    const sel = q<HTMLSelectElement>(this.body, '[name="aselection"]');
    if (!projectStore.doc.open) { patchList(sel, [], { key: (n: string) => n, create: () => el('<option></option>'), update: () => undefined }); return; }
    try {
      const r = await api.run('selection.list', {}) as { result: { selections: Array<{ name: string; kind: string; count: number }> } };
      const items = r.result.selections.filter((s) => s.kind === 'glyphs');
      patchList(sel, items, {
        key: (s) => s.name,
        create: (s) => el(`<option value="${escapeHtml(s.name)}"></option>`),
        update: (n, s) => setText(n, `${s.name} (${s.count})`),
      });
      this.paintScope();
    } catch { this.paintScope(); }
  }

  private command(name: string): StepCommand | undefined { return this.catalogue.find((c) => c.name === name); }

  private paintSets(): void {
    patchList(this.setList, this.sets, {
      key: (s) => s.name,
      create: () => el('<div class="ui-act-set" role="option" tabindex="0"><span class="ui-act-set-name"></span><span class="ui-act-set-count"></span></div>'),
      update: (n, s) => {
        setText(q(n, '.ui-act-set-name'), s.name);
        setText(q(n, '.ui-act-set-count'), `${s.steps.length} step${s.steps.length === 1 ? '' : 's'}`);
        setAttr(n, 'aria-selected', String(s.name === this.chosen));
        n.title = s.note || s.steps.map((x) => this.command(x.command)?.title ?? x.command).join(', ');
      },
    });
    setHidden(q(this.body, '[data-empty="sets"]'), this.sets.length > 0);
  }

  private paintScope(): void {
    const target = q<HTMLSelectElement>(this.body, '[name="atarget"]');
    const sel = q<HTMLSelectElement>(this.body, '[name="aselection"]');
    const picked = gridSelection();
    const glyph = openGlyph();
    const words: Record<string, string> = {
      selected: picked.length ? `Selected glyphs (${picked.length})` : 'Selected glyphs (none selected)',
      current: glyph ? `Current glyph (${glyph})` : 'Current glyph (none open)',
      all: `All glyphs (${projectStore.doc.glyphCount ?? 0})`,
      selection: sel.options.length ? 'Saved selection' : 'Saved selection (none saved)',
    };
    for (const o of Array.from(target.options)) setText(o, words[o.value] ?? o.value);
    if (target.dataset.touched !== '1') target.value = glyph && !picked.length ? 'current' : picked.length ? 'selected' : 'all';
    sel.disabled = target.value !== 'selection';
    const masters = q<HTMLSelectElement>(this.body, '[name="amasters"]');
    setText(masters.options[0], `Current master (${currentMaster()})`);
    masters.disabled = (projectStore.doc.masters?.length ?? 1) < 2;
  }

  private paintSteps(): void {
    patchList(this.stepList, this.steps, {
      key: (s) => s.uid,
      create: (s) => {
        const node = el(STEP);
        const cmd = this.command(s.command);
        const box = q(node, '.ui-act-params');
        for (const p of cmd?.params ?? []) box.append(this.field(p, s.params[p.name]));
        if (!cmd) box.append(el('<span class="ui-note">This command is not in this FormMark.</span>'));
        return node;
      },
      update: (n, s) => {
        const cmd = this.command(s.command);
        const at = this.steps.indexOf(s);
        setText(q(n, '.ui-act-num'), String(at + 1));
        setText(q(n, '.ui-act-title'), cmd?.title ?? s.command);
        setText(q(n, '.ui-act-slot'), cmd ? `${SLOT_WORDS[cmd.slot]}${cmd.masters ? ', per master' : ''}` : '');
        n.title = cmd?.summary ?? '';
        q<HTMLInputElement>(n, '[data-on]').checked = !s.off;
        n.classList.toggle('is-off', !!s.off);
        setDisabled(q<HTMLButtonElement>(n, '[data-move="-1"]'), at === 0);
        setDisabled(q<HTMLButtonElement>(n, '[data-move="1"]'), at === this.steps.length - 1);
      },
    });
    setHidden(q(this.body, '[data-empty="steps"]'), this.steps.length > 0);
  }

  private field(p: StepParam, value: unknown): HTMLElement {
    const label = el(`<label class="ui-act-param" title="${escapeHtml(p.summary)}"><span>${escapeHtml(p.name.replace(/_/g, ' '))}</span></label>`);
    if (p.type === 'boolean') {
      const s = el<HTMLSelectElement>(`<select class="ui-input" data-param="${escapeHtml(p.name)}" data-type="boolean"><option value="">default</option><option value="true">yes</option><option value="false">no</option></select>`);
      s.value = value === true ? 'true' : value === false ? 'false' : '';
      label.append(s);
    } else {
      const i = el<HTMLInputElement>(`<input class="ui-input" data-param="${escapeHtml(p.name)}" data-type="${escapeHtml(p.type)}" autocomplete="off" spellcheck="false">`);
      i.type = NUMERIC.has(p.type) ? 'number' : 'text';
      if (NUMERIC.has(p.type)) i.step = 'any';
      if (p.maxLength) i.maxLength = p.maxLength;
      i.placeholder = p.required ? 'needed' : 'default';
      i.required = p.required;
      i.value = value === undefined || value === null ? '' : String(value);
      label.append(i);
    }
    return label;
  }

  private edit(e: Event): void {
    const t = e.target as HTMLInputElement | HTMLSelectElement;
    if (t.matches('[name="atarget"]')) { t.dataset.touched = '1'; this.paintScope(); this.soon(); return; }
    if (t.matches('[name="aselection"], [name="amasters"]')) { this.soon(); return; }
    const row = t.closest<HTMLElement>('.ui-act-step');
    const step = this.steps.find((s) => s.uid === row?.dataset.key);
    if (!step) return;
    if (t.matches('[data-on]')) { step.off = !(t as HTMLInputElement).checked || undefined; this.paintSteps(); this.soon(); return; }
    const name = t.dataset.param;
    if (!name) return;
    const raw = t.value.trim();
    if (raw === '') delete step.params[name];
    else if (t.dataset.type === 'boolean') step.params[name] = raw === 'true';
    else if (NUMERIC.has(t.dataset.type ?? '')) { const v = Number(raw); if (Number.isFinite(v)) step.params[name] = t.dataset.type === 'integer' ? Math.round(v) : v; }
    else step.params[name] = t.value;
    this.soon();
  }

  private pick(name: string): void {
    const s = this.sets.find((x) => x.name === name);
    if (!s) return;
    this.chosen = s.name;
    q<HTMLInputElement>(this.body, '[name="aname"]').value = s.name;
    this.steps = s.steps.map((x) => ({ ...x, params: { ...x.params }, uid: uid() }));
    this.paintSteps();
    this.paintSets();
    this.soon();
  }

  private payload(): Step[] {
    return this.steps.map((s) => ({ command: s.command, params: s.params, ...(s.off ? { off: true } : {}) }));
  }

  private scope(): Record<string, unknown> {
    const target = q<HTMLSelectElement>(this.body, '[name="atarget"]').value;
    const out: Record<string, unknown> = { steps: JSON.stringify(this.payload()), target, masters: q<HTMLSelectElement>(this.body, '[name="amasters"]').value, master: currentMaster() };
    if (target === 'selected') out.glyphs = gridSelection().join(' ');
    if (target === 'current') out.glyphs = openGlyph();
    if (target === 'selection') out.selection = q<HTMLSelectElement>(this.body, '[name="aselection"]').value;
    return out;
  }

  private soon(): void {
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.check(false), PREVIEW_WAIT_MS);
  }

  private words(r: Outcome, done: boolean): string {
    const glyphs = `${r.changed} of ${r.targets} glyph${r.targets === 1 ? '' : 's'}`;
    const where = r.masters.length ? ` in ${r.masters.join(', ')}` : '';
    const other = r.other.length ? `; also ${r.other.map((o) => OTHER_WORDS[o] ?? o).join(', ')}` : '';
    const fails = r.errors.length ? ` ${r.errors.length} step${r.errors.length === 1 ? '' : 's'} could not apply, such as step ${r.errors[0].step} on ${r.errors[0].glyph || 'the font'}: ${r.errors[0].error}` : '';
    return `${done ? 'Changed' : 'Would change'} ${glyphs}${where}${other}.${fails}`;
  }

  private async check(loud: boolean): Promise<void> {
    window.clearTimeout(this.timer);
    if (!this.isOpen) return;
    if (!projectStore.doc.open) { setText(this.preview, 'Open a project to run actions on it.'); return; }
    if (!this.steps.length) { setText(this.preview, 'No steps yet.'); return; }
    const ask = ++this.asked;
    setText(this.preview, 'Checking what would change...');
    try {
      const r = await api.run('actions.preview', this.scope()) as { result: Outcome };
      if (ask === this.asked) setText(this.preview, this.words(r.result, false));
    } catch (err) {
      if (ask !== this.asked) return;
      setText(this.preview, err instanceof Error ? err.message : 'The preview failed.');
      if (loud) noticeError(err);
    }
  }

  private async run(): Promise<void> {
    if (!this.steps.length) { setText(this.preview, 'Add a step first.'); return; }
    this.runBtn.disabled = true;
    try {
      const r = await api.run('actions.run', this.scope()) as { result: Outcome };
      const name = q<HTMLInputElement>(this.body, '[name="aname"]').value.trim() || 'The action';
      setText(this.preview, `${this.words(r.result, true)} One undo step reverts it.`);
      notice(`${name}: ${r.result.changed} glyph${r.result.changed === 1 ? '' : 's'} changed.`, 'ok');
    } catch (err) { setText(this.preview, err instanceof Error ? err.message : 'The run failed.'); noticeError(err); }
    this.runBtn.disabled = false;
  }

  private async save(): Promise<void> {
    const name = q<HTMLInputElement>(this.body, '[name="aname"]').value.trim();
    if (!name) { setText(this.preview, 'Give the set a name first.'); return; }
    if (!this.steps.length) { setText(this.preview, 'Add a step first.'); return; }
    try {
      const r = await api.run('actions.save', { name, steps: JSON.stringify(this.payload()) }) as { result: { replaced: boolean } };
      this.chosen = name;
      await this.loadSets();
      notice(`${r.result.replaced ? 'Updated' : 'Saved'} the action set ${name}.`, 'ok');
    } catch (err) { setText(this.preview, err instanceof Error ? err.message : 'Not saved.'); noticeError(err); }
  }

  private async remove(): Promise<void> {
    const name = this.chosen;
    if (!name) return;
    try {
      await api.run('actions.delete', { name });
      this.chosen = '';
      this.steps = [];
      q<HTMLInputElement>(this.body, '[name="aname"]').value = '';
      this.paintSteps();
      await this.loadSets();
      notice(`Deleted the action set ${name}.`, 'ok');
    } catch (err) { noticeError(err); }
  }

  private async file(): Promise<void> {
    const box = q(this.body, '.ui-act-file');
    const path = q<HTMLInputElement>(this.body, '[name="afile"]').value.trim();
    if (!path) return;
    try {
      if (this.fileMode === 'export') {
        const r = await api.run('actions.export', { path, names: this.chosen }) as { result: { path: string; sets: string[] } };
        notice(`Wrote ${r.result.sets.length} action set${r.result.sets.length === 1 ? '' : 's'} to ${r.result.path}.`, 'ok');
      } else {
        const r = await api.run('actions.import', { path }) as { result: { imported: string[]; problems: string[] } };
        await this.loadSets();
        notice(`Imported ${r.result.imported.length} action set${r.result.imported.length === 1 ? '' : 's'}${r.result.problems.length ? `; ${r.result.problems[0]}` : ''}.`, r.result.problems.length ? 'info' : 'ok');
      }
      setHidden(box, true);
      this.fileMode = '';
    } catch (err) { noticeError(err); }
  }

  private async exportOnDevice(): Promise<void> {
    try {
      const r = await api.run('actions.export', { path: await outbox(`${this.chosen || 'FormMark actions'}.json`), names: this.chosen }) as { result: { path: string } };
      await saveToDevice(r.result.path);
    } catch (err) { noticeError(err); }
  }

  private async askFile(mode: 'import' | 'export'): Promise<void> {
    if (mode === 'export' && systemPlaces()) { await this.exportOnDevice(); return; }
    if (canAsk()) {
      const got = mode === 'import' ? await host.pickJson('Import action sets') : await host.pickJsonSave('Export action sets', `${this.chosen || 'FormMark actions'}.json`);
      if (!got) return;
      this.fileMode = mode;
      q<HTMLInputElement>(this.body, '[name="afile"]').value = got;
      await this.file();
      return;
    }
    this.fileMode = mode;
    const box = q(this.body, '.ui-act-file');
    const input = q<HTMLInputElement>(this.body, '[name="afile"]');
    input.placeholder = mode === 'import' ? 'Path of a JSON file to import' : `File to write${this.chosen ? ` ${this.chosen}` : ' every set'} to, like ~/Desktop/actions.json`;
    setText(q(box, '[data-act="file-go"]'), mode === 'import' ? 'Import' : 'Export');
    setHidden(box, false);
    input.focus();
  }

  private move(row: string, by: number): void {
    const at = this.steps.findIndex((s) => s.uid === row);
    const to = at + by;
    if (at < 0 || to < 0 || to >= this.steps.length) return;
    const [s] = this.steps.splice(at, 1);
    this.steps.splice(to, 0, s);
    this.paintSteps();
    this.soon();
  }

  private async click(e: Event): Promise<void> {
    const t = e.target as HTMLElement;
    const setRow = t.closest<HTMLElement>('.ui-act-set');
    if (setRow) { this.pick(setRow.dataset.key ?? ''); return; }
    const row = t.closest<HTMLElement>('.ui-act-step')?.dataset.key ?? '';
    const mv = t.closest<HTMLElement>('[data-move]')?.dataset.move;
    if (mv && row) { this.move(row, Number(mv)); return; }
    if (t.closest('[data-remove]') && row) { this.steps = this.steps.filter((s) => s.uid !== row); this.paintSteps(); this.soon(); return; }
    const act = t.closest<HTMLElement>('[data-act]')?.dataset.act;
    if (act === 'add') {
      const name = q<HTMLSelectElement>(this.body, '[name="astep"]').value;
      if (!name) return;
      this.steps.push({ command: name, params: {}, uid: uid() });
      this.paintSteps();
      this.stepList.lastElementChild?.querySelector<HTMLElement>('[data-param]')?.focus();
      this.soon();
    } else if (act === 'new') {
      this.chosen = '';
      this.steps = [];
      q<HTMLInputElement>(this.body, '[name="aname"]').value = '';
      this.paintSteps();
      this.paintSets();
      q<HTMLInputElement>(this.body, '[name="aname"]').focus();
      this.soon();
    } else if (act === 'save') void this.save();
    else if (act === 'delete') void this.remove();
    else if (act === 'import' || act === 'export') void this.askFile(act);
    else if (act === 'file-go') void this.file();
    else if (act === 'record') void startRecording();
  }
}

let dialog: ActionsDialog | null = null;
const openActions = (extra: Step[] = []): void => { dialog ??= new ActionsDialog(); void dialog.show(extra); };

const PILL = `<div class="ui-rec" role="status" hidden><span class="ui-rec-dot" aria-hidden="true"></span><span class="ui-rec-text"></span>
<button class="ui-btn" type="button" data-rec="stop">${icon('stop')}<span>Stop</span></button></div>`;
let pill: HTMLElement | null = null;
let recording = false;

function paintPill(on: boolean, count: number, last = ''): void {
  recording = on;
  if (!pill) {
    pill = el(PILL);
    (document.getElementById('overlay-root') ?? document.body).appendChild(pill);
    q(pill, '[data-rec="stop"]').addEventListener('click', () => void stopRecording());
  }
  setText(q(pill, '.ui-rec-text'), `Recording an action: ${count} step${count === 1 ? '' : 's'}${last ? `, last ${last}` : ''}. Run commands in the window, then Stop.`);
  setHidden(pill, !on);
}

async function startRecording(): Promise<void> {
  try {
    await api.run('actions.record', { on: true });
    dialog?.close();
    paintPill(true, 0);
  } catch (err) { noticeError(err); }
}

async function stopRecording(): Promise<void> {
  try {
    const r = await api.run('actions.record', { on: false }) as { result: { steps: Step[] } };
    paintPill(false, 0);
    if (!r.result.steps.length) { notice('Nothing that can be a step was recorded.'); return; }
    openActions(r.result.steps);
  } catch (err) { noticeError(err); }
}

live.on('actions', (m) => paintPill(m.recording === true, Number(m.count ?? 0), typeof m.last === 'string' ? m.last : ''));
live.onState((s) => {
  if (s !== 'open') return;
  void api.run('actions.list', {}).then((r) => {
    const rec = (r as { result: { recording: { on: boolean; steps: Step[] } } }).result.recording;
    if (rec.on || recording) paintPill(rec.on, rec.steps.length);
  }, () => undefined);
});

commands.add(
  { id: 'edit.actions', title: 'Actions...', summary: 'Build, save and run action sets: named lists of steps such as remove overlap, correct direction, add extremes, round, set sidebearings, transform, slant, decompose or rename by pattern, on the selected glyphs, the current glyph, all glyphs or a saved selection, in one master or all, as one undo step.', icon: 'actions', group: 'Edit', keys: 'Mod+Shift+Y', enabled: () => projectStore.doc.open, run: () => openActions() },
  { id: 'edit.record_action', title: 'Record Action', summary: 'Start recording the commands you run in the window as the steps of an action set; run it again, or press Stop, to finish and edit the recording.', icon: 'record', group: 'Edit', enabled: () => projectStore.doc.open, run: () => void (recording ? stopRecording() : startRecording()) },
);
