import { ApiError } from '../io/api';
import { activeProvider, askAssistant, loadProviders, watchProviders, type ProvidersView, type WindowTool } from '../io/providers';
import { commands } from './commands';
import { escapeHtml, q, setAttr, setHidden, setText } from './dom';
import { icon } from './icons';

export const ASSISTANT = { id: 'assistant', label: 'Assistant' } as const;

const KEEP = 80;
const LEFT_OUT = /^(dock\.|assistant\.|agents\.|palette\.open$|app\.settings$|app\.preferences_|window\.close$)/;
const T = {
  off: "The Assistant is off. Turn it on in Preferences, Providers, then ask it here in words: it runs FormMark's own commands on the project open in this window, and you see each change.",
  open: 'Open Preferences, Providers',
  noModel: (name: string) => `${name} has no model chosen yet. Choose one in Preferences, Providers.`,
  ask: 'Ask the Assistant to do something in FormMark',
  send: 'Send',
  working: 'Working...',
  ran: (label: string) => `Ran ${label}.`,
  blocked: (label: string) => `${label} is not possible now.`,
  unknown: (id: string) => `There is no window command ${id}.`,
  done: 'Done.',
  tooLong: 'Stopped after the most steps one question may take; ask again to go on.',
};

function windowTools(): WindowTool[] {
  return commands.all().filter((c) => !LEFT_OUT.test(c.id)).map((c) => ({ id: c.id, title: c.title, summary: c.summary.slice(0, 400) }));
}

const say = (err: unknown): string => (err instanceof ApiError || err instanceof Error ? err.message : 'Something went wrong');

export function mountAssistant(host: HTMLElement, openSettings: () => void): () => void {
  host.innerHTML = `<div class="ui-assist">
<p class="ui-assist-using ui-note" aria-live="polite">&nbsp;</p>
<div class="ui-assist-off" hidden><p class="ui-note">${escapeHtml(T.off)}</p><button class="ui-btn" type="button" data-act="prefs">${escapeHtml(T.open)}</button></div>
<ol class="ui-assist-log" aria-live="polite"></ol>
<form class="ui-assist-ask"><textarea class="ui-input" rows="2" spellcheck="true" aria-label="${escapeHtml(T.ask)}" placeholder="${escapeHtml(T.ask)}"></textarea><button class="ui-btn ui-btn-primary" type="submit">${icon('send')}<span>${escapeHtml(T.send)}</span></button></form>
</div>`;
  const using = q(host, '.ui-assist-using');
  const off = q(host, '.ui-assist-off');
  const log = q(host, '.ui-assist-log');
  const form = q<HTMLFormElement>(host, '.ui-assist-ask');
  const input = q<HTMLTextAreaElement>(form, 'textarea');
  const send = q<HTMLButtonElement>(form, 'button');
  let ready = false;
  let busy = false;

  const line = (who: 'you' | 'it' | 'step' | 'error', text: string): HTMLElement => {
    const li = document.createElement('li');
    li.className = `ui-assist-line is-${who}`;
    li.textContent = text;
    log.append(li);
    while (log.children.length > KEEP) log.firstElementChild?.remove();
    log.scrollTop = log.scrollHeight;
    return li;
  };

  const paintReady = (): void => {
    if (input.disabled === ready) input.disabled = !ready;
    if (send.disabled !== (!ready || busy)) send.disabled = !ready || busy;
    setAttr(form, 'aria-busy', String(busy));
  };

  const paint = (v: ProvidersView): void => {
    const p = activeProvider(v);
    setHidden(off, v.assistant.enabled);
    setText(using, !p ? ' ' : p.model ? `${p.name} · ${p.model}` : T.noModel(p.name));
    ready = v.assistant.enabled && !!p?.model;
    paintReady();
  };

  const ask = async (question: string): Promise<void> => {
    busy = true;
    paintReady();
    line('you', question);
    const wait = line('it', T.working);
    try {
      let step = await askAssistant({ question, window: windowTools() });
      for (;;) {
        for (const r of step.ran) line('step', r);
        if (!step.calls.length) break;
        if (step.text) line('it', step.text);
        const results = step.calls.map((c) => {
          const cmd = commands.get(c.command);
          const text = !cmd ? T.unknown(c.command) : !commands.enabled(cmd) ? T.blocked(cmd.title) : (cmd.run(), T.ran(cmd.title));
          line('step', text);
          return { id: c.id, text };
        });
        await new Promise((done) => requestAnimationFrame(done));
        step = await askAssistant({ session: step.session, results });
      }
      setText(wait, step.text || (step.stopped ? T.tooLong : T.done));
      wait.title = `${step.provider} · ${step.model}`;
      log.append(wait);
    } catch (err) {
      setText(wait, say(err));
      wait.className = 'ui-assist-line is-error';
    } finally {
      busy = false;
      paintReady();
    }
  };

  q(off, '[data-act="prefs"]').addEventListener('click', openSettings);
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const question = input.value.trim();
    if (!question || busy || !ready) return;
    input.value = '';
    void ask(question);
  });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
  });
  paintReady();
  void loadProviders().catch(() => undefined);
  return watchProviders(paint);
}
