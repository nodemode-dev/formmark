import { api } from '../../io/api';
import { el, q, setAttr, setClass, setHidden, setText, setTitle } from '../dom';
import { noticeError } from '../notice';
import type { Editor, NodeSize, ViewMode } from './editor';
import { about, allPoints, boundsOf, type Mat, reverseContour, rotate, round, scale, selected, skew, transformPoints } from './geometry';

const ROW = (label: string, name: string, extra = ''): string => `<label class="ui-insp-field"><span>${label}</span><input class="ui-input" name="${name}" inputmode="decimal" autocomplete="off" ${extra}></label>`;

const VIEW = `<section class="ui-insp-section" data-part="glyph"><h3 class="ui-insp-head">Glyph</h3>
<div class="ui-insp-name"></div><div class="ui-insp-grid">${ROW('Width', 'width')}${ROW('Left', 'lsb')}${ROW('Right', 'rsb')}</div>
<div class="ui-insp-note" data-read="counts"></div></section>
<section class="ui-insp-section" data-part="selection"><h3 class="ui-insp-head">Selection</h3><div class="ui-insp-note" data-read="sel"></div>
<div class="ui-insp-grid">${ROW('X', 'x')}${ROW('Y', 'y')}<span data-box>${ROW('W', 'w')}</span><span data-box>${ROW('H', 'h')}</span></div>
<label class="ui-check" data-smooth><input type="checkbox" name="smooth">Smooth point</label></section>
<section class="ui-insp-section" data-part="transform"><h3 class="ui-insp-head">Transform</h3>
<div class="ui-insp-grid">${ROW('Rotate', 'rotate', 'value="15"')}<button class="ui-btn" type="button" data-do="rotate">Rotate</button>${ROW('Scale %', 'scale', 'value="110"')}<button class="ui-btn" type="button" data-do="scale">Scale</button>${ROW('Skew', 'skew', 'value="10"')}<button class="ui-btn" type="button" data-do="skew">Skew</button></div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-do="flipH">Flip horizontal</button><button class="ui-btn" type="button" data-do="flipV">Flip vertical</button></div></section>
<section class="ui-insp-section" data-part="shapes"><h3 class="ui-insp-head">Shapes</h3>
<div class="ui-insp-grid">${ROW('Corner', 'corner', 'value="0"')}${ROW('Sides', 'sides', 'value="6"')}${ROW('Star %', 'star', 'value="0"')}</div></section>
<section class="ui-insp-section" data-part="view"><h3 class="ui-insp-head">View</h3>
<div class="ui-seg" data-group="mode"><button class="ui-btn" type="button" data-mode="outline">Outline</button><button class="ui-btn" type="button" data-mode="fill">Fill</button><button class="ui-btn" type="button" data-mode="preview">Preview</button></div>
<div class="ui-seg" data-group="nodes"><button class="ui-btn" type="button" data-nodes="small">Small nodes</button><button class="ui-btn" type="button" data-nodes="medium">Medium</button><button class="ui-btn" type="button" data-nodes="large">Large</button></div>
<label class="ui-check"><input type="checkbox" name="grid" checked>Grid</label><label class="ui-check"><input type="checkbox" name="snap" checked>Snap</label></section>
<section class="ui-insp-section" data-part="trace"><h3 class="ui-insp-head">Tracing image</h3>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-do="place">Place image</button><button class="ui-btn" type="button" data-do="unplace">Remove</button></div>
<label class="ui-row" data-trace>Opacity<input type="range" name="opacity" min="0.05" max="1" step="0.05" value="0.35"></label>
<label class="ui-row" data-trace>Size<input type="range" name="bgscale" min="0.25" max="2" step="0.05" value="1"></label>
<label class="ui-check" data-trace><input type="checkbox" name="lock" checked>Locked</label><input type="file" accept="image/*" hidden name="file"></section>`;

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
  const traceRows = Array.from(host.querySelectorAll<HTMLElement>('[data-trace]'));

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
    for (const r of traceRows) setHidden(r, !ed.background);
    if (input('grid').checked !== ed.showGrid) input('grid').checked = ed.showGrid;
    if (input('snap').checked !== ed.snapOn) input('snap').checked = ed.snapOn;
  };
  ed.onRender((what) => { if (what.has('glyph') || what.has('overlay') || what.has('metrics') || what.has('view')) paint(); });

  const commitTransform = (m: Mat): void => {
    const pts = ed.sel.size ? selected(ed.contours, ed.sel) : allPoints(ed.contours);
    const b = boundsOf(pts);
    if (!b) return;
    let next = transformPoints(ed.contours, ed.sel, about(m, (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2));
    if (m[0] * m[3] - m[1] * m[2] < 0) {
      const whole = new Set(next.map((_, ci) => ci).filter((ci) => !ed.sel.size || next[ci].every((_, i) => ed.sel.has(`${ci}:${i}`))));
      next = next.map((c, ci) => (whole.has(ci) ? reverseContour(c) : c));
      if (ed.sel.size) ed.sel = new Set(next.flatMap((c, ci) => (whole.has(ci) ? c.map((_, i) => `${ci}:${i}`) : [])).concat([...ed.sel].filter((k) => !whole.has(Number(k.split(':')[0])))));
    }
    void ed.commit(next);
  };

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
    const next = ed.contours.map((x) => x.map((p) => ({ ...p })));
    next[c][i].smooth = input('smooth').checked;
    void ed.commit(next);
  });
  input('grid').addEventListener('change', () => { ed.showGrid = input('grid').checked; ed.saveView(); ed.invalidate('grid'); });
  input('snap').addEventListener('change', () => { ed.snapOn = input('snap').checked; ed.saveView(); });
  input('opacity').addEventListener('input', () => { if (ed.background) { ed.background.opacity = Number(input('opacity').value); ed.invalidate('bg'); } });
  input('bgscale').addEventListener('input', () => { if (ed.background) { ed.background.scale = Number(input('bgscale').value); ed.invalidate('bg'); } });
  input('lock').addEventListener('change', () => { if (ed.background) ed.background.locked = input('lock').checked; });
  input('file').addEventListener('change', () => {
    const file = input('file').files?.[0];
    if (!file) return;
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      if (ed.background) URL.revokeObjectURL(ed.background.url);
      ed.background = { url, opacity: Number(input('opacity').value), locked: true, x: 0, y: ed.descender, scale: 1, ratio: img.naturalWidth / Math.max(1, img.naturalHeight) };
      ed.invalidate('bg');
      paint();
    };
    img.src = url;
    input('file').value = '';
  });

  host.addEventListener('click', (e) => {
    const t = (e.target as HTMLElement).closest<HTMLElement>('[data-do], [data-mode], [data-nodes]');
    if (!t || !host.contains(t)) return;
    if (t.dataset.mode) { ed.mode = t.dataset.mode as ViewMode; ed.saveView(); ed.invalidate('glyph', 'overlay'); paint(); return; }
    if (t.dataset.nodes) { ed.nodeSize = t.dataset.nodes as NodeSize; ed.saveView(); ed.invalidate('overlay'); paint(); return; }
    const v = (n: string): number => num(input(n).value) ?? 0;
    switch (t.dataset.do) {
      case 'rotate': commitTransform(rotate(v('rotate'))); break;
      case 'scale': commitTransform(scale(v('scale') / 100, v('scale') / 100)); break;
      case 'skew': commitTransform(skew(v('skew'), 0)); break;
      case 'flipH': commitTransform(scale(-1, 1)); break;
      case 'flipV': commitTransform(scale(1, -1)); break;
      case 'place': input('file').click(); break;
      case 'unplace': if (ed.background) { URL.revokeObjectURL(ed.background.url); ed.background = null; ed.invalidate('bg'); paint(); } break;
    }
  });
}
