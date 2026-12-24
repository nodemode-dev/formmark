import { api } from '../../io/api';
import { commands } from '../commands';
import { Dialog } from '../dialogs';
import { el, patchList, q, setDisabled, setText, setTitle } from '../dom';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';
import { fillMasters, jumpTo } from './analysis-common';

interface Check { check: string; title: string; summary: string; count: number; fix: boolean }
interface Row { name: string; count: number; fixable: number; checks: string[] }
interface Result { master: string; glyphs: number; clean: number; count: number; checks: Check[]; report: Row[] }

const BODY = `<div class="ui-oaudit"><div class="ui-form-row ui-form-tight"><label class="ui-field">Master<select class="ui-input" name="omaster"></select></label>
<label class="ui-check" title="Points that are not on whole units; they are moved to whole units when a font is built"><input type="checkbox" name="ofraction">Coordinates between units too</label></div>
<p class="ui-note" data-o="summary" aria-live="polite">Looking over the font...</p>
<div class="ui-gset-cols"><section class="ui-gset-col" aria-label="Kinds of problem"><h3 class="ui-gset-head">What was found</h3><ol class="ui-gset-list" data-o="checks"></ol></section>
<section class="ui-gset-col" aria-label="Glyphs"><h3 class="ui-gset-head">Glyphs</h3><ol class="ui-gset-list" data-o="glyphs"></ol></section></div></div>`;

const FRACTION = 'fraction';

class OutlineAudit extends Dialog {
  private readonly master: HTMLSelectElement;
  private readonly fix: HTMLButtonElement;
  private result: Result | null = null;
  private readonly off = new Set<string>();
  private token = 0;

  constructor() {
    super('Outline Audit', 'oaudit');
    this.body.append(el(BODY));
    this.master = q<HTMLSelectElement>(this.body, '[name="omaster"]');
    this.fix = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button" disabled title="Repair the ticked kinds in every glyph, as one undo step; a point added or removed is added or removed in every matching master">Fix ticked</button>');
    this.foot.append(this.fix);
    this.fix.addEventListener('click', () => void this.repair());
    this.master.addEventListener('change', () => void this.look());
    this.body.addEventListener('change', (e) => {
      const t = e.target as HTMLInputElement;
      if (t.name === 'ofraction') void this.look();
      else if (t.dataset.check) { if (t.checked) this.off.delete(t.dataset.check); else this.off.add(t.dataset.check); this.paint(); }
    });
    this.body.addEventListener('click', (e) => {
      const row = (e.target as HTMLElement).closest<HTMLElement>('[data-glyph]');
      if (row?.dataset.glyph) { const m = this.master.value; this.close(); jumpTo(row.dataset.glyph, m); }
    });
  }

  show(): void { fillMasters(this.master); this.open(this.fix); void this.look(); }

  private wants(): string[] { return (this.result?.checks ?? []).filter((c) => c.fix && !this.off.has(c.check)).map((c) => c.check); }

  private async look(): Promise<void> {
    const mine = ++this.token;
    setDisabled(this.fix, true);
    setText(q(this.body, '[data-o="summary"]'), 'Looking over the font...');
    try {
      const r = (await api.run('audit.font', { master: this.master.value })) as { result: Result };
      let got = r.result;
      if (q<HTMLInputElement>(this.body, '[name="ofraction"]').checked) {
        const f = ((await api.run('audit.font', { master: this.master.value, checks: FRACTION })) as { result: Result }).result;
        const by = new Map(got.report.map((x) => [x.name, { ...x, checks: [...x.checks] }]));
        for (const x of f.report) { const have = by.get(x.name); if (have) { have.count += x.count; have.fixable += x.fixable; have.checks.push(...x.checks); } else by.set(x.name, x); }
        got = { ...got, count: got.count + f.count, checks: [...got.checks, ...f.checks], report: [...by.values()], clean: got.glyphs - by.size };
      }
      if (mine !== this.token) return;
      this.result = got;
      this.paint();
    } catch (err) { noticeError(err); }
  }

  private paint(): void {
    const r = this.result;
    if (!r) return;
    const wanted = new Set(this.wants());
    setText(q(this.body, '[data-o="summary"]'), r.count ? `${r.count} thing${r.count === 1 ? '' : 's'} to look at in ${r.report.length} of ${r.glyphs} glyphs. Untick what you meant to draw that way.` : `Nothing to report in ${r.glyphs} glyphs.`);
    patchList(q(this.body, '[data-o="checks"]'), r.checks, {
      key: (c) => c.check,
      create: (c) => el(`<li><label class="ui-check"><input type="checkbox" data-check="${c.check}"><span></span></label></li>`),
      update: (n, c) => {
        const i = q<HTMLInputElement>(n, 'input');
        i.checked = c.fix && !this.off.has(c.check);
        i.disabled = !c.fix;
        setText(q(n, 'span'), `${c.title} · ${c.count}`);
        setTitle(n, c.fix ? c.summary : `${c.summary} This one is for you to decide.`);
      },
    });
    patchList(q(this.body, '[data-o="glyphs"]'), r.report.slice(0, 1500), {
      key: (x) => x.name,
      create: () => el('<li><button class="ui-btn ui-oaudit-glyph" type="button"><span></span><small></small><b></b></button></li>'),
      update: (n, x) => {
        const b = q<HTMLButtonElement>(n, 'button');
        const kinds = x.checks.map((c) => r.checks.find((k) => k.check === c)?.title ?? c).join(', ');
        b.dataset.glyph = x.name;
        setText(q(n, 'span'), x.name);
        setText(q(n, 'small'), kinds);
        setText(q(n, 'b'), String(x.count));
        setTitle(b, `Open ${x.name}: ${kinds}`);
      },
    });
    setDisabled(this.fix, !wanted.size);
  }

  private async repair(): Promise<void> {
    const checks = this.wants();
    if (!checks.length || !this.result) return;
    setDisabled(this.fix, true);
    try {
      const r = (await api.run('audit.fix', { names: this.result.report.filter((x) => x.checks.some((c) => checks.includes(c))).map((x) => x.name).join(' '), checks: checks.join(','), master: this.master.value })) as { result: { repaired: number; glyphs: unknown[] } };
      await this.look();
      setText(q(this.body, '[data-o="summary"]'), `Repaired ${r.result.repaired} in ${r.result.glyphs.length} glyphs; Undo takes it all back. ${this.result.count} left to look at.`);
    } catch (err) { noticeError(err); setDisabled(this.fix, false); }
  }
}

let dialog: OutlineAudit | null = null;
commands.add({
  id: 'font.outline_audit', title: 'Outline Audit...', icon: 'check', group: 'Font', enabled: () => projectStore.doc.open,
  summary: 'Look over every glyph for drawing problems, such as missing extremes, crossed or uneven handles, almost straight lines and needless points, and repair the kinds you tick.',
  run: () => { dialog ??= new OutlineAudit(); dialog.show(); },
});
