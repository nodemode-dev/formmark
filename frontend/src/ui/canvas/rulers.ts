import { attrs, type Editor, type Guide, svg } from './editor';

const RULER = 20;

function step(scale: number): number {
  const target = 60 / scale;
  const p = 10 ** Math.floor(Math.log10(target));
  return [1, 2, 5, 10].map((m) => m * p).find((s) => s >= target) ?? 10 * p;
}

function ticks(host: SVGSVGElement, horizontal: boolean, ed: Editor): void {
  const cam = ed.camera;
  const s = step(cam.scale);
  const a = horizontal ? cam.toFont(0, 0).x : cam.toFont(0, cam.height).y;
  const b = horizontal ? cam.toFont(cam.width, 0).x : cam.toFont(0, 0).y;
  let path = host.querySelector<SVGPathElement>('path');
  if (!path) { path = svg('path', { class: 'ui-ruler-ticks' }); host.appendChild(path); }
  const parts: string[] = [];
  const texts: Array<[number, string]> = [];
  for (let v = Math.ceil(a / (s / 5)) * (s / 5); v <= b && parts.length < 600; v += s / 5) {
    const scr = horizontal ? cam.toScreen(v, 0).x : cam.toScreen(0, v).y;
    const major = Math.abs(Math.round(v / s) * s - v) < s / 1000;
    const len = major ? RULER * 0.6 : RULER * 0.25;
    parts.push(horizontal ? `M${scr} ${RULER}v${-len}` : `M${RULER} ${scr}h${-len}`);
    if (major) texts.push([scr, String(Math.round(v))]);
  }
  attrs(path, { d: parts.join('') || 'M0 0' });
  const labels = Array.from(host.querySelectorAll('text'));
  texts.forEach(([at, label], i) => {
    let t = labels[i];
    if (!t) { t = svg('text', { class: 'ui-ruler-label' }); host.appendChild(t); }
    if (horizontal) attrs(t, { x: at + 3, y: 9, transform: '' });
    else attrs(t, { x: 3, y: at - 3, transform: `rotate(-90 3 ${at - 3})` });
    if (t.textContent !== label) t.textContent = label;
    if (t.style.display) t.style.display = '';
  });
  for (let i = texts.length; i < labels.length; i++) if (labels[i].style.display !== 'none') labels[i].style.display = 'none';
}

function paintGuides(ed: Editor, extra: Guide | null): void {
  const host = ed.layers.guides;
  const cam = ed.camera;
  const a = cam.toFont(0, cam.height), b = cam.toFont(cam.width, 0);
  const list = [...(ed.glyph?.guidelines ?? []), ...(extra ? [extra] : [])];
  const nodes = Array.from(host.querySelectorAll('path'));
  list.forEach((g, i) => {
    let n = nodes[i];
    if (!n) { n = svg('path', { class: 'ui-guide', 'vector-effect': 'non-scaling-stroke' }); host.appendChild(n); }
    const rad = (g.angle * Math.PI) / 180;
    const far = 4 * Math.max(b.x - a.x, b.y - a.y);
    const d = g.angle % 180 === 0 ? `M${a.x} ${g.y}H${b.x}` : g.angle % 180 === 90 ? `M${g.x} ${a.y}V${b.y}` : `M${g.x - Math.cos(rad) * far} ${g.y - Math.sin(rad) * far}L${g.x + Math.cos(rad) * far} ${g.y + Math.sin(rad) * far}`;
    attrs(n, { d, class: extra && i === list.length - 1 ? 'ui-guide is-new' : `ui-guide${g.magnet ? ' is-magnet' : ''}` });
    if (n.style.display) n.style.display = '';
  });
  for (let i = list.length; i < nodes.length; i++) if (nodes[i].style.display !== 'none') nodes[i].style.display = 'none';
}

export function mountRulers(ed: Editor): void {
  let fresh: Guide | null = null;
  ed.onRender((what) => {
    if (what.has('rulers')) { ticks(ed.rulerTop, true, ed); ticks(ed.rulerLeft, false, ed); }
    if (what.has('guides') || what.has('view')) paintGuides(ed, fresh);
  });
  const start = (horizontal: boolean) => (e: PointerEvent): void => {
    if (e.button !== 0 || !ed.glyph) return;
    e.preventDefault();
    (e.target as Element).setPointerCapture(e.pointerId);
    fresh = { x: 0, y: 0, angle: horizontal ? 0 : 90, name: '' };
    const follow = (ev: PointerEvent): void => {
      const r = ed.canvas.getBoundingClientRect();
      const p = ed.camera.toFont(ev.clientX - r.left, ev.clientY - r.top);
      if (fresh) { fresh.x = Math.round(p.x); fresh.y = Math.round(p.y); }
      paintGuides(ed, fresh);
    };
    const done = (ev: PointerEvent): void => {
      const r = ed.canvas.getBoundingClientRect();
      const inside = ev.clientX >= r.left && ev.clientX <= r.right && ev.clientY >= r.top && ev.clientY <= r.bottom;
      const made = fresh;
      fresh = null;
      (e.target as Element).removeEventListener('pointermove', follow as EventListener);
      (e.target as Element).removeEventListener('pointerup', done as EventListener);
      if (inside && made && ed.glyph) void ed.commitGuides([...ed.glyph.guidelines, made]);
      else paintGuides(ed, null);
    };
    (e.target as Element).addEventListener('pointermove', follow as EventListener);
    (e.target as Element).addEventListener('pointerup', done as EventListener);
  };
  ed.rulerTop.addEventListener('pointerdown', start(true));
  ed.rulerLeft.addEventListener('pointerdown', start(false));
}
