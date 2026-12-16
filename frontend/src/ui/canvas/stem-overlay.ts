import { onShellMounted } from '../../app';
import { api } from '../../io/api';
import { commands } from '../commands';
import { el, q, setAttr, store, stored } from '../dom';
import { projectStore } from '../project-store';
import { attrs, type Editor, Pool, svg } from './editor';
import { glyphEditor } from './index';

export interface Stem { dir: 'v' | 'h'; width: number; at: number; from: number; to: number; nearest: number | null; deviation: number; off: boolean }

const KEY = 'formmark.stemOverlay';
const TICK = 4;
const ICON = '<span class="ui-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M6 4v16M11 4v16"/><path d="M6 12h5M3.5 12h1M12.5 12h1"/><path d="M15 8h5M15 16h5M17.5 8v8"/></svg></span>';

let on = stored(KEY) === 'on';

class StemOverlay {
  private readonly host: SVGGElement;
  private readonly lines: Pool<'path'>;
  private readonly labels: Pool<'text'>;
  private stems: Stem[] = [];
  private shown = '';
  private asked = '';
  private timer = 0;
  private token = 0;
  readonly button: HTMLButtonElement;

  constructor(private readonly ed: Editor) {
    const overlay = q<SVGGElement>(ed.canvas, '[data-layer="overlay"]');
    this.host = svg('g', { 'data-part': 'stems', class: 'ui-stem-overlay' });
    overlay.appendChild(this.host);
    this.lines = new Pool(this.host, 'path', 'ui-stem-line');
    this.labels = new Pool(this.host, 'text', 'ui-stem-label');
    this.button = el<HTMLButtonElement>(`<button class="ui-btn ui-stems-btn" type="button" data-act="stems" aria-pressed="false" title="Show the width of each stem in this glyph">${ICON}<span>Stems</span></button>`);
    this.button.addEventListener('click', () => { this.toggle(); ed.canvas.focus({ preventScroll: true }); });
    ed.onRender((what) => {
      if (what.has('glyph')) this.want();
      if (what.has('glyph') || what.has('overlay') || what.has('view')) this.paint();
    });
    projectStore.onChange(() => this.want());
    this.sync();
  }

  toggle(): void {
    on = !on;
    store(KEY, on ? 'on' : 'off');
    this.sync();
  }

  private sync(): void {
    setAttr(this.button, 'aria-pressed', String(on));
    if (on) this.want();
    this.paint();
  }

  private ident(): string {
    const g = this.ed.glyph;
    return g ? `${g.name}\n${g.master}\n${projectStore.doc.revision}` : '';
  }

  private want(): void {
    if (!on || !this.ed.isOpen || !this.ed.glyph || this.ed.draft) return;
    const id = this.ident();
    if (id === this.shown || id === this.asked) return;
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.fetch(id), 120);
  }

  private async fetch(id: string): Promise<void> {
    const g = this.ed.glyph;
    if (!g || id !== this.ident()) return;
    this.asked = id;
    const token = ++this.token;
    try {
      const r = await api.run('glyph.stems', { name: g.name, master: g.master }) as { result: { stems: Stem[] } };
      if (token !== this.token) return;
      this.stems = r.result.stems;
      this.shown = id;
    } catch {
      if (token !== this.token) return;
      this.stems = [];
      this.shown = id;
    }
    this.asked = '';
    this.paint();
  }

  private paint(): void {
    this.lines.begin();
    this.labels.begin();
    const same = (id: string): string => id.split('\n', 2).join('\n');
    const fresh = !!this.shown && same(this.shown) === same(this.ident());
    if (on && fresh && !this.ed.draft && this.ed.isOpen) {
      const cam = this.ed.camera;
      for (const s of this.stems) {
        const a = s.dir === 'v' ? cam.toScreen(s.from, s.at) : cam.toScreen(s.at, s.from);
        const b = s.dir === 'v' ? cam.toScreen(s.to, s.at) : cam.toScreen(s.at, s.to);
        const d = s.dir === 'v'
          ? `M${a.x} ${a.y}H${b.x}M${a.x} ${a.y - TICK}V${a.y + TICK}M${b.x} ${b.y - TICK}V${b.y + TICK}`
          : `M${a.x} ${a.y}V${b.y}M${a.x - TICK} ${a.y}H${a.x + TICK}M${b.x - TICK} ${b.y}H${b.x + TICK}`;
        attrs(this.lines.take(), { d, class: `ui-stem-line${s.off ? ' is-off' : ''}` });
        const t = this.labels.take();
        const text = s.off && s.nearest !== null ? `${s.width} (${s.deviation > 0 ? '+' : ''}${s.deviation})` : String(s.width);
        if (s.dir === 'v') attrs(t, { x: (a.x + b.x) / 2, y: a.y - TICK - 3, 'text-anchor': 'middle', class: `ui-stem-label${s.off ? ' is-off' : ''}` });
        else attrs(t, { x: a.x + TICK + 3, y: (a.y + b.y) / 2 + 4, 'text-anchor': 'start', class: `ui-stem-label${s.off ? ' is-off' : ''}` });
        if (t.textContent !== text) t.textContent = text;
      }
    }
    this.lines.end();
    this.labels.end();
  }
}

let overlay: StemOverlay | null = null;

onShellMounted(() => {
  const ed = glyphEditor();
  if (!ed) return;
  overlay = new StemOverlay(ed);
  const bar = q(ed.section, '.ui-editor-bar-inner');
  bar.insertBefore(overlay.button, q(bar, '[data-act="fit"]'));
});

commands.add({
  id: 'canvas.stem_widths', title: 'Show Stem Widths', summary: 'Turn on or off the width of each vertical and horizontal stem drawn over the glyph on the canvas; stems far from the font\'s dominant stems are marked.', icon: 'toolMeasure', group: 'View',
  enabled: () => !!glyphEditor()?.glyph, run: () => overlay?.toggle(),
});
