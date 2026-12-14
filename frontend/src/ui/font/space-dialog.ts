import { api } from '../../io/api';
import { Dialog } from '../dialogs';
import { el, escapeHtml, q, setText } from '../dom';
import { noticeError } from '../notice';

interface Proposal { name: string; reference: string; left: number | null; right: number | null; newLeft: number | null; newRight: number | null }

class SpaceDialog extends Dialog {
  private rows: Proposal[] = [];
  constructor() {
    super('Propose Spacing', 'propose');
    this.body.append(el(`<div class="ui-metrics-form"><label class="ui-field">Glyphs<textarea class="ui-input" name="snames" rows="2" spellcheck="false"></textarea></label>
<div class="ui-fontinfo-grid"><label class="ui-field">Reference (blank picks H, n or zero per glyph)<input class="ui-input" name="sref" autocomplete="off" spellcheck="false"></label><label class="ui-field">Depth, share of the x-height<input class="ui-input" name="sdepth" inputmode="decimal" value="0.15"></label></div>
<p class="ui-insp-note">The white space beside each glyph is measured in slices, limited to the depth, and matched to the reference. Nothing changes until you apply.</p>
<div class="ui-prop-list" role="list"></div><p class="ui-note" aria-live="polite"></p></div>`));
    const run = el<HTMLButtonElement>('<button class="ui-btn" type="button">Propose</button>');
    const apply = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Apply Checked</button>');
    this.foot.append(run, apply);
    run.addEventListener('click', () => void this.propose());
    apply.addEventListener('click', () => void this.apply());
  }

  show(names: string[]): void {
    q<HTMLTextAreaElement>(this.body, '[name="snames"]').value = names.join(' ');
    q(this.body, '.ui-prop-list').replaceChildren();
    setText(q(this.body, '.ui-note'), '');
    this.open();
    void this.propose();
  }

  private async propose(): Promise<void> {
    const params: Record<string, unknown> = { names: q<HTMLTextAreaElement>(this.body, '[name="snames"]').value };
    const ref = q<HTMLInputElement>(this.body, '[name="sref"]').value.trim();
    const depth = Number(q<HTMLInputElement>(this.body, '[name="sdepth"]').value.replace(',', '.'));
    if (ref) params.reference = ref;
    if (Number.isFinite(depth) && depth > 0) params.depth = depth;
    try {
      const r = await api.run('assist.space', params) as { result: { proposals: Proposal[] } };
      this.rows = r.result.proposals;
      q(this.body, '.ui-prop-list').replaceChildren(...this.rows.map((p, i) => el(`<label class="ui-prop-row ui-prop-space" role="listitem"><input type="checkbox" data-i="${i}"${p.newLeft !== null && (p.newLeft !== p.left || p.newRight !== p.right) ? ' checked' : ''}${p.newLeft === null ? ' disabled' : ''}>
<span>${escapeHtml(p.name)}</span><span>${p.left ?? ''} to ${p.newLeft ?? 'no ink'}</span><span>${p.right ?? ''} to ${p.newRight ?? ''}</span></label>`)));
      setText(q(this.body, '.ui-note'), `${this.rows.length} glyphs measured.`);
    } catch (err) { noticeError(err); }
  }

  private async apply(): Promise<void> {
    const picked = [...this.body.querySelectorAll<HTMLInputElement>('.ui-prop-row input:checked')].map((b) => this.rows[Number(b.dataset.i)]);
    let done = 0;
    for (const p of picked) {
      if (p.newLeft === null || p.newRight === null) continue;
      try { await api.run('glyph.set_metrics', { names: p.name, left: p.newLeft, right: p.newRight }); done++; } catch (err) { noticeError(err); break; }
    }
    setText(q(this.body, '.ui-note'), `Spaced ${done} glyphs; each is one undo step.`);
  }
}

let dialog: SpaceDialog | null = null;
export function proposeSpacing(names: string[]): void { (dialog ??= new SpaceDialog()).show(names); }
