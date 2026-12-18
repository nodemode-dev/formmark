import { onShellMounted } from '../../app';
import { api } from '../../io/api';
import { commands } from '../commands';
import { el, patchList, q, setDisabled, setText } from '../dom';
import { icon } from '../icons';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';
import { attrs, type Editor, Pool, svg } from './editor';
import { type Contour, copyContours, nextIndex, prevIndex, unkey } from './geometry';
import { glyphEditor } from './index';
import { type FoundStem, findStems } from './snap-suggest';
import { onStemStore, setStemListing, setStemSuggest, type StandardStem, standardStems, type StemListing as Listing, stemListing, stemSuggestOn } from './stem-store';

interface Match { stem: FoundStem; std: StandardStem; width: number; exact: boolean }

const PILL = 4;

let ident = '';
let asked = '';
let timer = 0;
let token = 0;

function setData(node: Element, text: string): void {
  const t = node.firstChild;
  if (t instanceof Text) { if (t.data !== text) t.data = text; } else node.textContent = text;
}

const tolerance = (w: number): number => Math.max(2, Math.round(w * 0.08));

function match(stems: FoundStem[]): Match[] {
  const std = standardStems();
  const out: Match[] = [];
  for (const s of stems) {
    const width = s.b - s.a;
    let best: StandardStem | null = null;
    for (const t of std) if (t.axis === s.axis && Math.abs(width - t.width) <= tolerance(t.width) && (!best || Math.abs(width - t.width) < Math.abs(width - best.width))) best = t;
    if (best) out.push({ stem: s, std: best, width, exact: Math.abs(width - best.width) < 0.5 });
  }
  return out;
}

function fitted(contours: Contour[], m: Match, outer: boolean): Contour[] | null {
  const { stem, std } = m;
  const ax = stem.axis;
  let lo = Infinity, hi = -Infinity;
  for (const c of contours) for (const p of c) { lo = Math.min(lo, p[ax]); hi = Math.max(hi, p[ax]); }
  const centre = (lo + hi) / 2;
  const innerIsB = Math.abs(stem.b - centre) <= Math.abs(stem.a - centre);
  const moveB = outer ? !innerIsB : innerIsB;
  const at = moveB ? stem.b : stem.a;
  const delta = moveB ? stem.a + std.width - stem.b : stem.b - std.width - stem.a;
  const keys = moveB ? stem.bKeys : stem.aKeys;
  const next = copyContours(contours);
  const moved = new Set<string>();
  const move = (c: number, i: number): void => {
    const k = `${c}:${i}`;
    if (moved.has(k)) return;
    moved.add(k);
    next[c][i][ax] = Math.round((contours[c][i][ax] + delta) * 100) / 100;
  };
  for (const k of keys) {
    const { c, i } = unkey(k);
    const p = contours[c]?.[i];
    if (!p?.type || Math.abs(p[ax] - at) > 0.5) continue;
    move(c, i);
    for (const j of [prevIndex(contours[c], i), nextIndex(contours[c], i)]) if (j !== null && !contours[c][j].type) move(c, j);
  }
  return moved.size ? next : null;
}

function want(ed: Editor): void {
  const g = ed.glyph;
  if (!stemSuggestOn() || !g || !ed.isOpen || !projectStore.doc.open) return;
  const id = `${g.master}\n${projectStore.doc.revision}`;
  if (id === ident || id === asked) return;
  window.clearTimeout(timer);
  timer = window.setTimeout(() => void fetchStems(id, g.master), stemListing() ? 250 : 0);
}

async function fetchStems(id: string, master: string): Promise<void> {
  asked = id;
  const mine = ++token;
  let next: Listing | null = null;
  try {
    const r = await api.run('stems.list', { master, measure: false }) as { result: { masters: Listing[] } };
    next = r.result.masters[0] ?? null;
  } catch { next = null; }
  if (mine !== token) return;
  ident = id;
  asked = '';
  setStemListing(next);
}

async function saveStems(stems: StandardStem[], master: string): Promise<void> {
  const was = stemListing();
  if (was) setStemListing({ ...was, stems, automatic: false });
  try {
    const r = await api.run('stems.set', { stems: JSON.stringify(stems), master }) as { result: { masters: Listing[] } };
    setStemListing(r.result.masters[0] ?? stemListing());
  } catch (err) { setStemListing(was); noticeError(err); }
}

async function autoStems(master: string): Promise<void> {
  try {
    const r = await api.run('stems.auto', { master }) as { result: { masters: Listing[] } };
    const got = r.result.masters[0];
    if (got) setStemListing(got);
    notice(got?.stems.length ? `Standard stems of ${got.master}: ${got.stems.map((s) => `${s.name} ${s.width}`).join(', ')}.` : 'No stems were found to learn from; draw a few glyphs with straight stems first.', got?.stems.length ? 'ok' : 'info');
  } catch (err) { noticeError(err); }
}

class StemMarks {
  private readonly host: SVGGElement;
  private readonly pills: Pool<'path'>;
  private readonly chips: SVGGElement[] = [];
  private used = 0;
  private found: FoundStem[] = [];
  private seen: Contour[] | null = null;
  private matches: Match[] = [];

  constructor(private readonly ed: Editor) {
    const overlay = q<SVGGElement>(ed.canvas, '[data-layer="overlay"]');
    this.host = svg('g', { 'data-part': 'stem-standard', class: 'ui-stemstd' });
    overlay.appendChild(this.host);
    this.pills = new Pool(this.host, 'path', 'ui-stemstd-pill');
    this.host.addEventListener('pointerdown', (e) => {
      const chip = (e.target as Element).closest<SVGGElement>('[data-fit]');
      if (!chip || e.button !== 0) return;
      e.stopPropagation();
      e.preventDefault();
      const m = this.matches[Number(chip.dataset.fit)];
      if (m) this.apply([m], e.altKey);
    });
    ed.onRender((what) => { if (what.has('glyph') || what.has('view') || what.has('overlay')) this.paint(); });
    onStemStore(() => this.paint());
  }

  get current(): Match[] { return this.matches; }

  apply(list: Match[], outer = false): void {
    const ed = this.ed;
    if (!ed.glyph || ed.draft) return;
    let cs: Contour[] = ed.contours;
    let done = 0;
    const order = [...list].sort((a, b) => (a.stem.axis === b.stem.axis ? b.stem.a - a.stem.a : a.stem.axis < b.stem.axis ? -1 : 1));
    for (const m of order) {
      if (m.exact) continue;
      const next = fitted(cs, m, outer);
      if (next) { cs = next; done++; }
    }
    if (!done) { notice('Those stems have no points on their edges to move, so they cannot be fitted.', 'info'); return; }
    void ed.commit(cs);
  }

  private chip(): SVGGElement {
    let g = this.chips[this.used];
    if (!g) {
      g = svg('g', { class: 'ui-stemstd-chip' });
      g.append(svg('rect', { rx: 3, ry: 3 }), svg('text', {}), svg('title', {}));
      this.chips.push(g);
      this.host.appendChild(g);
    }
    if (g.style.display) g.style.display = '';
    this.used++;
    return g;
  }

  private paint(): void {
    const ed = this.ed;
    this.pills.begin();
    this.used = 0;
    const live = !!ed.draft;
    if (ed.isOpen && ed.glyph && standardStems().length) {
      const cs = ed.contours;
      if (cs !== this.seen) { this.seen = cs; this.found = findStems(cs, ed.upm); }
      this.matches = match(this.found);
      const cam = ed.camera;
      this.matches.forEach((m, k) => {
        const s = m.stem;
        const mid = (s.a + s.b) / 2, along = (s.lo + s.hi) / 2;
        const c = s.axis === 'x' ? cam.toScreen(mid, along) : cam.toScreen(along, mid);
        const span = Math.abs((s.hi - s.lo) * cam.scale);
        const len = Math.max(8, Math.min(32, span * 0.3)) / 2;
        const d = s.axis === 'x'
          ? `M${c.x - PILL} ${c.y - len + PILL}a${PILL} ${PILL} 0 0 1 ${PILL * 2} 0v${len * 2 - PILL * 2}a${PILL} ${PILL} 0 0 1 ${-PILL * 2} 0Z`
          : `M${c.x - len + PILL} ${c.y - PILL}h${len * 2 - PILL * 2}a${PILL} ${PILL} 0 0 1 0 ${PILL * 2}h${-(len * 2 - PILL * 2)}a${PILL} ${PILL} 0 0 1 0 ${-PILL * 2}Z`;
        attrs(this.pills.take(), { d, class: `ui-stemstd-pill${m.exact ? ' is-match' : ' is-near'}` });
        if (m.exact && !live) return;
        const g = this.chip();
        const text = m.exact ? `${m.std.name} ${m.std.width}` : `${Math.round(m.width * 10) / 10} to ${m.std.width} ${m.std.name}`;
        const t = g.children[1] as SVGTextElement, r = g.children[0] as SVGRectElement, tip = g.children[2] as SVGTitleElement;
        setData(t, text);
        const tipText = m.exact ? `This stem is the standard stem ${m.std.name}, ${m.std.width} units` : `Click to make this stem ${m.std.width} units, the standard stem ${m.std.name}; the inner side moves. Alt-click moves the outer side.`;
        setData(tip, tipText);
        const w = text.length * 6.4 + 10, h = 16;
        const x = s.axis === 'x' ? c.x - w / 2 : c.x + len + 6, y = s.axis === 'x' ? c.y + len + 6 : c.y - h / 2;
        attrs(r, { x: x.toFixed(1), y: y.toFixed(1), width: w.toFixed(1), height: h });
        attrs(t, { x: (x + w / 2).toFixed(1), y: (y + 11.5).toFixed(1), 'text-anchor': 'middle' });
        attrs(g, { class: `ui-stemstd-chip${m.exact ? ' is-match' : ' is-near'}${live ? ' is-live' : ''}` });
        if (m.exact) delete g.dataset.fit; else g.dataset.fit = String(k);
      });
    } else this.matches = [];
    this.pills.end();
    for (let i = this.used; i < this.chips.length; i++) if (this.chips[i].style.display !== 'none') this.chips[i].style.display = 'none';
  }
}

const ROW = `<div class="ui-stemstd-row" role="listitem"><input class="ui-input" name="stname" maxlength="31" autocomplete="off" spellcheck="false" aria-label="Stem name"><input class="ui-input" name="stwidth" inputmode="decimal" autocomplete="off" aria-label="Width in units"><button class="ui-icon-btn" type="button" data-st="remove" title="Remove this stem" aria-label="Remove this stem">${icon('close')}</button></div>`;
const PANEL = `<section class="ui-insp-section" data-part="stems"><h3 class="ui-insp-head">Stems</h3>
<label class="ui-check" title="Mark stems that match a standard stem, offer to fit those that are close, and snap to the standard widths while you draw"><input type="checkbox" name="stsuggest">Suggest stems</label>
<div class="ui-stemstd-group" data-axis="x"><div class="ui-stemstd-head"><span>Vertical</span><button class="ui-icon-btn" type="button" data-st="add" data-axis="x" title="Add a vertical stem, as wide as the selected or first vertical stem of this glyph" aria-label="Add a vertical stem">${icon('add')}</button></div><div class="ui-stemstd-list" role="list" aria-label="Vertical stems"></div></div>
<div class="ui-stemstd-group" data-axis="y"><div class="ui-stemstd-head"><span>Horizontal</span><button class="ui-icon-btn" type="button" data-st="add" data-axis="y" title="Add a horizontal stem, as thick as the selected or first horizontal stem of this glyph" aria-label="Add a horizontal stem">${icon('add')}</button></div><div class="ui-stemstd-list" role="list" aria-label="Horizontal stems"></div></div>
<p class="ui-insp-note" data-read="stems"></p>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-st="auto" title="Learn the most common stem widths of this master from its glyphs">Auto stems</button><button class="ui-btn" type="button" data-st="fit" title="Fit every stem of this glyph that is close to a standard stem">Fit glyph</button><button class="ui-btn" type="button" data-st="font" title="A histogram of every stem in the font, to pick standard stems from">Font stems...</button></div></section>`;

function mountPanel(ed: Editor, marks: StemMarks): void {
  const insp = q(ed.section, '.ui-insp');
  const section = el(PANEL);
  const after = insp.querySelector('[data-part="draw"]') ?? q(insp, '[data-part="shapes"]');
  after.after(section);
  const check = q<HTMLInputElement>(section, '[name="stsuggest"]');
  const note = q(section, '[data-read="stems"]');
  const lists = { x: q(section, '[data-axis="x"] .ui-stemstd-list'), y: q(section, '[data-axis="y"] .ui-stemstd-list') };
  const fitBtn = q<HTMLButtonElement>(section, '[data-st="fit"]');
  const master = (): string => ed.glyph?.master ?? '';
  const all = (): StandardStem[] => stemListing()?.stems ?? [];

  const commitRow = (row: HTMLElement): void => {
    const axis = row.dataset.axis as 'x' | 'y';
    const at = Number(row.dataset.index);
    const nameIn = q<HTMLInputElement>(row, '[name="stname"]'), widthIn = q<HTMLInputElement>(row, '[name="stwidth"]');
    const list = all().map((s) => ({ ...s }));
    const mine = list.filter((s) => s.axis === axis)[at];
    if (!mine) return;
    const w = Number(widthIn.value.replace(',', '.'));
    const name = nameIn.value.trim();
    if (!Number.isFinite(w) || w <= 0) { widthIn.value = String(mine.width); return; }
    if (name === mine.name && w === mine.width) return;
    mine.name = name || mine.name;
    mine.width = Math.round(w * 100) / 100;
    void saveStems(list, master());
  };

  const paint = (): void => {
    const on = stemSuggestOn();
    check.checked = on;
    const l = stemListing();
    for (const axis of ['x', 'y'] as const) {
      const items = (l?.stems ?? []).filter((s) => s.axis === axis);
      patchList(lists[axis], items.map((s, i) => ({ s, i })), {
        key: ({ i }) => `${axis}${i}`,
        create: () => el(ROW),
        update: (row, { s, i }) => {
          row.dataset.axis = axis;
          row.dataset.index = String(i);
          const n = q<HTMLInputElement>(row, '[name="stname"]'), w = q<HTMLInputElement>(row, '[name="stwidth"]');
          if (document.activeElement !== n && n.value !== s.name) n.value = s.name;
          if (document.activeElement !== w && w.value !== String(s.width)) w.value = String(s.width);
        },
      });
    }
    const text = !l ? '' : !l.stems.length ? `${l.master} has no standard stems yet. Draw some glyphs, then Auto stems.` : l.automatic ? `Measured from the outlines of ${l.master} until you change them or press Auto stems.` : `Kept with ${l.master}; TrueType and CFF hinting use them too.`;
    setText(note, on ? text : 'Stem suggestions are off.');
    setDisabled(fitBtn, !on || !marks.current.some((m) => !m.exact));
  };

  section.addEventListener('change', (e) => {
    const t = e.target as HTMLInputElement;
    if (t === check) { setOn(check.checked); return; }
    const row = t.closest<HTMLElement>('.ui-stemstd-row');
    if (row) commitRow(row);
  });
  section.addEventListener('keydown', (e) => {
    const t = e.target as HTMLElement;
    if (t instanceof HTMLInputElement && t.type !== 'checkbox') {
      e.stopPropagation();
      if (e.key === 'Enter') { e.preventDefault(); t.blur(); ed.canvas.focus({ preventScroll: true }); }
    }
  });
  section.addEventListener('click', (e) => {
    const b = (e.target as HTMLElement).closest<HTMLElement>('[data-st]');
    if (!b) return;
    const act = b.dataset.st;
    if (act === 'auto') void autoStems(master());
    else if (act === 'fit') marks.apply(marks.current);
    else if (act === 'font') commands.run('font.stems_dialog');
    else if (act === 'add') {
      const axis = b.dataset.axis as 'x' | 'y';
      const list = all().map((s) => ({ ...s }));
      const taken = new Set(list.map((s) => s.name));
      let k = 1;
      while (taken.has(`${axis === 'x' ? 'X' : 'Y'}${k}`)) k++;
      const found = findStems(ed.contours, ed.upm).filter((s) => s.axis === axis);
      const picked = found.find((s) => [...s.aKeys, ...s.bKeys].some((x) => ed.sel.has(x))) ?? found[0];
      const width = picked ? Math.round(picked.b - picked.a) : Math.round(ed.upm * 0.08);
      list.push({ name: `${axis === 'x' ? 'X' : 'Y'}${k}`, axis, width });
      void saveStems(list, master());
    } else if (act === 'remove') {
      const row = b.closest<HTMLElement>('.ui-stemstd-row');
      if (!row) return;
      const axis = row.dataset.axis, at = Number(row.dataset.index);
      let n = -1;
      void saveStems(all().filter((s) => (s.axis === axis ? ++n !== at : true)), master());
    }
  });
  onStemStore(paint);
  ed.onRender((what) => { if (what.has('glyph')) { want(ed); paint(); } });
  projectStore.onChange(({ kind }) => { if (kind !== 'previews') want(ed); });
  paint();
}

function setOn(v: boolean): void {
  if (!setStemSuggest(v)) return;
  const ed = glyphEditor();
  if (v && ed) want(ed);
}

let marks: StemMarks | null = null;

onShellMounted(() => {
  const ed = glyphEditor();
  if (!ed) return;
  marks = new StemMarks(ed);
  mountPanel(ed, marks);
});

const fontOpen = (): boolean => !!projectStore.doc.open;

commands.add({
  id: 'view.stem_suggestions', title: 'Stem Suggestions', summary: 'Turn on or off the standard stem suggestions on the canvas: a mark on stems that match a standard stem, an offer to fit stems that are close, and snapping to the standard widths while you draw.', icon: 'toolMeasure', group: 'View',
  run: () => { setOn(!stemSuggestOn()); notice(stemSuggestOn() ? 'Stem suggestions are on.' : 'Stem suggestions are off.', 'info'); },
}, {
  id: 'glyph.fit_standard_stems', title: 'Fit Stems to Standard Stems', summary: 'Make every stem of the glyph on the canvas that is close to a standard stem exactly that wide, moving its inner side; one step to undo.', icon: 'toolMeasure', group: 'Glyph',
  enabled: () => !!glyphEditor()?.glyph && stemSuggestOn(), run: () => { if (marks) marks.apply(marks.current); },
}, {
  id: 'font.auto_stems', title: 'Auto Stems', summary: 'Learn the most common vertical and horizontal stem widths of the master on the canvas (or the first master) and keep them as its standard stems.', icon: 'toolMeasure', group: 'Font',
  enabled: fontOpen, run: () => void autoStems(glyphEditor()?.glyph?.master ?? ''),
});
