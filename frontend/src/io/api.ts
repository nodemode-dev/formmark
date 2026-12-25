export interface GlyphSummary { name: string; unicodes: string[]; width: number; contours: number; points: number; components: string[] }
export interface GlyphPreview extends GlyphSummary { path: string; layers?: Array<{ path: string; colour: string }> }
export interface ProjectDoc {
  open: boolean; revision: number; dirty?: boolean; path?: string | null; recent?: string[]; restored?: boolean;
  kind?: 'icons' | 'font'; name?: string; unitsPerEm?: number; ascender?: number; descender?: number; xHeight?: number | null; capHeight?: number | null; italicAngle?: number | null;
  masters?: Array<{ name: string; location: Record<string, number> }>; instances?: Array<{ name: string; location: Record<string, number>; static: boolean; variable: boolean }>; glyphCount?: number; glyphs?: GlyphSummary[]; grid?: number | null;
  iconStyle?: IconStyle | null;
}
export interface IconStyle {
  grid: number; padding: number; keyline: number; cell: number; cornerRadius: number; guides: string[]; palettes: string[][];
  stroke: { width: number; cap: 'butt' | 'round' | 'square'; join: 'miter' | 'round' | 'bevel' };
}
export interface Health { ok: boolean; version?: string; started?: number; restart?: boolean }

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly there: { fact: string; param: string } | null;
  constructor(status: number, message: string, code = '', there: { fact: string; param: string } | null = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.there = there;
  }
}

const TOKEN_STORE = 'formmark-token';
const TIMEOUT_MS = 30000;
const LONG_MS = 900000;
const LONG = /^(build|export|project|library|master|interp|audit|script|actions)\./;
let cachedToken = '';

function keptToken(): string {
  try { return sessionStorage.getItem(TOKEN_STORE) ?? ''; } catch { return ''; }
}

function keepToken(value: string): void {
  try { sessionStorage.setItem(TOKEN_STORE, value); } catch { return; }
}

export function token(): string {
  if (cachedToken) return cachedToken;
  const holder = window as unknown as { __FORMMARK_TOKEN?: unknown };
  const given = holder.__FORMMARK_TOKEN;
  delete holder.__FORMMARK_TOKEN;
  if (typeof given === 'string' && given) {
    cachedToken = given;
    return cachedToken;
  }
  const served = document.querySelector<HTMLMetaElement>('meta[name="formmark-token"]')?.content ?? '';
  if (served) keepToken(served);
  cachedToken = served || keptToken();
  return cachedToken;
}

const CLAIM = /(?:^#|&)claim=([A-Za-z0-9_-]{16,128})(?:&|$)/;

export async function claimKey(): Promise<void> {
  const found = CLAIM.exec(location.hash);
  if (!found) return;
  history.replaceState(history.state, '', location.pathname + location.search);
  try {
    const res = await fetch('/api/window/key', { method: 'POST', headers: { 'X-FormMark-Claim': found[1] } });
    if (!res.ok) return;
    const body = (await res.json()) as { key?: unknown };
    if (typeof body.key === 'string' && /^[A-Za-z0-9_-]+$/.test(body.key)) {
      cachedToken = body.key;
      keepToken(body.key);
    }
  } catch {
    return;
  }
}

export function keyHeaders(): Record<string, string> {
  const tok = token();
  return tok ? { 'X-FormMark-Token': tok } : {};
}

export function socketUrl(path: string): string {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
  const tok = token();
  return `${scheme}://${location.host}${path}${tok ? `${path.includes('?') ? '&' : '?'}token=${encodeURIComponent(tok)}` : ''}`;
}

async function failure(res: Response): Promise<ApiError> {
  let message = res.statusText || `Request failed (${res.status})`;
  let code = '';
  let there: { fact: string; param: string } | null = null;
  try {
    const data = await res.json() as { detail?: unknown; message?: unknown; code?: unknown };
    const detail = data.detail;
    if (typeof detail === 'string') message = detail;
    else if (detail && typeof detail === 'object') {
      const d = detail as { message?: unknown; code?: unknown; fact?: unknown; param?: unknown };
      if (typeof d.message === 'string') message = d.message;
      if (typeof d.code === 'string') code = d.code;
      if (code === 'exists' && typeof d.fact === 'string' && typeof d.param === 'string') there = { fact: d.fact, param: d.param };
    } else if (typeof data.message === 'string') message = data.message;
    if (typeof data.code === 'string') code = data.code;
  } catch {
    return new ApiError(res.status, message, code);
  }
  return new ApiError(res.status, message, code, there);
}

export async function call<T>(method: string, path: string, body?: unknown, wait = TIMEOUT_MS): Promise<T> {
  const headers: Record<string, string> = { ...keyHeaders() };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const ctl = new AbortController();
  const timer = window.setTimeout(() => ctl.abort(), wait);
  let res: Response;
  try {
    res = await fetch(path, { method, headers, body: body === undefined ? null : JSON.stringify(body), signal: ctl.signal });
  } catch (e) {
    throw new ApiError(0, e instanceof DOMException && e.name === 'AbortError' ? 'The engine did not answer in time' : 'The engine is not reachable');
  } finally {
    window.clearTimeout(timer);
  }
  if (!res.ok) throw await failure(res);
  if (res.status === 204) return undefined as T;
  return await res.json() as T;
}

let standing: (revision: number) => void = () => undefined;
export function onStanding(fn: (revision: number) => void): void { standing = fn; }

async function told(reply: Promise<unknown>): Promise<unknown> {
  const said = await reply;
  const revision = (said as { revision?: unknown } | null)?.revision;
  if (typeof revision === 'number') standing(revision);
  return said;
}

export const api = {
  health: (): Promise<Health> => call('GET', '/api/health'),
  commands: (): Promise<unknown> => call('GET', '/api/commands'),
  doc: (): Promise<ProjectDoc> => call('GET', '/api/doc'),
  previews: (names: string[], master = ''): Promise<{ revision: number; glyphs: Record<string, GlyphPreview> }> =>
    call('GET', `/api/doc/glyphs?names=${encodeURIComponent(names.join(','))}${master ? `&master=${encodeURIComponent(master)}` : ''}`),
  run: (name: string, params: Record<string, unknown> = {}): Promise<unknown> => told(call('POST', '/api/commands/run', { name, params }, LONG.test(name) ? LONG_MS : TIMEOUT_MS)),
  undo: (): Promise<unknown> => told(call('POST', '/api/undo')),
  redo: (): Promise<unknown> => told(call('POST', '/api/redo')),
};
