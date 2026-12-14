import type { CatalogueCommand } from '../io/catalogue';
import { Dialog } from './dialogs';
import { el, setHidden, setText } from './dom';

const MAX_LINES = 400;

function lines(value: unknown, indent = ''): string[] {
  if (value === null || value === undefined || value === '') return [`${indent}nothing`];
  if (typeof value !== 'object') return [`${indent}${String(value)}`];
  const nested = (v: unknown): boolean => typeof v === 'object' && v !== null;
  if (Array.isArray(value)) {
    if (!value.length) return [`${indent}none`];
    return value.flatMap((v, i) => (nested(v) ? [`${indent}${i + 1}.`, ...lines(v, `${indent}  `)] : [`${indent}${i + 1}. ${String(v)}`]));
  }
  const entries = Object.entries(value);
  if (!entries.length) return [`${indent}nothing`];
  return entries.flatMap(([k, v]) => (nested(v) ? [`${indent}${k}:`, ...lines(v, `${indent}  `)] : [`${indent}${k}: ${String(v)}`]));
}

class AnswerDialog extends Dialog {
  private readonly summary = el<HTMLParagraphElement>('<p class="ui-note"></p>');
  private readonly text = el<HTMLPreElement>('<pre class="ui-answer" tabindex="0"></pre>');

  constructor() {
    super('Answer');
    const close = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Close</button>');
    close.addEventListener('click', () => this.close());
    this.body.append(this.summary, this.text);
    this.foot.append(close);
  }

  show(cmd: CatalogueCommand, result: unknown): void {
    this.setTitle(cmd.title);
    setText(this.summary, cmd.summary);
    setHidden(this.summary, !cmd.summary);
    const all = lines(result);
    const shown = all.length > MAX_LINES ? [...all.slice(0, MAX_LINES), `and ${all.length - MAX_LINES} more lines`] : all;
    setText(this.text, shown.join('\n'));
    this.open(this.text);
  }
}

let dialog: AnswerDialog | null = null;

export function showAnswer(cmd: CatalogueCommand, reply: unknown): void {
  const result = reply && typeof reply === 'object' && 'result' in reply ? (reply as { result: unknown }).result : reply;
  window.setTimeout(() => {
    dialog ??= new AnswerDialog();
    dialog.show(cmd, result);
  }, 0);
}
