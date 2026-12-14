import { api } from '../../io/api';
import { el, q, setHidden, setText } from '../dom';
import { icon } from '../icons';
import { notice, noticeError } from '../notice';
import type { Anchor, Editor } from './editor';
import { allPoints, boundsOf, round } from './geometry';

const SECTION = `<section class="ui-insp-section" data-part="parts"><h3 class="ui-insp-head">Components and anchors</h3>
<div class="ui-insp-note" data-read="parts-empty">No components.</div><div class="ui-parts-list" data-list="components"></div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-part-do="build">Build composite</button><button class="ui-btn" type="button" data-part-do="align">Align components</button></div>
<div class="ui-parts-list" data-list="anchors"></div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-part-do="add">${icon('anchor')}<span>Add anchor</span></button></div></section>`;

interface AnchorRow { box: HTMLElement; name: HTMLInputElement; x: HTMLInputElement; y: HTMLInputElement }
interface CompRow { box: HTMLElement; open: HTMLButtonElement; at: HTMLElement }

const DEFAULT_NAMES = ['top', 'bottom', '_top', '_bottom', 'ogonek', 'center'];

export function mountAnchorsPanel(ed: Editor): void {
  const insp = q(ed.section, '.ui-insp');
  const section = el(SECTION);
  q(insp, '[data-part="glyph"]').after(section);
  const anchorList = q(section, '[data-list="anchors"]');
  const compList = q(section, '[data-list="components"]');
  const empty = q(section, '[data-read="parts-empty"]');
  const alignBtn = q<HTMLButtonElement>(section, '[data-part-do="align"]');
  const anchorRows: AnchorRow[] = [];
  const compRows: CompRow[] = [];

  const setValue = (i: HTMLInputElement, v: string): void => { if (document.activeElement !== i && i.value !== v) i.value = v; };

  const anchorRow = (): AnchorRow => {
    const box = el(`<div class="ui-parts-row"><input class="ui-input" name="aname" maxlength="63" aria-label="Anchor name" spellcheck="false" autocomplete="off"><input class="ui-input" name="ax" inputmode="decimal" aria-label="X"><input class="ui-input" name="ay" inputmode="decimal" aria-label="Y"><button class="ui-icon-btn" type="button" data-drop title="Remove anchor" aria-label="Remove anchor">${icon('close')}</button></div>`);
    const row = { box, name: q<HTMLInputElement>(box, '[name="aname"]'), x: q<HTMLInputElement>(box, '[name="ax"]'), y: q<HTMLInputElement>(box, '[name="ay"]') };
    anchorList.append(box);
    return row;
  };
  const compRow = (): CompRow => {
    const box = el('<div class="ui-parts-row is-component"><button class="ui-btn" type="button" data-open></button><span class="ui-insp-note" data-at></span></div>');
    const row = { box, open: q<HTMLButtonElement>(box, '[data-open]'), at: q(box, '[data-at]') };
    compList.append(box);
    return row;
  };

  const paint = (): void => {
    const g = ed.glyph;
    if (!g) return;
    while (anchorRows.length < g.anchors.length) anchorRows.push(anchorRow());
    anchorRows.forEach((r, i) => {
      const a = g.anchors[i];
      setHidden(r.box, !a);
      if (!a) return;
      setValue(r.name, a.name);
      setValue(r.x, String(a.x));
      setValue(r.y, String(a.y));
    });
    while (compRows.length < g.components.length) compRows.push(compRow());
    compRows.forEach((r, i) => {
      const c = g.components[i];
      setHidden(r.box, !c);
      if (!c) return;
      setText(r.open, c.base);
      r.open.dataset.base = c.base;
      setText(r.at, `at ${round(c.transform[4])}, ${round(c.transform[5])}`);
    });
    setHidden(empty, g.components.length > 0);
    alignBtn.disabled = g.components.length < 2;
  };
  ed.onRender((what) => { if (what.has('glyph')) paint(); });

  const save = async (list: Anchor[]): Promise<void> => {
    const g = ed.glyph;
    if (!g) return;
    try {
      await api.run('glyph.set_anchors', { name: g.name, anchors: JSON.stringify(list), master: g.master });
      await ed.load(g.name);
    } catch (err) {
      noticeError(err);
      paint();
    }
  };
  const fromRows = (): Anchor[] => {
    const g = ed.glyph!;
    return g.anchors.map((a, i) => {
      const r = anchorRows[i];
      const x = Number(r.x.value.replace(',', '.')), y = Number(r.y.value.replace(',', '.'));
      return { name: r.name.value.trim() || a.name, x: Number.isFinite(x) ? x : a.x, y: Number.isFinite(y) ? y : a.y };
    });
  };
  anchorList.addEventListener('change', () => { if (ed.glyph) void save(fromRows()); });
  anchorList.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); (e.target as HTMLElement).blur(); } e.stopPropagation(); });
  anchorList.addEventListener('click', (e) => {
    const drop = (e.target as HTMLElement).closest('[data-drop]');
    if (!drop || !ed.glyph) return;
    const at = anchorRows.findIndex((r) => r.box.contains(drop));
    void save(ed.glyph.anchors.filter((_, i) => i !== at));
  });
  compList.addEventListener('click', (e) => {
    const b = (e.target as HTMLElement).closest<HTMLElement>('[data-open]');
    if (b?.dataset.base) void ed.open(b.dataset.base);
  });
  section.addEventListener('click', (e) => {
    const t = (e.target as HTMLElement).closest<HTMLElement>('[data-part-do]');
    const g = ed.glyph;
    if (!t || !g) return;
    if (t.dataset.partDo === 'add') {
      const have = new Set(g.anchors.map((a) => a.name));
      const mark = /comb/.test(g.name);
      const pick = (mark ? ['_top', '_bottom', 'top'] : DEFAULT_NAMES).find((n) => !have.has(n)) ?? `anchor${g.anchors.length + 1}`;
      const b = boundsOf(allPoints(ed.contours));
      const x = b ? round((b.x0 + b.x1) / 2) : round(g.width / 2);
      const high = pick.endsWith('top') !== pick.startsWith('_');
      const y = b ? round(high ? b.y1 : b.y0) : high ? ed.ascender : 0;
      void save([...g.anchors, { name: pick, x, y }]);
      return;
    }
    const name = t.dataset.partDo === 'build' ? 'glyph.build' : 'glyph.align_components';
    void api.run(name, { name: g.name }).then(() => { notice(t.dataset.partDo === 'build' ? `Built ${g.name} from its parts.` : 'Components aligned.', 'ok'); return ed.load(g.name); }, noticeError);
  });
}
