import { api } from '../../io/api';
import { commands } from '../commands';
import { Dialog } from '../dialogs';
import { el, patchList, q, setClass, setText } from '../dom';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';

interface Planned { name: string; unicode: string; kind: 'composite' | 'ligature' | 'copy' | 'empty'; parts?: string[]; from?: string; note?: string }
interface Result { made: Planned[]; counts: Record<string, number>; skipped: string[]; invalid: Array<{ name: string; note: string }>; dryRun: boolean }

const SAMPLE = 'aacute eacute ccedilla uni0108 f_f f_f_i a.sc A.alt one.tf';

const BODY = `<div class="ui-metrics-form">
<label class="ui-field">Glyph names<textarea class="ui-input" name="gnames" rows="4" spellcheck="false" placeholder="${SAMPLE}"></textarea></label>
<p class="ui-insp-note">Accented letters are built from their base and marks placed by anchors, ligatures from their parts, small caps (.sc) and alternates (.alt, .ss01, .tf) as copies to edit. Unicode values come from the names. Names the font has are skipped.</p>
<div class="ui-gen-head" aria-hidden="true"><span>Name</span><span>Unicode</span><span>Made as</span></div>
<div class="ui-gen-list" role="list" aria-label="Planned glyphs"></div>
<p class="ui-note" data-gnote aria-live="polite"></p></div>`;

const ROW = '<div class="ui-gen-row" role="listitem"><span class="ui-gen-name"></span><span class="ui-gen-code"></span><span class="ui-gen-what"></span></div>';

function what(p: Planned): string {
  if (p.kind === 'composite') return `${p.parts?.join(' + ')}`;
  if (p.kind === 'ligature') return `Ligature of ${p.parts?.join(' ')}`;
  if (p.kind === 'copy') return `Copy of ${p.from} to edit`;
  return p.note ? `Empty: ${p.note}` : 'Empty glyph';
}

class GenerateDialog extends Dialog {
  private readonly list: HTMLElement;
  private readonly note: HTMLElement;
  private readonly make: HTMLButtonElement;
  private timer = 0;

  constructor() {
    super('Generate Glyphs from Names', 'propose');
    this.body.append(el(BODY));
    this.list = q(this.body, '.ui-gen-list');
    this.note = q(this.body, '[data-gnote]');
    this.make = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button" disabled>Generate</button>');
    const close = el<HTMLButtonElement>('<button class="ui-btn" type="button">Close</button>');
    this.foot.append(close, this.make);
    close.addEventListener('click', () => this.close());
    this.make.addEventListener('click', () => void this.run(false));
    q(this.body, '[name="gnames"]').addEventListener('input', () => { window.clearTimeout(this.timer); this.timer = window.setTimeout(() => void this.run(true), 250); });
  }

  show(): void {
    this.open(q(this.body, '[name="gnames"]'));
    void this.run(true);
  }

  private names(): string { return q<HTMLTextAreaElement>(this.body, '[name="gnames"]').value.trim(); }

  private paint(r: Result | null): void {
    const rows = r ? r.made : [];
    patchList(this.list, rows, {
      key: (p) => p.name,
      create: () => el(ROW),
      update: (node, p) => {
        setText(q(node, '.ui-gen-name'), p.name);
        setText(q(node, '.ui-gen-code'), p.unicode ? `U+${p.unicode}` : '');
        setText(q(node, '.ui-gen-what'), what(p));
        setClass(node, 'is-empty', p.kind === 'empty');
      },
    });
  }

  private summary(r: Result, done: boolean): string {
    const c = r.counts;
    const parts = [['composite', 'composites'], ['ligature', 'ligatures'], ['copy', 'copies'], ['empty', 'empty']].filter(([k]) => c[k]).map(([k, label]) => `${c[k]} ${label}`);
    const head = r.made.length ? `${done ? 'Made' : 'Will make'} ${r.made.length}: ${parts.join(', ')}.` : 'Nothing to make.';
    const tail = [r.skipped.length ? `${r.skipped.length} already in the font` : '', r.invalid.length ? `${r.invalid.length} not valid names (${r.invalid.slice(0, 3).map((x) => x.name).join(', ')})` : ''].filter(Boolean).join('; ');
    return tail ? `${head} ${tail}.` : head;
  }

  private async run(dry: boolean): Promise<void> {
    const names = this.names();
    if (!names) { this.paint(null); setText(this.note, ''); this.make.disabled = true; return; }
    try {
      const r = await api.run('font.generate_glyphs', { names, dry_run: dry }) as { result: Result };
      if (names !== this.names()) return;
      this.paint(r.result);
      setText(this.note, this.summary(r.result, !dry));
      this.make.disabled = !dry || !r.result.made.length;
      if (!dry && r.result.made.length) notice(this.summary(r.result, true), 'ok');
    } catch (err) {
      if (dry) { setText(this.note, err instanceof Error ? err.message : String(err)); this.make.disabled = true; } else noticeError(err);
    }
  }
}

let dialog: GenerateDialog | null = null;
commands.add({
  id: 'font.generate_dialog', title: 'Generate Glyphs...', summary: 'Type or paste glyph names like aacute, a.sc, f_f_i, uni0108 or A.alt and make them: accented letters from components placed by anchors, ligatures from their parts, small caps and alternates as copies to edit, each with its Unicode value.',
  icon: 'add', group: 'Font', keys: 'Mod+Alt+G',
  enabled: () => projectStore.doc.open && projectStore.doc.kind === 'font', run: () => { dialog ??= new GenerateDialog(); dialog.show(); },
});
