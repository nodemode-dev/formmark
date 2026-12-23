import { isMac } from './dom';

export interface WindowCommand {
  id: string;
  title: string;
  summary: string;
  icon: string;
  group: string;
  keys?: string;
  canvasKey?: string;
  enabled?(): boolean;
  checked?(): boolean;
  run(): void;
}

const PUNCTUATION: Record<string, string> = {
  Comma: ',', Period: '.', Slash: '/', Semicolon: ';', Quote: "'", BracketLeft: '[', BracketRight: ']', Backslash: '\\', Minus: '-', Equal: '=', Backquote: '`', Space: 'Space',
};

const RESERVED = new Set(['Mod+Q', 'Mod+W', 'Mod+H', 'Mod+Alt+H', 'Mod+M', 'Mod+Tab', 'Mod+`', 'Mod+Space', 'Mod+C', 'Mod+V', 'Mod+X', 'Mod+A', 'Mod+Shift+3', 'Mod+Shift+4', 'Mod+Shift+5']);

const HELD_WORDS: ReadonlyArray<readonly [string, string]> = isMac
  ? [['Alt', 'Option'], ['Shift', 'Shift'], ['Mod', 'Cmd']]
  : [['Mod', 'Ctrl'], ['Alt', 'Alt'], ['Shift', 'Shift']];

function keyCap(e: KeyboardEvent): string {
  if (/^Key[A-Z]$/.test(e.code)) return e.code.slice(3);
  if (/^Digit[0-9]$/.test(e.code)) return e.code.slice(5);
  return PUNCTUATION[e.code] ?? (e.key.length === 1 ? e.key.toUpperCase() : e.key);
}

export function comboOf(e: KeyboardEvent): string {
  if (e.repeat || e.isComposing || e.key === 'Process') return '';
  const parts: string[] = [];
  if (isMac ? e.ctrlKey : e.metaKey) parts.push('Other');
  if (isMac ? e.metaKey : e.ctrlKey) parts.push('Mod');
  if (e.altKey) parts.push('Alt');
  if (e.shiftKey) parts.push('Shift');
  parts.push(keyCap(e));
  return parts.join('+');
}

export function keyLabel(keys: string | undefined): string {
  if (!keys) return '';
  const parts = keys.split('+');
  const held = new Set(parts.slice(0, -1));
  return [...HELD_WORDS.filter(([part]) => held.has(part)).map(([, word]) => word), parts[parts.length - 1]].join('+');
}

export class Commands {
  private readonly list: WindowCommand[] = [];

  add(...given: WindowCommand[]): void {
    for (const asked of given) {
      const c = asked.keys && RESERVED.has(asked.keys) ? { ...asked, keys: undefined } : asked;
      if (c !== asked) console.warn(`${asked.id} keeps no key: ${keyLabel(asked.keys)} belongs to the system or to text editing`);
      const at = this.list.findIndex((x) => x.id === c.id);
      if (at >= 0) this.list[at] = c;
      else this.list.push(c);
    }
  }

  all(): WindowCommand[] { return this.list; }

  get(id: string): WindowCommand | undefined { return this.list.find((c) => c.id === id); }

  enabled(c: WindowCommand): boolean { return c.enabled ? c.enabled() : true; }

  forCombo(combo: string): WindowCommand | undefined { return this.list.find((c) => c.keys === combo); }

  run(id: string): boolean {
    const c = this.get(id);
    if (!c || !this.enabled(c)) return false;
    c.run();
    return true;
  }
}

export const commands = new Commands();
