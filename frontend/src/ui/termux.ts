import { providerAnswers } from '../io/providers';
import { ask, bridge } from './android';
import { escapeHtml, q, setHidden, setText } from './dom';

export const TERMUX = { id: 'termux', label: 'Termux agents' } as const;

const T = {
  lead: 'Claude Code, Codex, OpenCode and Grok Build run on this device inside Termux. Each one Termux has gets a Start button here and opens in a Termux session; the Assistant tab works without Termux.',
  checking: 'Asking Termux which agents it has.',
  none: 'Termux answered, and none of Claude Code, Codex, OpenCode or Grok Build is installed in it. Install one inside Termux (for example pkg install nodejs, then npm install -g @anthropic-ai/claude-code), then Check Again.',
  noTermux: 'Termux is not installed. Install it from F-Droid or its GitHub releases, then Check Again.',
  allow: 'Allow Running Commands in Termux',
  again: 'Check Again',
  start: (label: string) => `Start ${label}`,
  started: (label: string) => `${label} opened in Termux.`,
  failed: (label: string) => `Termux did not start ${label}.`,
  noBridge: 'This window is not inside FormMark for Android.',
  providers: 'Providers and Ollama',
  ollama: (address: string, on: boolean) => on
    ? `Ollama answers at ${address}. Choose Ollama in Preferences, Providers, and the Assistant tab uses its models.`
    : `No Ollama server answers at ${address || 'its address'}. Run one in Termux on this device, or on a computer on your network, and set its address for Ollama in Preferences, Providers.`,
};

interface State { installed: boolean; permitted: boolean; answered: boolean; agents: Array<{ id: string; program: string; label: string }>; steps: string[]; note: string }

export function mountTermux(host: HTMLElement, openProviders: () => void): void {
  host.innerHTML = `<div class="ui-termux">
<p class="ui-note">${escapeHtml(T.lead)}</p>
<p class="ui-termux-said" role="status">&nbsp;</p>
<ol class="ui-termux-steps" hidden></ol>
<div class="ui-termux-acts"><button class="ui-btn" type="button" data-act="allow" hidden>${escapeHtml(T.allow)}</button><button class="ui-btn" type="button" data-act="again">${escapeHtml(T.again)}</button></div>
<ul class="ui-termux-agents"></ul>
<p class="ui-note ui-termux-ollama">&nbsp;</p>
<div class="ui-termux-acts"><button class="ui-btn" type="button" data-act="providers">${escapeHtml(T.providers)}</button></div>
</div>`;
  const ollama = q(host, '.ui-termux-ollama');
  q(host, '[data-act="providers"]').addEventListener('click', openProviders);
  const askOllama = (): void => {
    void providerAnswers('ollama').then((r) => setText(ollama, T.ollama(r.address, r.answers)), () => setText(ollama, T.ollama('', false)));
  };
  askOllama();
  const said = q(host, '.ui-termux-said');
  const steps = q<HTMLOListElement>(host, '.ui-termux-steps');
  const allow = q<HTMLButtonElement>(host, '[data-act="allow"]');
  const again = q<HTMLButtonElement>(host, '[data-act="again"]');
  const list = q<HTMLUListElement>(host, '.ui-termux-agents');
  const b = bridge();
  const rows = new Map<string, HTMLLIElement>();

  const row = (a: State['agents'][number]): HTMLLIElement => {
    const li = document.createElement('li');
    const go = Object.assign(document.createElement('button'), { type: 'button', className: 'ui-btn', textContent: T.start(a.label) });
    go.addEventListener('click', () => {
      if (b) void ask((t) => b.termuxStart(t, a.id)).then((ok) => setText(said, ok ? T.started(a.label) : T.failed(a.label)));
    });
    li.append(go);
    return li;
  };

  const paint = (st: State | null): void => {
    if (!st) {
      setText(said, b ? T.checking : T.noBridge);
      return;
    }
    setText(said, !st.installed ? T.noTermux : st.note || (st.answered && !st.agents.length ? T.none : ' '));
    setHidden(steps, !st.installed || !st.steps.length);
    const lines = st.steps.join('\n');
    if (steps.dataset.lines !== lines) {
      steps.dataset.lines = lines;
      steps.replaceChildren(...st.steps.map((line) => Object.assign(document.createElement('li'), { textContent: line })));
    }
    setHidden(allow, !st.installed || st.permitted);
    const want = new Set(st.agents.map((a) => a.id));
    for (const [id, li] of rows) if (!want.has(id)) { li.remove(); rows.delete(id); }
    for (const a of st.agents) {
      if (rows.has(a.id)) continue;
      const li = row(a);
      rows.set(a.id, li);
      list.append(li);
    }
  };

  const probe = (): void => {
    paint(null);
    if (!b) return;
    void ask((t) => b.termuxProbe(t)).then((text) => {
      try {
        paint(JSON.parse(text) as State);
      } catch {
        paint({ installed: true, permitted: true, answered: false, agents: [], steps: [], note: T.failed('the check') });
      }
    });
  };
  allow.addEventListener('click', () => { if (b) void ask((t) => b.termuxAllow(t)).then(probe); });
  again.addEventListener('click', () => { probe(); askOllama(); });
  probe();
}
