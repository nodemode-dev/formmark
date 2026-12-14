import { api } from '../../io/api';
import { el, escapeHtml, patchList, q, setText } from '../dom';
import { icon } from '../icons';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';

interface Group { name: string; side: 'left' | 'right'; members: string[] }

const PANE = `<div class="ui-kg">
<aside class="ui-kg-glyphs"><input class="ui-input" name="gsearch" placeholder="Find glyphs" autocomplete="off" spellcheck="false" aria-label="Find glyphs">
<p class="ui-insp-note">Drag a glyph onto a group, or onto New group.</p><div class="ui-kg-palette" role="list"></div></aside>
<section class="ui-kg-side" data-side="left"><h3 class="ui-insp-head">Left side groups</h3><p class="ui-insp-note">Used when the glyph comes second, after another glyph.</p><div class="ui-kg-list"></div></section>
<section class="ui-kg-side" data-side="right"><h3 class="ui-insp-head">Right side groups</h3><p class="ui-insp-note">Used when the glyph comes first, before another glyph.</p><div class="ui-kg-list"></div></section></div>`;

export class KernGroups {
  private groups: Group[] = [];
  private timer = 0;
  private loaded = false;

  constructor(private readonly root: HTMLElement) {
    root.append(el(PANE));
    root.addEventListener('input', (e) => { if ((e.target as HTMLInputElement).name === 'gsearch') this.palette(); });
    root.addEventListener('dragstart', (e) => {
      const chip = (e.target as HTMLElement).closest<HTMLElement>('[data-glyph]');
      if (chip && e.dataTransfer) { e.dataTransfer.setData('application/x-formmark-glyph', chip.dataset.glyph!); e.dataTransfer.setData('text/plain', chip.dataset.glyph!); e.dataTransfer.effectAllowed = 'copyMove'; }
    });
    root.addEventListener('dragover', (e) => { const t = (e.target as HTMLElement).closest('[data-drop]'); if (t) { e.preventDefault(); t.classList.add('is-over'); } });
    root.addEventListener('dragleave', (e) => (e.target as HTMLElement).closest('[data-drop]')?.classList.remove('is-over'));
    root.addEventListener('drop', (e) => this.drop(e));
    root.addEventListener('click', (e) => this.click(e));
    root.addEventListener('dblclick', (e) => this.rename(e));
  }

  show(): void { if (!this.loaded) void this.load(); }

  later(): void {
    if (this.root.hidden) { this.loaded = false; return; }
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.load(), 150);
  }

  private async load(): Promise<void> {
    try {
      const r = await api.run('kern.groups', {}) as { result: { groups: Group[] } };
      this.groups = r.result.groups;
      this.loaded = true;
      this.paintSide('left');
      this.paintSide('right');
      this.palette();
    } catch (err) { noticeError(err); }
  }

  private palette(): void {
    const box = q(this.root, '.ui-kg-palette');
    const find = q<HTMLInputElement>(this.root, '[name="gsearch"]').value.trim().toLowerCase();
    const names = (projectStore.doc.glyphs ?? []).map((g) => g.name).filter((n) => !find || n.toLowerCase().includes(find)).slice(0, 400);
    patchList(box, names, {
      key: (n) => n,
      create: (n) => el(`<span class="ui-kg-chip" draggable="true" role="listitem" data-glyph="${escapeHtml(n)}">${escapeHtml(n)}</span>`),
      update: () => undefined,
    });
  }

  private paintSide(side: 'left' | 'right'): void {
    const list = q(this.root, `[data-side="${side}"] .ui-kg-list`);
    const groups: Array<Group | null> = [...this.groups.filter((g) => g.side === side), null];
    patchList(list, groups, {
      key: (g) => (g ? `g:${g.name}` : 'new'),
      create: (g) => g
        ? el(`<div class="ui-kg-card" data-drop="${side}" data-group="${escapeHtml(g.name)}"><div class="ui-kg-name" title="Double-click to rename">@${escapeHtml(g.name)}</div><div class="ui-kg-members"></div></div>`)
        : el(`<div class="ui-kg-card ui-kg-new" data-drop="${side}" data-group=""><div class="ui-kg-name">New group</div><div class="ui-insp-note">Drop a glyph here; the group takes its name.</div></div>`),
      update: (node, g) => {
        if (!g) return;
        patchList(q(node, '.ui-kg-members'), g.members, {
          key: (m) => m,
          create: (m) => el(`<span class="ui-kg-chip" draggable="true" data-glyph="${escapeHtml(m)}">${escapeHtml(m)}<button class="ui-kg-x" type="button" aria-label="Take ${escapeHtml(m)} out" data-remove="${escapeHtml(m)}">${icon('close')}</button></span>`),
          update: () => undefined,
        });
      },
    });
  }

  private async drop(e: DragEvent): Promise<void> {
    const card = (e.target as HTMLElement).closest<HTMLElement>('[data-drop]');
    const glyph = e.dataTransfer?.getData('application/x-formmark-glyph');
    if (!card || !glyph) return;
    e.preventDefault();
    card.classList.remove('is-over');
    const side = card.dataset.drop!;
    const name = card.dataset.group || glyph.split('.')[0];
    try { await api.run('kern.group', { side, name, glyphs: glyph }); } catch (err) { noticeError(err); }
  }

  private async click(e: Event): Promise<void> {
    const x = (e.target as HTMLElement).closest<HTMLElement>('[data-remove]');
    if (!x) return;
    const card = x.closest<HTMLElement>('[data-group]')!;
    try { await api.run('kern.group', { side: card.dataset.drop!, name: card.dataset.group!, glyphs: x.dataset.remove!, remove: true }); } catch (err) { noticeError(err); }
  }

  private rename(e: Event): void {
    const head = (e.target as HTMLElement).closest<HTMLElement>('.ui-kg-name');
    const card = head?.closest<HTMLElement>('[data-group]');
    if (!head || !card?.dataset.group) return;
    const old = card.dataset.group;
    const input = el<HTMLInputElement>(`<input class="ui-input" value="${escapeHtml(old)}" aria-label="Group name">`);
    head.replaceChildren(input);
    input.focus();
    input.select();
    const done = (save: boolean): void => {
      const name = input.value.trim();
      setText(head, `@${old}`);
      if (save && name && name !== old) void api.run('kern.rename_group', { side: card.dataset.drop!, name: old, new_name: name }).catch(noticeError);
    };
    input.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') done(true); if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); done(false); } });
    input.addEventListener('blur', () => { if (input.isConnected) done(true); });
  }
}
