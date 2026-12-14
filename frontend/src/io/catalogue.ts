import { api } from './api';

export interface CommandParam { name: string; type: string; summary: string; required: boolean; maxLength?: number }
export interface CatalogueCommand { name: string; title: string; summary: string; params: CommandParam[]; readOnly: boolean }

type Raw = Record<string, unknown>;

const text = (v: unknown): string => (typeof v === 'string' ? v : '');

function param(name: string, raw: unknown, required: boolean): CommandParam {
  if (typeof raw === 'string') return { name, type: raw, summary: '', required };
  const r = (raw && typeof raw === 'object' ? raw : {}) as Raw;
  return {
    name,
    type: text(r.type) || 'string',
    summary: text(r.summary) || text(r.description),
    required: typeof r.required === 'boolean' ? r.required : required,
    ...(typeof r.maxLength === 'number' ? { maxLength: r.maxLength } : {}),
  };
}

function params(raw: unknown): CommandParam[] {
  if (Array.isArray(raw)) {
    return raw.flatMap((p) => {
      if (typeof p === 'string') return [param(p, 'string', true)];
      const name = text((p as Raw | null)?.name);
      return name ? [param(name, p, true)] : [];
    });
  }
  if (!raw || typeof raw !== 'object') return [];
  const r = raw as Raw;
  if (r.properties && typeof r.properties === 'object') {
    const needed = new Set(Array.isArray(r.required) ? r.required.filter((x): x is string => typeof x === 'string') : []);
    return Object.entries(r.properties as Raw).map(([name, p]) => param(name, p, needed.has(name)));
  }
  return Object.entries(r).map(([name, p]) => param(name, p, true));
}

function command(raw: unknown): CatalogueCommand | null {
  if (!raw || typeof raw !== 'object') return null;
  const r = raw as Raw;
  const name = text(r.name);
  if (!name) return null;
  return {
    name,
    title: text(r.title) || name,
    summary: text(r.summary) || text(r.description),
    params: params(r.params),
    readOnly: r.read_only === true || r.readOnly === true,
  };
}

export class Catalogue {
  private list: CatalogueCommand[] = [];
  private readonly listeners = new Set<(list: CatalogueCommand[]) => void>();
  private loading: Promise<void> | null = null;

  all(): CatalogueCommand[] { return this.list; }

  find(name: string): CatalogueCommand | undefined { return this.list.find((c) => c.name === name); }

  onChange(fn: (list: CatalogueCommand[]) => void): () => void {
    this.listeners.add(fn);
    return () => { this.listeners.delete(fn); };
  }

  refresh(): Promise<void> {
    if (this.loading) return this.loading;
    this.loading = api.commands().then((raw) => {
      const items = Array.isArray(raw) ? raw : ((raw as Raw | null)?.commands ?? []);
      const next = (Array.isArray(items) ? items : []).map(command).filter((c): c is CatalogueCommand => c !== null);
      if (JSON.stringify(next) === JSON.stringify(this.list)) return;
      this.list = next;
      for (const fn of this.listeners) fn(this.list);
    }, () => undefined).finally(() => { this.loading = null; });
    return this.loading;
  }
}

export const catalogue = new Catalogue();
