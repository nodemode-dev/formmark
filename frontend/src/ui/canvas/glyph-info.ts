import { api } from '../../io/api';
import { el, q, setHidden, setText } from '../dom';
import { noticeError } from '../notice';
import type { Editor } from './editor';

const MARKS: Array<[string, string]> = [['', 'None'], ['#ef4444', 'Red'], ['#f97316', 'Orange'], ['#e8b546', 'Yellow'], ['#22c55e', 'Green'], ['#06b6d4', 'Cyan'], ['#3b82f6', 'Blue'], ['#a855f7', 'Purple'], ['#9ca3af', 'Grey']];

const SECTION = `<section class="ui-insp-section" data-part="ginfo"><h3 class="ui-insp-head">Glyph info</h3>
<div class="ui-insp-note" data-gi="kind"></div>
<div class="ui-insp-grid"><label class="ui-insp-field"><span>Mark</span><select class="ui-input" name="gmark">${MARKS.map(([v, l]) => `<option value="${v}">${l}</option>`).join('')}</select></label>
<label class="ui-check"><input type="checkbox" name="gexport">Export</label></div>
<label class="ui-insp-field"><span>Note</span><input class="ui-input" name="gnote" maxlength="2000" autocomplete="off"></label>
<h3 class="ui-insp-head">Metrics keys</h3>
<div class="ui-insp-grid"><label class="ui-insp-field"><span>Left</span><input class="ui-input" name="kleft" placeholder="=n" autocomplete="off" spellcheck="false"></label>
<label class="ui-insp-field"><span>Right</span><input class="ui-input" name="kright" placeholder="=|n" autocomplete="off" spellcheck="false"></label>
<label class="ui-insp-field"><span>Width</span><input class="ui-input" name="kwidth" placeholder="=zero" autocomplete="off" spellcheck="false"></label></div></section>`;

interface Info { category: string; subCategory: string; script: string; mark: string; export: boolean; note: string; keys: Record<string, string> }

export function mountGlyphInfo(ed: Editor): void {
  const insp = q(ed.section, '.ui-insp');
  const section = el(SECTION);
  q(insp, '[data-part="parts"]').after(section);
  const input = (n: string): HTMLInputElement => q<HTMLInputElement>(section, `[name="${n}"]`);
  const sel = q<HTMLSelectElement>(section, '[name="gmark"]');
  let shownFor = '';
  let seq = 0;

  const setValue = (i: HTMLInputElement, v: string): void => { if (document.activeElement !== i && i.value !== v) i.value = v; };

  const load = async (): Promise<void> => {
    const g = ed.glyph;
    if (!g || ed.doc.kind !== 'font') { setHidden(section, true); return; }
    setHidden(section, false);
    const mine = ++seq;
    let info: Info;
    try {
      const [row, full] = await Promise.all([
        api.run('font.glyphs', { search: g.name }) as Promise<{ result: { glyphs: Array<{ name: string; category: string; subCategory: string; script: string; mark: string; export: boolean }> } }>,
        api.run('glyph.get', { name: g.name, master: g.master }) as Promise<{ result: { note?: string; metricsKeys?: Record<string, string> } }>,
      ]);
      const r = row.result.glyphs.find((x) => x.name === g.name);
      info = { category: r?.category ?? '', subCategory: r?.subCategory ?? '', script: r?.script ?? '', mark: r?.mark ?? '', export: r?.export ?? true, note: full.result.note ?? '', keys: full.result.metricsKeys ?? {} };
    } catch { return; }
    if (mine !== seq || ed.glyph?.name !== g.name) return;
    setText(q(section, '[data-gi="kind"]'), [info.category, info.subCategory, info.script].filter(Boolean).join(' · ') || 'No category known');
    if (document.activeElement !== sel) sel.value = MARKS.some(([v]) => v === info.mark) ? info.mark : '';
    input('gexport').checked = info.export;
    setValue(input('gnote'), info.note);
    setValue(input('kleft'), info.keys.left ?? '');
    setValue(input('kright'), info.keys.right ?? '');
    setValue(input('kwidth'), info.keys.width ?? '');
    shownFor = g.name;
  };

  ed.onRender((what) => { if (what.has('glyph') && (ed.glyph?.name !== shownFor || what.has('metrics'))) void load(); });

  section.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target instanceof HTMLInputElement) { e.preventDefault(); e.target.blur(); } e.stopPropagation(); });
  section.addEventListener('change', (e) => {
    const t = e.target as HTMLInputElement;
    const g = ed.glyph;
    if (!g) return;
    const done = (): void => { shownFor = ''; void ed.load(g.name); };
    if (t.name === 'gmark') void api.run('glyph.set_info', { name: g.name, mark: sel.value }).then(done, noticeError);
    else if (t.name === 'gexport') void api.run('glyph.set_info', { name: g.name, export: t.checked }).then(done, noticeError);
    else if (t.name === 'gnote') void api.run('glyph.set_info', { name: g.name, note: t.value }).then(done, noticeError);
    else if (t.name.startsWith('k')) {
      const side = { kleft: 'left', kright: 'right', kwidth: 'width' }[t.name];
      if (side) void api.run('glyph.set_metrics_keys', { name: g.name, [side]: t.value.trim() }).then(done, (err) => { noticeError(err); shownFor = ''; void load(); });
    }
  });
}
