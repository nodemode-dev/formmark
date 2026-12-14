import type { ConsentChoice, ConsentRequest, StoredChoice, StoredChoiceState } from '../dock/adapter';
import { call } from './api';
import { live } from './live';

interface Question { id: string; tool: string; what: string; lines: string[]; client: string; wait: number; always: boolean }

const ALWAYS_NOTE = 'Always allows this tool only, for every outside agent, until you choose Ask me each time.';
interface AgentsState { choice?: unknown; sealBroken?: unknown }

const adders: Array<(r: ConsentRequest) => void> = [];
const withdrawers: Array<(id: string) => void> = [];
const early: ConsentRequest[] = [];
const open = new Map<string, ConsentRequest>();

const text = (v: unknown): string => (typeof v === 'string' ? v : '');

function drop(id: string): void {
  if (!open.delete(id)) return;
  const at = early.findIndex((r) => r.id === id);
  if (at >= 0) early.splice(at, 1);
  for (const w of withdrawers) w(id);
}

function arrive(q: Question): void {
  if (!q.id || open.has(q.id)) return;
  const request: ConsentRequest = {
    id: q.id,
    agent: q.client,
    what: q.what || (q.tool ? `use ${q.tool.replace(/_/g, ' ')}` : 'change your project'),
    ...(q.lines.length || q.always ? { notes: [...q.lines, ...(q.always ? [ALWAYS_NOTE] : [])] } : {}),
    offers: q.always ? ['deny', 'once', 'always'] : ['deny', 'once'],
    always: 'all',
    escape: 'deny',
    ...(q.wait > 0 ? { expires: Date.now() + q.wait * 1000 } : {}),
  };
  open.set(q.id, request);
  if (adders.length) for (const add of adders) add(request);
  else early.push(request);
}

const lines = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : []);
const question = (m: Record<string, unknown>): Question => ({ id: text(m.id), tool: text(m.tool), what: text(m.what), lines: lines(m.lines), client: text(m.client), wait: typeof m.wait === 'number' ? m.wait : 0, always: m.always === true });

async function recover(): Promise<void> {
  let list: Question[];
  try {
    list = ((await call<{ questions?: Record<string, unknown>[] }>('GET', '/api/mcp/bridge/questions')).questions ?? []).map(question);
  } catch {
    return;
  }
  const waiting = new Set(list.map((q) => q.id));
  for (const id of [...open.keys()]) if (!waiting.has(id)) drop(id);
  for (const q of list) arrive(q);
}

live.on('consent', (m) => arrive(question(m)));
live.on('consent_done', (m) => drop(text(m.id)));
live.onState((s) => { if (s === 'open' && adders.length) void recover(); });

export const outsideAgents = {
  subscribe(add: (r: ConsentRequest) => void, withdraw: (id: string) => void): void {
    adders.push(add);
    withdrawers.push(withdraw);
    for (const r of early.splice(0)) add(r);
    void recover();
  },
  async answer(id: string, choice: ConsentChoice): Promise<void> {
    open.delete(id);
    try {
      await call('POST', '/api/mcp/bridge/result', { id, result: { allowed: choice !== 'deny', once: choice !== 'always' } });
    } catch {
      return;
    }
  },
  async get(): Promise<StoredChoiceState> {
    const s = await call<AgentsState>('GET', '/api/agents');
    const value: StoredChoice = s.choice === 'allowed' || s.choice === 'blocked' ? s.choice : 'ask';
    return { value, changedOutside: s.sealBroken === true };
  },
  async set(value: StoredChoice): Promise<void> {
    await call('POST', '/api/agents/choice', { value });
  },
  async remembered(): Promise<{ value: StoredChoice; agents: string[]; changedOutside: boolean }> {
    const s = await call<AgentsState & { allowedAgents?: unknown }>('GET', '/api/agents');
    const value: StoredChoice = s.choice === 'allowed' || s.choice === 'blocked' ? s.choice : 'ask';
    const agents = Array.isArray(s.allowedAgents) ? s.allowedAgents.filter((a): a is string => typeof a === 'string') : [];
    return { value, agents, changedOutside: s.sealBroken === true };
  },
  async forget(_client: string): Promise<void> {
    await call('POST', '/api/agents/choice', { value: 'ask' });
  },
};
