import { attrs, type Editor, type Guide, Pool, type Pointer, svg, type Tool } from './editor';
import {
  boundsOf, type Contour, copyContours, ellipseContour, hitPoint, hitSegment, insertPoint, isClosed, isOn, key, moveHandle,
  movePoints, nextIndex, pointsIn, polygonContour, prevIndex, rectContour, reverseContour, round, selected, smoothThrough, unkey, withHandles,
} from './geometry';
import { snapPoint } from './snap';

const DRAG_PX = 3;
const GUIDE_PX = 4;

function guideAt(ed: Editor, p: Pointer): number {
  const gs = ed.glyph?.guidelines ?? [];
  for (let i = 0; i < gs.length; i++) {
    const g = gs[i];
    const horizontal = g.angle % 180 === 0;
    const d = horizontal ? Math.abs(p.y - g.y) : g.angle % 180 === 90 ? Math.abs(p.x - g.x) : Infinity;
    if (d * ed.camera.scale <= GUIDE_PX) return i;
  }
  return -1;
}

function marquee(layer: SVGGElement, ed: Editor, a: Pointer | null, b: Pointer | null): void {
  let r = layer.querySelector<SVGRectElement>('.ui-marquee');
  if (!a || !b) { r?.remove(); return; }
  if (!r) { r = svg('rect', { class: 'ui-marquee' }); layer.appendChild(r); }
  attrs(r, { x: Math.min(a.sx, b.sx), y: Math.min(a.sy, b.sy), width: Math.abs(a.sx - b.sx), height: Math.abs(a.sy - b.sy) });
  void ed;
}

export function selectTool(ed: Editor): Tool {
  let start: Pointer | null = null;
  let now: Pointer | null = null;
  let mode: 'none' | 'points' | 'handle' | 'marquee' | 'width' | 'guide' = 'none';
  let grabbed: { c: number; i: number } | null = null;
  let base: Contour[] = [];
  let baseSel = new Set<string>();
  let guide = -1;
  let moved = false;

  return {
    id: 'select',
    cursor: 'default',
    down(p) {
      start = p; now = p; moved = false; base = copyContours(ed.contours);
      const hit = hitPoint(ed.contours, p.x, p.y, ed.tol);
      if (hit) {
        const k = key(hit);
        if (p.clicks === 2 && isOn(ed.contours[hit.c][hit.i])) {
          const next = copyContours(ed.contours);
          next[hit.c][hit.i].smooth = !next[hit.c][hit.i].smooth;
          void ed.commit(next);
          mode = 'none';
          return;
        }
        if (p.shift) { if (ed.sel.has(k)) ed.sel.delete(k); else ed.sel.add(k); }
        else if (!ed.sel.has(k)) { ed.sel.clear(); ed.sel.add(k); }
        grabbed = hit;
        mode = !isOn(ed.contours[hit.c][hit.i]) && ed.sel.size === 1 ? 'handle' : 'points';
        ed.invalidate('overlay');
        return;
      }
      const g = ed.glyph;
      if (g && Math.abs(p.x - g.width) * ed.camera.scale <= GUIDE_PX) { mode = 'width'; return; }
      guide = guideAt(ed, p);
      if (guide >= 0) { mode = 'guide'; return; }
      const seg = hitSegment(ed.contours, p.x, p.y, ed.tol);
      if (seg && p.alt) {
        const ins = insertPoint(ed.contours, seg);
        ed.sel = new Set([key(ins.at)]);
        void ed.commit(ins.contours);
        mode = 'none';
        return;
      }
      if (seg) {
        const c = ed.contours[seg.c];
        if (p.clicks === 2) ed.sel = new Set(c.map((_, i) => key({ c: seg.c, i })));
        else {
          if (!p.shift) ed.sel.clear();
          ed.sel.add(key({ c: seg.c, i: seg.from })); ed.sel.add(key({ c: seg.c, i: seg.to }));
        }
        mode = 'points';
        grabbed = { c: seg.c, i: seg.from };
        ed.invalidate('overlay');
        return;
      }
      baseSel = p.shift || p.alt ? new Set(ed.sel) : new Set();
      if (!p.shift && !p.alt) { ed.sel.clear(); ed.invalidate('overlay'); }
      mode = 'marquee';
    },
    move(p, held) {
      if (!held || !start) return;
      now = p;
      if (!moved && Math.hypot(p.sx - start.sx, p.sy - start.sy) < DRAG_PX) return;
      moved = true;
      if (mode === 'points' && grabbed) {
        const anchor = base[grabbed.c][grabbed.i];
        const target = snapPoint(anchor.x + (p.x - start.x), anchor.y + (p.y - start.y), ed.snapSources(withHandles(base, ed.sel)), ed.camera.scale, ed.snapOn && !p.mod);
        let dx = target.x - anchor.x, dy = target.y - anchor.y;
        if (p.shift) { if (Math.abs(dx) > Math.abs(dy)) dy = 0; else dx = 0; }
        ed.draft = movePoints(base, ed.sel, dx, dy);
        ed.hoverLine = target;
        ed.invalidate('glyph', 'overlay');
      } else if (mode === 'handle' && grabbed) {
        const t = snapPoint(p.x, p.y, ed.snapSources(new Set([key(grabbed)])), ed.camera.scale, ed.snapOn && !p.mod);
        ed.draft = moveHandle(base, grabbed, t.x, t.y);
        ed.invalidate('glyph', 'overlay');
      } else if (mode === 'width' && ed.glyph) {
        ed.glyph.width = Math.max(0, Math.round(snapPoint(p.x, 0, ed.snapSources(new Set()), ed.camera.scale, ed.snapOn && !p.mod).x));
        ed.invalidate('metrics');
      } else if (mode === 'guide' && ed.glyph) {
        const gs = ed.glyph.guidelines.map((g) => ({ ...g }));
        const g = gs[guide];
        if (g.angle % 180 === 0) g.y = Math.round(p.y); else g.x = Math.round(p.x);
        ed.glyph.guidelines = gs;
        ed.invalidate('guides');
      } else if (mode === 'marquee') {
        const box = boundsOf([start, p]);
        if (box) {
          const inside = pointsIn(ed.contours, box).map(key);
          const next = new Set(baseSel);
          for (const k of inside) { if (p.alt) next.delete(k); else next.add(k); }
          ed.sel = next;
        }
        ed.invalidate('overlay');
      }
      ed.tool.paint?.(ed.layers.tool);
    },
    up(p) {
      const was = mode;
      mode = 'none';
      ed.hoverLine = { lineX: null, lineY: null };
      if (!moved) { ed.tool.paint?.(ed.layers.tool); start = null; return; }
      if ((was === 'points' || was === 'handle') && ed.draft) void ed.commit(ed.draft);
      else if (was === 'width' && ed.glyph) void ed.commitWidth(ed.glyph.width);
      else if (was === 'guide' && ed.glyph) {
        const r = ed.canvas.getBoundingClientRect();
        const gone = p.sx < 0 || p.sy < 0 || p.sx > r.width || p.sy > r.height;
        void ed.commitGuides(gone ? ed.glyph.guidelines.filter((_, i) => i !== guide) : ed.glyph.guidelines);
      }
      start = null; now = null;
      ed.invalidate('overlay');
      ed.tool.paint?.(ed.layers.tool);
    },
    cancel() { if (ed.draft) { ed.draft = null; ed.invalidate('glyph', 'overlay'); } mode = 'none'; start = null; now = null; },
    paint(layer) {
      marquee(layer, ed, mode === 'marquee' ? start : null, mode === 'marquee' ? now : null);
      let snapLine = layer.querySelector<SVGPathElement>('.ui-snap-line');
      const { lineX, lineY } = ed.hoverLine;
      if (lineX === null && lineY === null) { snapLine?.remove(); return; }
      if (!snapLine) { snapLine = svg('path', { class: 'ui-snap-line' }); layer.appendChild(snapLine); }
      let d = '';
      if (lineX !== null) { const s = ed.camera.toScreen(lineX, 0); d += `M${s.x} 0V${ed.camera.height}`; }
      if (lineY !== null) { const s = ed.camera.toScreen(0, lineY); d += `M0 ${s.y}H${ed.camera.width}`; }
      attrs(snapLine, { d });
    },
  };
}

export function penTool(ed: Editor): Tool {
  let active: number | null = null;
  let pendingOut: { x: number; y: number } | null = null;
  let downAt: Pointer | null = null;
  let work: Contour[] | null = null;
  let hover: { x: number; y: number } | null = null;

  const finish = (): void => { active = null; pendingOut = null; hover = null; ed.tool.paint?.(ed.layers.tool); };
  const snap = (p: Pointer) => snapPoint(p.x, p.y, ed.snapSources(new Set()), ed.camera.scale, ed.snapOn && !p.mod);

  return {
    id: 'pen',
    cursor: 'crosshair',
    down(p) {
      const cs = copyContours(ed.contours);
      const at = snap(p);
      if (active !== null && cs[active]) {
        const c = cs[active];
        const first = c[0];
        if (c.length > 1 && Math.hypot(first.x - p.x, first.y - p.y) <= ed.tol) {
          if (pendingOut) { c.push({ x: pendingOut.x, y: pendingOut.y }, { x: first.x, y: first.y }); first.type = 'curve'; }
          else first.type = 'line';
          work = cs; downAt = p;
          ed.draft = cs;
          void ed.commit(cs);
          finish();
          return;
        }
        if (pendingOut) c.push({ x: pendingOut.x, y: pendingOut.y }, { x: at.x, y: at.y }, { x: at.x, y: at.y, type: 'curve' });
        else c.push({ x: at.x, y: at.y, type: 'line' });
        pendingOut = null;
      } else {
        const hit = hitPoint(cs, p.x, p.y, ed.tol);
        const target = hit && !isClosed(cs[hit.c]) && (hit.i === 0 || hit.i === cs[hit.c].length - 1) ? hit : null;
        if (target) {
          if (target.i === 0) cs[target.c] = reverseContour(cs[target.c]);
          active = target.c;
          ed.draft = cs;
          downAt = null;
          ed.invalidate('glyph', 'overlay');
          return;
        }
        cs.push([{ x: at.x, y: at.y, type: 'move' }]);
        active = cs.length - 1;
      }
      work = cs; downAt = p;
      ed.draft = cs;
      ed.sel = new Set([key({ c: active ?? 0, i: cs[active ?? 0].length - 1 })]);
      ed.invalidate('glyph', 'overlay');
    },
    move(p, held) {
      hover = held ? null : { x: p.x, y: p.y };
      if (held && downAt && work && active !== null && Math.hypot(p.sx - downAt.sx, p.sy - downAt.sy) >= DRAG_PX) {
        const c = work[active];
        const n = c.length - 1;
        const pt = c[n];
        const out = { x: round(p.x), y: round(p.y) };
        const mirror = { x: round(2 * pt.x - out.x), y: round(2 * pt.y - out.y) };
        if (pt.type === 'curve' && c[n - 1] && !isOn(c[n - 1])) { c[n - 1].x = mirror.x; c[n - 1].y = mirror.y; }
        else if (pt.type === 'line' && n > 0) {
          const prev = c[n - 1];
          c.splice(n, 0, { x: round(prev.x + (pt.x - prev.x) / 3), y: round(prev.y + (pt.y - prev.y) / 3) }, { ...mirror });
          c[c.length - 1].type = 'curve';
        }
        c[c.length - 1].smooth = true;
        pendingOut = out;
        ed.draft = work;
        ed.invalidate('glyph', 'overlay');
      }
      ed.tool.paint?.(ed.layers.tool);
    },
    up() {
      if (work) void ed.commit(work);
      work = null; downAt = null;
    },
    key(e) {
      if (e.key === 'Escape' || e.key === 'Enter') { if (active === null) return false; finish(); return true; }
      return false;
    },
    cancel() { finish(); },
    paint(layer) {
      let line = layer.querySelector<SVGPathElement>('.ui-pen-rubber');
      const c = active !== null ? ed.contours[active] : null;
      if (!c || !hover || !c.length) { line?.remove(); return; }
      if (!line) { line = svg('path', { class: 'ui-pen-rubber' }); layer.appendChild(line); }
      const last = ed.camera.toScreen(c[c.length - 1].x, c[c.length - 1].y), h = ed.camera.toScreen(hover.x, hover.y);
      attrs(line, { d: `M${last.x} ${last.y}L${h.x} ${h.y}` });
    },
  };
}

export function curvatureTool(ed: Editor): Tool {
  let on: Array<{ x: number; y: number }> = [];
  let index: number | null = null;
  return {
    id: 'curvature',
    cursor: 'crosshair',
    down(p) {
      const at = snapPoint(p.x, p.y, ed.snapSources(new Set()), ed.camera.scale, ed.snapOn && !p.mod);
      const cs = copyContours(ed.contours);
      if (on.length > 2 && Math.hypot(on[0].x - p.x, on[0].y - p.y) <= ed.tol && index !== null) {
        cs[index] = smoothThrough(on, true);
        void ed.commit(cs);
        on = []; index = null;
        return;
      }
      on.push({ x: at.x, y: at.y });
      const contour = smoothThrough(on, false);
      if (index === null) { cs.push(contour); index = cs.length - 1; } else cs[index] = contour;
      void ed.commit(cs);
    },
    move() { return; },
    up() { return; },
    key(e) { if ((e.key === 'Escape' || e.key === 'Enter') && on.length) { on = []; index = null; return true; } return false; },
    cancel() { on = []; index = null; },
  };
}

export function shapeTool(ed: Editor, id: 'rect' | 'ellipse' | 'polygon'): Tool {
  let a: Pointer | null = null;
  let base: Contour[] = [];
  const build = (p: Pointer): Contour => {
    const s = snapPoint(p.x, p.y, ed.snapSources(new Set()), ed.camera.scale, ed.snapOn && !p.mod);
    const o = snapPoint(a!.x, a!.y, ed.snapSources(new Set()), ed.camera.scale, ed.snapOn && !a!.mod);
    let dx = s.x - o.x, dy = s.y - o.y;
    if (p.shift) { const m = Math.max(Math.abs(dx), Math.abs(dy)); dx = Math.sign(dx || 1) * m; dy = Math.sign(dy || 1) * m; }
    const [x0, y0] = p.alt ? [o.x - dx, o.y - dy] : [o.x, o.y];
    const x1 = o.x + dx, y1 = o.y + dy;
    if (id === 'rect') return rectContour(x0, y0, x1, y1, ed.cornerRadius);
    if (id === 'ellipse') return ellipseContour(x0, y0, x1, y1);
    const r = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0)) / 2;
    return polygonContour((x0 + x1) / 2, (y0 + y1) / 2, r, ed.shapeSides, ed.starInner > 0 ? r * ed.starInner : 0);
  };
  return {
    id,
    cursor: 'crosshair',
    down(p) { a = p; base = copyContours(ed.contours); },
    move(p, held) {
      if (!held || !a || Math.hypot(p.sx - a.sx, p.sy - a.sy) < DRAG_PX) return;
      ed.draft = [...base, build(p)];
      ed.sel = new Set(ed.draft[ed.draft.length - 1].map((_, i) => key({ c: ed.draft!.length - 1, i })));
      ed.invalidate('glyph', 'overlay');
    },
    up(p) {
      if (a && Math.hypot(p.sx - a.sx, p.sy - a.sy) >= DRAG_PX) void ed.commit([...base, build(p)]);
      a = null;
    },
    cancel() { a = null; if (ed.draft) { ed.draft = null; ed.invalidate('glyph', 'overlay'); } },
  };
}

export function handTool(ed: Editor): Tool {
  let last: Pointer | null = null;
  return {
    id: 'hand',
    cursor: 'grab',
    down(p) { last = p; ed.canvas.style.cursor = 'grabbing'; },
    move(p, held) { if (!held || !last) return; ed.camera.pan(p.sx - last.sx, p.sy - last.sy); last = p; ed.invalidate('view'); },
    up() { last = null; ed.canvas.style.cursor = 'grab'; },
  };
}

export function zoomTool(ed: Editor): Tool {
  let a: Pointer | null = null;
  let b: Pointer | null = null;
  return {
    id: 'zoom',
    cursor: 'zoom-in',
    down(p) { a = p; b = p; },
    move(p, held) { if (!held || !a) return; b = p; ed.tool.paint?.(ed.layers.tool); },
    up(p) {
      if (a && Math.hypot(p.sx - a.sx, p.sy - a.sy) > 8) {
        const box = boundsOf([a, p]);
        if (box) { ed.camera.fit(box); ed.invalidate('view'); }
      } else ed.camera.zoomAt(p.alt ? 0.5 : 2, p.sx, p.sy);
      ed.invalidate('view');
      a = null; b = null;
      ed.tool.paint?.(ed.layers.tool);
    },
    paint(layer) { marquee(layer, ed, a, b); },
  };
}

function crossings(cs: Contour[], ax: number, ay: number, bx: number, by: number): number[] {
  const ts: number[] = [];
  const seg = (p: { x: number; y: number }, q: { x: number; y: number }): void => {
    const d = (bx - ax) * (q.y - p.y) - (by - ay) * (q.x - p.x);
    if (Math.abs(d) < 1e-9) return;
    const t = ((p.x - ax) * (q.y - p.y) - (p.y - ay) * (q.x - p.x)) / d;
    const u = ((p.x - ax) * (by - ay) - (p.y - ay) * (bx - ax)) / d;
    if (t >= 0 && t <= 1 && u >= 0 && u <= 1) ts.push(t);
  };
  for (const c of cs) {
    const flat: Array<{ x: number; y: number }> = [];
    c.forEach((p, i) => {
      if (!isOn(p)) return;
      const prev = prevIndex(c, i);
      if (prev === null) { flat.push(p); return; }
      const offs: Array<{ x: number; y: number }> = [];
      let j: number | null = prev;
      while (j !== null && !isOn(c[j])) { offs.unshift(c[j]); j = prevIndex(c, j); }
      if (j === null) { flat.push(p); return; }
      const s = c[j];
      if (offs.length === 2 && p.type === 'curve') for (let k = 1; k <= 16; k++) { const t = k / 16, u = 1 - t; flat.push({ x: u * u * u * s.x + 3 * u * u * t * offs[0].x + 3 * u * t * t * offs[1].x + t * t * t * p.x, y: u * u * u * s.y + 3 * u * u * t * offs[0].y + 3 * u * t * t * offs[1].y + t * t * t * p.y }); }
      else flat.push(p);
    });
    for (let i = 0; i + 1 < flat.length; i++) seg(flat[i], flat[i + 1]);
    if (isClosed(c) && flat.length > 1) seg(flat[flat.length - 1], flat[0]);
  }
  return ts.sort((x, y) => x - y);
}

export function measureTool(ed: Editor): Tool {
  let a: Pointer | null = null;
  let b: Pointer | null = null;
  let labels: Pool<'text'> | null = null;
  return {
    id: 'measure',
    cursor: 'crosshair',
    down(p) { a = p; b = p; },
    move(p, held) { if (!held || !a) return; b = p; ed.tool.paint?.(ed.layers.tool); },
    up() { ed.tool.paint?.(ed.layers.tool); },
    cancel() { a = null; b = null; },
    paint(layer) {
      let line = layer.querySelector<SVGPathElement>('.ui-measure');
      let group = layer.querySelector<SVGGElement>('.ui-measure-labels');
      if (!a || !b) { line?.remove(); group?.remove(); labels = null; return; }
      if (!line) { line = svg('path', { class: 'ui-measure' }); layer.appendChild(line); }
      if (!group) { group = svg('g', { class: 'ui-measure-labels' }); layer.appendChild(group); labels = new Pool(group, 'text', 'ui-measure-label'); }
      attrs(line, { d: `M${a.sx} ${a.sy}L${b.sx} ${b.sy}` });
      const len = Math.hypot(b.x - a.x, b.y - a.y);
      const ang = (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI;
      const ts = crossings(ed.contours, a.x, a.y, b.x, b.y);
      labels!.begin();
      const t0 = labels!.take();
      attrs(t0, { x: b.sx + 8, y: b.sy - 8 });
      t0.textContent = `${Math.round(len)} units, ${Math.round(ang * 10) / 10} deg`;
      for (let k = 0; k + 1 < ts.length; k++) {
        const t = (ts[k] + ts[k + 1]) / 2;
        const sx = a.sx + (b.sx - a.sx) * t, sy = a.sy + (b.sy - a.sy) * t;
        const t1 = labels!.take();
        attrs(t1, { x: sx + 6, y: sy + 14 });
        t1.textContent = String(Math.round((ts[k + 1] - ts[k]) * len));
      }
      labels!.end();
    },
  };
}

export function deleteSelection(ed: Editor, deletePoints: (cs: Contour[], sel: Set<string>) => Contour[]): void {
  if (!ed.sel.size) return;
  const next = deletePoints(ed.contours, ed.sel);
  ed.sel.clear();
  void ed.commit(next);
}

export function nudge(ed: Editor, dx: number, dy: number): void {
  if (!ed.sel.size) return;
  void ed.commit(movePoints(ed.contours, ed.sel, dx, dy));
}

export function selectedContours(ed: Editor): number[] {
  const set = new Set<number>();
  for (const k of ed.sel) set.add(unkey(k).c);
  return [...set].sort((x, y) => x - y);
}

export function selectedPoints(ed: Editor) { return selected(ed.contours, ed.sel); }

export function nextOn(c: Contour, i: number): number | null { let j = nextIndex(c, i); while (j !== null && j !== i && !isOn(c[j])) j = nextIndex(c, j); return j; }

export type GuideList = Guide[];
