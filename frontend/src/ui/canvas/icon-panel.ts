import { api } from '../../io/api';
import { el, q, setAttr, setHidden } from '../dom';
import { noticeError } from '../notice';
import { attrs, type Editor, svg } from './editor';
import { pathD } from './geometry';
import { GUIDES } from './guides';

const SIZES = [12, 16, 20, 24, 32, 48, 64];
const PIXEL_SIZES = [16, 20, 24, 32, 48];
const PIXEL_BOX = 192;
const INKS: Array<[string, string]> = [['text', 'Ink'], ['accent', 'Accent']];

const SECTION = `<section class="ui-insp-section" data-part="icon"><h3 class="ui-insp-head">Icon</h3>
<label class="ui-check"><input type="checkbox" name="live">Live stroke (edit the centre lines)</label>
<div class="ui-insp-grid" data-live><label class="ui-insp-field"><span>Width (cells)</span><input class="ui-input" name="iwidth" inputmode="decimal" autocomplete="off"></label>
<label class="ui-insp-field"><span>Caps</span><select class="ui-input" name="icap"><option value="">Set's</option><option>butt</option><option>round</option><option>square</option></select></label>
<label class="ui-insp-field"><span>Joins</span><select class="ui-input" name="ijoin"><option value="">Set's</option><option>miter</option><option>round</option><option>bevel</option></select></label></div>
<h3 class="ui-insp-head">At size</h3>
<div class="ui-atsize" data-bg="dark"></div><div class="ui-atsize is-light" data-bg="light"></div>
<div class="ui-seg ui-chips" data-group="ink"></div>
<h3 class="ui-insp-head">Pixels</h3>
<div class="ui-seg ui-chips" data-group="px"></div>
<canvas class="ui-pixels" width="${PIXEL_BOX}" height="${PIXEL_BOX}" aria-label="Pixel preview"></canvas>
<h3 class="ui-insp-head">Icon set</h3>
<div class="ui-insp-grid"><label class="ui-insp-field"><span>Grid</span><input class="ui-input" name="sgrid" inputmode="numeric" autocomplete="off"></label>
<label class="ui-insp-field"><span>Padding</span><input class="ui-input" name="spad" inputmode="decimal" autocomplete="off"></label>
<label class="ui-insp-field"><span>Stroke</span><input class="ui-input" name="swidth" inputmode="decimal" autocomplete="off"></label>
<label class="ui-insp-field"><span>Corner radius</span><input class="ui-input" name="sradius" inputmode="decimal" autocomplete="off"></label></div>
<div class="ui-guide-list" data-guides></div></section>`;

export function mountIconPanel(ed: Editor): void {
  const insp = q(ed.section, '.ui-insp');
  const section = el(SECTION);
  q(insp, '[data-part="glyph"]').after(section);
  const input = (n: string): HTMLInputElement => q<HTMLInputElement>(section, `[name="${n}"]`);
  const select = (n: string): HTMLSelectElement => q<HTMLSelectElement>(section, `[name="${n}"]`);
  const liveRow = q(section, '[data-live]');
  const guideList = q(section, '[data-guides]');
  for (const g of GUIDES) guideList.append(el(`<label class="ui-check"><input type="checkbox" data-guide="${g.id}">${g.title}</label>`));
  let ink = 'text';
  let px = 24;
  const inkSeg = q(section, '[data-group="ink"]');
  for (const [id, label] of INKS) inkSeg.append(el(`<button class="ui-btn" type="button" data-ink="${id}" aria-pressed="${id === ink}">${label}</button>`));
  const pxSeg = q(section, '[data-group="px"]');
  for (const s of PIXEL_SIZES) pxSeg.append(el(`<button class="ui-btn" type="button" data-px="${s}" aria-pressed="${s === px}">${s}</button>`));

  const minis: Array<{ path: SVGPathElement; svg: SVGSVGElement }> = [];
  for (const row of section.querySelectorAll<HTMLElement>('.ui-atsize')) {
    for (const s of SIZES) {
      const box = svg('svg', { width: s, height: s, class: 'ui-atsize-mini', 'aria-hidden': 'true' });
      const g = svg('g');
      const p = svg('path', { class: 'ui-atsize-path' });
      g.appendChild(p);
      box.appendChild(g);
      row.appendChild(box);
      minis.push({ path: p, svg: box });
    }
  }
  const pixels = q<HTMLCanvasElement>(section, '.ui-pixels');
  const small = document.createElement('canvas');

  const setValue = (i: HTMLInputElement, v: string): void => { if (document.activeElement !== i && i.value !== v) i.value = v; };

  const drawPixels = (d: string, live: ReturnType<Editor['liveStroke']>): void => {
    const ctx = pixels.getContext('2d');
    const sctx = small.getContext('2d');
    if (!ctx || !sctx) return;
    if (small.width !== px) { small.width = px; small.height = px; }
    const h = ed.ascender - ed.descender;
    const k = px / Math.max(ed.upm, h);
    sctx.setTransform(1, 0, 0, 1, 0, 0);
    sctx.clearRect(0, 0, px, px);
    sctx.setTransform(k, 0, 0, -k, 0, ed.ascender * k);
    const styles = getComputedStyle(section);
    const colour = styles.getPropertyValue(ink === 'accent' ? '--accent-color' : '--text-primary').trim() || '#fff';
    const path = new Path2D(d);
    if (live) {
      sctx.strokeStyle = colour; sctx.lineWidth = live.width; sctx.lineCap = live.cap as CanvasLineCap; sctx.lineJoin = live.join as CanvasLineJoin;
      sctx.stroke(path);
    } else {
      sctx.fillStyle = colour;
      sctx.fill(path, 'nonzero');
    }
    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, PIXEL_BOX, PIXEL_BOX);
    ctx.drawImage(small, 0, 0, PIXEL_BOX, PIXEL_BOX);
    const step = PIXEL_BOX / px;
    ctx.strokeStyle = styles.getPropertyValue('--line-1').trim() || 'rgba(128,128,128,0.3)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let i = 1; i < px; i++) { const v = Math.round(i * step) + 0.5; ctx.moveTo(v, 0); ctx.lineTo(v, PIXEL_BOX); ctx.moveTo(0, v); ctx.lineTo(PIXEL_BOX, v); }
    ctx.stroke();
  };

  const paintGlyph = (): void => {
    const g = ed.glyph;
    if (!g || ed.doc.kind !== 'icons') return;
    const live = ed.liveStroke();
    const d = (pathD(ed.contours) || 'M0 0') + (g.componentsPath ? ` ${g.componentsPath}` : '');
    const h = ed.ascender - ed.descender;
    const view = `0 ${-ed.ascender} ${Math.max(ed.upm, 1)} ${Math.max(h, 1)}`;
    for (const m of minis) {
      attrs(m.svg, { viewBox: view, class: `ui-atsize-mini is-${ink}` });
      attrs(m.path, live
        ? { d, transform: 'scale(1 -1)', 'stroke-width': live.width, 'stroke-linecap': live.cap, 'stroke-linejoin': live.join, class: 'ui-atsize-path is-stroke' }
        : { d, transform: 'scale(1 -1)', 'stroke-width': 0, 'stroke-linecap': 'butt', 'stroke-linejoin': 'miter', class: 'ui-atsize-path' });
    }
    drawPixels(d, live);
  };

  const paintMeta = (): void => {
    const icons = ed.doc.kind === 'icons';
    setHidden(section, !icons);
    const g = ed.glyph, style = ed.doc.iconStyle;
    if (!icons || !g || !style) return;
    input('live').checked = !!g.stroke;
    setHidden(liveRow, !g.stroke);
    setValue(input('iwidth'), String(g.stroke?.width ?? style.stroke.width));
    if (document.activeElement !== select('icap')) select('icap').value = g.stroke?.cap ?? '';
    if (document.activeElement !== select('ijoin')) select('ijoin').value = g.stroke?.join ?? '';
    setValue(input('sgrid'), String(style.grid));
    setValue(input('spad'), String(style.padding));
    setValue(input('swidth'), String(style.stroke.width));
    setValue(input('sradius'), String(style.cornerRadius));
    guideList.querySelectorAll<HTMLInputElement>('[data-guide]').forEach((c) => { c.checked = style.guides.includes(c.dataset.guide!); });
    inkSeg.querySelectorAll<HTMLElement>('[data-ink]').forEach((b) => setAttr(b, 'aria-pressed', String(b.dataset.ink === ink)));
    pxSeg.querySelectorAll<HTMLElement>('[data-px]').forEach((b) => setAttr(b, 'aria-pressed', String(Number(b.dataset.px) === px)));
  };

  ed.onRender((what) => {
    if (what.has('glyph') || what.has('overlay')) paintGlyph();
    if (what.has('glyph') || what.has('grid')) paintMeta();
  });

  const run = (name: string, params: Record<string, unknown>): void => {
    void api.run(name, params).then(() => ed.glyph && ed.load(ed.glyph.name), (err) => { noticeError(err); paintMeta(); });
  };
  const num = (v: string): number | null => { const n = Number(v.replace(',', '.')); return v.trim() && Number.isFinite(n) ? n : null; };
  section.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target instanceof HTMLInputElement) { e.preventDefault(); e.target.blur(); } e.stopPropagation(); });
  section.addEventListener('change', (e) => {
    const t = e.target as HTMLInputElement;
    const g = ed.glyph;
    if (!g) return;
    if (t.name === 'live') { run('icon.set_stroke', { name: g.name, live: t.checked, master: g.master }); return; }
    if (t.name === 'iwidth') { const v = num(t.value); if (v !== null) run('icon.set_stroke', { name: g.name, width: v, master: g.master }); return; }
    if (t.name === 'icap' || t.name === 'ijoin') { if (t.value) run('icon.set_stroke', { name: g.name, [t.name === 'icap' ? 'cap' : 'join']: t.value, master: g.master }); return; }
    if (t.name === 'sgrid') { const v = num(t.value); if (v !== null) run('icon.set_grid', { grid: Math.round(v) }); return; }
    if (t.name === 'spad') { const v = num(t.value); if (v !== null) run('icon.set_grid', { padding: v }); return; }
    if (t.name === 'swidth') { const v = num(t.value); if (v !== null) run('icon.set_style', { stroke_width: v }); return; }
    if (t.name === 'sradius') { const v = num(t.value); if (v !== null) run('icon.set_style', { corner_radius: v }); return; }
    if (t.dataset.guide) {
      const on = [...guideList.querySelectorAll<HTMLInputElement>('[data-guide]')].filter((c) => c.checked).map((c) => c.dataset.guide);
      run('icon.set_grid', { guides: on.length ? on.join(',') : 'none' });
    }
  });
  section.addEventListener('click', (e) => {
    const b = (e.target as HTMLElement).closest<HTMLElement>('[data-ink], [data-px]');
    if (!b) return;
    if (b.dataset.ink) ink = b.dataset.ink;
    if (b.dataset.px) px = Number(b.dataset.px);
    paintMeta();
    paintGlyph();
  });
}
