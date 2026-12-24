import { api } from '../../io/api';
import { commands } from '../commands';
import { el, q, setAttr, setClass, setHidden, setText, setTitle } from '../dom';
import { noticeError } from '../notice';
import type { Editor, NodeSize, ViewMode } from './editor';
import { about, allPoints, boundsOf, key, type Mat, round, scale, selected, transformPoints } from './geometry';
import { setSmooth } from './handles';
import { transformSelection } from './reshape';

const ROW = (label: string, name: string, extra = ''): string => `<label class="ui-insp-field"><span>${label}</span><input class="ui-input" name="${name}" inputmode="decimal" autocomplete="off" ${extra}></label>`;

const VIEW = `<section class="ui-insp-section" data-part="glyph"><h3 class="ui-insp-head">Glyph</h3>
<div class="ui-insp-name"></div><div class="ui-insp-grid">${ROW('Width', 'width')}${ROW('Left', 'lsb')}${ROW('Right', 'rsb')}</div>
<div class="ui-insp-note" data-read="counts"></div></section>
<section class="ui-insp-section" data-part="selection"><h3 class="ui-insp-head">Selection</h3><div class="ui-insp-note" data-read="sel"></div>
<div class="ui-insp-grid">${ROW('X', 'x')}${ROW('Y', 'y')}<span data-box>${ROW('W', 'w')}</span><span data-box>${ROW('H', 'h')}</span></div>
<label class="ui-check" data-smooth><input type="checkbox" name="smooth">Smooth point</label>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-run="path.add_handles" title="Give the straight segments at the selected points handles, so they can be bent. Or hold Alt and drag a point: its handles come out with the pointer.">Add handles</button><button class="ui-btn" type="button" data-run="path.remove_handles" title="Take the handles of the selected points away">Remove handles</button><button class="ui-btn" type="button" data-run="path.balance" title="Even out the two handles of the selected curves">Balance</button></div></section>
<section class="ui-insp-section" data-part="transform"><h3 class="ui-insp-head">Transform</h3>
<div class="ui-insp-grid">${ROW('Rotate', 'rotate', 'value="15"')}<button class="ui-btn" type="button" data-do="rotate">Rotate</button>${ROW('Scale %', 'scale', 'value="110"')}<button class="ui-btn" type="button" data-do="scale">Scale</button>${ROW('Skew', 'skew', 'value="10"')}<button class="ui-btn" type="button" data-do="skew">Skew</button></div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-do="flipH" title="Mirror left to right about the centre (W on the canvas)">Flip horizontal</button><button class="ui-btn" type="button" data-do="flipV" title="Mirror top to bottom about the centre (E on the canvas)">Flip vertical</button><button class="ui-btn" type="button" data-do="delta" title="Scale, condense or slant in every master while keeping the stems">Keep stems...</button></div></section>
<section class="ui-insp-section" data-part="shapes"><h3 class="ui-insp-head">Shapes</h3>
<div class="ui-insp-grid">${ROW('Corner', 'corner', 'value="0"')}${ROW('Sides', 'sides', 'value="6"')}${ROW('Star %', 'star', 'value="0"')}</div></section>
<section class="ui-insp-section" data-part="view"><h3 class="ui-insp-head">View</h3>
<div class="ui-seg" data-group="mode"><button class="ui-btn" type="button" data-mode="outline">Outline</button><button class="ui-btn" type="button" data-mode="fill">Fill</button><button class="ui-btn" type="button" data-mode="preview">Preview</button></div>
<div class="ui-seg" data-group="nodes"><button class="ui-btn" type="button" data-nodes="small">Small nodes</button><button class="ui-btn" type="button" data-nodes="medium">Medium</button><button class="ui-btn" type="button" data-nodes="large">Large</button></div>
<label class="ui-check"><input type="checkbox" name="grid" checked>Grid</label><label class="ui-check"><input type="checkbox" name="snap" checked>Snap</label></section>`;

const num = (v: string): number | null => { const n = Number(v.replace(',', '.')); return Number.isFinite(n) ? n : null; };
type MetricSide = 'left' | 'right' | 'width';

export function mountInspector(ed: Editor): void {
  const host = q(ed.section, '.ui-inspector');
  host.append(el(`<div class="ui-insp">${VIEW}</div>`));
  const input = (n: string): HTMLInputElement => q<HTMLInputElement>(host, `[name="${n}"]`);
  const read = (n: string): HTMLElement => q(host, `[data-read="${n}"]`);
  const name = q(host, '.ui-insp-name');
  const boxes = Array.from(host.querySelectorAll<HTMLElement>('[data-box]'));
  const smoothRow = q(host, '[data-smooth]');

  const setValue = (i: HTMLInputElement, v: string): void => { if (document.activeElement !== i && i.value !== v) i.value = v; };
  const keyOf = (side: MetricSide): string => ed.glyph?.metricsKeys?.[side] ?? '';
  const showMetric = (n: string, side: MetricSide, value: string): void => {
    const i = input(n);
    const k = keyOf(side);
    setClass(i, 'is-keyed', !!k);
    setTitle(i, k ? `${k} gives ${value || 'nothing yet'}; type a number to unlink, or clear the field to drop the expression` : 'A number, or an expression like =n, =o+10, =|H or =n*0.9');
    setValue(i, k ? `${k} · ${value}` : value);
  };

  const paint = (): void => {
    const g = ed.glyph;
    if (!g) return;
    setText(name, `${g.name}${g.unicodes.length ? `  U+${g.unicodes.join(' U+')}` : ''}`);
    const all = boundsOf(allPoints(ed.contours));
    showMetric('width', 'width', String(g.width));
    showMetric('lsb', 'left', all ? String(round(all.x0)) : '');
    showMetric('rsb', 'right', all ? String(round(g.width - all.x1)) : '');
    input('lsb').disabled = input('rsb').disabled = !all;
    setText(read('counts'), `${ed.contours.length} contours, ${allPoints(ed.contours).length} points`);
    const pts = selected(ed.contours, ed.sel);
    setText(read('sel'), pts.length ? `${pts.length} point${pts.length === 1 ? '' : 's'} selected` : 'Nothing selected; transforms apply to the whole glyph.');
    const b = boundsOf(pts);
    for (const n of ['x', 'y', 'w', 'h']) input(n).disabled = !b;
    for (const box of boxes) setHidden(box, pts.length < 2);
    if (b) { setValue(input('x'), String(round(b.x0))); setValue(input('y'), String(round(b.y0))); setValue(input('w'), String(round(b.x1 - b.x0))); setValue(input('h'), String(round(b.y1 - b.y0))); }
    const one = pts.length === 1 && pts[0].type ? pts[0] : null;
    setHidden(smoothRow, !one);
    if (one) input('smooth').checked = !!one.smooth;
    host.querySelectorAll<HTMLElement>('[data-mode]').forEach((m) => setAttr(m, 'aria-pressed', String(m.dataset.mode === ed.mode)));
    host.querySelectorAll<HTMLElement>('[data-nodes]').forEach((m) => setAttr(m, 'aria-pressed', String(m.dataset.nodes === ed.nodeSize)));
    if (input('grid').checked !== ed.showGrid) input('grid').checked = ed.showGrid;
    if (input('snap').checked !== ed.snapOn) input('snap').checked = ed.snapOn;
  };
  ed.onRender((what) => { if (what.has('glyph') || what.has('overlay') || what.has('metrics') || what.has('view')) paint(); });

  const onField = (n: string, fn: (v: number) => void): void => {
    const i = input(n);
    const go = (): void => { const v = num(i.value); if (v !== null) fn(v); };
    i.addEventListener('change', go);
    i.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); go(); ed.canvas.focus({ preventScroll: true }); } e.stopPropagation(); });
  };
  const metricField = (n: string, side: MetricSide): void => {
    const i = input(n);
    let sent: string | null = null;
    i.addEventListener('focus', () => { sent = null; const k = keyOf(side); if (k) { i.value = k; i.select(); } });
    i.addEventListener('blur', () => paint());
    const go = (): void => {
      const g = ed.glyph;
      const text = i.value.trim();
      if (!g || text === sent) return;
      sent = text;
      const k = keyOf(side);
      const done = (): void => { void ed.load(g.name); };
      const failed = (err: unknown): void => { noticeError(err); paint(); };
      if (text.startsWith('=')) { if (text !== k) void api.run('glyph.set_metrics_keys', { name: g.name, [side]: text }).then(done, failed); return; }
      if (!text) { if (k) void api.run('glyph.set_metrics_keys', { name: g.name, [side]: '' }).then(done, failed); return; }
      if (k && text.startsWith(`${k} · `)) return;
      const v = num(text);
      if (v === null) { paint(); return; }
      if (side === 'width' && !k) { void ed.commitWidth(v); return; }
      void api.run('glyph.set_metrics', { names: g.name, [side]: v, master: g.master }).then(done, failed);
    };
    i.addEventListener('change', go);
    i.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); go(); ed.canvas.focus({ preventScroll: true }); } e.stopPropagation(); });
  };
  metricField('width', 'width');
  metricField('lsb', 'left');
  metricField('rsb', 'right');
  const placeBox = (fn: (b: { x0: number; y0: number; x1: number; y1: number }, v: number) => Mat | null) => (v: number): void => {
    const b = boundsOf(selected(ed.contours, ed.sel));
    if (!b) return;
    const m = fn(b, v);
    if (m) void ed.commit(transformPoints(ed.contours, ed.sel, m));
  };
  onField('x', placeBox((b, v) => [1, 0, 0, 1, v - b.x0, 0]));
  onField('y', placeBox((b, v) => [1, 0, 0, 1, 0, v - b.y0]));
  onField('w', placeBox((b, v) => (b.x1 - b.x0 > 0 ? about(scale(v / (b.x1 - b.x0), 1), b.x0, b.y0) : null)));
  onField('h', placeBox((b, v) => (b.y1 - b.y0 > 0 ? about(scale(1, v / (b.y1 - b.y0)), b.x0, b.y0) : null)));
  onField('corner', (v) => { ed.cornerRadius = Math.max(0, v); });
  onField('sides', (v) => { ed.shapeSides = Math.max(3, Math.min(64, Math.round(v))); });
  onField('star', (v) => { ed.starInner = Math.max(0, Math.min(95, v)) / 100; });

  input('smooth').addEventListener('change', () => {
    const k = [...ed.sel][0];
    if (!k) return;
    const [c, i] = k.split(':').map(Number);
    const made = setSmooth(ed.contours, [{ c, i }], input('smooth').checked);
    ed.sel = new Set(made.at.map(key));
    void ed.commit(made.contours);
  });
  input('grid').addEventListener('change', () => { ed.showGrid = input('grid').checked; ed.saveView(); ed.invalidate('grid'); });
  input('snap').addEventListener('change', () => { ed.snapOn = input('snap').checked; ed.saveView(); });

  host.addEventListener('click', (e) => {
    const t = (e.target as HTMLElement).closest<HTMLElement>('[data-do], [data-run], [data-mode], [data-nodes]');
    if (!t || !host.contains(t)) return;
    if (t.dataset.run) { commands.run(t.dataset.run); return; }
    if (t.dataset.mode) { ed.mode = t.dataset.mode as ViewMode; ed.saveView(); ed.invalidate('glyph', 'overlay'); paint(); return; }
    if (t.dataset.nodes) { ed.nodeSize = t.dataset.nodes as NodeSize; ed.saveView(); ed.invalidate('overlay'); paint(); return; }
    const v = (n: string): number => num(input(n).value) ?? 0;
    switch (t.dataset.do) {
      case 'rotate': transformSelection(ed, { rotate: v('rotate') }); break;
      case 'scale': transformSelection(ed, { scale_x: v('scale') }); break;
      case 'skew': transformSelection(ed, { slant: v('skew') }); break;
      case 'flipH': transformSelection(ed, { flip: 'horizontal' }); break;
      case 'flipV': transformSelection(ed, { flip: 'vertical' }); break;
      case 'delta': commands.run('glyph.delta_transform_dialog'); break;
    }
  });
}
