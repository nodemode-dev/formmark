import { api } from '../../io/api';
import { commands } from '../commands';
import { Dialog } from '../dialogs';
import { el, q, setText } from '../dom';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';

const PICKS: Array<[string, Record<string, string>]> = [
  ['Figures', { category: 'Number' }], ['Lowercase Latin', { category: 'Letter', script: 'latin', search: '' }], ['Punctuation', { category: 'Punctuation' }],
  ['Greek', { script: 'greek' }], ['Cyrillic', { script: 'cyrillic' }], ['Arabic', { script: 'arabic' }], ['Marked glyphs', { mark: 'any' }],
];

const BODY = `<div class="ui-metrics-form">
<label class="ui-field">Glyphs<textarea class="ui-input" name="mnames" rows="3" spellcheck="false" placeholder="n o p, or pick a group"></textarea></label>
<label class="ui-field">Fill with<select class="ui-input" name="mpick"><option value="">A group of glyphs</option>${PICKS.map(([n], i) => `<option value="${i}">${n}</option>`).join('')}</select></label>
<div class="ui-fontinfo-grid"><label class="ui-field">Left<input class="ui-input" name="mleft" inputmode="decimal"></label><label class="ui-field">Right<input class="ui-input" name="mright" inputmode="decimal"></label><label class="ui-field">Width<input class="ui-input" name="mwidth" inputmode="decimal"></label></div>
<label class="ui-check"><input type="checkbox" name="mdelta">Add to each glyph's values instead of setting them</label>
<label class="ui-check"><input type="checkbox" name="mall" checked>Every master</label>
<p class="ui-note" aria-live="polite"></p></div>`;

class MetricsDialog extends Dialog {
  private readonly note: HTMLElement;
  constructor() {
    super('Sidebearings and Widths', 'metrics');
    this.body.append(el(BODY));
    this.note = q(this.body, '.ui-note');
    const tab = el<HTMLButtonElement>('<button class="ui-btn" type="button" title="Give the glyphs one shared width, centring each">Make Tabular</button>');
    const apply = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Apply</button>');
    this.foot.append(tab, apply);
    q(this.body, '[name="mpick"]').addEventListener('change', (e) => void this.pick(e.target as HTMLSelectElement));
    apply.addEventListener('click', () => void this.apply());
    tab.addEventListener('click', () => void this.tabular());
  }

  show(): void {
    const sel = document.querySelector<HTMLElement>('.ui-cell.is-selected')?.dataset.key;
    const names = q<HTMLTextAreaElement>(this.body, '[name="mnames"]');
    if (sel && !names.value.trim()) names.value = sel;
    setText(this.note, '');
    this.open();
  }

  private field(name: string): string { return q<HTMLInputElement>(this.body, `[name="${name}"]`).value.trim(); }

  private async pick(sel: HTMLSelectElement): Promise<void> {
    const at = PICKS[Number(sel.value)];
    sel.value = '';
    if (!at) return;
    try {
      const r = await api.run('font.glyphs', at[1]) as { result: { glyphs: Array<{ name: string }> } };
      let names = r.result.glyphs.map((g) => g.name);
      if (at[0] === 'Lowercase Latin') names = names.filter((n) => /^[a-z]/.test(n));
      if (at[0] === 'Figures') names = names.filter((n) => /^(zero|one|two|three|four|five|six|seven|eight|nine)(\.|$)/.test(n));
      q<HTMLTextAreaElement>(this.body, '[name="mnames"]').value = names.join(' ');
      setText(this.note, `${names.length} glyphs.`);
    } catch (err) { noticeError(err); }
  }

  private names(): string { return q<HTMLTextAreaElement>(this.body, '[name="mnames"]').value.trim(); }

  private async apply(): Promise<void> {
    const params: Record<string, unknown> = { names: this.names(), delta: q<HTMLInputElement>(this.body, '[name="mdelta"]').checked, all_masters: q<HTMLInputElement>(this.body, '[name="mall"]').checked };
    for (const [k, f] of [['left', 'mleft'], ['right', 'mright'], ['width', 'mwidth']] as const) {
      const v = this.field(f);
      if (v !== '' && Number.isFinite(Number(v))) params[k] = Number(v);
    }
    if (!params.names) { setText(this.note, 'Name at least one glyph.'); return; }
    try {
      const r = await api.run('glyph.set_metrics', params) as { result: { glyphs: number; followed?: string[] } };
      const followed = r.result.followed?.length ? `, and ${r.result.followed.length} that follow them by metrics keys` : '';
      setText(this.note, `Changed ${r.result.glyphs} glyphs${followed}.`);
    } catch (err) { noticeError(err); }
  }

  private async tabular(): Promise<void> {
    const width = this.field('mwidth');
    const params: Record<string, unknown> = { names: this.names(), all_masters: q<HTMLInputElement>(this.body, '[name="mall"]').checked };
    if (width !== '' && Number.isFinite(Number(width))) params.width = Number(width);
    if (!params.names) { setText(this.note, 'Name at least one glyph.'); return; }
    try {
      const r = await api.run('font.set_tabular', params) as { result: { width: number } };
      setText(this.note, `All now ${r.result.width} units wide.`);
    } catch (err) { noticeError(err); }
  }
}

let dialog: MetricsDialog | null = null;
commands.add({
  id: 'font.metrics_dialog', title: 'Sidebearings and Widths...', summary: 'Set or add to the left and right sidebearings and widths of many glyphs at once, or give figures one tabular width.', icon: 'glyph', group: 'Font', keys: 'Mod+Alt+M',
  enabled: () => projectStore.doc.open && projectStore.doc.kind === 'font', run: () => { dialog ??= new MetricsDialog(); dialog.show(); },
});
