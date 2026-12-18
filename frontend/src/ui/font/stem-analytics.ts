import { api } from '../../io/api';
import { commands } from '../commands';
import { Dialog } from '../dialogs';
import { el, patchList, q, setAttr, setDisabled, setText } from '../dom';
import { notice, noticeError } from '../notice';
import { isFont, jumpTo } from './analysis-common';

interface Dom { width: number; count: number }
interface Side { count: number; histogram: Array<{ from: number; count: number }>; dominant: Dom[]; min: number | null; max: number | null }
interface Off { dir: 'v' | 'h'; width: number; nearest: number; deviation: number }
interface StdStem { name: string; axis: 'x' | 'y'; width: number }
interface MasterStems { master: string; step: number; glyphs: number; vertical: Side; horizontal: Side; deviants: Array<{ glyph: string; worst: number; stems: Off[] }>; deviantCount: number }

const W = 320, H = 112, BASE = 92;
const FIG = (dir: string, label: string): string => `<figure class="ui-stem-fig" data-dir="${dir}"><figcaption><span>${label}</span><span class="ui-stem-dom"></span></figcaption>
<svg class="ui-stem-hist" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img"><path class="ui-stem-axis" d="M0 ${BASE + 0.5}H${W}"/><path class="ui-stem-bars" d="M0 0"/><path class="ui-stem-peaks" d="M0 0"/><path class="ui-stem-std-mark" d="M0 0"/><text class="ui-stem-tick" x="0" y="${H - 4}"></text><text class="ui-stem-tick" x="${W}" y="${H - 4}" text-anchor="end"></text></svg></figure>`;
const CARD = `<section class="ui-stem-card"><h3 class="ui-stem-title"></h3><div class="ui-stem-figs">${FIG('vertical', 'Vertical stems')}${FIG('horizontal', 'Horizontal stems')}</div>
<div class="ui-stem-std"><span class="ui-note ui-stem-std-text"></span><span class="ui-stem-std-add"></span><button class="ui-btn" type="button" data-std="use" title="Make the dominant widths this master's standard stems, replacing the list">Use dominant widths</button></div>
<p class="ui-note ui-stem-devhead"></p><ol class="ui-stem-devs" aria-label="Glyphs whose stems stray"></ol></section>`;
const BODY = `<div class="ui-stems">
<div class="ui-stem-controls"><label class="ui-field">Threshold, units<input class="ui-input" name="sthreshold" inputmode="decimal" placeholder="Auto: 4 percent"></label><label class="ui-field">Bin width, units<input class="ui-input" name="sstep" inputmode="decimal" placeholder="Auto"></label></div>
<p class="ui-note ui-stem-summary" aria-live="polite">Measures every glyph's vertical and horizontal stems in each master.</p>
<div class="ui-stem-cards"></div>
</div>`;

function paintSide(fig: HTMLElement, s: Side, step: number, std: StdStem[]): void {
  const svgEl = q<SVGSVGElement>(fig, 'svg');
  const mark = q<SVGPathElement>(svgEl, '.ui-stem-std-mark');
  setText(q(fig, '.ui-stem-dom'), s.dominant.length ? `dominant ${s.dominant.map((d) => `${d.width} (${d.count})`).join(', ')}` : 'none measured');
  setAttr(svgEl, 'aria-label', `${s.count} stems${s.dominant.length ? `, most often ${s.dominant[0].width} units` : ''}`);
  const bars = q<SVGPathElement>(svgEl, '.ui-stem-bars'), peaks = q<SVGPathElement>(svgEl, '.ui-stem-peaks');
  const ticks = svgEl.querySelectorAll('text');
  if (!s.histogram.length || s.min === null || s.max === null) {
    setAttr(bars, 'd', 'M0 0'); setAttr(peaks, 'd', 'M0 0'); setAttr(mark, 'd', 'M0 0'); setText(ticks[0], ''); setText(ticks[1], '');
    return;
  }
  const lo = s.histogram[0].from - step, hi = s.histogram[s.histogram.length - 1].from + step * 2;
  const span = hi - lo;
  const x = (v: number): number => ((v - lo) / span) * (W - 2) + 1;
  const top = Math.max(...s.histogram.map((b) => b.count));
  const bw = Math.max(1, x(lo + step) - x(lo) - 1);
  setAttr(bars, 'd', s.histogram.map((b) => { const h = Math.max(1, (b.count / top) * (BASE - 6)); return `M${x(b.from).toFixed(1)} ${BASE}h${bw.toFixed(1)}v${(-h).toFixed(1)}h${(-bw).toFixed(1)}Z`; }).join(''));
  setAttr(peaks, 'd', s.dominant.map((d) => `M${x(d.width).toFixed(1)} 2V${BASE}`).join('') || 'M0 0');
  setAttr(mark, 'd', std.filter((t) => t.width >= lo && t.width <= hi).map((t) => `M${x(t.width).toFixed(1)} ${BASE + 3}v6`).join('') || 'M0 0');
  setText(ticks[0], String(lo));
  setText(ticks[1], String(Math.round(hi * 10) / 10));
}

class StemDialog extends Dialog {
  private readonly cards: HTMLElement;
  private readonly summary: HTMLElement;
  private readonly go: HTMLButtonElement;
  private std = new Map<string, StdStem[]>();

  constructor() {
    super('Stem Analytics', 'stems');
    this.body.append(el(BODY));
    this.cards = q(this.body, '.ui-stem-cards');
    this.summary = q(this.body, '.ui-stem-summary');
    this.go = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Measure</button>');
    this.foot.append(this.go);
    this.go.addEventListener('click', () => void this.run());
    this.cards.addEventListener('click', (e) => {
      const act = (e.target as HTMLElement).closest<HTMLElement>('[data-std]');
      if (act) { void this.adopt(act); return; }
      const row = (e.target as HTMLElement).closest<HTMLElement>('[data-glyph]');
      if (row?.dataset.glyph) { this.close(); jumpTo(row.dataset.glyph, row.dataset.master ?? ''); }
    });
    this.cards.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.target as HTMLElement).dataset?.glyph) { e.preventDefault(); (e.target as HTMLElement).click(); } });
  }

  show(): void {
    this.open(this.go);
    void this.run();
  }

  private async adopt(b: HTMLElement): Promise<void> {
    const master = b.closest<HTMLElement>('.ui-stem-card')?.dataset.master ?? '';
    try {
      if (b.dataset.std === 'use') await api.run('stems.auto', { master, most: 3 });
      else {
        const axis = b.dataset.axis === 'y' ? 'y' : 'x';
        const list = [...(this.std.get(master) ?? [])];
        const prefix = axis === 'x' ? 'X' : 'Y';
        let k = 1;
        while (list.some((t) => t.name === `${prefix}${k}`)) k++;
        list.push({ name: `${prefix}${k}`, axis, width: Number(b.dataset.width) });
        await api.run('stems.set', { master, stems: JSON.stringify(list) });
      }
      notice(`The standard stems of ${master} changed; Undo takes it back.`, 'ok');
    } catch (err) { noticeError(err); return; }
    await this.run();
  }

  private num(name: string): number | null {
    const v = q<HTMLInputElement>(this.body, `[name="${name}"]`).value.trim();
    return v !== '' && Number.isFinite(Number(v)) && Number(v) > 0 ? Number(v) : null;
  }

  private async run(): Promise<void> {
    const params: Record<string, number> = {};
    const t = this.num('sthreshold'), s = this.num('sstep');
    if (t !== null) params.threshold = t;
    if (s !== null) params.step = s;
    setDisabled(this.go, true);
    setText(this.summary, 'Measuring...');
    try {
      const [r, l] = await Promise.all([
        api.run('font.stems', params) as Promise<{ result: { masters: MasterStems[] } }>,
        api.run('stems.list', { all_masters: true, measure: false }) as Promise<{ result: { masters: Array<{ master: string; stems: StdStem[] }> } }>,
      ]);
      this.std = new Map(l.result.masters.map((x) => [x.master, x.stems]));
      this.paint(r.result.masters, t);
    } catch (err) {
      setText(this.summary, err instanceof Error ? err.message : String(err));
    } finally { setDisabled(this.go, false); }
  }

  private paint(masters: MasterStems[], threshold: number | null): void {
    const total = masters.reduce((n, m) => n + m.deviantCount, 0);
    setText(this.summary, `${masters.length} ${masters.length === 1 ? 'master' : 'masters'}, ${masters[0]?.glyphs ?? 0} glyphs each. ${total ? `${total} glyph and master pairs have a stem more than ${threshold ?? '4 percent'}${threshold ? ' units' : ''} from the nearest dominant stem; click one to open it.` : 'Every stem is close to a dominant stem.'}`);
    patchList(this.cards, masters, {
      key: (m) => m.master,
      create: () => el(CARD),
      update: (node, m) => {
        setText(q(node, '.ui-stem-title'), `${m.master} · ${m.vertical.count} vertical and ${m.horizontal.count} horizontal stems, bins of ${m.step}`);
        const std = this.std.get(m.master) ?? [];
        node.dataset.master = m.master;
        paintSide(q(node, '[data-dir="vertical"]'), m.vertical, m.step, std.filter((t) => t.axis === 'x'));
        paintSide(q(node, '[data-dir="horizontal"]'), m.horizontal, m.step, std.filter((t) => t.axis === 'y'));
        setText(q(node, '.ui-stem-std-text'), std.length ? `Standard stems: ${std.map((t) => `${t.name} ${t.width}`).join(', ')}.` : 'No standard stems yet.');
        const close = (a: number, b: number): boolean => Math.abs(a - b) <= Math.max(2, Math.min(a, b) * 0.04);
        const offers = [...m.vertical.dominant.map((d) => ({ axis: 'x' as const, d })), ...m.horizontal.dominant.map((d) => ({ axis: 'y' as const, d }))]
          .filter((o) => !std.some((t) => t.axis === o.axis && close(t.width, o.d.width)));
        patchList(q(node, '.ui-stem-std-add'), offers, {
          key: (o) => `${o.axis}${o.d.width}`,
          create: () => el('<button class="ui-btn" type="button" data-std="add"></button>'),
          update: (b, o) => {
            b.dataset.axis = o.axis;
            b.dataset.width = String(Math.round(o.d.width));
            setText(b, `Add ${o.axis === 'x' ? 'vertical' : 'horizontal'} ${Math.round(o.d.width)}`);
            b.title = `Add ${Math.round(o.d.width)} units, measured ${o.d.count} times, to the standard stems of ${m.master}`;
          },
        });
        setText(q(node, '.ui-stem-devhead'), m.deviantCount ? `${m.deviantCount} ${m.deviantCount === 1 ? 'glyph strays' : 'glyphs stray'}${m.deviantCount > m.deviants.length ? `, the ${m.deviants.length} that stray most shown` : ''}:` : 'No glyph strays.');
        patchList(q(node, '.ui-stem-devs'), m.deviants, {
          key: (d) => d.glyph,
          create: () => el('<li class="ui-stem-dev" role="button" tabindex="0" title="Open this glyph"><span class="ui-stem-dev-name"></span><span class="ui-stem-dev-what"></span></li>'),
          update: (row, d) => {
            row.dataset.glyph = d.glyph;
            row.dataset.master = m.master;
            setText(q(row, '.ui-stem-dev-name'), d.glyph);
            setText(q(row, '.ui-stem-dev-what'), d.stems.map((s) => `${s.dir === 'v' ? 'vertical' : 'horizontal'} ${s.width} (${s.deviation > 0 ? '+' : ''}${s.deviation} from ${s.nearest})`).join(', '));
          },
        });
      },
    });
  }
}

let dialog: StemDialog | null = null;
commands.add({
  id: 'font.stems_dialog', title: 'Stem Analytics...', summary: 'Measure vertical and horizontal stems across every glyph and master: a histogram per master, the dominant stems, and the glyphs whose stems stray from them, one click from the canvas.', icon: 'toolMeasure', group: 'Font',
  enabled: isFont, run: () => { dialog ??= new StemDialog(); dialog.show(); },
});
