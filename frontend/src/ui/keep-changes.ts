import { Dialog } from './dialogs';
import { el, setText } from './dom';
import { projectStore } from './project-store';

class KeepChanges extends Dialog {
  private readonly text = el<HTMLParagraphElement>('<p class="ui-note"></p>');
  private readonly save = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Save...</button>');
  private settle: ((go: 'save' | 'drop' | '') => void) | null = null;

  constructor() {
    super('Unsaved changes');
    const drop = el<HTMLButtonElement>('<button class="ui-btn" type="button">Open without Saving</button>');
    const cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>');
    this.body.append(this.text);
    this.foot.append(cancel, drop, this.save);
    cancel.addEventListener('click', () => this.close());
    drop.addEventListener('click', () => this.answer('drop'));
    this.save.addEventListener('click', () => this.answer('save'));
    this.onClose = () => this.answer('');
  }

  ask(opening: string): Promise<'save' | 'drop' | ''> {
    this.settle?.('');
    setText(this.text, `${projectStore.doc.name ?? 'The open project'} has changes that are not saved. Save them before ${opening} opens?`);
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

export async function mayReplace(opening: string, save: () => Promise<boolean>): Promise<boolean> {
  if (!projectStore.doc.open || !projectStore.doc.dirty) return true;
  dialog ??= new KeepChanges();
  const go = await dialog.ask(opening);
  return go === 'save' ? save() : go === 'drop';
}
