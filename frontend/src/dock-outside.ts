import type { StoredChoice } from './dock/adapter';
import { outsideAgents } from './io/outside-agents';
import { Dialog } from './ui/dialogs';
import { el, patchList, q, setHidden, setText } from './ui/dom';

const WORDS = {
  title: 'Outside agents',
  lead: 'An agent outside this window is an AI program on this computer, such as Claude Code, Codex, OpenCode, Grok Build, Cursor or Antigravity started in a terminal, that reaches FormMark through its MCP server. Reading your project needs no answer; a change does.',
  choices: [
    ['ask', 'Ask me each time', 'A question appears in the middle of the window, and nothing changes until you answer it.'],
    ['allowed', 'Allow every outside agent', 'Changes are made without a question. The Outside agents tab of the dock still shows each call.'],
    ['blocked', 'Block every agent', 'Every agent is refused at once, the dock\'s own tabs and Chat included.'],
  ] as Array<[StoredChoice, string, string]>,
  when: 'When an outside agent asks to change your project',
  kept: 'Always allowed by name',
  none: 'No agent is always allowed by name.',
  forget: 'Ask again',
  outside: 'This setting was changed outside FormMark, so FormMark asks again until you choose here.',
  failed: 'FormMark did not take that change. Try again.',
};

class OutsideAgents extends Dialog {
  private readonly radios = new Map<StoredChoice, HTMLInputElement>();
  private readonly list = el('<ul class="ui-outside-list"></ul>');
  private readonly empty = el(`<p class="ui-note ui-outside-empty">${WORDS.none}</p>`);
  private readonly warn = el(`<p class="ui-note ui-outside-warn" role="status" hidden>${WORDS.outside}</p>`);
  private readonly failed = el(`<p class="ui-note ui-outside-warn" role="status" hidden>${WORDS.failed}</p>`);

  constructor() {
    super(WORDS.title, 'outside');
    const group = el(`<fieldset class="ui-outside-choices"><legend class="ui-outside-legend">${WORDS.when}</legend></fieldset>`);
    for (const [value, label, note] of WORDS.choices) {
      const line = el(`<label class="ui-outside-choice"><input type="radio" name="ui-outside-choice"><span class="ui-outside-text"><span class="ui-outside-label"></span><span class="ui-note"></span></span></label>`);
      const radio = q<HTMLInputElement>(line, 'input');
      radio.value = value;
      radio.dataset.dockPart = `outside.${value}`;
      setText(q(line, '.ui-outside-label'), label);
      setText(q(line, '.ui-note'), note);
      radio.addEventListener('change', () => { if (radio.checked) void this.choose(value); });
      this.radios.set(value, radio);
      group.append(line);
    }
    const kept = el(`<section class="ui-outside-kept"><h3 class="ui-outside-head">${WORDS.kept}</h3></section>`);
    kept.append(this.list, this.empty);
    this.body.append(el(`<p class="ui-dialog-text">${WORDS.lead}</p>`), this.warn, group, kept, this.failed);
  }

  async show(): Promise<void> {
    await this.paint();
    this.open(this.checked());
  }

  private checked(): HTMLInputElement | undefined {
    return [...this.radios.values()].find((r) => r.checked);
  }

  private async paint(): Promise<void> {
    let state: Awaited<ReturnType<typeof outsideAgents.remembered>>;
    try { state = await outsideAgents.remembered(); } catch { setHidden(this.failed, false); return; }
    setHidden(this.failed, true);
    for (const [value, radio] of this.radios) radio.checked = value === state.value;
    setHidden(this.warn, !state.changedOutside);
    setHidden(this.empty, state.agents.length > 0);
    patchList(this.list, state.agents, {
      key: (name) => name,
      create: () => {
        const item = el(`<li class="ui-outside-agent"><span class="ui-outside-name"></span><button class="ui-btn" type="button" data-dock-part="outside.forget">${WORDS.forget}</button></li>`);
        q(item, 'button').addEventListener('click', () => { void this.forget(item.dataset.name ?? ''); });
        return item;
      },
      update: (item, name) => {
        item.dataset.name = name;
        setText(q(item, '.ui-outside-name'), name);
      },
    });
  }

  private async choose(value: StoredChoice): Promise<void> {
    try { await outsideAgents.set(value); } catch { setHidden(this.failed, false); }
    await this.paint();
  }

  private async forget(name: string): Promise<void> {
    if (!name) return;
    try { await outsideAgents.forget(name); } catch { setHidden(this.failed, false); }
    await this.paint();
  }
}

let dialog: OutsideAgents | null = null;

export function openOutsideAgents(): void {
  dialog ??= new OutsideAgents();
  void dialog.show();
}
