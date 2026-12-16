import { call } from './api';
import { live } from './live';

export interface Provider { id: string; kind: 'preset' | 'custom'; name: string; base_url: string; model: string; key_ref: string }
export interface ProviderKey { id: string; present: boolean; last4: string | null; error?: string }
export interface Preset { id: string; name: string; base_url: string; local: boolean }
export interface ProvidersView { providers: { active: string; list: Provider[] }; assistant: { enabled: boolean }; keys: ProviderKey[]; presets: Preset[]; kept: string }
export interface WindowTool { id: string; title: string; summary: string }
export interface AssistantStep { session: string; text: string; calls: Array<{ id: string; command: string }>; ran: string[]; stopped?: boolean; provider: string; model: string }

type Listener = (view: ProvidersView) => void;

const ASK_WAIT_MS = 300000;

const listeners = new Set<Listener>();
let held: ProvidersView | null = null;
let asking: Promise<ProvidersView> | null = null;
let watching = false;

function take(view: ProvidersView): ProvidersView {
  held = view;
  for (const fn of listeners) fn(view);
  return view;
}

export function loadProviders(): Promise<ProvidersView> {
  asking ??= call<ProvidersView>('GET', '/api/providers').then(take).finally(() => { asking = null; });
  return asking;
}

export function watchProviders(fn: Listener): () => void {
  listeners.add(fn);
  if (held) fn(held);
  if (!watching) {
    watching = true;
    for (const type of ['providers', 'assistant']) live.on(type, () => { void loadProviders().catch(() => undefined); });
    live.onState((s) => { if (s === 'open') void loadProviders().catch(() => undefined); });
  }
  if (!held) void loadProviders().catch(() => undefined);
  return () => { listeners.delete(fn); };
}

export const heldProviders = (): ProvidersView | null => held;

export async function saveProviders(patch: { providers?: ProvidersView['providers']; assistant?: { enabled: boolean } }): Promise<ProvidersView> {
  return take(await call<ProvidersView>('PUT', '/api/providers', patch));
}

export async function saveKey(id: string, key: string): Promise<ProvidersView> {
  return take(await call<ProvidersView>('POST', '/api/providers/key', { id, key }));
}

export async function listModels(id: string): Promise<Array<{ id: string; messages: boolean }>> {
  return (await call<{ models: Array<{ id: string; messages: boolean }> }>('POST', '/api/providers/models', { id })).models;
}

export const providerAnswers = (id: string): Promise<{ id: string; address: string; answers: boolean }> => call('POST', '/api/providers/answers', { id });

export function activeProvider(view: ProvidersView): Provider | undefined {
  return view.providers.list.find((p) => p.id === view.providers.active);
}

export const askAssistant = (body: { question?: string; window?: WindowTool[]; session?: string; results?: Array<{ id: string; text: string }> }): Promise<AssistantStep> =>
  call<AssistantStep>('POST', '/api/assistant', body, ASK_WAIT_MS);
