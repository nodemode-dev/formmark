import { api } from '../../io/api';
import { commands } from '../commands';
import { el, escapeHtml, q, setAttr, setHidden, setText, setTitle } from '../dom';
import { axesOf, locationText, masterSelect } from '../font/masters';
import { icon } from '../icons';
import { notice } from '../notice';
import { projectStore } from '../project-store';
import { attrs, type Editor, svg } from './editor';
import { pathD } from './geometry';
import { drawnAt, LiveModel, normalised, withOutline } from './live-model';
import { mountVariationMap } from './variation-map';
import { Variation } from './variation-state';
import { mountVariationStrip } from './variation-strip';

const SECTION = `<section class="ui-insp-section" data-part="axes" hidden><h3 class="ui-insp-head">Masters</h3>
<div class="ui-insp-grid ui-axes-master"></div>
<label class="ui-check"><input type="checkbox" name="ishow">Show the interpolation over the master</label>
<div class="ui-axes-sliders"></div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-ax="playall" title="Move along every axis at once, each at its own pace">Play all</button><button class="ui-btn" type="button" data-ax="home" title="Go back to the default place on every axis">Default</button><button class="ui-btn" type="button" data-ax="strip" aria-pressed="false" title="Text at this place, or this glyph in steps, under the canvas">Preview</button></div>
<label class="ui-check" title="Let the sliders and the map run past the outermost masters; mistakes in the drawings show up sooner there"><input type="checkbox" name="ibeyond">Go beyond the masters</label>
<div class="ui-axes-map"></div><p class="ui-insp-note" data-ax="note" aria-live="polite"></p>
<p class="ui-insp-note ui-ax-compat" data-ax="compat" aria-live="polite"></p><div class="ui-insp-buttons"><button class="ui-btn" type="button" data-ax="fix" title="Same contour order, direction and start in every master, with missing points added where they lie on the outline" disabled>Match masters</button></div></section>`;

interface GlyphReport { compatible: boolean; issues: Array<{ master: string; text: string; fix: boolean }>; kinks: Array<{ contour: number; point: number; degrees: number }> }

export function mountAxesPanel(ed: Editor): void {
  const insp = q(ed.section, '.ui-insp');
  const section = el(SECTION);
  q(insp, '[data-part="glyph"]').before(section);
  q(section, '.ui-axes-master').append(masterSelect());
  const sliders = q(section, '.ui-axes-sliders');
  const note = q(section, '[data-ax="note"]');
  const show = q<HTMLInputElement>(section, '[name="ishow"]');
  const ghost = svg('path', { class: 'ui-interp-ghost' }) as SVGPathElement;
  const holder = svg('g', { class: 'ui-interp' });
  holder.appendChild(ghost);
  const live = new LiveModel();
  const variation = new Variation();
  const strip = mountVariationStrip(ed, variation, live, () => { paintControls(); map.paint(); });
  const map = mountVariationMap(q(section, '.ui-axes-map'), variation, () => strip.steps());
  let timer = 0;
  let token = 0;

  const rows = (): HTMLElement[] => Array.from(sliders.querySelectorAll<HTMLElement>('[data-row]'));
  const paintControls = (): void => {
    const axes = axesOf();
    for (const row of rows()) {
      const a = axes.find((x) => x.name === row.dataset.row);
      if (!a) continue;
      const v = variation.at[a.name] ?? a.default;
      const slider = q<HTMLInputElement>(row, '[data-axis]'), field = q<HTMLInputElement>(row, '[data-value]'), play = q(row, '[data-play]');
      if (Number(slider.value) !== v) slider.value = String(v);
      const text = String(Math.round(v * 10) / 10);
      if (document.activeElement !== field && field.value !== text) field.value = text;
      const on = variation.playing.has(a.name);
      setAttr(play, 'aria-pressed', String(on));
      setTitle(play, on ? `Stop ${a.name}` : `Move along ${a.name}; Alt and click plays or stops every axis`);
    }
    setText(q(section, '[data-ax="playall"]'), variation.playing.size ? 'Stop' : 'Play all');
    setAttr(q(section, '[data-ax="strip"]'), 'aria-pressed', String(strip.open()));
  };
  const paintSliders = (): void => {
    const axes = axesOf();
    setHidden(section, axes.length === 0 && (projectStore.doc.masters ?? []).length < 2);
    const key = axes.map((a) => `${a.name}:${variation.range(a).join(':')}`).join('|');
    if (sliders.dataset.key !== key) {
      sliders.dataset.key = key;
      sliders.replaceChildren(...axes.map((a) => {
        const [lo, hi] = variation.range(a), n = escapeHtml(a.name);
        return el(`<div class="ui-insp-field ui-axis-row is-live" data-row="${n}"><span>${n}</span><button class="ui-icon-btn ui-axis-play" type="button" data-play="${n}" aria-label="Play ${n}" aria-pressed="false">${icon('play')}${icon('stop')}</button><input type="range" data-axis="${n}" aria-label="${n}" min="${lo}" max="${hi}" step="any" value="${a.default}"><input class="ui-input" data-value="${n}" inputmode="decimal" autocomplete="off" aria-label="${n} value"></div>`);
      }));
    }
    paintControls();
  };

  const instant = (): boolean => {
    const g = ed.glyph;
    if (!g || !show.checked || !axesOf().length) { if (ghost.getAttribute('d')) ghost.setAttribute('d', ''); return true; }
    live.want([g.name]);
    const known = live.get(g.name);
    if (!known?.live || g.stroke || g.layer) return false;
    const r = drawnAt(withOutline(known, g.master, ed.contours, g.width), normalised(live.axes, variation.at));
    attrs(ghost, { d: pathD(r.contours) });
    setText(note, `${locationText(variation.at)}: width ${Math.round(r.width)}`);
    return true;
  };

  const fetch = (): void => {
    if (instant()) return;
    window.clearTimeout(timer);
    timer = window.setTimeout(async () => {
      const g = ed.glyph;
      if (instant() || !g) return;
      const mine = ++token;
      const loc = variation.at;
      try {
        const r = await api.run('interp.glyph', { name: g.name, location: locationText(loc) }) as { result: { path: string; width: number } };
        if (mine !== token) return;
        attrs(ghost, { d: r.result.path || '' });
        setText(note, `${locationText(loc)}: width ${r.result.width}`);
      } catch (err) {
        if (mine !== token) return;
        attrs(ghost, { d: '' });
        setText(note, err instanceof Error ? err.message : String(err));
      }
    }, 40);
  };

  section.addEventListener('input', (e) => {
    const t = e.target as HTMLInputElement;
    if (!t.dataset.axis) return;
    variation.set({ [t.dataset.axis]: Number(t.value) });
  });
  section.addEventListener('change', (e) => {
    const t = e.target as HTMLInputElement;
    if (t.name === 'ishow') fetch();
    else if (t.name === 'ibeyond') variation.setBeyond(t.checked);
    else if (t.dataset.value) {
      const a = axesOf().find((x) => x.name === t.dataset.value);
      const v = Number(t.value.replace(',', '.'));
      if (a && Number.isFinite(v)) { const [lo, hi] = variation.range(a); variation.set({ [a.name]: Math.max(lo, Math.min(hi, v)) }); }
      if (a) t.value = String(Math.round((variation.at[a.name] ?? a.default) * 10) / 10);
      paintControls();
    }
  });
  section.addEventListener('click', (e) => {
    if (e.detail && (e.target as HTMLElement).matches('input[type="range"], input[type="checkbox"]')) ed.canvas.focus({ preventScroll: true });
    const b =(e.target as HTMLElement).closest<HTMLElement>('[data-play], [data-ax]');
    if (!b) return;
    const all = axesOf().map((a) => a.name);
    if (b.dataset.play) variation.play(e.altKey ? all : [b.dataset.play], !variation.playing.has(b.dataset.play));
    else if (b.dataset.ax === 'playall') { if (variation.playing.size) variation.stop(); else variation.play(all, true); }
    else if (b.dataset.ax === 'home') variation.set(Object.fromEntries(axesOf().map((a) => [a.name, a.default])));
    else if (b.dataset.ax === 'strip') strip.toggle();
  });
  variation.onChange((why) => {
    if (why === 'axes') paintSliders();
    else paintControls();
    if (why === 'move' && !show.checked && !strip.open()) show.checked = true;
    fetch();
  });
  live.onChange(() => fetch());

  const kinkDots: SVGCircleElement[] = [];
  let checkTimer = 0;
  const check = (): void => {
    window.clearTimeout(checkTimer);
    checkTimer = window.setTimeout(async () => {
      const g = ed.glyph;
      const fixBtn = q<HTMLButtonElement>(section, '[data-ax="fix"]');
      if (!g || (projectStore.doc.masters ?? []).length < 2) { setText(q(section, '[data-ax="compat"]'), ''); fixBtn.disabled = true; paintKinks([]); return; }
      try {
        const r = await api.run('interp.check', { names: g.name }) as { result: { report: Array<GlyphReport & { glyph: string }> } };
        const mine = r.result.report.find((x) => x.glyph === g.name);
        const text = !mine ? 'Compatible with every master.' : mine.issues.length ? mine.issues.map((i) => `${i.master}: ${i.text}`).join('; ') : `Compatible; ${mine.kinks.length} kinks marked.`;
        setText(q(section, '[data-ax="compat"]'), text);
        fixBtn.disabled = !mine?.issues.length;
        paintKinks(mine?.kinks ?? []);
      } catch { setText(q(section, '[data-ax="compat"]'), ''); }
    }, 250);
  };
  const paintKinks = (kinks: GlyphReport['kinks']): void => {
    const g = ed.glyph;
    kinks.forEach((k, i) => {
      const p = g?.contours[k.contour]?.[k.point];
      let dot = kinkDots[i];
      if (!dot) { dot = svg('circle', { class: 'ui-interp-kink', r: '6' }) as SVGCircleElement; holder.appendChild(dot); kinkDots.push(dot); }
      if (p) attrs(dot, { cx: String(p.x), cy: String(p.y) });
      if (dot.style.display) dot.style.display = '';
    });
    for (let i = kinks.length; i < kinkDots.length; i++) if (kinkDots[i].style.display !== 'none') kinkDots[i].style.display = 'none';
  };
  const matchMasters = (names: string): void => {
    void api.run('interp.match', names ? { names } : {}).then((r) => {
      const got = (r as { result: { matched: Array<{ glyph: string }>; left: Array<{ glyph: string; why: string }> } }).result;
      const left = got.left.slice(0, 3).map((x) => `${x.glyph}: ${x.why}`).join('; ');
      notice(`${got.matched.length ? `Matched ${got.matched.length} glyph${got.matched.length === 1 ? '' : 's'} across the masters.` : 'Nothing needed matching.'}${left ? ` Not matched: ${left}${got.left.length > 3 ? ' and more' : ''}.` : ''}`, got.left.length ? 'info' : 'ok');
      check();
    }, (err) => setText(q(section, '[data-ax="compat"]'), err instanceof Error ? err.message : String(err)));
  };
  q(section, '[data-ax="fix"]').addEventListener('click', () => { const g = ed.glyph; if (g) matchMasters(g.name); });
  commands.add(
    {
      id: 'glyph.match_masters', title: 'Match Masters', icon: 'actions', group: 'Glyph', enabled: () => projectStore.doc.open && (projectStore.doc.masters ?? []).length > 1,
      summary: 'Make this glyph interpolate, or every glyph that does not when none is open: the same contour order, directions and starts in each master, and points one master lacks added where they lie on its outline.',
      run: () => matchMasters(ed.isOpen && ed.glyph ? ed.glyph.name : ''),
    },
    {
      id: 'canvas.play_axes', title: 'Play the Axes', icon: 'play', group: 'View', enabled: () => ed.isOpen && axesOf().length > 0, checked: () => variation.playing.size > 0,
      summary: 'Move the interpolation back and forth along every axis, on the canvas and in the preview, while you go on editing; run it again to stop.',
      run: () => { if (variation.playing.size) variation.stop(); else variation.play(axesOf().map((a) => a.name), true); },
    },
  );
  section.addEventListener('keydown', (e) => { if ((e.target as HTMLElement).matches('input:not([type="range"]):not([type="checkbox"]), select')) e.stopPropagation(); });

  ed.onRender((what) => {
    if (!holder.isConnected && ed.layers.context.parentNode) ed.layers.context.after(holder);
    if (what.has('glyph')) { paintSliders(); fetch(); check(); }
  });
  projectStore.onChange(({ kind }) => {
    if (kind === 'all' || kind === 'meta') paintSliders();
    if (ed.isOpen && (kind === 'all' || kind === 'meta' || kind === 'glyphs')) { paintSliders(); fetch(); check(); }
  });
  paintSliders();
}
