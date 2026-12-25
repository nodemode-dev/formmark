import { api } from '../../io/api';
import { commands } from '../commands';
import { store, stored } from '../dom';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';
import { attrs, type CommitExtras, type Editor, type Pointer, svg } from './editor';
import { type Contour, copyContours, hitPoint, hitSegment, isClosed, isOn, key, type Ref, unkey } from './geometry';
import { addHandles, balanced, canPull, type HandleLine, handleLines, isCubic, lineShares, pullHandles, removeHandles, setShares, slidePoint, slidRef, spans } from './handles';

const DRAG_PX = 3;
const LINE_PX = 5;
const FINGER_LINE_PX = 14;
const CLEAR_PX = 9;
const MOST_PICKED = 8;
const LINES_KEY = 'formmark.handleLines';
const TRUETYPE = 'This glyph has TrueType curves, whose handles are shared between points. Path, Convert to Cubic Curves gives every curve two handles of its own.';

const percent = (v: number): string => `${Math.round(v * 100)}%`;

function snapTurn(from: { x: number; y: number }, to: { x: number; y: number }): { x: number; y: number } {
  const a = Math.round(Math.atan2(to.y - from.y, to.x - from.x) / (Math.PI / 4)) * (Math.PI / 4);
  const d = Math.hypot(to.x - from.x, to.y - from.y) * Math.cos(Math.atan2(to.y - from.y, to.x - from.x) - a);
  return { x: from.x + Math.cos(a) * d, y: from.y + Math.sin(a) * d };
}

function dropDraft(ed: Editor): void {
  if (!ed.draft) return;
  ed.draft = null;
  ed.invalidate('glyph', 'overlay');
}

function everyMaster(ed: Editor, picks: string): (points: string, more: CommitExtras) => Promise<void> {
  return async (points, more) => {
    const g = ed.glyph;
    if (!g) return;
    const r = (await api.run('glyph.set_outline', { name: g.name, points, keep_components: true, match_handles: picks, master: g.master, ...more })) as { result: { masters: string[] } };
    const left = (projectStore.doc.masters ?? []).filter((m) => m.name !== g.master && !r.result.masters.includes(m.name)).map((m) => m.name);
    if (left.length) notice(`Handles in this master only, not in ${left.join(', ')}: the points there differ. Match masters makes them alike.`, 'info');
  };
}

function mountPull(ed: Editor): void {
  let from: Pointer | null = null;
  let ref: Ref | null = null;
  let base: Contour[] = [];
  let made: { contours: Contour[]; at: Ref } | null = null;
  ed.grabs.push({
    down(p) {
      if (!p.alt || p.shift || p.mod || p.clicks > 1) return false;
      const hit = hitPoint(ed.contours, p.x, p.y, ed.tol);
      if (!hit || !isOn(ed.contours[hit.c][hit.i])) return false;
      if (!isCubic(ed.contours[hit.c])) { notice(TRUETYPE, 'info'); return false; }
      if (!canPull(ed.contours, hit)) return false;
      from = p; ref = hit; made = null; base = copyContours(ed.contours);
      ed.sel = new Set([key(hit)]);
      ed.invalidate('overlay');
      return true;
    },
    move(p) {
      if (!from || !ref || (!made && Math.hypot(p.sx - from.sx, p.sy - from.sy) < DRAG_PX)) return;
      const node = base[ref.c][ref.i];
      made = pullHandles(base, ref, p.shift ? snapTurn(node, p) : p);
      if (!made) return;
      ed.sel = new Set([key(made.at)]);
      ed.draft = made.contours;
      ed.invalidate('glyph', 'overlay');
    },
    up() {
      if (made && ref) void ed.commit(made.contours, everyMaster(ed, key(ref)));
      from = null; ref = null; made = null;
    },
    cancel() { if (made && ref) ed.sel = new Set([key(ref)]); from = null; ref = null; made = null; dropDraft(ed); },
  });
}

function mountSlide(ed: Editor): void {
  let from: Pointer | null = null;
  let ref: Ref | null = null;
  let base: Contour[] = [];
  let live = false;
  let amount = 0;
  ed.grabs.push({
    down(p) {
      if (!p.alt || !p.shift || p.mod) return false;
      const hit = hitPoint(ed.contours, p.x, p.y, ed.tol);
      const c = hit && ed.contours[hit.c];
      if (!hit || !c || !isOn(c[hit.i])) return false;
      if (!isCubic(c)) { notice(TRUETYPE, 'info'); return false; }
      if (!isClosed(c) && (hit.i === 0 || hit.i === c.length - 1)) return false;
      from = p; ref = hit; live = false; base = copyContours(ed.contours);
      ed.sel = new Set([key(hit)]);
      ed.invalidate('overlay');
      return true;
    },
    move(p) {
      if (!from || !ref || (!live && Math.hypot(p.sx - from.sx, p.sy - from.sy) < DRAG_PX)) return;
      live = true;
      const next = slidePoint(base, ref, p);
      amount = next.amount;
      ed.sel = new Set([key(slidRef(base, next.contours, ref))]);
      ed.draft = next.contours;
      ed.invalidate('glyph', 'overlay');
    },
    up() {
      const g = ed.glyph, point = ref && key(ref), by = amount;
      if (live && by && ed.draft && g) void ed.commit(ed.draft, async () => { await api.run('path.slide_point', { name: g.name, point, amount: by, all_masters: true, master: g.master }); });
      else dropDraft(ed);
      from = null; ref = null; live = false; amount = 0;
    },
    cancel() { if (live && ref) ed.sel = new Set([key(ref)]); from = null; ref = null; live = false; dropDraft(ed); },
  });
}

function mountHandleLines(ed: Editor): void {
  let on = stored(LINES_KEY) !== 'off';
  let over: HandleLine | null = null;
  let held: { line: HandleLine; from: Pointer; base: Contour[]; moved: boolean; shares: [number, number] } | null = null;
  const layer = svg('g', { class: 'ui-hline-layer', 'data-layer': 'handle-lines' });
  const lines = svg('path', { class: 'ui-hline', d: 'M0 0' });
  const hot = svg('path', { class: 'ui-hline is-hot', d: 'M0 0' });
  const labels = [svg('text', { class: 'ui-snap-label' }), svg('text', { class: 'ui-snap-label' })];
  layer.append(lines, hot, ...labels);
  ed.canvas.insertBefore(layer, ed.layers.tool);

  const usable = (): boolean => on && ed.mode !== 'preview' && ed.tool.id === 'select' && !!ed.glyph;
  const ends = (l: HandleLine): [{ x: number; y: number }, { x: number; y: number }] => [ed.camera.toScreen(l.p[1].x, l.p[1].y), ed.camera.toScreen(l.p[2].x, l.p[2].y)];
  const drawn = (): HandleLine[] => {
    const cs = ed.contours;
    if (!ed.sel.size || ed.sel.size > MOST_PICKED) return [];
    return handleLines(cs).filter((l) => { const sp = spans(cs[l.c])[l.span]; return [sp.s, ...sp.offs, sp.e].some((i) => ed.sel.has(key({ c: l.c, i }))); });
  };
  const near = (p: Pointer): HandleLine | null => {
    let best: HandleLine | null = null, bd = ed.reach(LINE_PX, FINGER_LINE_PX);
    for (const l of drawn()) {
      const [a, b] = ends(l);
      const len = Math.hypot(b.x - a.x, b.y - a.y);
      if (len < CLEAR_PX * 2.5) continue;
      const t = ((p.sx - a.x) * (b.x - a.x) + (p.sy - a.y) * (b.y - a.y)) / (len * len);
      if (t * len < CLEAR_PX || (1 - t) * len < CLEAR_PX) continue;
      const d = Math.abs((p.sx - a.x) * (b.y - a.y) - (p.sy - a.y) * (b.x - a.x)) / len;
      if (d < bd) { bd = d; best = l; }
    }
    if (!best || hitPoint(ed.contours, p.x, p.y, ed.tol)) return null;
    const seg = hitSegment(ed.contours, p.x, p.y, ed.tol);
    return seg && seg.d * ed.camera.scale < bd ? null : best;
  };
  const same = (a: HandleLine | null, b: HandleLine | null): boolean => a === b || (!!a && !!b && a.c === b.c && a.span === b.span);

  const paint = (): void => {
    if (!usable() || (ed.draft && !held)) { attrs(lines, { d: 'M0 0' }); attrs(hot, { d: 'M0 0' }); labels.forEach((t) => attrs(t, { visibility: 'hidden' })); return; }
    let d = '', h = '';
    let shown: HandleLine | null = null;
    for (const l of drawn()) {
      const mine = held ? same(held.line, l) : same(over, l);
      const [a, b] = ends(l);
      const seg = `M${a.x} ${a.y}L${b.x} ${b.y}`;
      if (mine) { h += seg; shown = l; } else d += seg;
    }
    attrs(lines, { d: d || 'M0 0' });
    attrs(hot, { d: h || 'M0 0' });
    labels.forEach((t, k) => {
      if (!shown) { attrs(t, { visibility: 'hidden' }); return; }
      const at = ends(shown)[k];
      const text = percent(k ? shown.b : shown.a);
      if (t.textContent !== text) t.textContent = text;
      attrs(t, { x: at.x + 8, y: at.y - 8, visibility: 'visible' });
    });
  };

  ed.grabs.push({
    down(p) {
      if (!usable() || p.alt || p.mod) return false;
      const l = near(p);
      if (!l) return false;
      if (p.clicks === 2) {
        const t = Math.min(1, (l.a + l.b) / 2);
        const next = Math.abs(l.a - l.b) < 0.001 ? ed.contours : setShares(ed.contours, l, t, t);
        if (next !== ed.contours) void ed.commitMoves(next);
        held = null;
        return true;
      }
      held = { line: l, from: p, base: copyContours(ed.contours), moved: false, shares: [l.a, l.b] };
      return true;
    },
    move(p) {
      if (!held || (!held.moved && Math.hypot(p.sx - held.from.sx, p.sy - held.from.sy) < DRAG_PX)) return;
      held.moved = true;
      held.shares = lineShares(held.line, { x: p.x - held.from.x, y: p.y - held.from.y }, p.shift);
      ed.draft = setShares(held.base, held.line, held.shares[0], held.shares[1]);
      if (ed.draft === held.base) ed.draft = copyContours(held.base);
      ed.invalidate('glyph', 'overlay');
    },
    up() {
      const was = held;
      held = null;
      if (was?.moved && ed.draft) void ed.commitMoves(ed.draft);
      else ed.invalidate('overlay');
    },
    cancel() { held = null; dropDraft(ed); },
    hover(p) {
      const l = usable() ? near(p) : null;
      if (!same(l, over)) { over = l; ed.invalidate('overlay'); }
      return l ? 'move' : '';
    },
  });
  ed.canvas.addEventListener('pointerleave', () => { if (over) { over = null; ed.invalidate('overlay'); } });
  ed.onRender((what) => { if (what.has('overlay') || what.has('glyph') || what.has('view')) paint(); });

  commands.add({
    id: 'canvas.tunni_lines', title: 'Tunni Lines', icon: 'toolCurve', group: 'View', enabled: () => ed.isOpen, checked: () => on,
    summary: 'Draw a dashed line between the two handles of each selected curve: drag it to move both handles together, hold Shift to even them out, double-click it to balance them.',
    run: () => { on = !on; store(LINES_KEY, on ? 'on' : 'off'); over = null; ed.invalidate('overlay'); },
  });
}

export function mountNodeGrabs(ed: Editor): void {
  mountPull(ed);
  mountSlide(ed);
  mountHandleLines(ed);
  const editing = (): boolean => ed.isOpen && !!ed.glyph;
  const picked = (): boolean => {
    if (!ed.sel.size) { notice('Select points on the outline first.', 'info'); return false; }
    if ([...ed.sel].some((k) => !isCubic(ed.contours[unkey(k).c] ?? []))) { notice(TRUETYPE, 'info'); return false; }
    return true;
  };
  commands.add(
    {
      id: 'path.add_handles', title: 'Add Handles', icon: 'toolCurve', group: 'Path', enabled: editing,
      summary: 'Give the straight segments at the selected points curve handles, so they can be bent. On the canvas: hold Alt and drag a point, and its handles come out with the pointer.',
      run: () => {
        if (!picked()) return;
        const r = addHandles(ed.contours, ed.sel);
        if (!r.changed) { notice('The selected points have handles already.', 'info'); return; }
        const picks = [...ed.sel].join(',');
        ed.sel = r.sel;
        void ed.commit(r.contours, everyMaster(ed, picks));
      },
    },
    {
      id: 'path.remove_handles', title: 'Remove Handles', icon: 'toolCurve', group: 'Path', enabled: editing,
      summary: 'Take away the handles of the selected points, or the selected handles; a segment left without any becomes a straight line.',
      run: () => {
        if (!picked()) return;
        const r = removeHandles(ed.contours, ed.sel);
        if (!r.changed) { notice('The selected points have no handles.', 'info'); return; }
        const g = ed.glyph, picks = [...ed.sel].join(',');
        ed.sel = r.sel;
        void ed.commit(r.contours, async () => { await api.run('path.remove_handles', { name: g?.name, points: picks, all_masters: true, master: g?.master }); });
      },
    },
    {
      id: 'path.balance', title: 'Balance Handles', icon: 'toolCurve', group: 'Path', enabled: editing,
      summary: 'Even out the two handles of each selected curve, or of every curve when nothing is selected, so its tension is even; the curve stays as full as it was.',
      run: () => {
        const r = balanced(ed.contours, ed.sel);
        if (!r.changed) { notice('The handles are balanced already.', 'info'); return; }
        void ed.commitMoves(r.contours);
      },
    },
    {
      id: 'path.to_cubic', title: 'Convert to Cubic Curves', icon: 'toolCurve', group: 'Path', enabled: () => projectStore.doc.open,
      summary: 'Turn the TrueType curves of this glyph, or of every glyph when none is open, into exact cubic ones with two handles each, in every master.',
      run: () => {
        const name = ed.isOpen && ed.glyph ? ed.glyph.name : '';
        void api.run('path.to_cubic', name ? { names: name } : {}).then((r) => {
          const n = (r as { result: { converted: number } }).result.converted;
          notice(n ? `Converted ${n} glyph${n === 1 ? '' : 's'} to cubic curves.` : 'The curves are cubic already.', 'info');
          if (name) void ed.load(name);
        }, noticeError);
      },
    },
  );
}
