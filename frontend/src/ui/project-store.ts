import { api, onStanding, type GlyphPreview, type GlyphSummary, type ProjectDoc } from '../io/api';
import { live, type DocEvent } from '../io/live';

export type ChangeKind = 'all' | 'glyphs' | 'meta' | 'previews' | 'type';
export interface ProjectChange { doc: ProjectDoc; kind: ChangeKind; names: Set<string> }

const GLYPH_PATH = /^masters\/\d+\/glyphs\/(.+)$/;
const TYPE_PATH = /^(masters\/\d+\/kerning(\/.*)?|groups(\/.*)?|features|fea)$/;
const BATCH = 200;
const EXPECT_MS = 250;
const EMPTY: ProjectDoc = { open: false, revision: -1 };

export class ProjectStore {
  private current: ProjectDoc = EMPTY;
  private index = new Map<string, number>();
  private readonly previews = new Map<string, GlyphPreview>();
  private readonly wanted = new Set<string>();
  private wantTimer = 0;
  private loading = false;
  private again = false;
  private readonly listeners = new Set<(change: ProjectChange) => void>();
  private readonly failures = new Set<(err: unknown) => void>();

  private chosen = '';

  get doc(): ProjectDoc { return this.current; }

  get master(): string { return this.chosen; }

  setMaster(name: string): void {
    const masters = this.current.masters ?? [];
    const next = masters[0]?.name === name ? '' : name;
    if (next === this.chosen || (next && !masters.some((m) => m.name === next))) return;
    this.chosen = next;
    this.previews.clear();
    this.emit('all', new Set((this.current.glyphs ?? []).map((g) => g.name)));
  }

  preview(name: string): GlyphPreview | undefined { return this.previews.get(name); }

  onChange(fn: (change: ProjectChange) => void): () => void {
    this.listeners.add(fn);
    return () => { this.listeners.delete(fn); };
  }

  onFailure(fn: (err: unknown) => void): () => void {
    this.failures.add(fn);
    return () => { this.failures.delete(fn); };
  }

  start(): void {
    live.onDoc((e) => this.event(e));
    onStanding((revision) => {
      window.setTimeout(() => { if (this.current.revision < revision) void this.load(); }, EXPECT_MS);
    });
    live.onState((s) => { if (s === 'open') void this.load(); });
    void this.load();
  }

  want(names: string[]): void {
    for (const n of names) if (!this.previews.has(n)) this.wanted.add(n);
    if (!this.wanted.size || this.wantTimer) return;
    this.wantTimer = window.setTimeout(() => { this.wantTimer = 0; void this.fetchWanted(); }, 0);
  }

  private emit(kind: ChangeKind, names: Set<string> = new Set()): void {
    for (const fn of this.listeners) fn({ doc: this.current, kind, names });
  }

  private event(e: DocEvent): void {
    if (e.revision === this.current.revision) {
      if (e.changed?.includes('path') || (e.dirty !== undefined && e.dirty !== this.current.dirty)) void this.load();
      return;
    }
    if (this.current.open && e.revision === this.current.revision + 1 && e.changed?.length && e.changed.every((p) => TYPE_PATH.test(p))) {
      this.current = { ...this.current, revision: e.revision, dirty: e.dirty ?? this.current.dirty };
      this.emit('type', new Set(e.changed));
      return;
    }
    const names = new Set<string>();
    const onlyGlyphs = this.current.open && e.revision === this.current.revision + 1 && !!e.changed?.length
      && e.changed.every((p) => { const m = GLYPH_PATH.exec(p); if (m) names.add(m[1]); return !!m; });
    if (!onlyGlyphs) { void this.load(); return; }
    void this.patch(e, this.withUsers(names));
  }

  private withUsers(names: Set<string>): Set<string> {
    const all = new Set(names);
    const glyphs = this.current.glyphs ?? [];
    let grew = true;
    while (grew) {
      grew = false;
      for (const g of glyphs) {
        if (!all.has(g.name) && g.components?.some((b) => all.has(b))) { all.add(g.name); grew = true; }
      }
    }
    return all;
  }

  private async patch(e: DocEvent, names: Set<string>): Promise<void> {
    let reply: { revision: number; glyphs: Record<string, GlyphPreview> };
    try {
      reply = await api.previews([...names], this.chosen);
    } catch {
      void this.load();
      return;
    }
    if (reply.revision !== e.revision || !this.current.glyphs) { void this.load(); return; }
    for (const name of names) {
      const fresh = reply.glyphs[name];
      const at = this.index.get(name);
      if (!fresh || at === undefined) { void this.load(); return; }
      this.current.glyphs[at] = summaryOf(fresh);
      this.previews.set(name, fresh);
    }
    this.current = { ...this.current, revision: e.revision, dirty: e.dirty ?? this.current.dirty };
    this.emit('glyphs', names);
  }

  async load(): Promise<void> {
    if (this.loading) { this.again = true; return; }
    this.loading = true;
    try {
      do {
        this.again = false;
        let next: ProjectDoc;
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

  private apply(next: ProjectDoc): void {
    const cur = this.current;
    if (next.revision === cur.revision && next.open === cur.open && next.path === cur.path && next.dirty === cur.dirty
      && (next.recent ?? []).join('\n') === (cur.recent ?? []).join('\n')) return;
    if (next.revision === cur.revision && next.open === cur.open) {
      this.current = { ...cur, path: next.path, dirty: next.dirty, recent: next.recent, restored: next.restored };
      this.emit('meta');
      return;
    }
    const before = new Map((this.current.glyphs ?? []).map((g) => [g.name, g]));
    const changed = new Set<string>();
    for (const g of next.glyphs ?? []) {
      const was = before.get(g.name);
      if (!was || !sameSummary(was, g)) changed.add(g.name);
    }
    if (next.revision !== this.current.revision) this.previews.clear();
    if (this.chosen && !(next.masters ?? []).some((m) => m.name === this.chosen)) this.chosen = '';
    this.current = next;
    this.index = new Map((next.glyphs ?? []).map((g, i) => [g.name, i]));
    const started = performance.now();
    this.emit('all', changed);
    performance.measure('formmark:project-paint', { start: started, detail: next.glyphs?.length ?? 0 });
  }

  private async fetchWanted(): Promise<void> {
    for (const n of this.wanted) if (!this.index.has(n) || this.previews.has(n)) this.wanted.delete(n);
    const names = [...this.wanted].slice(0, BATCH);
    for (const n of names) this.wanted.delete(n);
    if (this.wanted.size) this.want([]);
    if (!names.length) return;
    try {
      const reply = await api.previews(names, this.chosen);
      if (reply.revision !== this.current.revision) return;
      const got = new Set<string>();
      for (const [name, p] of Object.entries(reply.glyphs)) { this.previews.set(name, p); got.add(name); }
      this.emit('previews', got);
    } catch {
      return;
    }
  }
}

function summaryOf(p: GlyphPreview): GlyphSummary {
  return { name: p.name, unicodes: p.unicodes, width: p.width, contours: p.contours, points: p.points, components: p.components };
}

function sameSummary(a: GlyphSummary, b: GlyphSummary): boolean {
  return a.width === b.width && a.contours === b.contours && a.points === b.points
    && a.unicodes.join() === b.unicodes.join() && a.components.join() === b.components.join();
}

export const projectStore = new ProjectStore();
