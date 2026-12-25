import { api } from '../io/api';
import { outbox } from '../io/device';
import { canAsk, host, inDesktop } from '../io/host';
import { live } from '../io/live';
import { nameOf, onAndroid, systemPlaces } from './android';
import { askFirst } from './ask';
import { commands } from './commands';
import { Dialog } from './dialogs';
import { el, patchList, q, setAttr, setDisabled, setHidden, setText } from './dom';
import { notice, noticeError } from './notice';
import { projectStore } from './project-store';
import { showReady } from './ready-files';

interface Profile {
  name: string; outputs: string[]; hinting: string; download: boolean; colour: string; svg: boolean; naming: string; folder: string;
  instances: string | string[]; bdfSizes: number[]; glyphsVersion: number; prefix: string;
}
interface FileRow { path: string; name: string; kind: string; ok: boolean; note: string }
interface Row { source: string; path: string; profile: string; status: string; files: FileRow[]; kept: string[]; notes: string[]; errors: string[]; folder: string }
interface Asked { profiles: string; files: string; project: boolean }
interface Job { id: string; running: boolean; done?: number; total?: number; stage?: string; rows?: Row[]; cancelled?: boolean }

const OUTPUTS: Array<[string, string]> = [['otf', 'OTF'], ['ttf', 'TTF'], ['woff', 'WOFF'], ['woff2', 'WOFF2'], ['variable', 'Variable TTF'], ['cff2', 'Variable OTF (CFF2)'],
  ['ufo', 'UFO and designspace'], ['glyphs', '.glyphs file'], ['vfj', 'VFJ'], ['sfd', 'SFD'], ['bdf', 'BDF bitmaps'], ['eot', 'EOT'], ['iconfont', 'Icon font']];
const STATUS: Record<string, string> = { waiting: 'Waiting', running: 'Running', done: 'Done', partial: 'Partly done', failed: 'Failed', cancelled: 'Cancelled' };

const BODY = `<div class="ui-batch">
<div class="ui-act-side">
<div class="ui-act-head">Export profiles</div>
<div class="ui-batch-profiles" role="list" aria-label="Export profiles"><p class="ui-note ui-act-empty" data-empty="profiles">No profiles yet. Fill in the form and save one.</p></div>
<div class="ui-act-tools"><button class="ui-btn" type="button" data-b="new">New Profile</button></div>
<p class="ui-note">Tick the profiles to run.</p>
</div>
<div class="ui-batch-main">
<div class="ui-batch-profile">
<div class="ui-act-namerow"><input class="ui-input" name="pname" maxlength="60" autocomplete="off" spellcheck="false" placeholder="Profile name, like Web release" aria-label="Profile name">
<button class="ui-btn" type="button" data-b="save">Save Profile</button><button class="ui-btn" type="button" data-b="delete">Delete</button></div>
<div class="ui-build-formats ui-batch-outputs">${OUTPUTS.map(([v, t]) => `<label class="ui-check"><input type="checkbox" data-out="${v}">${t}</label>`).join('')}</div>
<div class="ui-batch-grid">
<label class="ui-field">Hinting<select class="ui-input" name="phint"><option value="none">None</option><option value="auto">Hint automatically</option><option value="project">As each project says</option></select></label>
<label class="ui-field">Colour tables<select class="ui-input" name="pcolour"><option value="none">None</option><option value="colr0">COLR v0</option><option value="colr1">COLR v1</option></select></label>
<label class="ui-field">Instances<select class="ui-input" name="pinst"><option value="all">All static instances</option><option value="masters">Masters only</option><option value="named">These instances</option></select></label>
<label class="ui-field">Instance names<input class="ui-input" name="pinstnames" spellcheck="false" placeholder="Regular, Bold"></label>
<label class="ui-field">BDF sizes (px)<input class="ui-input" name="pbdf" spellcheck="false" value="16"></label>
<label class="ui-field">.glyphs version<select class="ui-input" name="pglyphs"><option value="3">3</option><option value="2">2</option></select></label>
</div>
<div class="ui-batch-checks"><label class="ui-check"><input type="checkbox" name="psvg">SVG table for colour layers</label><label class="ui-check"><input type="checkbox" name="pdownload">Download FormMark's checked ttfautohint if needed</label></div>
<label class="ui-field">File names<input class="ui-input" name="pnaming" spellcheck="false" value="{family}-{style}"><span class="ui-field-note">{family} {style} {version} {project} {date} {format} {profile} {size}; the extension is added.</span></label>
<label class="ui-field">Destination folder<span class="ui-batch-pick"><input class="ui-input" name="pfolder" spellcheck="false" placeholder="Blank for a new folder under FormMark's builds folder"><button class="ui-btn" type="button" data-b="pick-folder" hidden>Choose...</button></span><span class="ui-field-note">May use {family} {version} {project} {date} {profile}.</span></label>
</div>
<div class="ui-batch-sources">
<div class="ui-act-head">Export</div>
<label class="ui-check"><input type="checkbox" name="bproject" checked><span data-projectname>The open project</span></label>
<label class="ui-field">And these files<textarea class="ui-input" name="bfiles" rows="3" spellcheck="false" placeholder="One .fmark, .ufo, .designspace, .glyphs or other source per line"></textarea></label>
<div class="ui-act-tools" data-desktop hidden><button class="ui-btn" type="button" data-b="add-files">Add Files...</button><button class="ui-btn" type="button" data-b="add-project">Add Project Folder...</button></div>
<p class="ui-note" data-added aria-live="polite"></p>
</div>
<div class="ui-batch-progress"><progress max="1" value="0" aria-label="Batch progress"></progress><span class="ui-batch-stage" aria-live="polite"></span></div>
<div class="ui-batch-results" role="list" aria-label="Results"><p class="ui-note ui-act-empty" data-empty="results">Results appear here, one line per file and profile.</p></div>
<div class="ui-batch-files" role="list" aria-label="Files written"></div>
</div></div>`;

const POLL_MS = 1000;
const ROW = `<div class="ui-batch-row" role="listitem" tabindex="0"><span class="ui-batch-src"></span><span class="ui-batch-prof"></span><span class="ui-batch-status"></span><span class="ui-batch-count"></span></div>`;

class BatchDialog extends Dialog {
  private profiles: Profile[] = [];
  private chosen = '';
  private ticked = new Set<string>();
  private job: Job = { id: '', running: false };
  private shown = -1;
  private fetching = false;
  private again = false;
  private poll = 0;
  private readonly runBtn: HTMLButtonElement;
  private readonly cancelBtn: HTMLButtonElement;

  constructor() {
    super('Batch Export', 'batch');
    this.body.append(el(BODY));
    const close = el<HTMLButtonElement>('<button class="ui-btn" type="button">Close</button>');
    this.cancelBtn = el<HTMLButtonElement>('<button class="ui-btn" type="button" disabled>Cancel Batch</button>');
    this.runBtn = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Run Batch</button>');
    this.foot.append(close, this.cancelBtn, this.runBtn);
    close.addEventListener('click', () => this.close());
    this.cancelBtn.addEventListener('click', () => void this.cancel());
    this.runBtn.addEventListener('click', () => void this.run());
    this.body.addEventListener('click', (e) => void this.click(e));
    this.body.addEventListener('change', (e) => {
      const t = e.target as HTMLInputElement;
      if (t.dataset.tick !== undefined) { const n = t.closest<HTMLElement>('.ui-batch-prow')?.dataset.key ?? ''; if (t.checked) this.ticked.add(n); else this.ticked.delete(n); this.paintRun(); }
      if (t.name === 'pinst') this.paintInstances();
    });
    this.body.addEventListener('keydown', (e) => {
      const row = (e.target as HTMLElement).closest<HTMLElement>('.ui-batch-row');
      if (row && (e as KeyboardEvent).key === 'Enter') { this.shown = Number(row.dataset.row); this.paintFiles(); }
    });
    setHidden(q(this.body, '[data-desktop]'), !canAsk());
    setHidden(q(this.body, '[data-b="pick-folder"]'), !inDesktop());
    if (onAndroid()) for (const name of ['pfolder', 'bfiles']) q(this.body, `[name="${name}"]`).closest('label')?.setAttribute('hidden', '');
    live.on('batch', (m) => this.event(m));
  }

  async show(): Promise<void> {
    this.open();
    const doc = projectStore.doc;
    const box = q<HTMLInputElement>(this.body, '[name="bproject"]');
    box.disabled = !doc.open;
    if (!doc.open) box.checked = false;
    setText(q(this.body, '[data-projectname]'), doc.open ? `The open project, ${doc.name ?? ''}${doc.dirty ? ' (as it is now, saved or not)' : ''}` : 'The open project (none is open)');
    this.paintInstances();
    await this.loadProfiles();
    await this.status();
  }

  private v(name: string): string { return q<HTMLInputElement>(this.body, `[name="${name}"]`).value.trim(); }
  private on(name: string): boolean { return q<HTMLInputElement>(this.body, `[name="${name}"]`).checked; }

  private paintInstances(): void {
    q<HTMLInputElement>(this.body, '[name="pinstnames"]').disabled = this.v('pinst') !== 'named';
  }

  private async loadProfiles(): Promise<void> {
    try {
      const r = await api.run('export.profiles_list', {}) as { result: { profiles: Profile[] } };
      this.profiles = r.result.profiles;
      for (const n of [...this.ticked]) if (!this.profiles.some((p) => p.name === n)) this.ticked.delete(n);
      if (!this.chosen && this.profiles.length) this.fill(this.profiles[0]);
      this.paintProfiles();
    } catch (err) { noticeError(err); }
  }

  private paintProfiles(): void {
    patchList(q(this.body, '.ui-batch-profiles'), this.profiles, {
      key: (p) => p.name,
      create: () => el('<div class="ui-batch-prow" role="listitem"><input type="checkbox" data-tick aria-label="Run this profile"><button class="ui-btn ui-batch-pname" type="button" data-b="edit"></button></div>'),
      update: (n, p) => {
        setText(q(n, '.ui-batch-pname'), p.name);
        q<HTMLButtonElement>(n, '.ui-batch-pname').title = `${p.outputs.join(', ')} · ${p.naming}${p.folder ? ` · ${p.folder}` : ''}`;
        q<HTMLInputElement>(n, '[data-tick]').checked = this.ticked.has(p.name);
        setAttr(n, 'aria-current', String(p.name === this.chosen));
      },
    });
    setHidden(q(this.body, '[data-empty="profiles"]'), this.profiles.length > 0);
    this.paintRun();
  }

  private paintRun(): void {
    setDisabled(this.runBtn, this.job.running || this.ticked.size === 0);
    setDisabled(this.cancelBtn, !this.job.running);
  }

  private fill(p: Profile | null): void {
    this.chosen = p?.name ?? '';
    const set = (name: string, value: string): void => { q<HTMLInputElement>(this.body, `[name="${name}"]`).value = value; };
    set('pname', p?.name ?? '');
    for (const b of this.body.querySelectorAll<HTMLInputElement>('[data-out]')) b.checked = p ? p.outputs.includes(b.dataset.out ?? '') : ['otf', 'ttf', 'woff2'].includes(b.dataset.out ?? '');
    set('phint', p?.hinting ?? 'none');
    set('pcolour', p?.colour ?? 'none');
    const inst = p?.instances ?? 'all';
    set('pinst', Array.isArray(inst) ? 'named' : inst);
    set('pinstnames', Array.isArray(inst) ? inst.join(', ') : '');
    set('pbdf', (p?.bdfSizes ?? [16]).join(', '));
    set('pglyphs', String(p?.glyphsVersion ?? 3));
    q<HTMLInputElement>(this.body, '[name="psvg"]').checked = !!p?.svg;
    q<HTMLInputElement>(this.body, '[name="pdownload"]').checked = !!p?.download;
    set('pnaming', p?.naming ?? '{family}-{style}');
    set('pfolder', p?.folder ?? '');
    this.paintInstances();
  }

  private async saveProfile(): Promise<void> {
    const name = this.v('pname');
    if (!name) { setText(q(this.body, '.ui-batch-stage'), 'Give the profile a name first.'); return; }
    const outputs = [...this.body.querySelectorAll<HTMLInputElement>('[data-out]:checked')].map((b) => b.dataset.out).join(', ');
    try {
      const r = await api.run('export.profiles_save', {
        name, outputs, hinting: this.v('phint'), colour: this.v('pcolour'), svg: this.on('psvg'), download: this.on('pdownload'), naming: this.v('pnaming'), folder: this.v('pfolder'),
        instances: this.v('pinst') === 'named' ? this.v('pinstnames') : this.v('pinst'), bdf_sizes: this.v('pbdf'), glyphs_version: Number(this.v('pglyphs')),
      }) as { result: { replaced: boolean } };
      this.chosen = name;
      this.ticked.add(name);
      await this.loadProfiles();
      notice(`${r.result.replaced ? 'Updated' : 'Saved'} the export profile ${name}.`, 'ok');
    } catch (err) { noticeError(err); }
  }

  private async deleteProfile(): Promise<void> {
    const name = this.chosen;
    if (!name) return;
    try {
      await api.run('export.profiles_delete', { name });
      this.ticked.delete(name);
      this.fill(null);
      await this.loadProfiles();
      notice(`Deleted the export profile ${name}.`, 'ok');
    } catch (err) { noticeError(err); }
  }

  private addPaths(paths: string[]): void {
    const area = q<HTMLTextAreaElement>(this.body, '[name="bfiles"]');
    const now = area.value.split('\n').map((l) => l.trim()).filter(Boolean);
    const all = [...now, ...paths.filter((p) => !now.includes(p))];
    area.value = all.join('\n');
    if (onAndroid()) setText(q(this.body, '[data-added]'), all.map(nameOf).join(', '));
  }

  private async run(): Promise<void> {
    const files = this.v('bfiles');
    const project = this.on('bproject');
    if (!project && !files) { setText(q(this.body, '.ui-batch-stage'), 'Tick the open project or give files to export.'); return; }
    await this.start({ profiles: [...this.ticked].join(', '), files, project }, systemPlaces());
  }

  private async start(asked: Asked, overwrite: boolean): Promise<void> {
    this.runBtn.disabled = true;
    try {
      this.outFolder = systemPlaces() ? await outbox('FormMark export') : '';
      const r = await api.run('export.batch', { ...asked, overwrite, ...(this.outFolder ? { folder: `${this.outFolder}/{profile}/{family}` } : {}) }) as { result: Job };
      this.shown = -1;
      this.waiting = overwrite ? null : { id: r.result.id, asked };
      this.take(r.result);
    } catch (err) { setText(q(this.body, '.ui-batch-stage'), err instanceof Error ? err.message : 'The batch did not start.'); noticeError(err); }
    this.paintRun();
  }

  private async cancel(): Promise<void> {
    try { this.take((await api.run('export.batch_cancel', {}) as { result: Job }).result); } catch (err) { noticeError(err); }
  }

  private async status(): Promise<void> {
    if (this.fetching) { this.again = true; return; }
    this.fetching = true;
    do {
      this.again = false;
      try { this.take((await api.run('export.batch_status', {}) as { result: Job }).result); } catch { void 0; }
    } while (this.again);
    this.fetching = false;
  }

  private event(m: Record<string, unknown>): void {
    if (!this.isOpen) return;
    const rows = Array.isArray(m.rows) ? m.rows as Array<{ status: string; files: number }> : [];
    this.job = { ...this.job, id: String(m.id ?? ''), running: m.running === true, done: Number(m.done ?? 0), total: Number(m.total ?? 0), stage: String(m.stage ?? '') };
    const rowsNow = this.job.rows ?? [];
    const changed = rows.some((r, i) => !rowsNow[i] || rowsNow[i].status !== r.status || rowsNow[i].files.length !== r.files);
    this.paintProgress();
    if (changed || m.final === true) void this.status();
  }

  private take(job: Job): void {
    this.job = job;
    window.clearTimeout(this.poll);
    if (job.running && this.isOpen) this.poll = window.setTimeout(() => void this.status(), POLL_MS);
    this.paintProgress();
    this.paintRows();
    this.paintFiles();
    this.paintRun();
    if (!job.running && job.rows?.length && job.id && this.reported !== job.id) {
      this.reported = job.id;
      const done = job.rows.filter((r) => r.status === 'done').length;
      const files = job.rows.reduce((n, r) => n + r.files.length, 0);
      notice(job.cancelled ? `Batch export cancelled: ${done} of ${job.rows.length} finished, ${files} files written.` : `Batch export finished: ${done} of ${job.rows.length} done, ${files} files written.`, job.cancelled || done < job.rows.length ? 'info' : 'ok');
      if (this.outFolder && files) showReady('Batch Export', { folder: this.outFolder, files: job.rows.flatMap((r) => r.files.map((f) => f.path)) });
    }
    if (!job.running && this.isOpen && this.waiting?.id === job.id) void this.offer(job, this.waiting.asked);
  }

  private async offer(job: Job, asked: Asked): Promise<void> {
    this.waiting = null;
    const kept = [...new Set((job.rows ?? []).flatMap((r) => r.kept))];
    if (!kept.length || job.cancelled) return;
    const names = kept.slice(0, 6).map(nameOf).join(', ') + (kept.length > 6 ? ` and ${kept.length - 6} more` : '');
    const text = `${kept.length === 1 ? 'A file was already there and was kept' : `${kept.length} files were already there and were kept`}: ${names}. Run the batch again and replace ${kept.length === 1 ? 'it' : 'them'}? This cannot be undone.`;
    if (await askFirst('Replace what is there?', text, 'Replace')) await this.start(asked, true);
  }

  private waiting: { id: string; asked: Asked } | null = null;
  private outFolder = '';
  private reported = '';

  private paintProgress(): void {
    const bar = q<HTMLProgressElement>(this.body, '.ui-batch-progress progress');
    const total = this.job.total ?? 0;
    bar.value = total ? (this.job.done ?? 0) / total : 0;
    setText(q(this.body, '.ui-batch-stage'), this.job.id ? `${this.job.done ?? 0} of ${total} · ${this.job.stage ?? ''}` : '');
    this.paintRun();
  }

  private paintRows(): void {
    const rows = this.job.rows ?? [];
    patchList(q(this.body, '.ui-batch-results'), rows.map((r, i) => ({ r, i })), {
      key: ({ i }) => `${this.job.id}:${i}`,
      create: () => el(ROW),
      update: (n, { r, i }) => {
        n.dataset.row = String(i);
        setText(q(n, '.ui-batch-src'), r.source);
        n.title = r.path || r.source;
        setText(q(n, '.ui-batch-prof'), r.profile);
        setText(q(n, '.ui-batch-status'), STATUS[r.status] ?? r.status);
        setAttr(q(n, '.ui-batch-status'), 'data-status', r.status);
        const bad = r.files.filter((f) => !f.ok).length;
        setText(q(n, '.ui-batch-count'), r.files.length ? `${r.files.length} file${r.files.length === 1 ? '' : 's'}${bad ? `, ${bad} did not open` : ', all open again'}` : r.errors[0] ?? '');
        setAttr(n, 'aria-current', String(i === this.shown));
      },
    });
    setHidden(q(this.body, '[data-empty="results"]'), rows.length > 0);
  }

  private paintFiles(): void {
    const row = (this.job.rows ?? [])[this.shown];
    const lines: Array<{ key: string; text: string; bad: boolean }> = [];
    if (row) {
      lines.push({ key: 'folder', text: [row.source, row.profile, onAndroid() ? '' : row.folder || 'no folder yet'].filter(Boolean).join(' · '), bad: false });
      for (const f of row.files) lines.push({ key: `f:${f.path}`, text: `${f.name}  ${f.ok ? 'opens' : 'does not open'}${f.note ? `, ${f.note}` : ''}`, bad: !f.ok });
      row.errors.forEach((e, k) => lines.push({ key: `e:${k}`, text: e, bad: true }));
      row.notes.slice(0, 12).forEach((e, k) => lines.push({ key: `n:${k}`, text: e, bad: false }));
    }
    patchList(q(this.body, '.ui-batch-files'), lines, {
      key: (l) => l.key,
      create: () => el('<div class="ui-batch-file" role="listitem"></div>'),
      update: (n, l) => { setText(n, l.text); n.classList.toggle('is-bad', l.bad); },
    });
    for (const n of this.body.querySelectorAll<HTMLElement>('.ui-batch-row')) setAttr(n, 'aria-current', String(Number(n.dataset.row) === this.shown));
  }

  private async click(e: Event): Promise<void> {
    const t = e.target as HTMLElement;
    const resRow = t.closest<HTMLElement>('.ui-batch-row');
    if (resRow) { this.shown = Number(resRow.dataset.row); this.paintFiles(); return; }
    const b = t.closest<HTMLElement>('[data-b]')?.dataset.b;
    if (b === 'edit') { const name = t.closest<HTMLElement>('.ui-batch-prow')?.dataset.key ?? ''; this.fill(this.profiles.find((p) => p.name === name) ?? null); this.paintProfiles(); }
    else if (b === 'new') { this.fill(null); this.paintProfiles(); q<HTMLInputElement>(this.body, '[name="pname"]').focus(); }
    else if (b === 'save') void this.saveProfile();
    else if (b === 'delete') void this.deleteProfile();
    else if (b === 'pick-folder') { const got = await host.pickFolder('Choose where the profile writes'); if (got) q<HTMLInputElement>(this.body, '[name="pfolder"]').value = got; }
    else if (b === 'add-files') { const got = await host.pickSources(); if (got) this.addPaths(Array.isArray(got) ? got : [got]); }
    else if (b === 'add-project') { const got = await host.pickFolder('Choose a FormMark project (.fmark) or UFO folder'); if (got) this.addPaths([got]); }
  }
}

let dialog: BatchDialog | null = null;
commands.add({
  id: 'file.batch_export', title: 'Batch Export...', summary: 'Run saved export profiles (OTF, TTF, WOFF, WOFF2, variable, UFO, .glyphs, VFJ, SFD, BDF, EOT and icon fonts, with hinting, colour tables, file naming and a destination) over the open project and a list of project and source files, in the background with progress, a result for every file and Cancel.',
  icon: 'build', group: 'File', keys: 'Mod+Alt+Shift+B', run: () => { dialog ??= new BatchDialog(); void dialog.show(); },
});
