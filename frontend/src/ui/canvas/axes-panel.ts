import { api } from '../../io/api';
import { el, q, setHidden, setText } from '../dom';
import { axesOf, locationText, masterSelect } from '../font/masters';
import { projectStore } from '../project-store';
import { attrs, type Editor, svg } from './editor';

const SECTION = `<section class="ui-insp-section" data-part="axes" hidden><h3 class="ui-insp-head">Masters</h3>
<div class="ui-insp-grid ui-axes-master"></div>
<label class="ui-check"><input type="checkbox" name="ishow">Show the interpolation over the master</label>
<div class="ui-axes-sliders"></div><p class="ui-insp-note" data-ax="note" aria-live="polite"></p></section>`;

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
  const loc: Record<string, number> = {};
  let timer = 0;
  let token = 0;

  const paintSliders = (): void => {
    const axes = axesOf();
    setHidden(section, axes.length === 0 && (projectStore.doc.masters ?? []).length < 2);
    const key = axes.map((a) => `${a.name}:${a.minimum}:${a.maximum}`).join('|');
    if (sliders.dataset.key !== key) {
      sliders.dataset.key = key;
      sliders.replaceChildren(...axes.map((a) => el(`<label class="ui-insp-field ui-axis-row"><span>${a.name}</span><input type="range" data-axis="${a.name}" min="${a.minimum}" max="${a.maximum}" step="any" value="${a.default}"><output data-out="${a.name}">${a.default}</output></label>`)));
      for (const a of axes) loc[a.name] = a.default;
    }
  };

  const fetch = (): void => {
    window.clearTimeout(timer);
    timer = window.setTimeout(async () => {
      const g = ed.glyph;
      if (!g || !show.checked || !axesOf().length) { if (ghost.getAttribute('d')) ghost.setAttribute('d', ''); return; }
      const mine = ++token;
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
    loc[t.dataset.axis] = Number(t.value);
    setText(q(section, `[data-out="${CSS.escape(t.dataset.axis)}"]`), String(Math.round(Number(t.value))));
    if (!show.checked) { show.checked = true; }
    fetch();
  });
  section.addEventListener('change', (e) => { if ((e.target as HTMLInputElement).name === 'ishow') fetch(); });
  section.addEventListener('keydown', (e) => e.stopPropagation());

  ed.onRender((what) => {
    if (!holder.isConnected && ed.layers.context.parentNode) ed.layers.context.after(holder);
    if (what.has('glyph')) { paintSliders(); fetch(); }
  });
  projectStore.onChange(({ kind }) => { if (ed.isOpen && (kind === 'all' || kind === 'meta' || kind === 'glyphs')) { paintSliders(); fetch(); } });
}
