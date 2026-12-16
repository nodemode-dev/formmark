import { api } from '../../io/api';
import { glyphEditor } from '../canvas';
import { selectedContours } from '../canvas/tools';
import { commands } from '../commands';
import { Dialog } from '../dialogs';
import { el, patchList, q, setClass, setDisabled, setText } from '../dom';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';

interface Stems { v: number | null; h: number | null }
interface MasterRow { master: string; location: Record<string, number>; before: Stems; target: Stems; after: Stems; afterPerpendicular: number | null; notes: string[] }
interface GlyphRow { name: string; into: string; masters: MasterRow[] }
interface Result { glyphs: GlyphRow[]; made: string[]; dryRun: boolean }
interface Line { key: string; glyph: string; row: MasterRow }

const PRESETS: Record<string, { x: number; y: number; slant: number; suffix: string; label: string }> = {
  smallcaps: { x: 80, y: 80, slant: 0, suffix: '.sc', label: 'Small caps' },
  superior: { x: 60, y: 60, slant: 0, suffix: '.sups', label: 'Superiors' },
  condense: { x: 85, y: 100, slant: 0, suffix: '', label: 'Condense 85%' },
  expand: { x: 115, y: 100, slant: 0, suffix: '', label: 'Expand 115%' },
  slant: { x: 100, y: 100, slant: 12, suffix: '', label: 'Slant 12' },
};

const NUM = (label: string, name: string, value: string, unit: string): string =>
  `<label class="ui-field">${label}<span class="ui-delta-num"><input class="ui-input" name="${name}" inputmode="decimal" autocomplete="off" value="${value}"><span>${unit}</span></span></label>`;

const BODY = `<div class="ui-metrics-form ui-delta">
<div class="ui-insp-buttons" data-presets>${Object.entries(PRESETS).map(([k, p]) => `<button class="ui-btn" type="button" data-preset="${k}">${p.label}</button>`).join('')}</div>
<label class="ui-field">Glyphs<input class="ui-input" name="dnames" autocomplete="off" spellcheck="false" placeholder="A B C, or the glyphs selected in the grid"></label>
<div class="ui-delta-grid">${NUM('Width', 'dx', '100', '%')}${NUM('Height', 'dy', '100', '%')}${NUM('Slant', 'dslant', '0', 'deg')}
<label class="ui-field">Keep<select class="ui-input" name="dkeep"><option value="vertical">Vertical stems</option><option value="horizontal">Horizontal stems</option><option value="both">Both (keeps contrast)</option></select></label></div>
<div class="ui-delta-grid">
<label class="ui-field">Vertical stem target<input class="ui-input" name="dstemv" autocomplete="off" spellcheck="false" placeholder="As the source"></label>
<label class="ui-field">Horizontal stem target<input class="ui-input" name="dstemh" autocomplete="off" spellcheck="false" placeholder="As the source"></label>
<label class="ui-field">Write into suffix<input class="ui-input" name="dsuffix" autocomplete="off" spellcheck="false" maxlength="31" placeholder="In place, or like .sc"></label>
<label class="ui-field">Axes<input class="ui-input" name="daxes" autocomplete="off" spellcheck="false" placeholder="Weight axis"></label></div>
<label class="ui-check" data-dsel><input type="checkbox" name="dcontours"><span data-dseltext>Only the selected contours of the open glyph</span></label>
<p class="ui-field-note">Each master is moved between the masters to the weight where the scale brings the measured stems back to their targets: units like 80, a percentage like 90%, or one value per master separated by commas.</p>
<div class="ui-delta-head" aria-hidden="true"><span>Glyph</span><span>Master</span><span>Moved to</span><span>Vertical</span><span>Horizontal</span></div>
<div class="ui-delta-list" role="list" aria-label="Stems before and after"></div>
<p class="ui-note" data-dnote aria-live="polite"></p></div>`;

const ROW = '<div class="ui-delta-row" role="listitem"><span data-c="glyph"></span><span data-c="master"></span><span data-c="loc"></span><span data-c="v"></span><span data-c="h"></span></div>';

const n1 = (v: number | null): string => (v === null || v === undefined ? 'none' : String(Math.round(v * 10) / 10));
const pair = (a: number | null, b: number | null): string => `${n1(a)} to ${n1(b)}`;

function gridSelection(): string[] {
  return Array.from(document.querySelectorAll<HTMLElement>('.ui-grid .ui-cell.is-selected')).map((c) => c.dataset.key ?? '').filter(Boolean);
}

class DeltaDialog extends Dialog {
  private readonly list: HTMLElement;
  private readonly note: HTMLElement;
  private readonly make: HTMLButtonElement;
  private timer = 0;
  private asked = 0;
  private contours: number[] = [];

  constructor() {
    super('Delta Transform', 'delta');
    this.body.append(el(BODY));
    this.list = q(this.body, '.ui-delta-list');
    this.note = q(this.body, '[data-dnote]');
    this.make = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button" disabled>Apply to every master</button>');
    const close = el<HTMLButtonElement>('<button class="ui-btn" type="button">Close</button>');
    this.foot.append(close, this.make);
    close.addEventListener('click', () => this.close());
    this.make.addEventListener('click', () => void this.run(false));
    this.body.addEventListener('input', () => this.later());
    this.body.addEventListener('change', () => this.later());
    this.body.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.target as HTMLElement).tagName === 'INPUT') { e.preventDefault(); void this.run(true); } });
    this.body.addEventListener('click', (e) => {
      const b = (e.target as HTMLElement).closest<HTMLElement>('[data-preset]');
      const p = b?.dataset.preset ? PRESETS[b.dataset.preset] : null;
      if (!p) return;
      this.field('dx').value = String(p.x);
      this.field('dy').value = String(p.y);
      this.field('dslant').value = String(p.slant);
      this.field('dsuffix').value = p.suffix;
      this.later(0);
    });
  }

  private field(n: string): HTMLInputElement { return q<HTMLInputElement>(this.body, `[name="${n}"]`); }

  show(): void {
    const ed = glyphEditor();
    const open = ed?.isOpen && ed.glyph ? ed.glyph.name : '';
    const names = open ? [open] : gridSelection();
    this.field('dnames').value = names.join(' ');
    this.contours = open && ed ? selectedContours(ed) : [];
    const tick = this.field('dcontours');
    tick.checked = false;
    setDisabled(tick, !this.contours.length);
    setText(q(this.body, '[data-dseltext]'), this.contours.length ? `Only the selected contours of ${open} (${this.contours.join(', ')})` : 'Only the selected contours of the open glyph');
    this.open(this.field('dnames'));
    this.later(0);
  }

  private later(ms = 300): void { window.clearTimeout(this.timer); this.timer = window.setTimeout(() => void this.run(true), ms); }

  private params(): Record<string, unknown> | null {
    const names = this.field('dnames').value.trim();
    if (!names) return null;
    const num = (n: string, d: number): number => { const v = Number(this.field(n).value.replace(',', '.')); return Number.isFinite(v) ? v : d; };
    const p: Record<string, unknown> = { names, scale_x: num('dx', 100), scale_y: num('dy', 100), slant: num('dslant', 0), keep: q<HTMLSelectElement>(this.body, '[name="dkeep"]').value };
    for (const [k, n] of [['stem_v', 'dstemv'], ['stem_h', 'dstemh'], ['suffix', 'dsuffix'], ['axes', 'daxes']] as const) { const v = this.field(n).value.trim(); if (v) p[k] = v; }
    if (this.field('dcontours').checked && this.contours.length) { p.contours = this.contours.join(','); delete p.suffix; }
    return p;
  }

  private paint(r: Result | null): void {
    const lines: Line[] = r ? r.glyphs.flatMap((g) => g.masters.map((m) => ({ key: `${g.name}/${m.master}`, glyph: g.into === g.name ? g.name : `${g.name} to ${g.into}`, row: m }))) : [];
    patchList(this.list, lines, {
      key: (l) => l.key,
      create: () => el(ROW),
      update: (node, l) => {
        const m = l.row;
        setText(q(node, '[data-c="glyph"]'), l.glyph);
        setText(q(node, '[data-c="master"]'), m.master);
        setText(q(node, '[data-c="loc"]'), Object.entries(m.location).map(([a, v]) => `${a} ${Math.round(v * 10) / 10}`).join(', '));
        setText(q(node, '[data-c="v"]'), pair(m.before.v, m.after.v));
        setText(q(node, '[data-c="h"]'), pair(m.before.h, m.after.h));
        setClass(node, 'is-extrapolated', m.notes.some((x) => x.startsWith('Extrapolated')));
      },
    });
  }

  private async run(dry: boolean): Promise<void> {
    const p = this.params();
    const ask = ++this.asked;
    if (!p) { this.paint(null); setText(this.note, 'Name the glyphs to transform.'); this.make.disabled = true; return; }
    try {
      const r = await api.run('glyph.delta_transform', { ...p, dry_run: dry }) as { result: Result };
      if (ask !== this.asked && dry) return;
      this.paint(r.result);
      const notes = [...new Set(r.result.glyphs.flatMap((g) => g.masters.flatMap((m) => m.notes)))];
      const head = dry ? 'Stems before and after, in units, per master.' : `Done in one undo step${r.result.made.length ? `; made ${r.result.made.join(', ')}` : ''}.`;
      setText(this.note, [head, ...notes].join(' '));
      this.make.disabled = !dry;
      if (!dry) { notice(head, 'ok'); const ed = glyphEditor(); if (ed?.isOpen && ed.glyph) void ed.load(ed.glyph.name); }
    } catch (err) {
      if (ask !== this.asked && dry) return;
      this.paint(null);
      this.make.disabled = true;
      if (dry) setText(this.note, err instanceof Error ? err.message : String(err)); else noticeError(err);
    }
  }
}

let dialog: DeltaDialog | null = null;
export function openDeltaDialog(): void { dialog ??= new DeltaDialog(); dialog.show(); }

commands.add({
  id: 'glyph.delta_transform_dialog', title: 'Delta Transform...', summary: 'Scale, condense or expand, and slant glyphs in every master while keeping their stems, by moving between the masters: small caps, superiors, condensed and extended variants.',
  icon: 'pathSlant', group: 'Glyph', enabled: () => projectStore.doc.open && projectStore.doc.kind === 'font', run: () => openDeltaDialog(),
});
