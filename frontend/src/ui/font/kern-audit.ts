import { api } from '../../io/api';
import { el, patchList, q, setAttr, setClass, setHidden, setText, setTitle } from '../dom';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';

type Section = 'exceptions' | 'collisions' | 'missing';
interface Exception { left: string; right: string; value: number; base: { left: string; right: string; value: number } | null; redundant: boolean; locked: boolean; rtl: boolean }
interface Collision { left: string; right: string; value: number; source: string; distance: number; collides: boolean; rtl: boolean; fix: number }
interface Missing { left: string; right: string; proposal: number; level: string; pair: [string, string]; rtl: boolean }
interface Audit { distance: number; exceptions: Exception[]; redundant: number; collisions: Collision[]; checked: number; truncated: boolean; missing: Missing[] }
interface Row { key: string; left: string; right: string; rtl: boolean; value: string; detail: string; warn: boolean; a: string; b: string; locked: boolean }

const SHOWN = 1000;
const SECTIONS: Array<[Section, string]> = [['exceptions', 'Exceptions'], ['collisions', 'Collisions'], ['missing', 'Missing pairs']];
const EMPTY: Record<Section, string> = {
  exceptions: 'No exceptions: every glyph in a group takes its group pair.',
  collisions: 'No pairs come closer than the distance with their kerning.',
  missing: 'No common pair without kerning needs any by the spacing rule.',
};

const PANE = `<div class="ui-ka">
<div class="ui-preview-bar"><div class="ui-seg" data-group="ka">${SECTIONS.map(([id, label]) => `<button class="ui-btn" type="button" data-kas="${id}" aria-pressed="${id === 'exceptions'}">${label}<span class="ui-ka-count" data-kac="${id}"></span></button>`).join('')}</div>
<label class="ui-row">Closer than<input class="ui-input ui-spacing-num" name="kadist" inputmode="decimal" aria-label="Distance in units"></label>
<button class="ui-btn ui-btn-primary" type="button" data-ka="run">Run Audit</button>
<button class="ui-btn" type="button" data-ka="redundant" disabled title="Remove every exception that equals the group value it overrides">Remove Redundant</button>
<span class="ui-insp-note ui-ka-note" data-ka="note" aria-live="polite"></span></div>
<div class="ui-ka-head" aria-hidden="true"><span>Pair</span><span>Value</span><span>Detail</span><span></span></div>
<div class="ui-ka-scroll"><div class="ui-ka-list" role="list" aria-label="Audit results"></div><p class="ui-note ui-ka-empty">Run the audit to list exceptions, collisions and missing pairs.</p></div></div>`;

const ROW = `<div class="ui-ka-row" role="listitem"><span class="ui-ka-pair"><span class="ui-ka-names"></span><span class="ui-ka-rtl" title="Right-to-left pair, shown in visual order: the first glyph is on the right">RTL</span></span>
<span class="ui-ka-value"></span><span class="ui-ka-detail"></span>
<span class="ui-ka-acts"><button class="ui-btn" type="button" data-kact="a"></button><button class="ui-btn" type="button" data-kact="b"></button><button class="ui-btn" type="button" data-kact="show" title="Show this pair in the Words tab">Show</button></span></div>`;

export class KernAudit {
  private section: Section = 'exceptions';
  private data: Audit | null = null;
  private rows = new Map<string, Row>();
  private timer = 0;
  private busy = false;
  private readonly list: HTMLElement;
  private readonly empty: HTMLElement;
  private readonly note: HTMLElement;

  constructor(private readonly root: HTMLElement, private readonly show: (left: string, right: string) => void) {
    root.append(el(PANE));
    this.list = q(root, '.ui-ka-list');
    this.empty = q(root, '.ui-ka-empty');
    this.note = q(root, '[data-ka="note"]');
    root.addEventListener('click', (e) => this.click(e));
    q<HTMLInputElement>(root, '[name="kadist"]').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); void this.run(); } });
  }

  showPane(): void { if (!this.data) void this.run(); }

  later(): void {
    if (!this.data) return;
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => { if (!this.root.hidden) void this.run(); else this.data = null; }, 300);
  }

  private async run(): Promise<void> {
    if (this.busy) return;
    this.busy = true;
    const field = q<HTMLInputElement>(this.root, '[name="kadist"]');
    const d = Number(field.value.replace(',', '.'));
    const params: Record<string, unknown> = { master: projectStore.master };
    if (field.value.trim() && Number.isFinite(d)) params.distance = d;
    try {
      const r = await api.run('kern.audit', params) as { result: Audit };
      this.data = r.result;
      if (!field.value.trim()) field.value = String(r.result.distance);
      this.paint();
    } catch (err) { noticeError(err); } finally { this.busy = false; }
  }

  private rowsOf(s: Section): Row[] {
    const a = this.data;
    if (!a) return [];
    if (s === 'exceptions') return a.exceptions.map((x) => ({
      key: `e ${x.left} ${x.right}`, left: x.left, right: x.right, rtl: x.rtl, value: String(x.value), locked: x.locked,
      detail: x.base ? `${x.redundant ? 'Same as' : 'Overrides'} ${x.base.left} ${x.base.right} (${x.base.value})` : 'Overrides no group pair (0)',
      warn: x.redundant, a: 'Remove', b: 'To Group',
    }));
    if (s === 'collisions') return a.collisions.map((x) => ({
      key: `c ${x.left} ${x.right}`, left: x.left, right: x.right, rtl: x.rtl, value: String(x.value), locked: false,
      detail: x.collides ? `Outlines overlap by ${-x.distance}` : `${x.distance} units apart`, warn: x.collides, a: `Kern to ${x.fix}`, b: '',
    }));
    return a.missing.map((x) => ({
      key: `m ${x.left} ${x.right}`, left: x.left, right: x.right, rtl: x.rtl, value: 'none', locked: false,
      detail: `Rule proposes ${x.proposal}${x.level === 'groups' ? ` for ${x.pair[0]} ${x.pair[1]}` : ''}`, warn: false, a: `Add ${x.proposal}`, b: '',
    }));
  }

  private paint(): void {
    const a = this.data;
    for (const [id] of SECTIONS) {
      const n = a ? this.rowsOf(id).length : 0;
      setText(q(this.root, `[data-kac="${id}"]`), a ? ` ${n}` : '');
      const b = q(this.root, `[data-kas="${id}"]`);
      setAttr(b, 'aria-pressed', String(id === this.section));
    }
    q<HTMLButtonElement>(this.root, '[data-ka="redundant"]').disabled = !a || !a.redundant;
    const rows = this.rowsOf(this.section);
    this.rows = new Map(rows.map((r) => [r.key, r]));
    patchList(this.list, rows.slice(0, SHOWN), {
      key: (r) => r.key,
      create: () => el(ROW),
      update: (node, r) => {
        setText(q(node, '.ui-ka-names'), r.rtl ? `${r.right}  ${r.left}` : `${r.left}  ${r.right}`);
        setHidden(q(node, '.ui-ka-rtl'), !r.rtl);
        setText(q(node, '.ui-ka-value'), r.value);
        setText(q(node, '.ui-ka-detail'), r.locked ? `${r.detail}, locked` : r.detail);
        setClass(node, 'is-warn', r.warn);
        const [ba, bb] = [q<HTMLButtonElement>(node, '[data-kact="a"]'), q<HTMLButtonElement>(node, '[data-kact="b"]')];
        setText(ba, r.a); setText(bb, r.b);
        setHidden(bb, !r.b);
        ba.disabled = bb.disabled = r.locked;
        setTitle(bb, r.b ? 'Give the group pair this value and remove the exception' : '');
      },
    });
    setHidden(this.empty, !!rows.length);
    setText(this.empty, a ? EMPTY[this.section] : 'Run the audit to list exceptions, collisions and missing pairs.');
    if (!a) { setText(this.note, ''); return; }
    const parts = [`${a.checked.toLocaleString()} glyph pairs measured`];
    if (a.truncated) parts.push('only the first 20,000 kerned pairs');
    if (rows.length > SHOWN) parts.push(`the first ${SHOWN} of ${rows.length} shown`);
    setText(this.note, parts.join(', '));
  }

  private async click(e: Event): Promise<void> {
    const t = e.target as HTMLElement;
    const sec = t.closest<HTMLElement>('[data-kas]')?.dataset.kas as Section | undefined;
    if (sec) { this.section = sec; this.paint(); return; }
    const top = t.closest<HTMLElement>('[data-ka]')?.dataset.ka;
    if (top === 'run') { void this.run(); return; }
    if (top === 'redundant') {
      try {
        const r = await api.run('kern.remove_redundant', { master: projectStore.master }) as { result: { removed: number; lockedKept: number } };
        notice(`Removed ${r.result.removed} redundant exceptions${r.result.lockedKept ? `; ${r.result.lockedKept} locked ones kept` : ''}.`, 'ok');
        void this.run();
      } catch (err) { noticeError(err); }
      return;
    }
    const act = t.closest<HTMLElement>('[data-kact]')?.dataset.kact;
    const key = t.closest<HTMLElement>('.ui-ka-row')?.dataset.key;
    const row = key ? this.rows.get(key) : undefined;
    if (!act || !row) return;
    if (act === 'show') { this.show(row.left, row.right); return; }
    const master = projectStore.master;
    try {
      if (this.section === 'exceptions') {
        await api.run('kern.exception', { left: row.left, right: row.right, op: act === 'a' ? 'remove' : 'convert', to: 'groups', replace: true, master });
      } else if (this.section === 'collisions') {
        const c = this.data?.collisions.find((x) => `c ${x.left} ${x.right}` === key);
        if (c) await api.run('kern.adjust', { left: c.left, right: c.right, delta: c.fix - c.value, level: 'glyphs', master });
      } else {
        const m = this.data?.missing.find((x) => `m ${x.left} ${x.right}` === key);
        if (m) await api.run('kern.set', { left: m.pair[0], right: m.pair[1], value: m.proposal, master });
      }
      void this.run();
    } catch (err) { noticeError(err); }
  }
}
