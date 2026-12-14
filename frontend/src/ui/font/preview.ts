import { onShellMounted } from '../../app';
import { api } from '../../io/api';
import { commands } from '../commands';
import { el, escapeHtml, patchList, q, setAttr, setClass, setHidden, setText } from '../dom';
import { icon as iconOf } from '../icons';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';
import { axesOf, locationText, userOf } from './masters';
import { openOverlay } from './overlay';
import { loadShaper, ShapedFont } from './shaper';

const NS = 'http://www.w3.org/2000/svg';
const WATERFALL = [12, 16, 20, 24, 32, 48, 72];
const SAMPLES: Array<[string, string]> = [
  ['Latin', 'Hamburgefonstiv nnonoo HHOHOO'], ['Pangram', 'The quick brown fox jumps over the lazy dog'], ['Arabic', 'مرحبا بالعالم'],
  ['Mixed', 'FormMark يكتب النص from right to left'], ['Hebrew', 'שלום עולם'], ['Greek', 'Ξεσκεπάζω την ψυχοφθόρα βδελυγμία'], ['Cyrillic', 'Съешь же ещё этих мягких французских булок'],
];

const VIEW = `<section class="ui-preview" aria-label="Text preview" hidden>
<div class="ui-preview-bar">
<select class="ui-input" name="psample" aria-label="Sample text"><option value="">Samples</option>${SAMPLES.map(([n, t]) => `<option value="${t}">${n}</option>`).join('')}</select>
<select class="ui-input" name="psource" aria-label="Font"><option value="">This font</option></select>
<label class="ui-row">Size<input type="range" name="psize" min="12" max="240" value="72"><span data-pv="size">72</span></label>
<label class="ui-row">Tracking<input type="range" name="ptrack" min="-200" max="400" step="5" value="0"><span data-pv="track">0</span></label>
<label class="ui-row">Line<input type="range" name="pline" min="0.8" max="2.4" step="0.05" value="1.2"><span data-pv="line">1.2</span></label>
<label class="ui-check"><input type="checkbox" name="pwater">Waterfall</label>
<input class="ui-input" name="pfeat" placeholder="Features, like smcp -liga" autocomplete="off" spellcheck="false" aria-label="OpenType features">
<button class="ui-btn" type="button" data-pv="print">Proof as PDF</button><button class="ui-icon-btn" type="button" data-pv="close" title="Close the preview" aria-label="Close the preview">${iconOf('close')}</button></div>
<textarea class="ui-input ui-preview-text" name="ptext" rows="2" dir="auto" spellcheck="false" aria-label="Preview text">Hamburgefonstiv nnonoo HHOHOO</textarea>
<div class="ui-preview-feats" role="group" aria-label="Features in the font; click to turn on, again to turn off"></div>
<div class="ui-preview-bar ui-preview-axes" hidden></div>
<p class="ui-insp-note ui-preview-note" aria-live="polite"></p>
<div class="ui-preview-scroll"><svg class="ui-preview-svg" aria-label="Rendered text"><defs></defs><g data-pv="lines"></g></svg></div></section>`;

class Preview {
  readonly root: HTMLElement;
  private readonly svg: SVGSVGElement;
  private readonly defs: SVGDefsElement;
  private readonly lines: SVGGElement;
  private readonly note: HTMLElement;
  private font: ShapedFont | null = null;
  private source = '';
  private fontRevision = -1;
  private order: string[] = [];
  private readonly defined = new Set<string>();
  private readonly uses: SVGUseElement[] = [];
  private timer = 0;
  private fetching: Promise<void> | null = null;
  private location: Record<string, number> | null = null;
  private builtFor = '';
  private place(): string { return this.location ? locationText(this.location) : ''; }
  private readonly varPaths = new Map<string, string>();
  private readonly missing = new Set<string>();
  private varToken = 0;

  private async fetchVar(): Promise<void> {
    const names = [...this.missing].slice(0, 400);
    this.missing.clear();
    const mine = ++this.varToken;
    try {
      const r = await api.run('interp.previews', { names: names.join(' '), location: locationText(this.location ?? {}) }) as { result: { glyphs: Record<string, { path: string }> } };
      if (mine !== this.varToken) return;
      for (const [n, g] of Object.entries(r.result.glyphs)) { this.varPaths.set(n, g.path); this.define(n, true); }
      this.layout();
    } catch (err) { noticeError(err); }
  }

  private axes(): void {
    const box = q(this.root, '.ui-preview-axes');
    const axes = axesOf();
    const insts = projectStore.doc.instances ?? [];
    const key = JSON.stringify([axes, insts.map((i) => i.name)]);
    setHidden(box, !axes.length);
    if (box.dataset.key === key) return;
    box.dataset.key = key;
    box.replaceChildren(el(`<select class="ui-input" name="pinst" aria-label="Instance"><option value="">Masters</option>${insts.map((i, n) => `<option value="${n}">${escapeHtml(i.name)}</option>`).join('')}</select>`),
      ...axes.map((a) => el(`<label class="ui-row">${escapeHtml(a.name)}<input type="range" data-paxis="${escapeHtml(a.name)}" min="${a.minimum}" max="${a.maximum}" step="any" value="${a.default}"><span data-pout="${escapeHtml(a.name)}">${a.default}</span></label>`)));
    this.location = null;
  }

  private moveTo(loc: Record<string, number> | null): void {
    this.location = loc;
    this.varPaths.clear();
    this.missing.clear();
    this.defined.clear();
    this.fontRevision = -1;
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.refresh(), 60);
  }
  private readonly toggles = new Map<string, boolean>();

  private chips(tags: string[]): void {
    for (const t of [...this.toggles.keys()]) if (!tags.includes(t)) this.toggles.delete(t);
    patchList(q(this.root, '.ui-preview-feats'), tags, {
      key: (t) => t,
      create: (t) => el(`<button class="ui-chip" type="button" data-feat="${t}" aria-pressed="mixed">${t}</button>`),
      update: (node, t) => {
        const state = this.toggles.get(t);
        setClass(node, 'is-on', state === true);
        setClass(node, 'is-off', state === false);
        setAttr(node, 'aria-pressed', state === undefined ? 'mixed' : String(state));
        setAttr(node, 'title', state === undefined ? `${t}: as apps apply it by default` : state ? `${t}: on` : `${t}: off`);
      },
    });
  }

  constructor(private readonly main: HTMLElement) {
    this.root = el(VIEW);
    main.append(this.root);
    this.svg = q<SVGSVGElement>(this.root, '.ui-preview-svg');
    this.defs = q<SVGDefsElement>(this.root, 'defs');
    this.lines = q<SVGGElement>(this.root, '[data-pv="lines"]');
    this.note = q(this.root, '.ui-preview-note');
    this.root.addEventListener('input', (e) => {
      const t = e.target as HTMLInputElement;
      if (t.dataset.paxis) {
        const loc: Record<string, number> = {};
        for (const s of this.root.querySelectorAll<HTMLInputElement>('[data-paxis]')) { loc[s.dataset.paxis!] = Number(s.value); setText(q(this.root, `[data-pout="${CSS.escape(s.dataset.paxis!)}"]`), String(Math.round(Number(s.value)))); }
        q<HTMLSelectElement>(this.root, '[name="pinst"]').value = '';
        this.moveTo(loc);
        return;
      }
      if (t.name === 'psize') setText(q(this.root, '[data-pv="size"]'), t.value);
      if (t.name === 'ptrack') setText(q(this.root, '[data-pv="track"]'), t.value);
      if (t.name === 'pline') setText(q(this.root, '[data-pv="line"]'), t.value);
      this.layout();
    });
    this.root.addEventListener('change', (e) => {
      const t = e.target as HTMLSelectElement;
      if (t.name === 'pinst') {
        const inst = (projectStore.doc.instances ?? [])[Number(t.value)];
        if (!t.value || !inst) { this.moveTo(null); return; }
        const loc: Record<string, number> = {};
        for (const a of axesOf()) {
          const v = userOf(a, inst.location[a.name] ?? a.default);
          loc[a.name] = v;
          const s = this.root.querySelector<HTMLInputElement>(`[data-paxis="${CSS.escape(a.name)}"]`);
          if (s) { s.value = String(v); setText(q(this.root, `[data-pout="${CSS.escape(a.name)}"]`), String(Math.round(v))); }
        }
        this.moveTo(loc);
        return;
      }
      if (t.name === 'psample' && t.value) { q<HTMLTextAreaElement>(this.root, '[name="ptext"]').value = t.value; t.value = ''; this.layout(); }
      if (t.name === 'psource') { this.source = t.value; this.font = null; this.clearDefs(); void this.refresh(); }
      if (t.name === 'pwater') this.layout();
    });
    this.root.addEventListener('keydown', (e) => { if (e.key !== 'Escape') e.stopPropagation(); });
    document.addEventListener('formmark:view', (e) => { if ((e as CustomEvent).detail !== 'preview' && this.isOpen) this.close(); });
    window.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && this.isOpen && !e.defaultPrevented && !openOverlay()) { this.close(); e.preventDefault(); }
    }, true);
    this.root.addEventListener('click', (e) => {
      const feat = (e.target as HTMLElement).closest<HTMLElement>('[data-feat]')?.dataset.feat;
      if (feat) {
        const now = this.toggles.get(feat);
        if (now === undefined) this.toggles.set(feat, true); else if (now) this.toggles.set(feat, false); else this.toggles.delete(feat);
        this.chips([...this.root.querySelectorAll<HTMLElement>('[data-feat]')].map((n) => n.dataset.feat!));
        this.layout();
        return;
      }
      const act = (e.target as HTMLElement).closest<HTMLElement>('[data-pv]')?.dataset.pv;
      if (act === 'close') this.close();
      if (act === 'print') this.print();
    });
    projectStore.onChange(({ kind, names }) => {
      if (!this.isOpen || this.source) return;
      if (kind === 'previews') { for (const n of names) if (this.defined.has(`pv-g-${n}`) || this.order.includes(n)) this.define(n, true); this.layout(); }
      if (kind === 'glyphs') { for (const n of names) { this.varPaths.delete(n); this.define(n, true); } this.later(); }
      if (kind === 'all') { this.axes(); this.later(); }
      if (kind === 'type') this.later();
    });
  }

  get isOpen(): boolean { return !this.root.hidden; }

  open(): void {
    document.dispatchEvent(new CustomEvent('formmark:view', { detail: 'preview' }));
    this.main.dataset.preview = '';
    this.root.hidden = false;
    this.axes();
    void this.loadSources();
    void this.refresh();
    q<HTMLTextAreaElement>(this.root, '[name="ptext"]').focus();
  }

  close(): void {
    if (this.root.contains(document.activeElement)) (document.activeElement as HTMLElement).blur();
    this.root.hidden = true;
    delete this.main.dataset.preview;
  }

  private async loadSources(): Promise<void> {
    const sel = q<HTMLSelectElement>(this.root, '[name="psource"]');
    if (sel.options.length > 1) return;
    try {
      const r = await api.run('font.system_fonts', {}) as { result: { fonts: string[] } };
      sel.append(...r.result.fonts.slice(0, 400).map((f) => { const o = document.createElement('option'); o.value = f; o.textContent = `Reference: ${f}`; return o; }));
    } catch { return; }
  }

  private later(): void { window.clearTimeout(this.timer); this.timer = window.setTimeout(() => void this.refresh(), 350); }

  private async refresh(): Promise<void> {
    if (this.fetching) return this.fetching;
    this.fetching = (async () => {
      try {
        await loadShaper();
        if (this.source) {
          if (!this.font) {
            const r = await api.run('font.reference_binary', { font: this.source }) as { result: { data: string; index: number } };
            this.font = new ShapedFont(bytes(r.result.data), r.result.index);
          }
        } else if (projectStore.doc.revision !== this.fontRevision || !this.font || this.builtFor !== this.place()) {
          const place = this.place();
          const r = await api.run(this.location ? 'interp.preview_binary' : 'font.preview_binary', this.location ? { location: place } : { master: projectStore.master }) as { result: { data: string; glyphOrder: string[]; revision: number; warning: string; features: string[] } };
          this.font = new ShapedFont(bytes(r.result.data));
          this.order = r.result.glyphOrder;
          this.fontRevision = r.result.revision;
          this.builtFor = place;
          setText(this.note, r.result.warning);
          this.chips(r.result.features);
        }
      } catch (err) { noticeError(err); }
      this.layout();
    })().finally(() => {
      this.fetching = null;
      if (!this.source && this.isOpen && this.builtFor !== this.place()) void this.refresh();
    });
    return this.fetching;
  }

  private clearDefs(): void { this.defs.replaceChildren(); this.defined.clear(); }

  private define(key: string, force = false): void {
    const id = `pv-${this.source ? 'r' : 'g'}-${key}`;
    if (this.defined.has(id) && !force) return;
    let d = '';
    if (this.source) d = this.font?.glyphPath(Number(key)) ?? '';
    else if (this.location) {
      const v = this.varPaths.get(key);
      if (v === undefined) { this.missing.add(key); return; }
      d = v;
    } else {
      const p = projectStore.preview(key);
      if (!p) { projectStore.want([key]); return; }
      d = p.path;
    }
    let node = this.defs.querySelector<SVGPathElement>(`#${CSS.escape(id)}`);
    if (!node) { node = document.createElementNS(NS, 'path'); node.id = id; this.defs.appendChild(node); }
    if (node.getAttribute('d') !== d) node.setAttribute('d', d);
    this.defined.add(id);
  }

  layout(): void {
    const font = this.font;
    if (!this.isOpen || !font) return;
    const text = q<HTMLTextAreaElement>(this.root, '[name="ptext"]').value;
    const size = Number(q<HTMLInputElement>(this.root, '[name="psize"]').value);
    const track = Number(q<HTMLInputElement>(this.root, '[name="ptrack"]').value);
    const lineH = Number(q<HTMLInputElement>(this.root, '[name="pline"]').value);
    const water = q<HTMLInputElement>(this.root, '[name="pwater"]').checked;
    const features = [...[...this.toggles].map(([t, on]) => (on ? t : `-${t}`)), ...q<HTMLInputElement>(this.root, '[name="pfeat"]').value.split(/[\s,]+/).filter(Boolean)];
    const rows = water ? WATERFALL.map((s) => ({ text: text.split('\n')[0] ?? '', size: s })) : text.split('\n').map((t) => ({ text: t, size }));
    const box = this.svg.parentElement!.clientWidth - 32;
    let y = 0, used = 0, widest = 0;
    const want: string[] = [];
    for (const row of rows) {
      const k = row.size / font.upem;
      const line = font.shapeLine(row.text, track, features);
      y += row.size * lineH;
      const startX = line.rtl ? Math.max(0, box - line.width * k) : 0;
      widest = Math.max(widest, line.width * k);
      for (const g of line.glyphs) {
        const key = this.source ? String(g.gid) : this.order[g.gid] ?? '.notdef';
        if (!this.source && !projectStore.preview(key)) want.push(key);
        this.define(key);
        let use = this.uses[used];
        if (!use) { use = document.createElementNS(NS, 'use'); this.lines.appendChild(use); this.uses.push(use); }
        used++;
        const href = `#pv-${this.source ? 'r' : 'g'}-${key}`;
        if (use.getAttribute('href') !== href) use.setAttribute('href', href);
        const tf = `translate(${(startX + g.x * k).toFixed(2)} ${(y - g.y * k).toFixed(2)}) scale(${k.toFixed(5)} ${(-k).toFixed(5)})`;
        if (use.getAttribute('transform') !== tf) use.setAttribute('transform', tf);
        if (use.style.display) use.style.display = '';
      }
    }
    for (let i = used; i < this.uses.length; i++) if (this.uses[i].style.display !== 'none') this.uses[i].style.display = 'none';
    if (want.length && !this.location) projectStore.want([...new Set(want)]);
    if (this.location && this.missing.size) void this.fetchVar();
    setAttr(this.svg, 'width', String(Math.max(box, widest + 16)));
    setAttr(this.svg, 'height', String(Math.ceil(y + 24)));
  }

  private print(): void {
    document.documentElement.dataset.printing = 'preview';
    window.print();
    delete document.documentElement.dataset.printing;
  }
}

function bytes(b64: string): Uint8Array {
  const raw = atob(b64);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

let preview: Preview | null = null;
export const textPreview = (): Preview | null => preview;

onShellMounted(({ hosts }) => {
  preview = new Preview(hosts.main);
  commands.add({
    id: 'font.preview_text', title: 'Text Preview', summary: 'Set text in the open font with real shaping (HarfBuzz), right-to-left and mixed text, size, tracking, line height, features, a waterfall and a proof to print as PDF; or compare with an installed font.', icon: 'glyph', group: 'Font', keys: 'Mod+Alt+P',
    enabled: () => projectStore.doc.open && projectStore.doc.kind === 'font', run: () => { if (preview?.isOpen) preview.close(); else preview?.open(); },
  });
  setHidden(preview.root, true);
});
