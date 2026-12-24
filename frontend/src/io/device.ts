export interface AndroidBridge {
  save(token: string, path: string, name: string, mime: string): void;
  saveFolder(token: string, path: string): void;
  share(token: string, path: string, name: string, mime: string): void;
  pickSave(token: string, name: string, mime: string): void;
  pickOpen(token: string, endings: string): void;
  pickFolder(token: string): void;
  write(token: string, id: string, path: string): void;
  link(token: string, id: string, project: string): void;
  linked(token: string, project: string): void;
  fresh(token: string, project: string): void;
  outbox(token: string): void;
  home(token: string): void;
  termuxProbe(token: string): void;
  termuxAllow(token: string): void;
  termuxStart(token: string, id: string): void;
}

export interface Picked { path: string; name: string; id: string; project: string }

type Holder = { FormmarkAndroid?: AndroidBridge; __formmarkAndroidDone?: (token: string, said: string) => void };

const holder = window as unknown as Holder;
const waiting = new Map<string, (said: string) => void>();
let serial = 0;
let trouble: (text: string) => void = () => undefined;

export const onAndroid = (): boolean => document.documentElement.dataset.platform === 'android';

export function bridge(): AndroidBridge | null {
  return onAndroid() ? holder.FormmarkAndroid ?? null : null;
}

export const systemPlaces = (): boolean => bridge() !== null;

export function onDeviceTrouble(fn: (text: string) => void): void { trouble = fn; }

holder.__formmarkAndroidDone = (token: string, said: string): void => {
  const fn = waiting.get(token);
  waiting.delete(token);
  fn?.(said);
};

export function ask(start: (token: string) => void): Promise<string> {
  serial += 1;
  const token = `fm-${serial}-${Date.now()}`;
  return new Promise((done) => {
    waiting.set(token, done);
    start(token);
  });
}

export async function answer<T>(start: (token: string) => void): Promise<T | null> {
  const said = await ask(start);
  if (!said) return null;
  const got = JSON.parse(said) as T & { error?: string };
  if (got.error) { trouble(got.error); return null; }
  return got;
}

export async function pickFile(endings: string[]): Promise<Picked | null> {
  const b = bridge();
  return b ? answer<Picked>((t) => b.pickOpen(t, endings.join(','))) : null;
}

export async function pickFolderIn(): Promise<Picked | null> {
  const b = bridge();
  return b ? answer((t) => b.pickFolder(t)) : null;
}

const safe = (name: string): string => name.replace(/[\\/:*?"<>|\u0000-\u001f]+/g, '-').replace(/^[.\s]+|[.\s]+$/g, '') || 'FormMark';

export async function outbox(name: string): Promise<string> {
  const b = bridge();
  if (!b) throw new Error('Only the Android app has an outbox.');
  return `${await ask((t) => b.outbox(t))}/${safe(name)}`;
}
