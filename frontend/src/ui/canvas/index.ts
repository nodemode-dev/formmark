import { onShellMounted } from '../../app';
import { api } from '../../io/api';
import { commands, keyLabel } from '../commands';
import { el, q, setAttr, setText } from '../dom';
import { icon } from '../icons';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';
import { mountAnchorsPanel } from './anchors-panel';
import { mountAuditPanel } from './audit-panel';
import { mountAxesPanel } from './axes-panel';
import { mountBooleanPanel } from './boolean-panel';
import { mountColourPanel } from './colour-panel';
import { mountSkinsPanel } from './skins-panel';
import { mountVarcPanel } from './varc-panel';
import { mountContext } from './context';
import { brushTool, mountDrawPanel, pencilTool, rapidTool } from './draw-tools';
import { mountTracePanel } from './trace-panel';
import { mountEditModes } from './edit-modes';
import { Editor, type Pointer } from './editor';
import { closeContour, copyContours, deletePoints, duplicateContours, hitPoint, isClosed, isOn, joinContours, key, openAt, pathD, reverseContour, setStart, setTension, unkey } from './geometry';
import { mountGlyphInfo } from './glyph-info';
import { mountGuides } from './guides';
import { mountIconPanel } from './icon-panel';
import { mountInspector } from './inspector';
import { mountMeasureHud } from './measure-hud';
import { knifeTool } from './knife';
import { mountMagnetGuides } from './magnet-guides';
import { mountNodeGrabs } from './node-grabs';
import { mountPathMenu } from './path-menu';
import { mountQuickTransform } from './quick-transform';
import { mountRulers } from './rulers';
import { mountSegmentMeasure } from './segment-measure';
import { curvatureTool, deleteSelection, handTool, measureTool, nudge, penTool, selectedContours, selectTool, shapeTool, zoomTool } from './tools';

interface ToolSpec { id: string; title: string; key: string; icon: string }

export const TOOLS: ToolSpec[] = [
  { id: 'select', title: 'Select and move points', key: 'V', icon: 'toolSelect' },
  { id: 'pen', title: 'Pen: click for corners, drag for curves', key: 'P', icon: 'toolPen' },
  { id: 'curvature', title: 'Curvature: click smooth points', key: 'C', icon: 'toolCurve' },
  { id: 'pencil', title: 'Pencil: draw freehand, or over an outline to redraw that part of it (Shift for a straight line)', key: 'N', icon: 'toolPencil' },
  { id: 'brush', title: 'Brush: paint a filled stroke with the nib, following pen pressure', key: 'B', icon: 'toolBrush' },
  { id: 'rapid', title: 'Polygon: click corners, drag smooth points; Enter or double-click ends, click the start to close', key: 'F', icon: 'toolRapid' },
  { id: 'rect', title: 'Rectangle (Shift square, Alt from centre)', key: 'R', icon: 'toolRect' },
  { id: 'ellipse', title: 'Ellipse (Shift circle, Alt from centre)', key: 'E', icon: 'toolEllipse' },
  { id: 'polygon', title: 'Polygon and star', key: 'Y', icon: 'toolPolygon' },
  { id: 'measure', title: 'Measure distances and stems', key: 'M', icon: 'toolMeasure' },
  { id: 'knife', title: 'Knife: drag across the outline to cut it (Shift for 45 degrees)', key: 'K', icon: 'toolKnife' },
  { id: 'hand', title: 'Hand: pan (or hold Space)', key: 'H', icon: 'toolHand' },
  { id: 'zoom', title: 'Zoom: click in, Alt-click out, drag an area', key: 'Z', icon: 'toolZoom' },
];

let editor: Editor | null = null;
export const glyphEditor = (): Editor | null => editor;

function typing(e: KeyboardEvent): boolean {
  const t = e.target;
  return t instanceof HTMLElement && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
}

function svgDocument(ed: Editor, contoursIdx: number[]): string {
  const cs = (contoursIdx.length ? contoursIdx.map((i) => ed.contours[i]) : ed.contours).map((c) => c.map((p) => ({ ...p, y: ed.ascender - p.y })));
  const height = ed.ascender - ed.descender;
  const width = Math.max(1, ed.glyph?.width ?? height);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}"><path d="${pathD(cs)}"/></svg>`;
}

function mount(main: HTMLElement): Editor {
  const ed = new Editor(main);
  for (const t of [selectTool(ed), penTool(ed), curvatureTool(ed), pencilTool(ed), brushTool(ed), rapidTool(ed), shapeTool(ed, 'rect'), shapeTool(ed, 'ellipse'), shapeTool(ed, 'polygon'), measureTool(ed), knifeTool(ed), handTool(ed), zoomTool(ed)]) ed.addTool(t);
  const bar = q(ed.section, '.ui-editor-bar');
  bar.append(el(`<div class="ui-editor-bar-inner"><button class="ui-btn" type="button" data-act="back">${icon('back')}<span>All glyphs</span></button>
<button class="ui-icon-btn" type="button" data-act="prev" title="Previous glyph" aria-label="Previous glyph">${icon('chevronLeft')}</button><span class="ui-editor-name"></span><button class="ui-icon-btn" type="button" data-act="next" title="Next glyph" aria-label="Next glyph">${icon('chevronRight')}</button>
<label class="ui-editor-context">Context<input class="ui-input" name="context" placeholder="nn@nn or /a/b" autocomplete="off" spellcheck="false" maxlength="200"></label>
<span class="ui-editor-status" aria-live="polite"></span><button class="ui-btn" type="button" data-act="fit">Fit</button><span class="ui-editor-zoom"></span></div>`));
  const rail = q(ed.section, '.ui-rail');
  for (const t of TOOLS) rail.append(el(`<button class="ui-icon-btn ui-rail-btn" type="button" data-tool="${t.id}" title="${t.title} (${t.key})" aria-label="${t.title}" aria-pressed="false">${icon(t.icon)}</button>`));
  const paintRail = (): void => rail.querySelectorAll<HTMLElement>('[data-tool]').forEach((b) => setAttr(b, 'aria-pressed', String(b.dataset.tool === (ed.tool.rail ?? ed.tool.id))));
  rail.addEventListener('click', (e) => { const b = (e.target as HTMLElement).closest<HTMLElement>('[data-tool]'); if (b?.dataset.tool) { ed.useTool(b.dataset.tool); paintRail(); ed.canvas.focus({ preventScroll: true }); } });
  mountRulers(ed);
  mountContext(ed);
  mountInspector(ed);
  const modes = mountEditModes(ed);
  mountNodeGrabs(ed);
  mountMagnetGuides(ed, modes.adaptive);
  mountSegmentMeasure(ed);
  mountAuditPanel(ed);
  mountDrawPanel(ed);
  mountTracePanel(ed);
  mountBooleanPanel(ed);
  const quick = mountQuickTransform(ed, () => held, paintRail);
  mountPathMenu(ed);
  mountAnchorsPanel(ed);
  mountGlyphInfo(ed);
  mountAxesPanel(ed);
  mountGuides(ed);
  mountIconPanel(ed);
  mountMeasureHud(ed);
  mountColourPanel(ed);
  mountVarcPanel(ed);
  mountSkinsPanel(ed);
  const name = q(bar, '.ui-editor-name');
  const zoom = q(bar, '.ui-editor-zoom');
  const contextInput = q<HTMLInputElement>(bar, '[name="context"]');
  contextInput.addEventListener('input', () => { ed.context = contextInput.value; ed.invalidate('context'); });
  contextInput.addEventListener('keydown', (e) => e.stopPropagation());
  ed.onRender((what) => {
    if (what.has('view')) setText(zoom, `${Math.round(ed.camera.scale * 1000) / 10}%`);
    if (what.has('glyph') && ed.glyph) setText(name, ed.glyph.name);
    if (what.has('view')) paintRail();
  });
  const step = (by: number): void => {
    const list = projectStore.doc.glyphs ?? [];
    const at = list.findIndex((g) => g.name === ed.glyph?.name);
    const next = list[(at + by + list.length) % list.length];
    if (next) void ed.open(next.name);
  };
  bar.addEventListener('click', (e) => {
    const b = (e.target as HTMLElement).closest<HTMLElement>('[data-act]');
    if (!b) return;
    if (b.dataset.act === 'back') ed.close();
    else if (b.dataset.act === 'prev') step(-1);
    else if (b.dataset.act === 'next') step(1);
    else if (b.dataset.act === 'fit') ed.fit();
  });

  let held = false;
  let spaceHand: string | null = null;
  let clicks = 0;
  let lastDown = 0;
  const pointer = (e: PointerEvent | MouseEvent): Pointer => {
    const r = ed.canvas.getBoundingClientRect();
    const sx = e.clientX - r.left, sy = e.clientY - r.top;
    const f = ed.camera.toFont(sx, sy);
    const pe = e instanceof PointerEvent ? e : null;
    if (pe) ed.finger = pe.pointerType === 'touch';
    const samples = pe && pe.type === 'pointermove' && typeof pe.getCoalescedEvents === 'function'
      ? pe.getCoalescedEvents().map((c) => { const q = ed.camera.toFont(c.clientX - r.left, c.clientY - r.top); return { x: q.x, y: q.y, pressure: c.pressure }; })
      : undefined;
    return { x: f.x, y: f.y, sx, sy, shift: e.shiftKey, alt: e.altKey, mod: e.metaKey || e.ctrlKey, button: e.button, clicks, pen: !!pe && pe.pointerType !== 'mouse', pressure: pe ? pe.pressure : undefined, samples: samples?.length ? samples : undefined };
  };
  ed.canvas.addEventListener('pointerdown', (e) => {
    if (e.button === 1) { spaceHand = ed.tool.id; ed.useTool('hand'); }
    else if (e.button !== 0) return;
    const now = performance.now();
    clicks = now - lastDown < 350 ? clicks + 1 : 1;
    lastDown = now;
    ed.canvas.setPointerCapture(e.pointerId);
    ed.canvas.focus({ preventScroll: true });
    held = true;
    ed.tool.down(pointer(e));
  });
  ed.canvas.addEventListener('pointermove', (e) => {
    const p = pointer(e);
    ed.tool.move(p, held);
    const hit = held ? null : hitPoint(ed.contours, p.x, p.y, ed.tol);
    const k = hit ? key(hit) : '';
    if (k !== ed.hover) { ed.hover = k; ed.invalidate('overlay'); }
    const pt = hit ? ed.contours[hit.c][hit.i] : null;
    ed.status(pt ? `${pt.type ? (pt.smooth ? 'smooth ' : '') + pt.type : 'handle'} point ${pt.x}, ${pt.y}` : `${Math.round(p.x)}, ${Math.round(p.y)}`);
  });
  ed.canvas.addEventListener('pointerleave', () => { if (ed.hover) { ed.hover = ''; ed.invalidate('overlay'); } ed.status(''); });
  const lift = (e: PointerEvent): void => {
    if (!held) return;
    held = false;
    ed.tool.up(pointer(e));
    if (spaceHand && e.button === 1) { ed.useTool(spaceHand); spaceHand = null; paintRail(); }
  };
  ed.canvas.addEventListener('pointerup', lift);
  ed.canvas.addEventListener('pointercancel', lift);
  ed.canvas.addEventListener('wheel', (e) => {
    e.preventDefault();
    const r = ed.canvas.getBoundingClientRect();
    if (e.ctrlKey || e.metaKey) ed.camera.zoomAt(Math.exp(-e.deltaY * 0.0025), e.clientX - r.left, e.clientY - r.top);
    else ed.camera.pan(-e.deltaX, -e.deltaY);
    ed.invalidate('view');
  }, { passive: false });

  const contourOp = (fn: (c: ReturnType<typeof copyContours>[number], i: number) => ReturnType<typeof copyContours>[number]): void => {
    const cs = copyContours(ed.contours);
    const picked = [...ed.sel].map(unkey).filter((r) => isOn(cs[r.c][r.i]));
    if (!picked.length) { notice('Select a point first.', 'info'); return; }
    const seen = new Set<number>();
    for (const r of picked) { if (seen.has(r.c)) continue; seen.add(r.c); cs[r.c] = fn(cs[r.c], r.i); }
    ed.sel.clear();
    void ed.commit(cs);
  };

  const canvasKey = (e: KeyboardEvent): boolean => {
    if (!ed.isOpen || e.defaultPrevented || typing(e) || document.querySelector('.ui-scrim:not([hidden]), .ui-pop:not([hidden])')) return false;
    if (ed.tool.key?.(e) || quick.key(e)) return true;
    const mod = e.metaKey || e.ctrlKey;
    if (e.key === ' ' && !spaceHand && !held) { spaceHand = ed.tool.id; ed.useTool('hand'); paintRail(); return true; }
    if (mod && (e.key === '=' || e.key === '+')) { ed.camera.zoomAt(1.25, ed.camera.width / 2, ed.camera.height / 2); ed.invalidate('view'); return true; }
    if (mod && e.key === '-') { ed.camera.zoomAt(0.8, ed.camera.width / 2, ed.camera.height / 2); ed.invalidate('view'); return true; }
    if (mod && e.key === '0') { if (e.altKey) ed.fitSelection(); else ed.fit(); return true; }
    if (mod && e.key === '1') { ed.camera.zoomTo(1); ed.invalidate('view'); return true; }
    if (mod && e.key.toLowerCase() === 'a') { ed.sel = new Set(ed.contours.flatMap((c, ci) => c.map((_, i) => key({ c: ci, i })))); ed.invalidate('overlay'); return true; }
    if (!mod && !e.altKey && e.key.length === 1) {
      const t = TOOLS.find((x) => x.key === e.key.toUpperCase());
      if (t) { ed.useTool(t.id); paintRail(); return true; }
    }
    const arrows: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] };
    if (arrows[e.key] && ed.sel.size) {
      const by = e.shiftKey && mod ? 100 : e.shiftKey ? 10 : 1;
      nudge(ed, arrows[e.key][0] * by, arrows[e.key][1] * by);
      return true;
    }
    if (e.key === 'Delete' || e.key === 'Backspace') { deleteSelection(ed, deletePoints); return true; }
    if (e.key === 'PageDown' || e.key === 'PageUp') { step(e.key === 'PageDown' ? 1 : -1); return true; }
    if (e.key === 'Escape') {
      if (ed.sel.size) { ed.sel.clear(); ed.invalidate('overlay'); return true; }
      ed.close();
      return true;
    }
    return false;
  };
  document.addEventListener('keydown', (e) => { if (canvasKey(e)) { e.preventDefault(); e.stopPropagation(); } }, true);
  document.addEventListener('keyup', (e) => { if (e.key === ' ' && spaceHand && ed.isOpen) { ed.useTool(spaceHand); spaceHand = null; paintRail(); } }, true);

  const copy = async (cut: boolean): Promise<void> => {
    const which = selectedContours(ed);
    const text = svgDocument(ed, which);
    try { await navigator.clipboard.writeText(text); } catch { notice('The clipboard is not available here.', 'error'); return; }
    notice(cut ? 'Cut as SVG.' : 'Copied as SVG.', 'ok');
    if (cut) {
      const drop = new Set(which.length ? which : ed.contours.map((_, i) => i));
      ed.sel.clear();
      void ed.commit(ed.contours.filter((_, i) => !drop.has(i)));
    }
  };
  const paste = async (): Promise<void> => {
    let text = '';
    try { text = await navigator.clipboard.readText(); } catch { notice('The clipboard is not available here.', 'error'); return; }
    if (!ed.glyph || !text.trim()) return;
    try {
      await api.run('glyph.paste_svg', { name: ed.glyph.name, svg: text.trim(), fit: false, master: ed.glyph.master });
      void ed.load(ed.glyph.name);
    } catch (err) { noticeError(err); }
  };
  document.addEventListener('copy', (e) => { if (ed.isOpen && !typing(e as unknown as KeyboardEvent)) { e.preventDefault(); void copy(false); } });
  document.addEventListener('cut', (e) => { if (ed.isOpen && !typing(e as unknown as KeyboardEvent)) { e.preventDefault(); void copy(true); } });
  document.addEventListener('paste', (e) => { if (ed.isOpen && !typing(e as unknown as KeyboardEvent)) { e.preventDefault(); void paste(); } });

  projectStore.onChange(({ kind, names, doc }) => {
    if (!ed.isOpen || !ed.glyph) return;
    if (!doc.open) { ed.close(); return; }
    if (!doc.glyphs?.some((g) => g.name === ed.glyph!.name)) { ed.close(); return; }
    if (kind === 'all' || (kind === 'glyphs' && names.has(ed.glyph.name))) void ed.load(ed.glyph.name);
    if (kind === 'all') ed.invalidate('metrics', 'grid', 'context');
  });

  const editing = (): boolean => ed.isOpen && !!ed.glyph;
  commands.add(
    { id: 'glyph.edit', title: 'Edit Glyph', summary: 'Open the selected glyph on the canvas (or double-click it, or press Enter).', icon: 'toolPen', group: 'Glyph', enabled: () => projectStore.doc.open, run: () => { const sel = document.querySelector<HTMLElement>('.ui-cell.is-selected'); const n = sel?.dataset.key ?? projectStore.doc.glyphs?.[0]?.name; if (n) void ed.open(n); } },
    { id: 'glyph.close_editor', title: 'Back to All Glyphs', summary: 'Leave the canvas for the glyph grid.', icon: 'back', group: 'Glyph', enabled: editing, run: () => ed.close() },
    { id: 'glyph.reverse', title: 'Reverse Contour Direction', summary: 'Reverse the direction of the contours with a selected point, or every contour.', icon: 'redo', group: 'Glyph', enabled: editing, run: () => { const which = selectedContours(ed); const cs = ed.contours.map((c, i) => (!which.length || which.includes(i) ? reverseContour(c) : c)); ed.sel.clear(); void ed.commit(cs); } },
    { id: 'glyph.set_start', title: 'Set Start Point', summary: 'Make the selected on-curve point the start of its contour.', icon: 'glyph', group: 'Glyph', enabled: editing, run: () => contourOp((c, i) => setStart(c, i)) },
    { id: 'glyph.open_contour', title: 'Open Contour at Point', summary: 'Cut a closed contour open at the selected point.', icon: 'glyph', group: 'Glyph', enabled: editing, run: () => contourOp((c, i) => (isClosed(c) ? openAt(c, i) : c)) },
    { id: 'glyph.close_contour', title: 'Close Contour', summary: 'Close the open contour with a selected point.', icon: 'glyph', group: 'Glyph', enabled: editing, run: () => contourOp((c) => closeContour(c)) },
    {
      id: 'glyph.harmonize', title: 'Harmonize Smooth Points', summary: 'Line up the handles of each selected smooth point (or every one) and slide it along them so the curvature runs on without a jump (G2).', icon: 'toolCurve', group: 'Glyph', enabled: editing,
      run: () => {
        const g = ed.glyph;
        if (!g) return;
        const points = [...ed.sel].map(unkey).filter((r) => ed.contours[r.c]?.[r.i]?.smooth).map((r) => `${r.c}:${r.i}`).join(',');
        void api.run('path.harmonize', { name: g.name, points, master: g.master }).then((r) => {
          if (!(r as { result: { changed: number } }).result.changed) notice('No smooth point needed harmonizing.', 'info');
          void ed.load(g.name);
        }, noticeError);
      },
    },
    {
      id: 'glyph.tension_circle', title: 'Curve Tension: Circle', summary: 'Set the handles of selected curves to a circle\'s tension (55 percent of the way to the corner).', icon: 'toolEllipse', group: 'Glyph', enabled: editing,
      run: () => { const r = setTension(ed.contours, ed.sel, 0.5523); if (r.changed) void ed.commit(r.contours); else notice('Select both ends of a curve first, or nothing for every curve.', 'info'); },
    },
    {
      id: 'glyph.tension_squircle', title: 'Curve Tension: Squircle', summary: 'Set the handles of selected curves to a squircle\'s tension (75 percent), the soft square of app icons.', icon: 'toolRect', group: 'Glyph', enabled: editing,
      run: () => { const r = setTension(ed.contours, ed.sel, 0.75); if (r.changed) void ed.commit(r.contours); else notice('Select both ends of a curve first, or nothing for every curve.', 'info'); },
    },
    {
      id: 'glyph.join_contours', title: 'Join Contours', summary: 'Join the two selected end points of open contours, or close one open contour whose two ends are selected.', icon: 'glyph', group: 'Glyph', enabled: editing,
      run: () => {
        const ends = [...ed.sel].map(unkey).filter((r) => { const c = ed.contours[r.c]; return c && !isClosed(c) && (r.i === 0 || r.i === c.length - 1); });
        const joined = ends.length === 2 ? joinContours(ed.contours, ends[0], ends[1]) : null;
        if (!joined) { notice('Select two end points of open contours.', 'info'); return; }
        ed.sel.clear();
        void ed.commit(joined);
      },
    },
    {
      id: 'glyph.duplicate_contours', title: 'Duplicate Contours', summary: 'Copy the contours with a selected point, 20 units right and up, and select the copies.', icon: 'add', group: 'Glyph', keys: 'Mod+D', enabled: editing,
      run: () => {
        const which = selectedContours(ed);
        if (!which.length) { notice('Select a point of each contour to duplicate.', 'info'); return; }
        const r = duplicateContours(ed.contours, which, 20, 20);
        ed.sel = new Set(r.added.flatMap((ci) => r.contours[ci].map((_, i) => key({ c: ci, i }))));
        void ed.commit(r.contours);
      },
    },
    {
      id: 'glyph.decompose_here', title: 'Decompose Components', summary: 'Turn the components of this glyph into its own outlines in this master, so they can be edited.', icon: 'glyph', group: 'Glyph', enabled: editing,
      run: () => { const g = ed.glyph; if (g) void api.run('glyph.decompose', { name: g.name, master: g.master }).then(() => ed.load(g.name), noticeError); },
    },
    { id: 'glyph.delete_points', title: 'Delete Points', summary: 'Delete the selected points and close the gap (Delete or Backspace).', icon: 'delete', group: 'Glyph', enabled: editing, run: () => deleteSelection(ed, deletePoints) },
    { id: 'glyph.copy_svg', title: 'Copy as SVG', summary: 'Copy the selected contours, or the whole glyph, as an SVG other apps paste.', icon: 'glyph', group: 'Glyph', enabled: editing, run: () => void copy(false) },
    { id: 'glyph.paste_svg_here', title: 'Paste SVG', summary: 'Add the SVG path or SVG document on the clipboard to this glyph.', icon: 'glyph', group: 'Glyph', enabled: editing, run: () => void paste() },
    { id: 'canvas.fit', title: 'Fit Glyph in Window', summary: `Zoom the canvas to the whole glyph (${keyLabel('Mod+0')}).`, icon: 'actualSize', group: 'View', enabled: editing, run: () => ed.fit() },
    { id: 'canvas.fit_selection', title: 'Zoom to Selection', summary: `Zoom the canvas to the selected points (${keyLabel('Mod+Alt+0')}).`, icon: 'zoomIn', group: 'View', enabled: editing, run: () => ed.fitSelection() },
  );
  return ed;
}

onShellMounted(({ hosts }) => { editor = mount(hosts.main); });
