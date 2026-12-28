import { api } from '../../io/api';
import { canAsk, host } from '../../io/host';
import { chooseOnly, onAndroid, pathOf, setPath } from '../android';
import { commands } from '../commands';
import { Dialog } from '../dialogs';
import { el, escapeHtml, patchList, q, setText } from '../dom';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';
import { type AxisInfo, locationText, userOf } from './masters';

interface Axes {
  axes: AxisInfo[]; masters: Array<{ name: string; location: Record<string, number> }>; instances: Array<{ name: string; location: Record<string, number>; static: boolean; variable: boolean }>;
  rules: Array<{ name: string; conditions: Array<{ axis: string; minimum: number; maximum: number }>; subs: string[][] }>;
  sparse: Array<{ name: string; location: Record<string, number>; glyphs: string[] }>; stat: Array<{ axis: string; values: Array<{ value: number; name: string }> }>;
}
interface Report { glyphs: number; incompatible: number; warnings: number; report: Array<{ glyph: string; compatible: boolean; issues: Array<{ kind: string; master: string; text: string; fix: boolean }>; kinks: Array<{ contour: number; point: number; degrees: number }> }> }

const NS = 'http://www.w3.org/2000/svg';
const BOX = 220;

const BODY = `<div class="ui-axes-dialog">
<section><h3 class="ui-insp-head">Axes</h3><div class="ui-ax-list" data-list="axes"></div>
<div class="ui-ax-add"><select class="ui-input" name="atag"><option value="wght">Weight (wght)</option><option value="wdth">Width (wdth)</option><option value="opsz">Optical size (opsz)</option><option value="slnt">Slant (slnt)</option><option value="ital">Italic (ital)</option><option value="custom">Custom...</option></select>
<input class="ui-input" name="acustom" placeholder="GRAD" maxlength="4" hidden><input class="ui-input ui-ax-num" name="amin" value="100" aria-label="Minimum"><input class="ui-input ui-ax-num" name="adef" value="400" aria-label="Default"><input class="ui-input ui-ax-num" name="amax" value="900" aria-label="Maximum"><button class="ui-btn" type="button" data-do="add-axis">Add axis</button></div>
<div class="ui-ax-map" hidden><p class="ui-insp-note">Drag a point up or down to map a user value to a design value; double-click the line to add a point.</p><svg class="ui-ax-curve" width="${BOX}" height="${BOX}" viewBox="0 0 ${BOX} ${BOX}"><path class="ui-ax-diag"></path><path class="ui-ax-line"></path><g class="ui-ax-pts"></g></svg>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-do="map-save">Save mapping</button><button class="ui-btn" type="button" data-do="map-clear">Clear mapping</button></div></div></section>
<section><h3 class="ui-insp-head">Masters</h3>
<div class="ui-ax-add"><input class="ui-input" name="vname" list="ax-styles" placeholder="Condensed, Bold, Light Expanded" aria-label="Style name"><datalist id="ax-styles"><option value="Thin"><option value="Light"><option value="Bold"><option value="Black"><option value="Condensed"><option value="Expanded"><option value="Bold Condensed"><option value="Oblique"></datalist>
<label class="ui-check" title="Change the width and the stems towards the name, with the same points, as a first sketch to correct"><input type="checkbox" name="vshape" checked>Sketch it</label><button class="ui-btn" type="button" data-do="add-variation" title="The name says which axis it is on and where; the axis is added when the font does not have it">Add variation</button></div>
<div class="ui-ax-add"><input class="ui-input" name="vpath" maxlength="4096" autocomplete="off" spellcheck="false" placeholder="~/Fonts/MyFont-Bold.otf, a font file of the same family" aria-label="Font file">${canAsk() ? '<button class="ui-btn" type="button" data-do="browse-master">Browse...</button>' : ''}<button class="ui-btn" type="button" data-do="import-master" title="Its style name says where it sits; glyphs are taken by name">Add as master</button></div>
<div class="ui-ax-list" data-list="masters"></div>
<div class="ui-ax-add"><input class="ui-input" name="mname" placeholder="Bold"><input class="ui-input" name="mloc" placeholder="Weight=700"><select class="ui-input" name="msource" aria-label="Start from"></select><button class="ui-btn" type="button" data-do="add-master">Add master</button><button class="ui-btn" type="button" data-do="extrapolate" title="Make a master beyond the others from their interpolation">Extrapolate</button></div></section>
<section><h3 class="ui-insp-head">Change width and weight</h3><div class="ui-ax-add"><select class="ui-input" name="jmaster" aria-label="Master to change"></select><label class="ui-ax-pct">Width %<input class="ui-input ui-ax-num" name="jwidth" inputmode="decimal" value="100"></label><label class="ui-ax-pct">Stems %<input class="ui-input ui-ax-num" name="jstems" inputmode="decimal" value="100"></label><label class="ui-ax-pct">Bars %<input class="ui-input ui-ax-num" name="jbars" inputmode="decimal" value="100"></label><button class="ui-btn" type="button" data-do="adjust" title="Every glyph of this master, keeping its points so it still interpolates">Change master</button></div>
<p class="ui-insp-note" data-ax="adjusted" aria-live="polite">Stems keep their thickness at 100 percent while the width changes.</p></section>
<section><h3 class="ui-insp-head">Instances</h3><div class="ui-ax-list" data-list="instances"></div>
<div class="ui-ax-add"><input class="ui-input ui-ax-stops" name="istops" aria-label="Stops on the axes" placeholder="Weight: Light=300, Bold=700; Width: Condensed=75, Normal=100"><button class="ui-btn" type="button" data-do="from-axes" title="One instance for every combination of these stops; with none written, the usual names within each axis">Make from stops</button></div>
<div class="ui-ax-add"><input class="ui-input" name="iname" placeholder="SemiBold"><input class="ui-input" name="iloc" placeholder="Weight=600"><button class="ui-btn" type="button" data-do="add-instance">Add instance</button></div><p class="ui-insp-note" data-ax="stat"></p></section>
<section><h3 class="ui-insp-head">Alternate and intermediate layers</h3><div class="ui-ax-list" data-list="layers"></div>
<div class="ui-ax-add"><input class="ui-input" name="lglyph" placeholder="dollar"><input class="ui-input" name="lfrom" placeholder="Switch at, like Weight=600"><button class="ui-btn" type="button" data-do="add-alt">Add alternate</button><button class="ui-btn" type="button" data-do="add-mid">Add intermediate</button></div></section>
<section><h3 class="ui-insp-head">Compatibility</h3><div class="ui-insp-buttons"><button class="ui-btn" type="button" data-do="check">Check</button><button class="ui-btn" type="button" data-do="fix">Fix order, starts and directions</button><button class="ui-btn" type="button" data-do="match" title="Also add the points one master lacks, where they lie on its outline, and handles where another master has a curve">Match masters</button></div>
<p class="ui-note" data-ax="summary" aria-live="polite"></p><div class="ui-ax-report"></div></section></div>`;

class AxesDialog extends Dialog {
  private data: Axes | null = null;
  private mapAxis: AxisInfo | null = null;
  private points: number[][] = [];

  constructor() {
    super('Axes and Masters', 'axes');
    this.body.append(el(BODY));
    chooseOnly(q<HTMLInputElement>(this.body, '[name="vpath"]'), 'A font file of the same family');
    this.body.addEventListener('click', (e) => void this.click(e));
    this.body.addEventListener('change', (e) => this.change(e));
    q(this.body, '.ui-ax-curve').addEventListener('pointerdown', (e) => this.drag(e as PointerEvent));
    q(this.body, '.ui-ax-curve').addEventListener('dblclick', (e) => this.addPoint(e as MouseEvent));
    projectStore.onChange(({ kind }) => { if (!this.scrim.hidden && (kind === 'all' || kind === 'meta')) void this.load(); });
  }

  show(): void { void this.load().then(() => this.open()); }

  private async run(name: string, params: Record<string, unknown>): Promise<unknown> {
    try { return await api.run(name, params); } catch (err) { noticeError(err); return null; }
  }

  private async load(): Promise<void> {
    const r = await this.run('font.axes', {}) as { result: Axes } | null;
    if (!r) return;
    this.data = r.result;
    const d = r.result;
    patchList(q(this.body, '[data-list="axes"]'), d.axes, {
      key: (a) => a.name,
      create: (a) => el(`<div class="ui-ax-row" data-axis="${escapeHtml(a.name)}"><code>${escapeHtml(a.tag)}</code><input class="ui-input" name="aname" aria-label="Name"><input class="ui-input ui-ax-num" name="aminv" aria-label="Minimum"><input class="ui-input ui-ax-num" name="adefv" aria-label="Default"><input class="ui-input ui-ax-num" name="amaxv" aria-label="Maximum">
<button class="ui-btn" type="button" data-do="map">Mapping</button><button class="ui-btn" type="button" data-do="remove-axis">Remove</button></div>`),
      update: (n, a) => { setVal(n, 'aname', a.name); setVal(n, 'aminv', String(a.minimum)); setVal(n, 'adefv', String(a.default)); setVal(n, 'amaxv', String(a.maximum)); },
    });
    const userLoc = (loc: Record<string, number>): string => locationText(Object.fromEntries(d.axes.map((a) => [a.name, userOf(a, loc[a.name] ?? a.default)])));
    patchList(q(this.body, '[data-list="masters"]'), d.masters, {
      key: (m) => m.name,
      create: (m) => el(`<div class="ui-ax-row" data-master="${escapeHtml(m.name)}"><input class="ui-input" name="mrename" aria-label="Name"><input class="ui-input" name="mmove" aria-label="Place"><button class="ui-btn" type="button" data-do="remove-master">Remove</button></div>`),
      update: (n, m) => { setVal(n, 'mrename', m.name); setVal(n, 'mmove', userLoc(m.location)); },
    });
    patchList(q(this.body, '[data-list="instances"]'), d.instances, {
      key: (i) => i.name,
      create: (i) => el(`<div class="ui-ax-row" data-instance="${escapeHtml(i.name)}"><span class="ui-ax-name"></span><span class="ui-insp-note"></span>
<label class="ui-check" title="Export as a static font"><input type="checkbox" name="istatic">Static</label><label class="ui-check" title="Keep as a named instance of the variable font"><input type="checkbox" name="ivariable">Variable</label><button class="ui-btn" type="button" data-do="remove-instance">Remove</button></div>`),
      update: (n, i) => { setText(q(n, '.ui-ax-name'), i.name); setText(q(n, '.ui-insp-note'), userLoc(i.location)); q<HTMLInputElement>(n, '[name="istatic"]').checked = i.static; q<HTMLInputElement>(n, '[name="ivariable"]').checked = i.variable; },
    });
    const startOf = (a: AxisInfo, at: number): number => Math.round(Math.max(a.minimum, userOf(a, at)));
    const layers = [...d.rules.map((r) => ({ key: `r:${r.name}`, text: `${r.subs.map((s) => `${s[0]} to ${s[1]}`).join(', ')} from ${r.conditions.map((c) => `${c.axis} ${startOf(d.axes.find((a) => a.name === c.axis)!, c.minimum)}`).join(', ')}`, glyph: r.subs[0]?.[0] ?? '', layer: '' })),
      ...d.sparse.flatMap((s) => s.glyphs.map((g) => ({ key: `s:${s.name}:${g}`, text: `${g} at ${userLoc(s.location)}`, glyph: g, layer: s.name })))];
    patchList(q(this.body, '[data-list="layers"]'), layers, {
      key: (l) => l.key,
      create: (l) => el(`<div class="ui-ax-row" data-glyph="${escapeHtml(l.glyph)}" data-layer="${escapeHtml(l.layer)}"><span class="ui-ax-name"></span><button class="ui-btn" type="button" data-do="${l.layer ? 'remove-mid' : 'remove-alt'}">Remove</button></div>`),
      update: (n, l) => setText(q(n, '.ui-ax-name'), l.text),
    });
    const src = q<HTMLSelectElement>(this.body, '[name="msource"]');
    const key = d.masters.map((m) => m.name).join('|');
    if (src.dataset.key !== key) {
      src.dataset.key = key;
      src.replaceChildren(...[...d.masters.map((m) => [m.name, `Copy ${m.name}`]), ['instance', 'Interpolate here']].map(([v, t]) => { const o = document.createElement('option'); o.value = v; o.textContent = t; return o; }));
    }
    const adjust = q<HTMLSelectElement>(this.body, '[name="jmaster"]');
    if (adjust.dataset.key !== key) {
      adjust.dataset.key = key;
      const was = adjust.value;
      adjust.replaceChildren(...d.masters.map((m) => { const o = document.createElement('option'); o.value = o.textContent = m.name; return o; }));
      adjust.value = d.masters.some((m) => m.name === was) ? was : d.masters[d.masters.length - 1].name;
    }
    setText(q(this.body, '[data-ax="stat"]'), d.stat.length ? `STAT: ${d.stat.map((s) => `${s.axis} ${s.values.map((v) => `${v.name} ${v.value}`).join(', ') || 'no named values'}`).join('; ')}` : '');
    if (this.mapAxis) this.paintMap(d.axes.find((a) => a.name === this.mapAxis!.name) ?? null);
  }

  private field(name: string): string { return q<HTMLInputElement>(this.body, `[name="${name}"]`).value.trim(); }

  private async click(e: Event): Promise<void> {
    const t = e.target as HTMLElement;
    const act = t.closest<HTMLElement>('[data-do]')?.dataset.do;
    if (!act) return;
    const row = t.closest<HTMLElement>('.ui-ax-row');
    if (act === 'add-axis') {
      const tag = this.field('atag') === 'custom' ? this.field('acustom').toUpperCase() : this.field('atag');
      await this.run('axis.add', { tag, minimum: Number(this.field('amin')), default: Number(this.field('adef')), maximum: Number(this.field('amax')) });
    }
    if (act === 'remove-axis' && row) await this.run('axis.remove', { name: row.dataset.axis });
    if (act === 'map' && row) this.paintMap(this.data?.axes.find((a) => a.name === row.dataset.axis) ?? null);
    if (act === 'map-save' && this.mapAxis) await this.run('axis.set_map', { name: this.mapAxis.name, map: this.points.map(([u, d]) => `${Math.round(u * 100) / 100}:${Math.round(d * 100) / 100}`).join(', ') });
    if (act === 'map-clear' && this.mapAxis) { await this.run('axis.set_map', { name: this.mapAxis.name, map: '' }); this.paintMap(null); }
    if (act === 'add-master') await this.run('master.add', { name: this.field('mname'), location: this.field('mloc'), source: this.field('msource') });
    if (act === 'add-variation') {
      const r = await this.run('master.add_variation', { name: this.field('vname'), shape: q<HTMLInputElement>(this.body, '[name="vshape"]').checked }) as { result: { master: string } } | null;
      if (r) { q<HTMLInputElement>(this.body, '[name="vname"]').value = ''; projectStore.setMaster(r.result.master); }
    }
    if (act === 'browse-master') {
      const got = await host.pickFont();
      if (typeof got === 'string' && got) setPath(q<HTMLInputElement>(this.body, '[name="vpath"]'), got);
      return;
    }
    if (act === 'import-master') {
      const path = pathOf(q<HTMLInputElement>(this.body, '[name="vpath"]'));
      if (!path) { setText(q(this.body, '[data-ax="summary"]'), onAndroid() ? 'Choose the font file first.' : 'Write the path of the font file first.'); q<HTMLInputElement>(this.body, '[name="vpath"]').focus(); return; }
      const r = await this.run('master.import_font', { path }) as { result: { master: string; glyphs: number; missing: string[]; incompatible: number } } | null;
      if (r) setText(q(this.body, '[data-ax="summary"]'), `Added ${r.result.master} with ${r.result.glyphs} glyphs${r.result.missing.length ? `; ${r.result.missing.length} are not in that file` : ''}. ${r.result.incompatible ? `${r.result.incompatible} do not interpolate yet: press Match masters.` : 'All of them interpolate.'}`);
    }
    if (act === 'adjust') {
      const num = (n: string): number => Number(this.field(n).replace(',', '.'));
      const r = await this.run('master.adjust', { name: this.field('jmaster'), width: num('jwidth'), stems: num('jstems'), bars: num('jbars') }) as { result: { glyphs: number; stem: number; from: { stem: number } } } | null;
      if (r) { setText(q(this.body, '[data-ax="adjusted"]'), `Changed ${r.result.glyphs} glyphs; the usual stem went from ${r.result.from.stem} to ${r.result.stem}.`); for (const n of ['jwidth', 'jstems', 'jbars']) q<HTMLInputElement>(this.body, `[name="${n}"]`).value = '100'; }
    }
    if (act === 'from-axes') await this.run('instance.from_axes', { stops: this.field('istops') });
    if (act === 'match') {
      const r = await this.run('interp.match', {}) as { result: { matched: unknown[]; left: Array<{ glyph: string; why: string }>; check: Report } } | null;
      if (r) { this.report(r.result.check); setText(q(this.body, '[data-ax="summary"]'), `Matched ${r.result.matched.length} glyphs. ${r.result.left.length ? `Not matched: ${r.result.left.slice(0, 6).map((x) => `${x.glyph} (${x.why})`).join(', ')}.` : 'Every glyph interpolates.'}`); }
    }
    if (act === 'extrapolate') await this.run('master.extrapolate', { name: this.field('mname'), location: this.field('mloc') });
    if (act === 'remove-master' && row) await this.run('master.remove', { name: row.dataset.master });
    if (act === 'add-instance') await this.run('instance.add', { name: this.field('iname'), location: this.field('iloc') });
    if (act === 'remove-instance' && row) await this.run('instance.remove', { name: row.dataset.instance });
    if (act === 'add-alt' || act === 'add-mid') {
      const at = this.field('lfrom');
      const [axis, value] = at.split('=');
      if (act === 'add-alt') await this.run('layer.add_alternate', { name: this.field('lglyph'), axis: (axis ?? '').trim(), minimum: Number(value) });
      else await this.run('layer.add_intermediate', { name: this.field('lglyph'), location: at });
    }
    if (act === 'remove-alt' && row) await this.run('layer.remove_alternate', { name: row.dataset.glyph });
    if (act === 'remove-mid' && row) await this.run('layer.remove_intermediate', { name: row.dataset.glyph, layer: row.dataset.layer });
    if (act === 'check') this.report((await this.run('interp.check', {}) as { result: Report } | null)?.result);
    if (act === 'fix') {
      const r = await this.run('interp.fix', {}) as { result: { fixed: string[]; check: Report } } | null;
      if (r) { this.report(r.result.check); setText(q(this.body, '[data-ax="summary"]'), `Fixed ${r.result.fixed.length}. ${q(this.body, '[data-ax="summary"]').textContent}`); }
    }
    await this.load();
  }

  private change(e: Event): void {
    const t = e.target as HTMLInputElement;
    const row = t.closest<HTMLElement>('.ui-ax-row');
    if (t.name === 'atag') { q(this.body, '[name="acustom"]').hidden = t.value !== 'custom'; return; }
    if (!row) return;
    if (row.dataset.axis && ['aname', 'aminv', 'adefv', 'amaxv'].includes(t.name)) {
      const v = t.value.trim();
      const params: Record<string, unknown> = { name: row.dataset.axis };
      if (t.name === 'aname') params.new_name = v; else params[{ aminv: 'minimum', adefv: 'default', amaxv: 'maximum' }[t.name]!] = Number(v);
      void this.run('axis.set', params).then(() => this.load());
    }
    if (row.dataset.instance && (t.name === 'istatic' || t.name === 'ivariable')) void this.run('instance.set', { name: row.dataset.instance, [t.name === 'istatic' ? 'static' : 'variable']: t.checked }).then(() => this.load());
    if (row.dataset.master && t.name === 'mrename') void this.run('master.set', { name: row.dataset.master, new_name: t.value.trim() }).then(() => this.load());
    if (row.dataset.master && t.name === 'mmove') void this.run('master.set', { name: row.dataset.master, location: t.value.trim() }).then(() => this.load());
  }

  private report(r: Report | undefined): void {
    if (!r) return;
    setText(q(this.body, '[data-ax="summary"]'), r.incompatible ? `${r.incompatible} of ${r.glyphs} glyphs need work${r.warnings ? `; ${r.warnings} kinks` : ''}.` : `All ${r.glyphs} glyphs are compatible${r.warnings ? `; ${r.warnings} kinks to look at` : ''}.`);
    patchList(q(this.body, '.ui-ax-report'), r.report.slice(0, 300), {
      key: (g) => g.glyph,
      create: (g) => el(`<div class="ui-ax-issue"><code>${escapeHtml(g.glyph)}</code><span></span></div>`),
      update: (n, g) => setText(q(n, 'span'), [...g.issues.map((i) => `${i.master}: ${i.text}${i.fix ? ' (fixable)' : ''}`), ...g.kinks.map((k) => `kink at contour ${k.contour + 1}, point ${k.point + 1} (${k.degrees} degrees)`)].join('; ')),
    });
  }

  private paintMap(axis: AxisInfo | null): void {
    this.mapAxis = axis;
    const box = q(this.body, '.ui-ax-map');
    box.hidden = !axis;
    if (!axis) return;
    this.points = axis.map?.length ? axis.map.map((p) => [...p]) : [[axis.minimum, axis.minimum], [axis.default, axis.default], [axis.maximum, axis.maximum]];
    this.drawMap();
  }

  private scale(): { sx: (u: number) => number; sy: (d: number) => number; ux: (x: number) => number; dy: (y: number) => number } {
    const a = this.mapAxis!;
    const ds = this.points.map((p) => p[1]);
    const lo = Math.min(...ds, a.minimum), hi = Math.max(...ds, a.maximum);
    const pad = 14, span = BOX - pad * 2;
    return {
      sx: (u) => pad + ((u - a.minimum) / ((a.maximum - a.minimum) || 1)) * span,
      sy: (d) => BOX - pad - ((d - lo) / ((hi - lo) || 1)) * span,
      ux: (x) => a.minimum + ((x - pad) / span) * (a.maximum - a.minimum),
      dy: (y) => lo + ((BOX - pad - y) / span) * (hi - lo),
    };
  }

  private drawMap(): void {
    const s = this.scale();
    const a = this.mapAxis!;
    q(this.body, '.ui-ax-diag').setAttribute('d', `M${s.sx(a.minimum)} ${s.sy(a.minimum)}L${s.sx(a.maximum)} ${s.sy(a.maximum)}`);
    q(this.body, '.ui-ax-line').setAttribute('d', this.points.map((p, i) => `${i ? 'L' : 'M'}${s.sx(p[0]).toFixed(1)} ${s.sy(p[1]).toFixed(1)}`).join(''));
    const g = q(this.body, '.ui-ax-pts');
    while (g.children.length < this.points.length) { const c = document.createElementNS(NS, 'circle'); c.setAttribute('r', '5'); g.appendChild(c); }
    while (g.children.length > this.points.length) g.lastElementChild!.remove();
    this.points.forEach((p, i) => { const c = g.children[i]; c.setAttribute('cx', s.sx(p[0]).toFixed(1)); c.setAttribute('cy', s.sy(p[1]).toFixed(1)); c.setAttribute('data-i', String(i)); });
  }

  private drag(e: PointerEvent): void {
    const c = (e.target as Element).closest('circle');
    if (!c) return;
    const i = Number(c.getAttribute('data-i'));
    const svgEl = q<SVGSVGElement>(this.body, '.ui-ax-curve');
    svgEl.setPointerCapture(e.pointerId);
    const s0 = this.scale();
    const move = (ev: PointerEvent): void => {
      const r = svgEl.getBoundingClientRect();
      const d = s0.dy(ev.clientY - r.top);
      const lo = i > 0 ? this.points[i - 1][1] : -Infinity, hi = i < this.points.length - 1 ? this.points[i + 1][1] : Infinity;
      this.points[i][1] = Math.min(hi, Math.max(lo, d));
      this.drawMap();
    };
    svgEl.addEventListener('pointermove', move);
    svgEl.addEventListener('pointerup', () => svgEl.removeEventListener('pointermove', move), { once: true });
  }

  private addPoint(e: MouseEvent): void {
    if (!this.mapAxis) return;
    const r = q<SVGSVGElement>(this.body, '.ui-ax-curve').getBoundingClientRect();
    const s = this.scale();
    const u = s.ux(e.clientX - r.left);
    if (u <= this.mapAxis.minimum || u >= this.mapAxis.maximum || this.points.some((p) => Math.abs(p[0] - u) < 1)) return;
    const after = this.points.findIndex((p) => p[0] > u);
    const [u0, d0] = this.points[after - 1], [u1, d1] = this.points[after];
    this.points.splice(after, 0, [Math.round(u), d0 + ((d1 - d0) * (u - u0)) / (u1 - u0)]);
    this.drawMap();
  }
}

function setVal(node: HTMLElement, name: string, v: string): void {
  const i = q<HTMLInputElement>(node, `[name="${name}"]`);
  if (document.activeElement !== i && i.value !== v) i.value = v;
}

let dialog: AxesDialog | null = null;
commands.add({
  id: 'font.axes_dialog', title: 'Axes and Masters...', summary: 'Axes with mappings, masters and where they sit, named instances, alternate and intermediate layers, STAT names and the compatibility check with fixes.', icon: 'sliders', group: 'Font', keys: 'Mod+Alt+A',
  enabled: () => projectStore.doc.open, run: () => { dialog ??= new AxesDialog(); dialog.show(); },
});
