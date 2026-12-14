import { api, type Note, type NotesDoc } from '../io/api';
import { live } from '../io/live';

export interface DocChange { doc: NotesDoc; changed: Set<string>; removed: Set<string> }

export class DocStore {
  private current: NotesDoc = { notes: [], revision: -1 };
  private loading = false;
  private again = false;
  private readonly listeners = new Set<(change: DocChange) => void>();
  private readonly failures = new Set<(err: unknown) => void>();

  get doc(): NotesDoc { return this.current; }

  onChange(fn: (change: DocChange) => void): () => void {
    this.listeners.add(fn);
    return () => { this.listeners.delete(fn); };
  }

  onFailure(fn: (err: unknown) => void): () => void {
    this.failures.add(fn);
    return () => { this.failures.delete(fn); };
  }

  start(): void {
    live.onDoc((e) => { if (e.revision !== this.current.revision) void this.load(); });
    live.onState((s) => { if (s === 'open') void this.load(); });
    void this.load();
  }

  async load(): Promise<void> {
    if (this.loading) { this.again = true; return; }
    this.loading = true;
    try {
      do {
        this.again = false;
        let next: NotesDoc;
        try {
          next = await api.doc();
        } catch (err) {
          for (const fn of this.failures) fn(err);
          return;
        }
        this.apply(next);
      } while (this.again);
    } finally {
      this.loading = false;
    }
  }

  private apply(next: NotesDoc): void {
    const before = new Map<string, Note>(this.current.notes.map((n) => [n.id, n]));
    const changed = new Set<string>();
    for (const n of next.notes) if (before.get(n.id)?.text !== n.text) changed.add(n.id);
    const removed = new Set<string>();
    const after = new Set(next.notes.map((n) => n.id));
    for (const id of before.keys()) if (!after.has(id)) removed.add(id);
    const reordered = next.notes.some((n, i) => this.current.notes[i]?.id !== n.id);
    if (next.revision === this.current.revision && !changed.size && !removed.size && !reordered) return;
    this.current = { notes: next.notes.slice(), revision: next.revision };
    for (const fn of this.listeners) fn({ doc: this.current, changed, removed });
  }
}

export const docStore = new DocStore();
