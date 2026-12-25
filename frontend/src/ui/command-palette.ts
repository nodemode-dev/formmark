import { catalogue } from '../io/catalogue';
import { commands, keyLabel } from './commands';
import { Dialog } from './dialogs';
import { el, q, setAttr, setClass, setHidden, setHtml, setText, setTitle, store, stored } from './dom';
import { icon } from './icons';
import { windowAsks } from './param-places';
import { invoke } from './run';

export function fuzzyScore(query: string, text: string): number | null {
  const needle = Array.from(query.toLowerCase()), raw = Array.from(text), hay = raw.map((c) => c.toLowerCase()), m = needle.length, n = hay.length;
  if (!m) return 0;
  if (m > n) return null;
  const opens = (j: number): boolean => j === 0 || /[\s>\-/(.,:]/.test(raw[j - 1] ?? '') || (raw[j] !== hay[j] && raw[j - 1] === hay[j - 1] && /[a-z]/.test(hay[j - 1] ?? ''));
  let prev = new Float64Array(n).fill(-Infinity), row = new Float64Array(n);
  for (let i = 0; i < m; i++) {
    let earlier = -Infinity;
    for (let j = 0; j < n; j++) {
      if (j >= 2) earlier = Math.max(earlier, prev[j - 2] ?? -Infinity);
      if (hay[j] !== needle[i]) { row[j] = -Infinity; continue; }
      const own = 1 + (opens(j) ? 5 : 0) - j * 0.01;
      const before = i === 0 ? 0 : Math.max(j >= 1 ? (prev[j - 1] ?? -Infinity) + 7 : -Infinity, earlier);
      row[j] = before === -Infinity ? -Infinity : before + own;
    }
    [prev, row] = [row, prev];
  }
  let best = -Infinity;
  for (let j = 0; j < n; j++) best = Math.max(best, prev[j] ?? -Infinity);
  return best === -Infinity ? null : Math.round(best) - Math.floor(n / 8);
}

interface Hit { key: string; label: string; meta: string; icon: string; enabled: boolean; why: string; score: number; run: () => void }

const SHOWN = 12;
const RECENT_KEY = 'formmark.paletteRecent';

function loadRecent(): string[] {
  try {
    const v: unknown = JSON.parse(stored(RECENT_KEY) ?? '[]');
    return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string').slice(0, SHOWN) : [];
  } catch {
    return [];
  }
}

export class CommandPalette extends Dialog {
  private readonly input = el<HTMLInputElement>('<input class="ui-input ui-palette-input" type="search" placeholder="Search commands" aria-label="Search commands" spellcheck="false" autocomplete="off">');
  private readonly list = el('<div class="ui-palette-list" role="listbox" aria-label="Commands"></div>');
  private readonly empty = el('<p class="ui-note ui-palette-empty" hidden>No command matches.</p>');
  private readonly rows: HTMLElement[] = [];
  private hits: Hit[] = [];
  private selected = 0;
  private recent: string[] = loadRecent();

  constructor() {
    super('Commands', 'palette');
    for (let i = 0; i < SHOWN; i++) {
      const row = el('<button class="ui-palette-row" type="button" role="option" tabindex="-1" hidden><span class="ui-palette-icon"></span><span class="ui-palette-name"></span><span class="ui-palette-meta"></span></button>');
      row.dataset.index = String(i);
      this.rows.push(row);
      this.list.appendChild(row);
    }
    const box = el('<div class="ui-palette-box"></div>');
    box.append(this.list, this.empty);
    this.body.append(this.input, box);
    this.input.addEventListener('input', () => { this.selected = 0; this.render(); });
    this.input.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        this.selected = Math.max(0, Math.min(this.hits.length - 1, this.selected + (e.key === 'ArrowDown' ? 1 : -1)));
        this.mark();
      } else if (e.key === 'Enter') {
        e.preventDefault();
        this.runHit(this.selected);
      }
    });
    this.list.addEventListener('mousedown', (e) => e.preventDefault());
    this.list.addEventListener('click', (e) => {
      const row = (e.target as HTMLElement).closest<HTMLElement>('.ui-palette-row');
      if (row) this.runHit(Number(row.dataset.index));
    });
    catalogue.onChange(() => { if (this.isOpen) this.render(); });
  }

  show(): void {
    if (this.isOpen) return;
    void catalogue.refresh();
    this.input.value = '';
    this.selected = 0;
    this.render();
    this.open(this.input);
  }

  private runHit(i: number): void {
    const h = this.hits[i];
    if (!h?.enabled) return;
    this.recent = [h.key, ...this.recent.filter((k) => k !== h.key)].slice(0, SHOWN);
    store(RECENT_KEY, JSON.stringify(this.recent));
    this.close();
    h.run();
  }

  private render(): void {
    const query = this.input.value.trim();
    const hits: Hit[] = [];
    const first = (key: string): number => {
      const i = this.recent.indexOf(key);
      return query || i < 0 ? 0 : 1000 - i;
    };
    for (const c of catalogue.all()) {
      if (windowAsks(c.name)) continue;
      const score = Math.max(fuzzyScore(query, c.title) ?? -Infinity, fuzzyScore(query, c.name) ?? -Infinity);
      if (!Number.isFinite(score)) continue;
      const key = `engine:${c.name}`;
      hits.push({ key, label: c.title, meta: c.name, icon: 'command', enabled: true, why: c.summary, score: score + first(key), run: () => invoke(c) });
    }
    for (const c of commands.all()) {
      const score = fuzzyScore(query, c.title) ?? fuzzyScore(query, `${c.title} ${c.group}`);
      if (score === null) continue;
      const key = `window:${c.id}`;
      hits.push({ key, label: c.title, meta: [c.group, keyLabel(c.keys ?? c.canvasKey)].filter(Boolean).join(' · '), icon: c.icon, enabled: commands.enabled(c), why: c.summary, score: score - 1 + first(key), run: () => { commands.run(c.id); } });
    }
    hits.sort((a, b) => b.score - a.score || a.label.localeCompare(b.label));
    this.hits = hits.slice(0, SHOWN);
    this.selected = Math.max(0, Math.min(this.selected, this.hits.length - 1));
    this.rows.forEach((row, i) => {
      const h = this.hits[i];
      setHidden(row, !h);
      if (h) this.fill(row, h);
    });
    setHidden(this.empty, this.hits.length > 0);
    this.mark();
  }

  private fill(n: HTMLElement, h: Hit): void {
    setText(q(n, '.ui-palette-name'), h.label);
    setText(q(n, '.ui-palette-meta'), h.meta);
    setClass(n, 'is-off', !h.enabled);
    setTitle(n, h.why);
    setAttr(n, 'aria-disabled', String(!h.enabled));
    setHtml(q(n, '.ui-palette-icon'), icon(h.icon), h.icon);
  }

  private mark(): void {
    this.rows.forEach((n, i) => {
      const on = i === this.selected && !n.hidden;
      setClass(n, 'is-selected', on);
      setAttr(n, 'aria-selected', String(on));
    });
  }
}
