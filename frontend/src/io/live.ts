import { socketUrl } from './api';

export interface DocEvent { type: 'doc'; revision: number; changed?: string[]; dirty?: boolean }
export type LiveEvent = DocEvent;
export type LinkState = 'idle' | 'connecting' | 'open' | 'closed';

const BACKOFF_MIN = 500;
const BACKOFF_MAX = 10000;

export class LiveChannel {
  private socket: WebSocket | null = null;
  private timer: number | undefined;
  private delay = BACKOFF_MIN;
  private wanted = false;
  private link: LinkState = 'idle';
  private readonly docListeners = new Set<(e: DocEvent) => void>();
  private readonly watchers = new Set<(s: LinkState) => void>();

  get state(): LinkState { return this.link; }

  connect(): void {
    this.wanted = true;
    if (this.socket || this.timer !== undefined) return;
    this.open();
  }

  close(): void {
    this.wanted = false;
    window.clearTimeout(this.timer);
    this.timer = undefined;
    const s = this.socket;
    this.socket = null;
    s?.close();
    this.setState('idle');
  }

  onDoc(fn: (e: DocEvent) => void): () => void {
    this.docListeners.add(fn);
    return () => { this.docListeners.delete(fn); };
  }

  private readonly typed = new Map<string, Set<(msg: Record<string, unknown>) => void>>();

  on(type: string, fn: (msg: Record<string, unknown>) => void): () => void {
    let set = this.typed.get(type);
    if (!set) { set = new Set(); this.typed.set(type, set); }
    set.add(fn);
    return () => { set.delete(fn); };
  }

  onState(fn: (s: LinkState) => void): () => void {
    this.watchers.add(fn);
    return () => { this.watchers.delete(fn); };
  }

  private setState(s: LinkState): void {
    if (this.link === s) return;
    this.link = s;
    for (const w of this.watchers) w(s);
  }

  private open(): void {
    this.timer = undefined;
    this.setState('connecting');
    let ws: WebSocket;
    try {
      ws = new WebSocket(socketUrl('/api/live'));
    } catch {
      this.retry();
      return;
    }
    this.socket = ws;
    ws.addEventListener('open', () => { this.delay = BACKOFF_MIN; this.setState('open'); });
    ws.addEventListener('message', (m) => this.receive(m.data));
    ws.addEventListener('close', () => {
      if (this.socket === ws) this.socket = null;
      this.setState('closed');
      this.retry();
    });
    ws.addEventListener('error', () => ws.close());
  }

  private retry(): void {
    if (!this.wanted || this.timer !== undefined) return;
    const wait = this.delay + Math.round(Math.random() * this.delay * 0.25);
    this.delay = Math.min(BACKOFF_MAX, this.delay * 2);
    this.timer = window.setTimeout(() => { if (this.wanted) this.open(); else this.timer = undefined; }, wait);
  }

  private receive(data: unknown): void {
    if (typeof data !== 'string') return;
    let msg: unknown;
    try { msg = JSON.parse(data); } catch { return; }
    if (!msg || typeof msg !== 'object') return;
    const m = msg as { type?: unknown; revision?: unknown; changed?: unknown; dirty?: unknown };
    if (typeof m.type === 'string' && m.type !== 'doc') for (const fn of this.typed.get(m.type) ?? []) fn(msg as Record<string, unknown>);
    if (m.type === 'doc' && typeof m.revision === 'number') {
      const changed = Array.isArray(m.changed) ? m.changed.filter((c): c is string => typeof c === 'string') : undefined;
      const e: DocEvent = { type: 'doc', revision: m.revision, changed, dirty: typeof m.dirty === 'boolean' ? m.dirty : undefined };
      for (const fn of this.docListeners) fn(e);
    }
  }
}

export const live = new LiveChannel();
