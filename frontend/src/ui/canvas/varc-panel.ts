import { api } from '../../io/api';
import { el, escapeHtml, patchList, q, setAttr, setHidden, setText } from '../dom';
import { axesOf } from '../font/masters';
import { icon } from '../icons';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';
import { attrs, type Component, type Editor, type GlyphAxis, svg } from './editor';
import { round } from './geometry';

const FIELD = (label: string, name: string): string => `<label class="ui-insp-field"><span>${label}</span><input class="ui-input" data-vc="${name}" inputmode="decimal" autocomplete="off"></label>`;

const AXES = `<section class="ui-insp-section" data-part="glyph-axes"><h3 class="ui-insp-head">Glyph axes and layers</h3>
<p class="ui-insp-note" data-ga="note">Give this glyph axes of its own, such as length, and glyph layers along them; variable components then use it at any place on them.</p>
<div class="ui-parts-list" data-ga="axes"></div>
<div class="ui-parts-row ui-varc-add"><input class="ui-input" data-ga="aname" placeholder="Axis" aria-label="New axis name" maxlength="31" spellcheck="false" autocomplete="off"><input class="ui-input" data-ga="amin" value="0" inputmode="decimal" aria-label="Minimum"><input class="ui-input" data-ga="amax" value="100" inputmode="decimal" aria-label="Maximum"><button class="ui-icon-btn" type="button" data-ga="addaxis" title="Add glyph axis (the minimum is the default)" aria-label="Add glyph axis">${icon('add')}</button></div>
<div class="ui-varc-layers" role="group" aria-label="Drawing being edited"><span class="ui-varc-layer" data-key="-"><button class="ui-btn" type="button" data-layer-pick="" aria-pressed="true">Own drawing</button></span></div>
<div class="ui-parts-row ui-varc-add" data-ga="layerform"><input class="ui-input" data-ga="lname" placeholder="Layer" aria-label="New glyph layer name" maxlength="40" spellcheck="false" autocomplete="off"><input class="ui-input ui-varc-wide" data-ga="lloc" placeholder="length=100" aria-label="Glyph layer place" spellcheck="false" autocomplete="off"><button class="ui-icon-btn" type="button" data-ga="addlayer" title="Add glyph layer, starting from the own drawing" aria-label="Add glyph layer">${icon('add')}</button></div>
<div class="ui-axes-sliders" data-ga="sliders"></div><label class="ui-check" data-ga="ghostrow"><input type="checkbox" data-ga="ghost">Show the glyph at the slider places</label></section>
<section class="ui-insp-section" data-part="varcomp" hidden><h3 class="ui-insp-head">Variable component</h3>
<label class="ui-insp-field"><span>Component</span><select class="ui-input" data-vc="pick" aria-label="Component"></select></label>
<p class="ui-insp-note" data-vc="kind"></p>
<div class="ui-axes-sliders" data-vc="sliders"></div>
<div class="ui-insp-grid">${FIELD('X', 'x')}${FIELD('Y', 'y')}${FIELD('Scale X', 'scaleX')}${FIELD('Scale Y', 'scaleY')}${FIELD('Rotation', 'rotation')}${FIELD('Skew X', 'skewX')}${FIELD('Skew Y', 'skewY')}${FIELD('Centre X', 'centerX')}${FIELD('Centre Y', 'centerY')}</div>
<label class="ui-check"><input type="checkbox" data-vc="all">Change every master</label>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-vc="plain">Make plain</button></div></section>`;

const PARAM: Record<string, string> = { x: 'x', y: 'y', scaleX: 'scale_x', scaleY: 'scale_y', rotation: 'rotation', skewX: 'skew_x', skewY: 'skew_y', centerX: 'center_x', centerY: 'center_y' };
const DEFAULT_PARTS: Record<string, number> = { x: 0, y: 0, scaleX: 1, scaleY: 1, rotation: 0, skewX: 0, skewY: 0, centerX: 0, centerY: 0 };

interface SliderAxis { name: string; minimum: number; default: number; maximum: number; font: boolean }

function partsOf(c: Component): Record<string, number> {
  if (c.parts) return { ...DEFAULT_PARTS, ...c.parts };
  const [a, b, cc, d, e, f] = c.transform;
  const sx = Math.hypot(a, b);
  const rot = Math.atan2(b, a) * 180 / Math.PI;
  const det = a * d - b * cc;
  const sy = sx ? det / sx : Math.hypot(cc, d);
  const skew = sx ? Math.atan2(a * cc + b * d, sx * sx) * 180 / Math.PI : 0;
  return { ...DEFAULT_PARTS, x: e, y: f, scaleX: sx, scaleY: sy, rotation: rot, skewX: -skew };
}

const locText = (loc: Record<string, number>): string => Object.entries(loc).map(([k, v]) => `${k}=${round(v)}`).join(', ');

export function mountVarcPanel(ed: Editor): void {
  const insp = q(ed.section, '.ui-insp');
  const frag = el(`<div>${AXES}</div>`);
  const axesSection = q(frag, '[data-part="glyph-axes"]');
  const compSection = q(frag, '[data-part="varcomp"]');
  insp.append(axesSection, compSection);
  const ga = (n: string): HTMLInputElement => q<HTMLInputElement>(axesSection, `[data-ga="${n}"]`);
  const vc = <T extends HTMLElement = HTMLInputElement>(n: string): T => q<T>(compSection, `[data-vc="${n}"]`);
  const axisList = ga('axes') as unknown as HTMLElement;
  const layerBar = q(axesSection, '.ui-varc-layers');
  const localSliders = ga('sliders') as unknown as HTMLElement;
  const compSliders = vc<HTMLElement>('sliders');
  const pick = vc<HTMLSelectElement>('pick');
  const ghost = svg('path', { class: 'ui-interp-ghost' }) as SVGPathElement;
  const localLoc: Record<string, number> = {};
  let compIndex = 0;
  let compLoc: Record<string, number> = {};
  let compStamp = '';
  let baseAxes: GlyphAxis[] = [];
  let baseFor = '';
  let token = 0;
  let previewTimer = 0;

  const setValue = (i: HTMLInputElement, v: string): void => { if (document.activeElement !== i && i.value !== v) i.value = v; };
  const reload = (): Promise<void> => (ed.glyph ? ed.load(ed.glyph.name) : Promise.resolve());
  const run = (cmd: string, params: Record<string, unknown>): Promise<void> => api.run(cmd, params).then(reload, (err) => { noticeError(err); return reload(); });

  const sliderRow = (a: SliderAxis, attr: string): HTMLElement => el(`<label class="ui-insp-field ui-axis-row"><span>${escapeHtml(a.name)}</span><input type="range" ${attr}="${escapeHtml(a.name)}" min="${a.minimum}" max="${a.maximum}" step="any" value="${a.default}"><output>${round(a.default)}</output></label>`);
  const paintSliders = (host: HTMLElement, axes: SliderAxis[], attr: string, values: Record<string, number>): void => {
    const key = axes.map((a) => `${a.name}:${a.minimum}:${a.maximum}:${a.font}`).join('|');
    if (host.dataset.key !== key) { host.dataset.key = key; host.replaceChildren(...axes.map((a) => sliderRow(a, attr))); }
    for (const a of axes) {
      const input = host.querySelector<HTMLInputElement>(`[${attr}="${CSS.escape(a.name)}"]`);
      if (!input) continue;
      const v = values[a.name] ?? a.default;
      if (document.activeElement !== input && Number(input.value) !== v) input.value = String(v);
      setText(input.nextElementSibling, String(round(Number(input.value))));
      input.closest('label')?.classList.toggle('is-unset', a.font && values[a.name] === undefined);
    }
  };

  const paintAxes = (): void => {
    const g = ed.glyph;
    if (!g) return;
    patchList(axisList, g.axes, {
      key: (a) => a.name,
      create: (a) => el(`<div class="ui-parts-row" data-axis-row="${escapeHtml(a.name)}"><input class="ui-input" data-f="name" aria-label="Axis name" maxlength="31" spellcheck="false"><input class="ui-input" data-f="minimum" inputmode="decimal" aria-label="Minimum"><input class="ui-input" data-f="maximum" inputmode="decimal" aria-label="Maximum"><button class="ui-icon-btn" type="button" data-drop-axis title="Remove glyph axis" aria-label="Remove glyph axis">${icon('close')}</button></div>`),
      update: (row, a) => {
        setValue(q<HTMLInputElement>(row, '[data-f="name"]'), a.name);
        setValue(q<HTMLInputElement>(row, '[data-f="minimum"]'), String(a.minimum));
        setValue(q<HTMLInputElement>(row, '[data-f="maximum"]'), String(a.maximum));
        setAttr(row, 'title', `Default ${a.default}`);
      },
    });
    setText(q(axesSection, '[data-ga="note"]'), g.axes.length ? `Editing ${g.layer ? `the glyph layer ${g.layer}` : 'the own drawing'}; glyph layers must keep its contours and points.` : 'Give this glyph axes of its own, such as length, then glyph layers along them; variable components use it at any place on them.');
    for (const n of ['lname', 'lloc', 'addlayer', 'ghost']) ga(n).disabled = g.axes.length === 0;
    if (!ga('lloc').value && g.axes.length) ga('lloc').placeholder = `${g.axes[0].name}=${g.axes[0].maximum}`;
    const items = [{ name: '', label: 'Own drawing' }, ...g.localMasters.map((lm) => ({ name: lm.name, label: `${lm.name} (${locText(lm.location)})` }))];
    patchList(layerBar, items, {
      key: (x) => x.name || '-',
      create: (x) => el(`<span class="ui-varc-layer"><button class="ui-btn" type="button" data-layer-pick="${escapeHtml(x.name)}"></button>${x.name ? `<button class="ui-icon-btn" type="button" data-drop-layer="${escapeHtml(x.name)}" title="Remove glyph layer" aria-label="Remove glyph layer ${escapeHtml(x.name)}">${icon('close')}</button>` : ''}</span>`),
      update: (box, x) => { const b = q(box, '[data-layer-pick]'); setText(b, x.label); setAttr(b, 'aria-pressed', String(g.layer === x.name)); },
    });
    for (const a of g.axes) if (localLoc[a.name] === undefined) localLoc[a.name] = a.default;
    paintSliders(localSliders, g.axes.map((a) => ({ ...a, font: false })), 'data-local', localLoc);
  };

  const fetchGhost = (): void => {
    const g = ed.glyph;
    const mine = ++token;
    if (!g || !ga('ghost').checked || !g.axes.length) { attrs(ghost, { d: '' }); return; }
    void api.run('glyph.local_instance', { name: g.name, location: locText(localLoc), master: g.master }).then((r) => {
      if (mine === token) attrs(ghost, { d: (r as { result: { path: string } }).result.path || '' });
    }, () => undefined);
  };

  const compAxes = (): SliderAxis[] => [...baseAxes.map((a) => ({ ...a, font: false })), ...axesOf().map((a) => ({ name: a.name, minimum: a.minimum, default: a.default, maximum: a.maximum, font: true }))];

  const paintComponent = (): void => {
    const g = ed.glyph;
    const comps = g?.components ?? [];
    setHidden(compSection, comps.length === 0);
    if (!g || !comps.length) return;
    if (compIndex >= comps.length) compIndex = 0;
    patchList(pick, comps.map((c, i) => ({ c, i })), {
      key: (x) => `${x.i}:${x.c.base}`,
      create: (x) => el(`<option value="${x.i}">${x.i + 1}. ${escapeHtml(x.c.base)}</option>`),
      update: () => undefined,
    });
    if (pick.value !== String(compIndex)) pick.value = String(compIndex);
    const c = comps[compIndex];
    const stamp = `${g.name}|${g.master}|${compIndex}|${JSON.stringify(c)}`;
    if (stamp !== compStamp) { compStamp = stamp; compLoc = { ...(c.location ?? {}) }; }
    const parts = partsOf(c);
    for (const k of Object.keys(PARAM)) setValue(vc(k), String(round(parts[k] ?? 0)));
    const variable = Object.keys(compLoc).length > 0;
    setText(vc<HTMLElement>('kind'), variable ? `Drawn at ${locText(compLoc)}.` : baseAxes.length ? `A plain component at ${c.base}'s default; move a slider to place it on its axes.` : `${c.base} has no axes of its own; it can still be placed on the font's axes.`);
    vc<HTMLButtonElement>('plain').disabled = !variable;
    if (baseFor !== `${g.master}|${c.base}`) {
      baseFor = `${g.master}|${c.base}`;
      baseAxes = [];
      void api.run('glyph.variable_components', { name: c.base, master: g.master }).then((r) => {
        baseAxes = (r as { result: { glyphs: Array<{ axes: GlyphAxis[] }> } }).result.glyphs[0]?.axes ?? [];
        paintSliders(compSliders, compAxes(), 'data-comp', compLoc);
      }, () => undefined);
    }
    paintSliders(compSliders, compAxes(), 'data-comp', compLoc);
  };

  const previewComponent = (): void => {
    const g = ed.glyph;
    if (!g) return;
    window.clearTimeout(previewTimer);
    previewTimer = window.setTimeout(() => {
      const mine = ++token;
      void api.run('glyph.component_preview', { name: g.name, index: compIndex, location: locText(compLoc), master: g.master }).then((r) => {
        if (mine !== token || ed.glyph !== g) return;
        ed.componentsOverride = (r as { result: { componentsPath: string } }).result.componentsPath;
        ed.invalidate('glyph');
      }, () => undefined);
    }, 16);
  };

  const commitComponent = (params: Record<string, unknown>): void => {
    const g = ed.glyph;
    if (!g) return;
    void run('glyph.set_component', { name: g.name, index: compIndex, ...params, ...(vc('all').checked ? { all_masters: true } : { master: g.master }) });
  };

  axesSection.addEventListener('click', (e) => {
    const t = e.target as HTMLElement;
    const g = ed.glyph;
    if (!g) return;
    const layerPick = t.closest<HTMLElement>('[data-layer-pick]');
    if (layerPick) { void ed.editLayer(layerPick.dataset.layerPick ?? ''); return; }
    const dropLayer = t.closest<HTMLElement>('[data-drop-layer]');
    if (dropLayer?.dataset.dropLayer) { const name = dropLayer.dataset.dropLayer; void run('glyph.remove_local_master', { name: g.name, layer: name }); return; }
    const dropAxis = t.closest<HTMLElement>('[data-drop-axis]');
    if (dropAxis) { const row = dropAxis.closest<HTMLElement>('[data-axis-row]'); if (row?.dataset.axisRow) void run('glyph.remove_axis', { name: g.name, axis: row.dataset.axisRow }); return; }
    if (t.closest('[data-ga="addaxis"]')) {
      const name = ga('aname').value.trim();
      const min = Number(ga('amin').value), max = Number(ga('amax').value);
      if (!name) { ga('aname').focus(); return; }
      void run('glyph.add_axis', { name: g.name, axis: name, minimum: min, default: min, maximum: max }).then(() => { ga('aname').value = ''; });
      return;
    }
    if (t.closest('[data-ga="addlayer"]')) {
      const name = ga('lname').value.trim();
      const loc = ga('lloc').value.trim() || ga('lloc').placeholder;
      if (!name) { ga('lname').focus(); return; }
      void run('glyph.add_local_master', { name: g.name, layer: name, location: loc }).then(() => { ga('lname').value = ''; ga('lloc').value = ''; });
    }
  });
  axisList.addEventListener('change', (e) => {
    const t = e.target as HTMLInputElement;
    const row = t.closest<HTMLElement>('[data-axis-row]');
    const g = ed.glyph;
    if (!row?.dataset.axisRow || !g) return;
    const field = t.dataset.f;
    if (field === 'name') void run('glyph.set_axis', { name: g.name, axis: row.dataset.axisRow, new_name: t.value.trim() });
    else if (field) void run('glyph.set_axis', { name: g.name, axis: row.dataset.axisRow, [field]: Number(t.value) });
  });
  localSliders.addEventListener('input', (e) => {
    const t = e.target as HTMLInputElement;
    if (!t.dataset.local) return;
    localLoc[t.dataset.local] = Number(t.value);
    setText(t.nextElementSibling, String(round(Number(t.value))));
    if (!ga('ghost').checked) ga('ghost').checked = true;
    fetchGhost();
  });
  ga('ghost').addEventListener('change', fetchGhost);

  pick.addEventListener('change', () => { compIndex = Number(pick.value) || 0; ed.componentsOverride = null; ed.invalidate('glyph'); paintComponent(); });
  compSliders.addEventListener('input', (e) => {
    const t = e.target as HTMLInputElement;
    if (!t.dataset.comp) return;
    compLoc[t.dataset.comp] = Number(t.value);
    setText(t.nextElementSibling, String(round(Number(t.value))));
    t.closest('label')?.classList.remove('is-unset');
    previewComponent();
  });
  compSliders.addEventListener('change', (e) => {
    const t = e.target as HTMLInputElement;
    if (t.dataset.comp) commitComponent({ location: `${t.dataset.comp}=${Number(t.value)}` });
  });
  for (const k of Object.keys(PARAM)) {
    const i = vc(k);
    i.addEventListener('change', () => { const v = Number(i.value.replace(',', '.')); if (Number.isFinite(v)) commitComponent({ [PARAM[k]]: v }); });
  }
  vc('plain').addEventListener('click', () => commitComponent({ clear_location: true }));
  for (const s of [axesSection, compSection]) s.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.target as HTMLElement).tagName === 'INPUT') (e.target as HTMLInputElement).blur(); e.stopPropagation(); });

  ed.onRender((what) => {
    if (!ghost.isConnected && ed.layers.context.parentNode) ed.layers.context.after(ghost);
    if (what.has('glyph')) { paintAxes(); paintComponent(); }
  });
  projectStore.onChange(({ kind }) => { if (ed.isOpen && (kind === 'all' || kind === 'meta')) { paintComponent(); fetchGhost(); } });
}
