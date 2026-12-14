import { onShellMounted } from '../app';
import type { Note } from '../io/api';
import { docStore } from './doc-store';
import { el, patchList, q, setDisabled, setHidden, setText } from './dom';
import { icon } from './icons';
import { runCommand } from './run';

const VIEW = `<div class="ui-notes-head"><h1 class="ui-notes-title">Notes</h1><span class="ui-notes-count">0 notes</span><button class="ui-btn ui-notes-clear" type="button" disabled>${icon('clear')}<span>Clear</span></button></div>
<form class="ui-notes-add"><input class="ui-input" type="text" name="text" placeholder="Write a note and press Enter" aria-label="New note" autocomplete="off" maxlength="2000"><button class="ui-btn ui-btn-primary" type="submit">${icon('add')}<span>Add</span></button></form>
<div class="ui-notes-scroll"><ol class="ui-notes-list" aria-label="Notes"></ol><p class="ui-notes-empty">No notes yet. Add one above, from the palette, or ask an agent in the dock.</p></div>`;

const ROW = `<li class="ui-note-row"><span class="ui-note-text"></span><button class="ui-icon-btn ui-note-remove" type="button" title="Remove this note" aria-label="Remove this note">${icon('delete')}</button></li>`;

function slide(row: HTMLElement, by: number): void {
  row.classList.add('is-moving');
  row.style.transform = `translateY(${by}px)`;
  requestAnimationFrame(() => requestAnimationFrame(() => {
    row.classList.remove('is-moving');
    row.style.transform = '';
  }));
}

onShellMounted(({ hosts }) => {
  const main = hosts.main;
  main.innerHTML = VIEW;
  const list = q<HTMLOListElement>(main, '.ui-notes-list');
  const empty = q(main, '.ui-notes-empty');
  const count = q(main, '.ui-notes-count');
  const clear = q<HTMLButtonElement>(main, '.ui-notes-clear');
  const form = q<HTMLFormElement>(main, '.ui-notes-add');
  const input = q<HTMLInputElement>(form, 'input');
  const add = q<HTMLButtonElement>(form, 'button');

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    setDisabled(add, true);
    void runCommand('note.add', { text }).then((ok) => {
      setDisabled(add, false);
      if (ok && input.value.trim() === text) input.value = '';
      input.focus();
    });
  });

  list.addEventListener('click', (e) => {
    const button = (e.target as HTMLElement).closest<HTMLButtonElement>('.ui-note-remove');
    const id = button?.closest<HTMLElement>('.ui-note-row')?.dataset.key;
    if (button && id) void runCommand('note.remove', { id });
  });

  clear.addEventListener('click', () => { void runCommand('note.clear'); });

  docStore.onChange(({ doc, changed }) => {
    const before = new Map<HTMLElement, number>();
    for (const row of Array.from(list.children) as HTMLElement[]) before.set(row, row.getBoundingClientRect().top);
    patchList<Note>(list, doc.notes, {
      key: (n) => n.id,
      create: () => el(ROW),
      update: (node, n) => { if (changed.has(n.id)) setText(q(node, '.ui-note-text'), n.text); },
    });
    for (const [row, top] of before) {
      const by = row.isConnected ? top - row.getBoundingClientRect().top : 0;
      if (by) slide(row, by);
    }
    const n = doc.notes.length;
    setText(count, n === 1 ? '1 note' : `${n} notes`);
    setHidden(empty, n > 0);
    setDisabled(clear, n === 0);
  });
});
