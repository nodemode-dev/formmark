import { api } from '../../io/api';
import { canAsk, host } from '../../io/host';
import { chooseOnly, onAndroid, pathOf, setPath } from '../android';
import { commands } from '../commands';
import { Dialog } from '../dialogs';
import { el, patchList, q, setAttr, setDisabled, setText, store, stored } from '../dom';
import { noticeError } from '../notice';
import { fillMasters, isFont, jumpTo } from './analysis-common';

type Aspect = 'outline' | 'metrics' | 'unicode' | 'components' | 'anchors';
type Filter = 'all' | Aspect | 'onlyHere' | 'onlyThere' | 'kerning' | 'features';
interface Pair { left: string; right: string; value?: number; here?: number; there?: number }
interface Report {
  here: { name: string; master: string };
  there: { name: string; path: string; kind: string; master: string; masters: string[]; cff: boolean };
  checked: string[]; notes: string[]; counts: Record<string, number>;
  onlyHere: string[]; onlyThere: string[]; renamed: string[][];
  glyphs: Array<{ name: string; there: string; diffs: Aspect[]; details: Record<string, { here?: unknown; there?: unknown; text?: string; area?: number }> }>;
  kerning: { onlyHere: Pair[]; onlyThere: Pair[]; changed: Pair[] };
  groups: Array<{ group: string; onlyHere: string[]; onlyThere: string[] }>;
  features: { onlyHere: string[]; onlyThere: string[]; changed: Array<{ tag: string; onlyHere: string[]; onlyThere: string[] }> };
}
interface Row { key: string; label: string; tags: string; detail: string; glyph: string; there: string; long: string }
interface Outline { path: string; width: number; bounds: number[] | null }
interface PairView { here?: Outline; there?: Outline & { name: string }; ascender: number; descender: number }

const PATH_KEY = 'formmark.comparePath';
const ROWS_MAX = 1500;
const FILTERS: Array<[Filter, string]> = [
  ['all', 'All'], ['outline', 'Outlines'], ['metrics', 'Widths'], ['unicode', 'Unicode'], ['components', 'Components'], ['anchors', 'Anchors'],
  ['onlyHere', 'Only here'], ['onlyThere', 'Only there'], ['kerning', 'Kerning'], ['features', 'Features'],
];
const ASPECT_WORD: Record<Aspect, string> = { outline: 'outline', metrics: 'width', unicode: 'Unicode', components: 'components', anchors: 'anchors' };
const KIND_WORD: Record<string, string> = { binary: 'built font', fmark: 'project', ufo: 'UFO', designspace: 'designspace', glyphs: '.glyphs file' };

const BODY = `<div class="ui-cmp">
<div class="ui-cmp-source">
<label class="ui-field ui-cmp-path">Other font<input class="ui-input" name="cpath" maxlength="4096" autocomplete="off" spellcheck="false" placeholder="~/Fonts/MyFont-Regular.otf, or a .fmark, .ufo, .designspace or .glyphs"></label>
<label class="ui-field">This master<select class="ui-input" name="cmaster"></select></label>
<label class="ui-field">Other master<input class="ui-input" name="cother" maxlength="63" autocomplete="off" spellcheck="false" placeholder="Same name"></label>
</div>
${canAsk() ? '<div class="ui-form-row ui-form-tight"><button class="ui-btn" type="button" data-pick="file">Choose file...</button><button class="ui-btn" type="button" data-pick="folder">Choose project...</button></div>' : ''}
<p class="ui-note ui-cmp-summary" aria-live="polite">Compare the open font with another project or with a font file you built.</p>
<div class="ui-seg ui-cmp-filters" role="group" aria-label="Show">${FILTERS.map(([f, t]) => `<button class="ui-btn" type="button" data-f="${f}" aria-pressed="${f === 'all'}"><span>${t}</span> <span class="ui-cmp-count">0</span></button>`).join('')}</div>
<input class="ui-input ui-cmp-search" name="csearch" type="search" placeholder="Filter by name" autocomplete="off" spellcheck="false" aria-label="Filter by name">
<div class="ui-cmp-main">
<ol class="ui-cmp-list" aria-label="Differences"></ol>
<div class="ui-cmp-view">
<svg class="ui-cmp-svg" viewBox="0 -750 600 1000" preserveAspectRatio="xMidYMid meet" aria-hidden="true"><g transform="scale(1 -1)"><path class="ui-cmp-metrics" d="M0 0" vector-effect="non-scaling-stroke"/><path class="ui-cmp-there" d="M0 0" vector-effect="non-scaling-stroke"/><path class="ui-cmp-here" d="M0 0" vector-effect="non-scaling-stroke"/></g></svg>
<div class="ui-cmp-legend"><span class="ui-cmp-key is-here">This font</span><span class="ui-cmp-key is-there">Other font</span></div>
<p class="ui-cmp-detail"></p>
<button class="ui-btn" type="button" data-open disabled>Open Glyph</button>
</div>
</div>
</div>`;

class CompareDialog extends Dialog {
  private readonly path: HTMLInputElement;
  private readonly master: HTMLSelectElement;
  private readonly other: HTMLInputElement;
  private readonly summary: HTMLElement;
  private readonly list: HTMLElement;
  private readonly detail: HTMLElement;
  private readonly openBtn: HTMLButtonElement;
  private readonly go: HTMLButtonElement;
  private readonly search: HTMLInputElement;
  private report: Report | null = null;
  private filter: Filter = 'all';
  private picked = '';
  private rows: Row[] = [];
  private viewToken = 0;

  constructor() {
    super('Compare Fonts', 'compare');
    this.body.append(el(BODY));
    this.path = q<HTMLInputElement>(this.body, '[name="cpath"]');
    this.master = q<HTMLSelectElement>(this.body, '[name="cmaster"]');
    this.other = q<HTMLInputElement>(this.body, '[name="cother"]');
    this.summary = q(this.body, '.ui-cmp-summary');
    this.list = q(this.body, '.ui-cmp-list');
    this.detail = q(this.body, '.ui-cmp-detail');
    this.openBtn = q<HTMLButtonElement>(this.body, '[data-open]');
    this.search = q<HTMLInputElement>(this.body, '[name="csearch"]');
    this.go = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Compare</button>');
    this.foot.append(this.go);
    this.path.value = onAndroid() ? '' : stored(PATH_KEY) ?? '';
    chooseOnly(this.path, 'Choose a file or a project');
    this.go.addEventListener('click', () => void this.run());
    this.path.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); void this.run(); } });
    this.body.querySelectorAll<HTMLButtonElement>('[data-pick]').forEach((b) => b.addEventListener('click', () => void this.pick(b.dataset.pick === 'folder')));
    q(this.body, '.ui-cmp-filters').addEventListener('click', (e) => {
      const b = (e.target as HTMLElement).closest<HTMLButtonElement>('[data-f]');
      if (b && !b.disabled) { this.filter = b.dataset.f as Filter; this.paint(); }
    });
    this.search.addEventListener('input', () => this.paint());
    this.list.addEventListener('click', (e) => { const r = (e.target as HTMLElement).closest<HTMLElement>('.ui-cmp-row'); if (r?.dataset.key) this.choose(r.dataset.key); });
    this.list.addEventListener('dblclick', (e) => { const r = (e.target as HTMLElement).closest<HTMLElement>('.ui-cmp-row'); if (r?.dataset.key) { this.choose(r.dataset.key); this.jump(); } });
    this.list.addEventListener('keydown', (e) => {
      const at = this.rows.findIndex((r) => r.key === this.picked);
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); const n = this.rows[Math.max(0, Math.min(this.rows.length - 1, at + (e.key === 'ArrowDown' ? 1 : -1)))]; if (n) this.choose(n.key, true); }
      else if (e.key === 'Enter') { e.preventDefault(); this.jump(); }
    });
    this.openBtn.addEventListener('click', () => this.jump());
  }

  show(): void {
    fillMasters(this.master);
    this.open(this.path.value ? this.go : this.path);
  }

  private async pick(folder: boolean): Promise<void> {
    const got = folder ? await host.pickProject() : await host.pickFont();
    if (typeof got === 'string' && got) setPath(this.path, got);
  }

  private async run(): Promise<void> {
    const path = pathOf(this.path);
    if (!path) { setText(this.summary, onAndroid() ? 'Choose the other font first.' : 'Name the other font first: a path to a project or a font file.'); this.path.focus(); return; }
    store(PATH_KEY, path);
    setDisabled(this.go, true);
    setText(this.summary, 'Comparing...');
    try {
      const params: Record<string, string> = { path, master: this.master.value };
      if (this.other.value.trim()) params.other_master = this.other.value.trim();
      const r = await api.run('font.compare', params) as { result: Report };
      this.report = r.result;
      this.picked = '';
      this.describe();
      this.paint();
    } catch (err) {
      setText(this.summary, err instanceof Error ? err.message : String(err));
      noticeError(err);
    } finally {
      setDisabled(this.go, false);
    }
  }

  private describe(): void {
    const r = this.report;
    if (!r) return;
    const c = r.counts;
    const n = (k: number, one: string, many: string): string => `${k} ${k === 1 ? one : many}`;
    const parts = [n(c.glyphs, 'glyph differs', 'glyphs differ'), `${c.onlyHere} only here`, `${c.onlyThere} only there`, n(c.kerning, 'kerning pair', 'kerning pairs'), n(c.features, 'feature', 'features')];
    if (c.renamed) parts.push(`${c.renamed} matched by Unicode under another name`);
    const same = !c.glyphs && !c.onlyHere && !c.onlyThere && !c.kerning && !c.features && !c.groups;
    const head = `${r.here.master} against ${r.there.name}, ${r.there.master} (${KIND_WORD[r.there.kind] ?? r.there.kind})`;
    setText(this.summary, `${head}: ${same ? 'no differences in what was compared.' : parts.join(', ') + '.'}${r.notes.length ? ' ' + r.notes.join(' ') : ''}`);
  }

  private count(f: Filter): number {
    const r = this.report;
    if (!r) return 0;
    if (f === 'all') return r.counts.glyphs + r.counts.onlyHere + r.counts.onlyThere + r.counts.kerning + r.counts.groups + r.counts.features;
    if (f === 'kerning') return r.counts.kerning + r.counts.groups;
    return r.counts[f] ?? 0;
  }

  private build(): Row[] {
    const r = this.report;
    if (!r) return [];
    const f = this.filter;
    const out: Row[] = [];
    const want = (x: Filter): boolean => f === 'all' || f === x;
    for (const g of r.glyphs) {
      if (f !== 'all' && !g.diffs.includes(f as Aspect)) continue;
      const long = g.diffs.map((d) => { const x = g.details[d]; return x.text ?? `${ASPECT_WORD[d]}: ${fmt(x.here)} here, ${fmt(x.there)} there`; }).join('; ');
      out.push({ key: `g:${g.name}`, label: g.there !== g.name ? `${g.name} (${g.there})` : g.name, tags: g.diffs.map((d) => ASPECT_WORD[d]).join(', '), detail: long, glyph: g.name, there: g.name, long });
    }
    if (want('onlyHere')) for (const n of r.onlyHere) out.push({ key: `h:${n}`, label: n, tags: 'only here', detail: '', glyph: n, there: '', long: `${n} is only in this font.` });
    if (want('onlyThere')) for (const n of r.onlyThere) out.push({ key: `t:${n}`, label: n, tags: 'only there', detail: '', glyph: '', there: n, long: `${n} is only in the other font.` });
    if (want('kerning')) {
      for (const p of r.kerning.changed) out.push(kernRow(p, 'changed', `${p.here} here, ${p.there} there`));
      for (const p of r.kerning.onlyHere) out.push(kernRow(p, 'only here', `${p.value} here, none there`));
      for (const p of r.kerning.onlyThere) out.push(kernRow(p, 'only there', `${p.value} there, none here`));
      for (const g of r.groups) {
        const long = [g.onlyHere.length ? `only here: ${g.onlyHere.join(' ')}` : '', g.onlyThere.length ? `only there: ${g.onlyThere.join(' ')}` : ''].filter(Boolean).join('; ');
        out.push({ key: `gr:${g.group}`, label: g.group.replace(/^public\.kern[12]\./, '@'), tags: 'kerning group', detail: long, glyph: '', there: '', long });
      }
    }
    if (want('features')) {
      for (const t of r.features.onlyHere) out.push({ key: `f:${t}`, label: t, tags: 'feature only here', detail: '', glyph: '', there: '', long: `The ${t} feature is only in this font.` });
      for (const t of r.features.onlyThere) out.push({ key: `f:${t}`, label: t, tags: 'feature only there', detail: '', glyph: '', there: '', long: `The ${t} feature is only in the other font.` });
      for (const c of r.features.changed) {
        const long = [c.onlyHere.length ? `Only here: ${c.onlyHere.join('; ')}` : '', c.onlyThere.length ? `Only there: ${c.onlyThere.join('; ')}` : ''].filter(Boolean).join('. ');
        out.push({ key: `f:${c.tag}`, label: c.tag, tags: 'feature differs', detail: `${c.onlyHere.length} rules only here, ${c.onlyThere.length} only there`, glyph: '', there: '', long });
      }
    }
    const term = this.search.value.trim().toLowerCase();
    return (term ? out.filter((x) => x.label.toLowerCase().includes(term)) : out).slice(0, ROWS_MAX);
  }

  private paint(): void {
    this.body.querySelectorAll<HTMLButtonElement>('[data-f]').forEach((b) => {
      const f = b.dataset.f as Filter;
      const n = this.count(f);
      setText(q(b, '.ui-cmp-count'), String(n));
      setAttr(b, 'aria-pressed', String(f === this.filter));
      setDisabled(b, f !== 'all' && n === 0 && f !== this.filter);
    });
    this.rows = this.build();
    patchList(this.list, this.rows, {
      key: (x) => x.key,
      create: () => el('<li class="ui-cmp-row" role="option" tabindex="-1"><span class="ui-cmp-name"></span><span class="ui-cmp-tags"></span><span class="ui-cmp-brief"></span></li>'),
      update: (node, x) => {
        setText(q(node, '.ui-cmp-name'), x.label);
        setText(q(node, '.ui-cmp-tags'), x.tags);
        setText(q(node, '.ui-cmp-brief'), x.detail);
        setAttr(node, 'aria-selected', String(x.key === this.picked));
      },
    });
    if (!this.rows.some((x) => x.key === this.picked)) {
      if (this.rows[0]) this.choose(this.rows[0].key);
      else { this.picked = ''; this.clearView(this.report ? 'Nothing to show for this filter.' : ''); }
    }
  }

  private choose(key: string, focus = false): void {
    this.picked = key;
    for (const node of Array.from(this.list.children) as HTMLElement[]) {
      setAttr(node, 'aria-selected', String(node.dataset.key === key));
      if (node.dataset.key === key) { node.scrollIntoView({ block: 'nearest' }); if (focus) node.focus(); }
    }
    const row = this.rows.find((x) => x.key === key);
    if (!row) return;
    setText(this.detail, row.long);
    setDisabled(this.openBtn, !row.glyph);
    if (row.glyph || row.there) void this.view(row.glyph || row.there);
    else this.drawPair(null);
  }

  private clearView(text: string): void {
    setText(this.detail, text);
    setDisabled(this.openBtn, true);
    this.drawPair(null);
  }

  private async view(name: string): Promise<void> {
    const token = ++this.viewToken;
    try {
      const params: Record<string, string> = { path: this.path.value.trim(), name, master: this.master.value };
      if (this.other.value.trim()) params.other_master = this.other.value.trim();
      const r = await api.run('font.compare_glyph', params) as { result: PairView };
      if (token === this.viewToken) this.drawPair(r.result);
    } catch {
      if (token === this.viewToken) this.drawPair(null);
    }
  }

  private drawPair(v: PairView | null): void {
    const svgEl = q<SVGSVGElement>(this.body, '.ui-cmp-svg');
    const here = q<SVGPathElement>(svgEl, '.ui-cmp-here'), there = q<SVGPathElement>(svgEl, '.ui-cmp-there'), metrics = q<SVGPathElement>(svgEl, '.ui-cmp-metrics');
    const d = (p: string | undefined): string => p || 'M0 0';
    setAttr(here, 'd', d(v?.here?.path));
    setAttr(there, 'd', d(v?.there?.path));
    if (!v) { setAttr(metrics, 'd', 'M0 0'); return; }
    const bx = [v.here?.bounds, v.there?.bounds].filter((b): b is number[] => !!b);
    const w = Math.max(v.here?.width ?? 0, v.there?.width ?? 0, ...bx.map((b) => b[2]));
    const x0 = Math.min(0, ...bx.map((b) => b[0]));
    const y0 = Math.min(v.descender, ...bx.map((b) => b[1])), y1 = Math.max(v.ascender, ...bx.map((b) => b[3]));
    const pad = (y1 - y0) * 0.06;
    setAttr(svgEl, 'viewBox', `${x0 - pad} ${-y1 - pad} ${Math.max(1, w - x0) + pad * 2} ${y1 - y0 + pad * 2}`);
    const widths = [...new Set([v.here?.width, v.there?.width].filter((x): x is number => x !== undefined))];
    setAttr(metrics, 'd', `M${x0 - pad} 0H${w + pad}${widths.map((x) => `M${x} ${y0}V${y1}`).join('')}M0 ${y0}V${y1}`);
  }

  private jump(): void {
    const row = this.rows.find((x) => x.key === this.picked);
    if (!row?.glyph) return;
    const master = this.master.value;
    this.close();
    jumpTo(row.glyph, master);
  }
}

function fmt(v: unknown): string {
  if (Array.isArray(v)) return v.length ? v.join(' ') : 'none';
  return v === undefined || v === null ? 'none' : String(v);
}

function kernRow(p: Pair, tags: string, detail: string): Row {
  const name = (n: string): string => n.replace(/^public\.kern[12]\./, '@');
  return { key: `k:${p.left} ${p.right}`, label: `${name(p.left)} ${name(p.right)}`, tags: `kerning ${tags}`, detail, glyph: '', there: '', long: `${name(p.left)} ${name(p.right)}: ${detail}.` };
}

let dialog: CompareDialog | null = null;
commands.add({
  id: 'font.compare_dialog', title: 'Compare Fonts...', summary: 'Compare the open font with another project or a built OTF, TTF or UFO: glyphs only in one, outlines, widths, components, anchors, Unicode, kerning and features that differ, with the two outlines drawn over each other.', icon: 'glyph', group: 'Font',
  enabled: isFont, run: () => { dialog ??= new CompareDialog(); dialog.show(); },
});
