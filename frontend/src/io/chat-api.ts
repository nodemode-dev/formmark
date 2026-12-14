import { call, socketUrl } from './api';

export type ChatMode = 'ask' | 'auto-edits' | 'plan';
export interface ChatStatus {
  installed: boolean;
  version: string | null;
  signedIn: boolean | null;
  install: string;
  running: boolean;
  state: string;
  session: string | null;
  mode?: ChatMode;
  modes?: ChatMode[];
}

const BASE = '/api/agent/claude';

export function chatSocket(): WebSocket {
  return new WebSocket(socketUrl(`${BASE}/stream`));
}

export const chatApi = {
  status: (): Promise<ChatStatus> => call('GET', `${BASE}/status`),
  start: async (mode: ChatMode, fresh: boolean): Promise<void> => { await call('POST', `${BASE}/start`, { mode, fresh }); },
  send: async (text: string): Promise<void> => { await call('POST', `${BASE}/send`, { text }); },
  stop: async (): Promise<void> => { await call('POST', `${BASE}/stop`); },
  answer: async (id: string, allow: boolean): Promise<void> => { await call('POST', `${BASE}/permission`, { id, allow }); },
};
