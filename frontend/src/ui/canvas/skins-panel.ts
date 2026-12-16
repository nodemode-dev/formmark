import { api } from '../../io/api';
import { commands } from '../commands';
import { el, escapeHtml, patchList, q, setText } from '../dom';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';
import type { Editor } from './editor';
import { isClosed, unkey } from './geometry';

interface Skin { name: string; width: number; angle: number; contrast: number; cap: string; join: string; profile: number[][]; masters: Record<string, { width?: number; angle?: number; contrast?: number }>; glyphs: string[] }

const PRESETS: Array<[string, string]> = [['even', 'Even'], ['0:0.35, 0.5:1, 1:0.35', 'Taper both ends'], ['0:1, 1:0.25', 'Taper the end'], ['0:0.25, 1:1', 'Taper the start'], ['0:0.7, 0.5:1.25, 1:0.7', 'Swell']];
const NUM = (label: string, name: string, title: string): string => `<label class="ui-insp-field" title="${title}"><span>${label}</span><input class="ui-input" data-sk="${name}" inputmode="decimal" autocomplete="off"></label>`;

const SECTION = `<section class="ui-insp-section" data-part="skins"><h3 class="ui-insp-head">Skins</h3>
<div class="ui-insp-grid"><label class="ui-insp-field"><span>Skin</span><select class="ui-input" data-sk="pick" aria-label="Skin"></select></label>
<label class="ui-insp-field"><span>New skin</span><span class="ui-varc-inline"><input class="ui-input" data-sk="newname" placeholder="Pen" maxlength="40" spellcheck="false" autocomplete="off" aria-label="New skin name"><button class="ui-btn" type="button" data-sk="add">Add</button></span></label></div>
<div class="ui-insp-grid">${NUM('Width', 'width', 'Nib width in units')}${NUM('Angle', 'angle', 'Nib angle in degrees')}${NUM('Contrast', 'contrast', '0 is an even round brush; up to 0.95 for a flat broad nib')}
<label class="ui-insp-field"><span>Caps</span><select class="ui-input" data-sk="cap"><option value="round">Round</option><option value="butt">Butt</option><option value="square">Square</option></select></label>
<label class="ui-insp-field"><span>Joins</span><select class="ui-input" data-sk="join"><option value="round">Round</option><option value="miter">Miter</option><option value="bevel">Bevel</option></select></label>
<label class="ui-insp-field"><span>Width profile</span><select class="ui-input" data-sk="preset">${PRESETS.map(([v, t]) => `<option value="${v}">${t}</option>`).join('')}<option value="custom">Custom</option></select></label></div>
<label class="ui-insp-field"><span>Profile as place:factor pairs along the path</span><input class="ui-input" data-sk="profile" spellcheck="false" autocomplete="off"></label>
<p class="ui-insp-note" data-sk="scope"></p>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-sk="shared">Use the shared values here</button></div>
<p class="ui-insp-note" data-sk="usage" aria-live="polite"></p>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-sk="apply">Apply to paths</button><button class="ui-btn" type="button" data-sk="clear">Remove from paths</button><button class="ui-btn" type="button" data-sk="expand">Expand Skin</button></div></section>`;

const profileText = (p: number[][]): string => (p.every(([, f]) => f === 1) ? 'even' : p.map(([t, f]) => `${t}:${f}`).join(', '));

export function mountSkinsPanel(ed: Editor): void {
  const insp = q(ed.section, '.ui-insp');
  const section = el(SECTION);
  q(insp, '[data-part="glyph-axes"]').before(section);
  const f = <T extends HTMLElement = HTMLInputElement>(n: string): T => q<T>(section, `[data-sk="${n}"]`);
  const pick = f<HTMLSelectElement>('pick');
  let skins: Skin[] = [];
  let chosen = '';
  let asked = 0;

  const setValue = (i: HTMLInputElement | HTMLSelectElement, v: string): void => { if (document.activeElement !== i && i.value !== v) i.value = v; };
  const firstMaster = (): string => projectStore.doc.masters?.[0]?.name ?? '';
  const own = (): string => { const m = ed.glyph?.master ?? ''; return m && m !== firstMaster() ? m : ''; };
  const current = (): Skin | undefined => skins.find((s) => s.name === chosen);

  const paint = (): void => {
    patchList(pick, skins, { key: (s) => s.name, create: (s) => el(`<option value="${escapeHtml(s.name)}">${escapeHtml(s.name)}</option>`), update: () => undefined });
    const g = ed.glyph;
    const mine = g?.skins ?? [];
    if (!skins.some((s) => s.name === chosen)) chosen = mine[0]?.skin ?? skins[0]?.name ?? '';
    if (pick.value !== chosen) pick.value = chosen;
    const s = current();
    for (const n of ['width', 'angle', 'contrast', 'cap', 'join', 'preset', 'profile', 'apply', 'shared']) (f<HTMLInputElement>(n)).disabled = !s;
    const m = own();
    if (s) {
      const vals = { width: s.width, angle: s.angle, contrast: s.contrast, ...(m ? s.masters[m] ?? {} : {}) };
      setValue(f('width'), String(vals.width));
      setValue(f('angle'), String(vals.angle));
      setValue(f('contrast'), String(vals.contrast));
      setValue(f<HTMLSelectElement>('cap'), s.cap);
      setValue(f<HTMLSelectElement>('join'), s.join);
      const text = profileText(s.profile);
      setValue(f('profile'), text);
      setValue(f<HTMLSelectElement>('preset'), PRESETS.some(([v]) => v === text) ? text : 'custom');
      setText(f<HTMLElement>('scope'), m ? (s.masters[m] ? `Width, angle and contrast here are ${m}'s own.` : `Width, angle and contrast typed here become ${m}'s own; the other masters keep theirs.`) : 'Width, angle and contrast here are shared by every master that has none of its own.');
      f<HTMLButtonElement>('shared').disabled = !m || !s.masters[m];
    } else setText(f<HTMLElement>('scope'), 'Add a skin, then draw open skeleton paths with the pen and apply it.');
    const used = [...new Set(mine.map((x) => x.skin))];
    setText(f<HTMLElement>('usage'), mine.length ? `${mine.length} skinned path${mine.length === 1 ? '' : 's'} in ${g?.name}: ${used.join(', ')}.` : 'No skinned paths in this glyph.');
    f<HTMLButtonElement>('clear').disabled = f<HTMLButtonElement>('expand').disabled = !mine.length;
  };

  const refresh = async (): Promise<void> => {
    const mine = ++asked;
    try {
      const r = await api.run('skin.list', {}) as { result: { skins: Skin[] } };
      if (mine !== asked) return;
      skins = r.result.skins;
    } catch { skins = []; }
    paint();
  };

  const run = async (cmd: string, params: Record<string, unknown>, done?: string): Promise<void> => {
    try {
      await api.run(cmd, params);
      if (done) notice(done, 'ok');
    } catch (err) { noticeError(err); }
    await refresh();
    if (ed.glyph) await ed.load(ed.glyph.name);
  };

  const pickedContours = (): string => {
    const which = new Set([...ed.sel].map((k) => unkey(k).c));
    return [...which].sort((a, b) => a - b).join(',');
  };

  const setSkin = (params: Record<string, unknown>): void => {
    const s = current();
    if (!s) return;
    const m = own();
    void run('skin.set', { skin: s.name, ...params, ...(m && ('width' in params || 'angle' in params || 'contrast' in params) ? { master: m } : {}) });
  };

  pick.addEventListener('change', () => { chosen = pick.value; paint(); });
  for (const n of ['width', 'angle', 'contrast']) {
    const i = f(n);
    i.addEventListener('change', () => { const v = Number(i.value.replace(',', '.')); if (Number.isFinite(v)) setSkin({ [n]: v }); else paint(); });
  }
  f<HTMLSelectElement>('cap').addEventListener('change', () => setSkin({ cap: f<HTMLSelectElement>('cap').value }));
  f<HTMLSelectElement>('join').addEventListener('change', () => setSkin({ join: f<HTMLSelectElement>('join').value }));
  f<HTMLSelectElement>('preset').addEventListener('change', () => { const v = f<HTMLSelectElement>('preset').value; if (v !== 'custom') setSkin({ profile: v }); else f('profile').focus(); });
  f('profile').addEventListener('change', () => { const v = f('profile').value.trim(); if (v) setSkin({ profile: v }); });
  section.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.target as HTMLElement).tagName === 'INPUT') (e.target as HTMLInputElement).blur(); e.stopPropagation(); });
  section.addEventListener('click', (e) => {
    const t = (e.target as HTMLElement).closest<HTMLElement>('[data-sk]');
    const g = ed.glyph;
    if (!t || !g) return;
    switch (t.dataset.sk) {
      case 'add': {
        const name = f('newname').value.trim();
        if (!name) { f('newname').focus(); return; }
        chosen = name;
        void run('skin.add', { name }).then(() => { f('newname').value = ''; });
        break;
      }
      case 'shared': { const s = current(); if (s && own()) void run('skin.set', { skin: s.name, master: own(), clear_master: true }); break; }
      case 'apply': {
        const s = current();
        if (!s) return;
        const which = pickedContours();
        if (!which && !ed.contours.some((c) => c.length && !isClosed(c))) { notice('Draw an open skeleton path with the pen first, or select points of the paths to skin.', 'info'); return; }
        void run('skin.apply', { name: g.name, skin: s.name, contours: which }, `${s.name} applied.`);
        break;
      }
      case 'clear': void run('skin.clear', { name: g.name, contours: pickedContours() }); break;
      case 'expand': void run('skin.expand', { name: g.name, contours: pickedContours() }, 'Skin expanded into outlines.'); break;
    }
  });

  let shown = '';
  ed.onRender((what) => {
    if (!what.has('glyph')) return;
    const key = `${ed.glyph?.name}|${ed.glyph?.master}`;
    if (key !== shown) { shown = key; void refresh(); } else paint();
  });
  projectStore.onChange(({ kind }) => { if (ed.isOpen && (kind === 'all' || kind === 'meta')) void refresh(); });

  commands.add({
    id: 'skin.expand_here', title: 'Expand Skin', summary: 'Turn the skinned skeleton paths of this glyph (the selected ones, or all) into plain filled outlines in every master.', icon: 'glyph', group: 'Glyph',
    enabled: () => ed.isOpen && !!ed.glyph?.skins.length,
    run: () => { const g = ed.glyph; if (g) void run('skin.expand', { name: g.name, contours: pickedContours() }, 'Skin expanded into outlines.'); },
  });
}
