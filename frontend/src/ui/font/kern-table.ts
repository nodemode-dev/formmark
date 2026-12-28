import { api } from '../../io/api';
import { Dialog } from '../dialogs';
import { el, escapeHtml, q, setAttr, setClass, setText } from '../dom';
import { icon } from '../icons';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';

const ROW = 28;
const COMMON = 'A V; A W; A Y; A T; A v; A w; A y; L T; L V; L W; L Y; P A; T A; T a; T e; T o; T r; T y; V A; V a; V e; V o; W a; W e; W o; Y a; Y e; Y o; F a; F o; r a; r o; v a; w a; y a; y o; f f; quoteleft A; A quoteright';

interface Row { left: string; right: string; value: number; kind: string; locked: boolean; rtl?: boolean }

const PANE = `<div class="ui-preview-bar">
<input class="ui-input" name="kfilter" placeholder="Filter by name" autocomplete="off" spellcheck="false" aria-label="Filter pairs">
<select class="ui-input" name="kkind" aria-label="Kind of pair"><option value="">All pairs</option><option value="groups">Group pairs</option><option value="exception">Exceptions</option><option value="glyphs">Glyph pairs</option><option value="rtl">Right-to-left pairs</option></select>
<select class="ui-input" name="ksort" aria-label="Sort"><option value="">By first name</option><option value="right">By second name</option><option value="value">Tightest first</option><option value="-value">Loosest first</option></select>
<span class="ui-insp-note" data-kt="count"></span><span class="ui-kern-spacer"></span>
<button class="ui-btn" type="button" data-kt="propose">Propose Kerning...</button><button class="ui-btn" type="button" data-kt="scale">Scale...</button><button class="ui-btn" type="button" data-kt="copy">Copy From Master...</button></div>
<div class="ui-preview-bar ui-kt-bulk"><span data-kt="selected">Click rows to select; Shift and Ctrl or Command add to the selection.</span>
<select class="ui-input" name="kop" aria-label="Change"><option value="set">Set to</option><option value="add">Add</option><option value="scale">Scale by</option></select>
<input class="ui-input ui-spacing-num" name="kbulk" inputmode="decimal" aria-label="Value"><button class="ui-btn" type="button" data-kt="apply">Apply</button>
<button class="ui-btn" type="button" data-kt="lock">Lock</button><button class="ui-btn" type="button" data-kt="unlock">Unlock</button><button class="ui-btn" type="button" data-kt="delete">Delete</button></div>
<div class="ui-kt-head" aria-hidden="true"><span title="Right-to-left pairs show their second glyph here, as they read">Left</span><span>Right</span><span>Value</span><span>Kind</span><span></span></div>
<div class="ui-kt-scroll" tabindex="0" role="listbox" aria-multiselectable="true" aria-label="Kerning pairs"><div class="ui-kt-space"></div></div>`;

export class KernTable {
  private rows: Row[] = [];
  private readonly picked = new Set<string>();
  private anchor = -1;
  private readonly scroll: HTMLElement;
  private readonly space: HTMLElement;
  private readonly pool: HTMLElement[] = [];
  private timer = 0;
  private loaded = false;

  constructor(private readonly root: HTMLElement) {
    root.append(el(`<div class="ui-kt">${PANE}</div>`));
    this.scroll = q(root, '.ui-kt-scroll');
    this.space = q(root, '.ui-kt-space');
    this.scroll.addEventListener('scroll', () => this.paint());
    root.addEventListener('input', (e) => { if ((e.target as HTMLInputElement).name === 'kfilter') this.later(); });
    root.addEventListener('change', (e) => { const n = (e.target as HTMLInputElement).name; if (n === 'kkind' || n === 'ksort') this.later(); });
    root.addEventListener('click', (e) => this.click(e as MouseEvent));
    root.addEventListener('dblclick', (e) => this.edit(e));
  }

  show(): void { if (!this.loaded) void this.load(); else this.paint(); }

  later(): void {
    if (this.root.hidden) { this.loaded = false; return; }
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.load(), 200);
  }

  private key(r: Row): string { return `${r.left} ${r.right}`; }

  private async load(): Promise<void> {
    const params = { filter: q<HTMLInputElement>(this.root, '[name="kfilter"]').value, kind: q<HTMLSelectElement>(this.root, '[name="kkind"]').value, sort: q<HTMLSelectElement>(this.root, '[name="ksort"]').value };
    try {
      const all: Row[] = [];
      let offset = 0, count = 0;
      do {
        const r = await api.run('kern.list', { ...params, offset, limit: 5000, master: projectStore.master }) as { result: { count: number; pairs: Row[] } };
        all.push(...r.result.pairs);
        count = r.result.count;
        offset += 5000;
      } while (offset < count && offset < 200000);
      this.rows = all;
      this.loaded = true;
      const have = new Set(all.map((r) => this.key(r)));
      for (const k of [...this.picked]) if (!have.has(k)) this.picked.delete(k);
      setText(q(this.root, '[data-kt="count"]'), `${count.toLocaleString()} pairs`);
      this.space.style.height = `${all.length * ROW}px`;
      this.paint();
    } catch (err) { noticeError(err); }
  }

  private paint(): void {
    const top = this.scroll.scrollTop;
    const first = Math.max(0, Math.floor(top / ROW) - 4);
    const count = Math.ceil(this.scroll.clientHeight / ROW) + 8;
    for (let n = 0; n < count; n++) {
      const i = first + n;
      let row = this.pool[n];
      if (!row) {
        row = el(`<div class="ui-kt-row" role="option" aria-selected="false"><span></span><span></span><span></span><span></span><span class="ui-kt-lock"></span></div>`);
        this.space.appendChild(row);
        this.pool.push(row);
      }
      const r = this.rows[i];
      if (!r) { if (!row.hidden) row.hidden = true; continue; }
      if (row.hidden) row.hidden = false;
      const y = `translateY(${i * ROW}px)`;
      if (row.style.transform !== y) row.style.transform = y;
      setAttr(row, 'data-i', String(i));
      const cells = row.children;
      setText(cells[0], r.rtl ? r.right : r.left); setText(cells[1], r.rtl ? r.left : r.right); setText(cells[2], String(r.value));
      setText(cells[3], `${r.kind === 'groups' ? 'Groups' : r.kind === 'exception' ? 'Exception' : 'Glyphs'}${r.rtl ? ' · RTL' : ''}`);
      const lockKey = r.locked ? '1' : '0';
      const lockCell = cells[4] as HTMLElement;
      if (lockCell.dataset.k !== lockKey) { lockCell.dataset.k = lockKey; lockCell.innerHTML = r.locked ? icon('lock') : ''; }
      const on = this.picked.has(this.key(r));
      setClass(row, 'is-selected', on);
      setAttr(row, 'aria-selected', String(on));
    }
    for (let n = count; n < this.pool.length; n++) if (!this.pool[n].hidden) this.pool[n].hidden = true;
    const size = this.picked.size;
    setText(q(this.root, '[data-kt="selected"]'), size ? `${size} selected` : 'Click rows to select; Shift and Ctrl or Command add to the selection.');
  }

  private click(e: MouseEvent): void {
    const t = e.target as HTMLElement;
    const act = t.closest<HTMLElement>('[data-kt]')?.dataset.kt;
    if (act) { void this.action(act); return; }
    const row = t.closest<HTMLElement>('.ui-kt-row');
    if (!row) return;
    const i = Number(row.dataset.i);
    const key = this.key(this.rows[i]);
    if (e.shiftKey && this.anchor >= 0) {
      const [a, b] = [Math.min(this.anchor, i), Math.max(this.anchor, i)];
      for (let j = a; j <= b; j++) this.picked.add(this.key(this.rows[j]));
    } else if (e.metaKey || e.ctrlKey) {
      if (this.picked.has(key)) this.picked.delete(key); else this.picked.add(key);
      this.anchor = i;
    } else {
      this.picked.clear();
      this.picked.add(key);
      this.anchor = i;
    }
    this.paint();
  }

  private edit(e: Event): void {
    const row = (e.target as HTMLElement).closest<HTMLElement>('.ui-kt-row');
    if (!row) return;
    const r = this.rows[Number(row.dataset.i)];
    const cell = row.children[2] as HTMLElement;
    const input = el<HTMLInputElement>(`<input class="ui-input ui-kt-edit" inputmode="decimal" value="${r.value}" aria-label="Kerning value">`);
    cell.replaceChildren(input);
    input.focus();
    input.select();
    const done = (save: boolean): void => {
      const v = Number(input.value.replace(',', '.'));
      cell.replaceChildren();
      setText(cell, String(r.value));
      if (save && Number.isFinite(v) && v !== r.value) void api.run('kern.set', { left: r.left, right: r.right, value: v, master: projectStore.master }).catch(noticeError);
    };
    input.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') done(true); if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); done(false); } });
    input.addEventListener('blur', () => { if (input.isConnected) done(true); });
  }

  private pairs(): string { return [...this.picked].join('; '); }

  private async action(act: string): Promise<void> {
    try {
      if (act === 'propose') { proposeDialog().show(); return; }
      if (act === 'scale') { scaleDialog().show(); return; }
      if (act === 'copy') { copyDialog().show(); return; }
      if (!this.picked.size) { notice('Select pairs first.'); return; }
      if (act === 'lock' || act === 'unlock') await api.run('kern.lock', { pairs: this.pairs(), locked: act === 'lock' });
      if (act === 'delete') { await api.run('kern.bulk', { pairs: this.pairs(), op: 'delete', master: projectStore.master }); this.picked.clear(); }
      if (act === 'apply') {
        const v = Number(q<HTMLInputElement>(this.root, '[name="kbulk"]').value.replace(',', '.'));
        if (!Number.isFinite(v)) { notice('Type a number.'); return; }
        const r = await api.run('kern.bulk', { pairs: this.pairs(), op: q<HTMLSelectElement>(this.root, '[name="kop"]').value, value: v, master: projectStore.master }) as { result: { changed: number; skipped: string[] } };
        if (r.result.skipped.length) notice(`${r.result.skipped.length} locked pairs were left alone.`);
      }
    } catch (err) { noticeError(err); }
  }
}

class ProposeDialog extends Dialog {
  private rows: Array<{ left: string; right: string; value: number; proposal: number | null }> = [];
  constructor() {
    super('Propose Kerning', 'propose');
    this.body.append(el(`<div class="ui-metrics-form"><label class="ui-field">Pairs<textarea class="ui-input" name="ppairs" rows="3" spellcheck="false"></textarea></label>
<label class="ui-check"><input type="checkbox" name="pgroups" checked>Apply to the glyphs' groups where both have one</label>
<p class="ui-insp-note">Measured by rule from the white space between the glyphs, matched to n n or H H. Nothing changes until you apply.</p>
<div class="ui-prop-list" role="list"></div><p class="ui-note" aria-live="polite"></p></div>`));
    const run = el<HTMLButtonElement>('<button class="ui-btn" type="button">Propose</button>');
    const apply = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Apply Checked</button>');
    this.foot.append(run, apply);
    run.addEventListener('click', () => void this.propose());
    apply.addEventListener('click', () => void this.apply());
  }

  show(): void {
    const area = q<HTMLTextAreaElement>(this.body, '[name="ppairs"]');
    if (!area.value) {
      const have = new Set((projectStore.doc.glyphs ?? []).map((g) => g.name));
      area.value = COMMON.split(';').map((p) => p.trim()).filter((p) => p.split(' ').every((n) => have.has(n))).join('; ');
    }
    this.open();
  }

  private async propose(): Promise<void> {
    try {
      const r = await api.run('assist.kern', { pairs: q<HTMLTextAreaElement>(this.body, '[name="ppairs"]').value }) as { result: { proposals: ProposeDialog['rows'] } };
      this.rows = r.result.proposals;
      const list = q(this.body, '.ui-prop-list');
      list.replaceChildren(...this.rows.map((p, i) => el(`<label class="ui-prop-row" role="listitem"><input type="checkbox" data-i="${i}"${p.proposal !== null && p.proposal !== p.value ? ' checked' : ''}${p.proposal === null ? ' disabled' : ''}><span>${escapeHtml(p.left)} ${escapeHtml(p.right)}</span><span>${p.value}</span><span>${p.proposal ?? 'no ink'}</span></label>`)));
      setText(q(this.body, '.ui-note'), `${this.rows.length} pairs measured.`);
    } catch (err) { noticeError(err); }
  }

  private async apply(): Promise<void> {
    const groups = q<HTMLInputElement>(this.body, '[name="pgroups"]').checked;
    const picked = [...this.body.querySelectorAll<HTMLInputElement>('.ui-prop-row input:checked')].map((b) => this.rows[Number(b.dataset.i)]);
    if (!picked.length) return;
    let of: Record<string, { left?: string; right?: string }> = {};
    if (groups) {
      try { of = (await api.run('kern.groups', {}) as { result: { glyphs: typeof of } }).result.glyphs; } catch { of = {}; }
    }
    const pairs = picked.map((p) => {
      const l = groups && of[p.left]?.right && of[p.right]?.left ? `@${of[p.left].right}` : p.left;
      const r = groups && of[p.left]?.right && of[p.right]?.left ? `@${of[p.right].left}` : p.right;
      return `${l} ${r} ${p.proposal}`;
    });
    try {
      const r = await api.run('kern.bulk', { pairs: pairs.join('; '), op: 'set', master: projectStore.master }) as { result: { changed: number } };
      setText(q(this.body, '.ui-note'), `Applied ${r.result.changed}.`);
    } catch (err) { noticeError(err); }
  }
}

class ScaleDialog extends Dialog {
  constructor() {
    super('Scale Kerning', 'small');
    this.body.append(el('<div class="ui-metrics-form"><label class="ui-field">Factor<input class="ui-input" name="sfactor" inputmode="decimal" value="0.9"></label><p class="ui-insp-note">Every unlocked pair of the first master is multiplied.</p></div>'));
    const go = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Scale</button>');
    this.foot.append(go);
    go.addEventListener('click', () => {
      const f = Number(q<HTMLInputElement>(this.body, '[name="sfactor"]').value.replace(',', '.'));
      if (!Number.isFinite(f)) return;
      void api.run('kern.scale', { factor: f }).then(() => this.close(), noticeError);
    });
  }

  show(): void { this.open(); }
}

class CopyDialog extends Dialog {
  constructor() {
    super('Copy Kerning From Master', 'small');
    this.body.append(el(`<div class="ui-metrics-form"><label class="ui-field">From<select class="ui-input" name="csource"></select></label><label class="ui-field">Into<select class="ui-input" name="ctarget"></select></label>
<label class="ui-field">Scale<input class="ui-input" name="cscale" inputmode="decimal" value="1"></label><label class="ui-check"><input type="checkbox" name="creplace">Clear the target's unlocked pairs first</label><p class="ui-note" aria-live="polite"></p></div>`));
    const go = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Copy</button>');
    this.foot.append(go);
    go.addEventListener('click', () => void this.copy());
  }

  show(): void {
    const masters = projectStore.doc.masters ?? [];
    for (const name of ['csource', 'ctarget']) {
      const sel = q<HTMLSelectElement>(this.body, `[name="${name}"]`);
      sel.replaceChildren(...masters.map((m) => { const o = document.createElement('option'); o.value = m.name; o.textContent = m.name; return o; }));
    }
    if (masters.length > 1) q<HTMLSelectElement>(this.body, '[name="ctarget"]').value = masters[1].name;
    setText(q(this.body, '.ui-note'), masters.length < 2 ? 'This font has one master; add masters in a later version.' : '');
    this.open();
  }

  private async copy(): Promise<void> {
    try {
      const r = await api.run('kern.copy_master', { source: q<HTMLSelectElement>(this.body, '[name="csource"]').value, target: q<HTMLSelectElement>(this.body, '[name="ctarget"]').value, scale: Number(q<HTMLInputElement>(this.body, '[name="cscale"]').value) || 1, replace: q<HTMLInputElement>(this.body, '[name="creplace"]').checked }) as { result: { copied: number } };
      setText(q(this.body, '.ui-note'), `Copied ${r.result.copied} pairs.`);
    } catch (err) { noticeError(err); }
  }
}

let propose: ProposeDialog | null = null, scale: ScaleDialog | null = null, copy: CopyDialog | null = null;
const proposeDialog = (): ProposeDialog => (propose ??= new ProposeDialog());
const scaleDialog = (): ScaleDialog => (scale ??= new ScaleDialog());
const copyDialog = (): CopyDialog => (copy ??= new CopyDialog());
