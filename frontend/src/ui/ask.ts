import { api, ApiError } from '../io/api';
import { Dialog } from './dialogs';
import { el, setText } from './dom';

class Question extends Dialog {
  private readonly text = el<HTMLParagraphElement>('<p class="ui-note ui-ask-text"></p>');
  private readonly cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>');
  private readonly go = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button"></button>');
  private settle: ((go: boolean) => void) | null = null;

  constructor() {
    super('Question');
    this.body.append(this.text);
    this.foot.append(this.cancel, this.go);
    this.cancel.addEventListener('click', () => this.close());
    this.go.addEventListener('click', () => this.answer(true));
    this.onClose = () => this.answer(false);
  }

  ask(title: string, text: string, yes: string): Promise<boolean> {
    this.answer(false);
    this.setTitle(title);
    setText(this.text, text);
    setText(this.go, yes);
    this.open(this.cancel);
    return new Promise((done) => { this.settle = done; });
  }

  private answer(go: boolean): void {
    const done = this.settle;
    this.settle = null;
    this.close();
    done?.(go);
  }
}

let question: Question | null = null;

export function askFirst(title: string, text: string, yes: string): Promise<boolean> {
  question ??= new Question();
  return question.ask(title, text, yes);
}

export async function runAsking(name: string, params: Record<string, unknown> = {}): Promise<unknown> {
  try {
    return await api.run(name, params);
  } catch (err) {
    if (!(err instanceof ApiError) || !err.there) throw err;
    if (!(await askFirst('Replace what is there?', `${err.there.fact} This cannot be undone.`, 'Replace'))) return null;
    return api.run(name, { ...params, [err.there.param]: true });
  }
}
