import { onShellMounted } from './app';
import type { DockAdapter, DockAgentStatus, DockChannel, DockChatEvent, DockErrorKind, DockKind, DockTerminal } from './dock/adapter';
import { Dock } from './dock/dock';
import { openOutsideAgents } from './dock-outside';
import { showDockTourAgain, tourMayStart, watchDockTour } from './dock-tour';
import { ApiError, keyHeaders } from './io/api';
import { chatApi, chatSocket } from './io/chat-api';
import { live } from './io/live';
import { outsideAgents } from './io/outside-agents';
import { terminalApi, termSocket, type ProgramKind } from './io/terminal-api';
import { comboOf, commands, keyLabel } from './ui/commands';
import { anyDialogOpen } from './ui/dialogs';
import { holdPageFocus } from './ui/dock-focus';
import { el, isMac, setAttr, setClass } from './ui/dom';

const DOCK_KEYS = 'Mod+J';
const DOCK_STORE = 'formmark.agentDock';

const windowKeyFromTerminal = (e: KeyboardEvent): boolean => {
  if (!isMac) return false;
  const combo = comboOf(e);
  return /^Mod\+[^+]+$/.test(combo) && commands.forCombo(combo) !== undefined;
};
import { ICONS, icon } from './ui/icons';
import { notice, noticeError } from './ui/notice';
import { onTheme } from './ui/themes';
import { ASSISTANT, mountAssistant } from './ui/assistant';
import { onAndroid } from './ui/android';
import { openPreferences } from './ui/prefs';
import { TERMUX, mountTermux } from './ui/termux';

const assistantTab = { id: ASSISTANT.id, label: ASSISTANT.label, icon: ICONS.assistant, mount: (host: HTMLElement) => mountAssistant(host, () => openPreferences('Providers')) };
const termuxTab = { id: TERMUX.id, label: TERMUX.label, icon: ICONS.terminal, mount: (host: HTMLElement) => mountTermux(host, () => openPreferences('Providers')) };

function showOwnTab(dock: Dock<Extra>, label: string): void {
  if (!dock.isOpen()) dock.toggle(true, 'none');
  const tab = Array.from(document.querySelectorAll<HTMLElement>('.ft-dock-tab.is-app')).find((t) => t.textContent?.trim() === label);
  tab?.click();
}

type Extra = 'antigravity' | 'grok' | 'opencode' | 'ollama';

const WORDS = { app: 'FormMark', noun: 'project', start: './formmark' } as const;
const LEAD = "Ask Claude Code to draw icons and glyphs or tidy your project. It works through FormMark's commands, and every change shows in the window.";

const CODES: Record<string, DockErrorKind> = { refused: 'refused', unreachable: 'unreachable', not_installed: 'notInstalled', old_engine: 'oldEngine', busy: 'busy' };
const ALL: Array<DockKind | Extra> = ['chat', 'shell', 'claude', 'codex', 'opencode', 'grok', 'cursor', 'antigravity', 'ollama'];
const ALL_AGENTS = 'Codex, OpenCode, Grok Build, Cursor, Antigravity and Ollama each get a button of their own here when they are on this computer, and More agents installs any that are missing.';
const NEWER: Array<DockKind | Extra> = ['grok', 'opencode', 'ollama'];
const PROGRAM_LABELS: Record<string, string> = { opencode: 'OpenCode', ollama: 'Ollama' };
const AGENT_KINDS_FROM = [2, 2];
const GROK_FROM = [2, 3];
let offered: Array<DockKind | Extra> = [...ALL];

const atLeast = (version: string, want: number[]): boolean => {
  const have = version.split('.').map((n) => Number.parseInt(n, 10) || 0);
  for (let i = 0; i < want.length; i += 1) if ((have[i] ?? 0) !== want[i]) return (have[i] ?? 0) > (want[i] ?? 0);
  return true;
};

async function engineOffers(): Promise<Array<DockKind | Extra>> {
  try {
    const c = await terminalApi.contract();
    if (!c.available) return ['chat'];
    if (atLeast(c.contract, GROK_FROM)) return [...ALL];
    return atLeast(c.contract, AGENT_KINDS_FROM) ? ALL.filter((k) => !NEWER.includes(k)) : ALL.filter((k) => k !== 'antigravity' && !NEWER.includes(k));
  } catch (err) {
    return errorKind(err) === 'oldEngine' ? ['chat', 'shell', 'claude'] : [...ALL];
  }
}

function socketChannel(socket: WebSocket): DockChannel {
  let data = (_chunk: string | Uint8Array): void => undefined;
  let exit = (): void => undefined;
  let closed = (): void => undefined;
  let status = (_text: string): void => undefined;
  socket.binaryType = 'arraybuffer';
  socket.addEventListener('message', (msg) => {
    if (typeof msg.data === 'string') { data(msg.data); return; }
    try {
      const frame = JSON.parse(new TextDecoder().decode(msg.data as ArrayBuffer)) as { type?: string; text?: unknown };
      if (frame.type === 'exit') exit();
      else if (frame.type === 'status') status(typeof frame.text === 'string' ? frame.text : '');
    } catch { return; }
  });
  socket.addEventListener('close', () => closed());
  const send = (text: string): void => {
    if (socket.readyState === WebSocket.OPEN) socket.send(text);
    else if (socket.readyState === WebSocket.CONNECTING) socket.addEventListener('open', () => socket.send(text), { once: true });
  };
  return {
    send: (chunk) => send(JSON.stringify({ type: 'input', data: chunk })),
    resize: (cols, rows) => send(JSON.stringify({ type: 'resize', cols, rows })),
    onData: (handler) => { data = handler; },
    onExit: (handler) => { exit = handler; },
    onClose: (handler) => { closed = handler; },
    onStatus: (handler) => { status = handler; },
    close: () => socket.close(),
  };
}

function errorKind(err: unknown): DockErrorKind | null {
  if (!(err instanceof ApiError)) return err instanceof TypeError ? 'unreachable' : null;
  const coded = CODES[err.code];
  if (coded) return coded;
  if (err.status === 0 || err.status === 502 || err.status === 503 || err.status === 504) return 'unreachable';
  if (err.status === 401 || err.status === 403) return 'refused';
  if (err.status === 424) return 'notInstalled';
  if (err.status === 409) return 'busy';
  if ((err.status === 404 || err.status === 405) && /^(Not Found|Method Not Allowed)$/i.test(err.message)) return 'oldEngine';
  return null;
}

export function formmarkDock(): DockAdapter<Extra> {
  return {
    words: { app: WORDS.app, noun: WORDS.noun, lead: LEAD, example: 'draw a right arrow icon on the 24 grid', start: WORDS.start },
    strings: {
      grok: 'Grok Build',
      tourClose: 'Skip',
      tourInstalledBody: `Claude Code is installed. The robot button here opens it; the first time, it may ask you to sign in. ${ALL_AGENTS}`,
      tourReadyBody: `Claude Code is installed and signed in. The robot button here opens it when you want it to take on a bigger job. ${ALL_AGENTS}`,
    },
    placement: {
      mode: 'own',
      storage: { key: DOCK_STORE },
      sizes: { minHeight: 120, maxHeightShare: 0.7, defaultHeight: 280, minWidth: 520, maxWidthShare: 0.6, defaultWidth: 560, keepWidth: 640 },
    },
    firstRun: tourMayStart,
    chordLabel: () => keyLabel(DOCK_KEYS),
    isDockChord: (e) => comboOf(e) === DOCK_KEYS,
    passKey: windowKeyFromTerminal,
    tabs: () => (onAndroid() ? { builtin: [], own: [assistantTab, termuxTab] } : { builtin: offered, own: [assistantTab] }),
    classes: { iconButton: 'ui-icon-btn', button: 'ui-btn', primaryButton: 'ui-btn ui-btn-primary', input: 'ui-input', select: 'ui-input', note: 'ui-note' },
    t: (key, english) => (PROGRAM_LABELS[key] ?? english).replace(/\{(app|noun|start)\}/g, (_m, name: string) => WORDS[name as keyof typeof WORDS] ?? ''),
    onTheme: (handler) => { onTheme(() => handler()); },
    keyHeaders,
    errors: {
      message: (err) => (err instanceof ApiError ? err.message : null),
      kind: errorKind,
    },
    terminal: {
      list: async () => (await terminalApi.list()) as DockTerminal<Extra>[],
      open: async (kind, o) => {
        if (kind === 'shell') return (await terminalApi.openShell(o.cols, o.rows)) as DockTerminal<Extra>;
        return (await terminalApi.openAgent(kind, { cols: o.cols, rows: o.rows, ...(o.prompt ? { prompt: o.prompt } : {}), ...(o.resume ? { resume: o.resume } : {}) })) as DockTerminal<Extra>;
      },
      restart: (id) => terminalApi.restart(id),
      close: (id) => terminalApi.close(id),
      channel: (id) => socketChannel(termSocket(id)),
    },
    install: async (kind, o) => (await terminalApi.install(kind, o.cols, o.rows)) as DockTerminal<Extra>,
    agentStatus: async () => {
      try {
        const { contract: _contract, ...programs } = await terminalApi.status();
        return programs as DockAgentStatus<Extra>;
      } catch {
        return null;
      }
    },
    chat: {
      status: async () => { try { return await chatApi.status(); } catch { return null; } },
      start: (mode, fresh) => chatApi.start(mode ?? 'ask', fresh),
      send: (text) => chatApi.send(text),
      stop: () => chatApi.stop(),
      answer: (id, allow) => chatApi.answer(id, allow),
      modes: ['ask', 'auto-edits', 'plan'],
      subscribe: (handlers) => {
        const socket = chatSocket();
        socket.addEventListener('open', () => handlers.open());
        socket.addEventListener('message', (msg) => { try { handlers.event(JSON.parse(String(msg.data)) as DockChatEvent); } catch { return; } });
        socket.addEventListener('close', () => handlers.close());
        return () => socket.close();
      },
    },
    consent: { subscribe: (add, withdraw) => outsideAgents.subscribe(add, withdraw), answer: (id, choice) => outsideAgents.answer(id, choice) },
    storedChoice: { get: () => outsideAgents.get(), set: (value) => outsideAgents.set(value) },
    openSettings: () => openOutsideAgents(),
  };
}

let agentDock: Dock<Extra> | null = null;

export const theAgentDock = (): Dock<Extra> | null => agentDock;

onShellMounted(({ hosts }) => {
  const focus = holdPageFocus();
  const dock = new Dock(formmarkDock());
  agentDock = dock;
  watchDockTour(DOCK_STORE, () => agentDock, () => anyDialogOpen() || onAndroid());
  dock.mount(hosts.root, hosts.status);
  if (!onAndroid()) void engineOffers().then((kinds) => {
    if (kinds.join() === offered.join()) return;
    offered = kinds;
    dock.refresh();
  });
  live.on('terminals', () => { void dock.sync(); });
  live.onState((s) => { if (s === 'open') void dock.sync(); });
  commands.add(
    {
      id: 'dock.toggle',
      title: 'Agent Dock',
      summary: `Show or hide the agent dock (${keyLabel(DOCK_KEYS)}): a terminal, Claude Code, Codex, OpenCode, Grok Build, Cursor and Antigravity with FormMark connected, Ollama, and the Assistant. Tabs keep running while it is hidden.`,
      icon: 'terminal',
      group: 'Window',
      run: () => {
        focus.invite();
        dock.toggle();
      },
    },
    {
      id: 'assistant.show',
      title: 'Assistant',
      summary: "Open the Assistant in the agent dock: ask it in words and it runs FormMark's own commands with the language model provider chosen in Preferences, Providers. Off until turned on there.",
      icon: 'assistant',
      group: 'Window',
      run: () => {
        focus.invite();
        showOwnTab(dock, ASSISTANT.label);
      },
    },
    {
      id: 'dock.terminal',
      title: 'New Terminal Tab',
      summary: 'Open a new shell tab in the agent dock.',
      icon: 'terminal',
      group: 'Window',
      enabled: () => !onAndroid(),
      run: () => {
        focus.invite();
        void dock.newTerminal();
      },
    },
    {
      id: 'dock.tour_again',
      title: 'Show Agent Dock Tour Again',
      summary: 'Show the short tour of the agent dock once more: now when the dock is open, else the next time you open it.',
      icon: 'help',
      group: 'Window',
      enabled: () => !onAndroid(),
      run: () => { void showDockTourAgain().then((now) => { if (!now) notice('The tour starts the next time you open the agent dock.', 'info'); }, noticeError); },
    },
  );
  if (onAndroid()) commands.add({
    id: 'termux.show',
    title: 'Termux Agents',
    summary: 'Open the dock\'s Termux tab: Claude Code, Codex, OpenCode and Grok Build started in Termux on this device, the two setup steps when Termux is not ready, and whether Ollama answers at its address.',
    icon: 'terminal',
    group: 'Window',
    run: () => {
      focus.invite();
      showOwnTab(dock, TERMUX.label);
    },
  });
  const programs: Array<[ProgramKind, string]> =[['claude', 'Claude Code'], ['codex', 'Codex'], ['opencode', 'OpenCode'], ['grok', 'Grok Build'], ['cursor', 'Cursor'], ['antigravity', 'Antigravity'], ['ollama', 'Ollama']];
  commands.add(...(onAndroid() ? [] : programs).map(([kind, title]) => ({
    id: `agents.install.${kind}`,
    title: `Install ${title}`,
    summary: `Run ${title}'s own install command in a new dock tab, where you see every line it runs. The dock opens ${title} when the install ends.`,
    icon: 'terminal',
    group: 'Agents',
    run: () => {
      focus.invite();
      void dock.install(kind);
    },
  })));
  const button = el<HTMLButtonElement>(`<button class="ui-icon-btn" type="button" data-cmd="dock.toggle">${icon('terminal')}</button>`);
  button.title = `Agent Dock · ${keyLabel(DOCK_KEYS)}`;
  button.setAttribute('aria-label', 'Agent Dock');
  hosts.tools.insertBefore(button, hosts.tools.querySelector('[data-prefs-open]'));
  const paint = (): void => {
    const open = dock.isOpen();
    setClass(button, 'is-on', open);
    setAttr(button, 'aria-pressed', String(open));
  };
  paint();
  new MutationObserver(paint).observe(document.documentElement, { attributes: true, attributeFilter: ['data-ft-dock'] });
});
