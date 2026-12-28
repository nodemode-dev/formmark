import { api } from '../io/api';
import { Dialog } from './dialogs';
import { el, setText } from './dom';
import { noticeError } from './notice';

export interface Go { discard: boolean }

class KeepChanges extends Dialog {
  private readonly text = el<HTMLParagraphElement>('<p class="ui-note ui-ask-text"></p>');
  private readonly save = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Save...</button>');
  private readonly drop = el<HTMLButtonElement>('<button class="ui-btn" type="button">Open without Saving</button>');
  private settle: ((go: 'save' | 'drop' | '') => void) | null = null;

  constructor() {
    super('Unsaved changes');
    const cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>');
    this.body.append(this.text);
    this.foot.append(cancel, this.drop, this.save);
    cancel.addEventListener('click', () => this.close());
    this.drop.addEventListener('click', () => this.answer('drop'));
    this.save.addEventListener('click', () => this.answer('save'));
    this.onClose = () => this.answer('');
  }

  ask(text: string, drop: string): Promise<'save' | 'drop' | ''> {
    this.settle?.('');
    setText(this.text, text);
    setText(this.drop, drop);
    this.open(this.save);
    return new Promise((done) => { this.settle = done; });
  }

  private answer(go: 'save' | 'drop' | ''): void {
    const done = this.settle;
    this.settle = null;
    this.close();
    done?.(go);
  }
}

let dialog: KeepChanges | null = null;

async function mayLeave(before: string, drop: string, save: () => Promise<boolean>): Promise<Go | null> {
  try {
    const doc = await api.doc();
    if (!doc.open || !doc.dirty) return { discard: false };
    dialog ??= new KeepChanges();
    const go = await dialog.ask(`${doc.name ?? 'The open project'} has changes that are not saved. Save them before ${before}?`, drop);
    if (go === 'drop') return { discard: true };
    return go === 'save' && (await save()) ? { discard: false } : null;
  } catch (err) {
    noticeError(err);
    return null;
  }
}

export const mayReplace = (opening: string, save: () => Promise<boolean>): Promise<Go | null> => mayLeave(`${opening} opens`, 'Open without Saving', save);
export const mayClose = (save: () => Promise<boolean>): Promise<Go | null> => mayLeave('it closes', 'Close without Saving', save);
