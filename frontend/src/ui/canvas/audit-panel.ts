import { api } from '../../io/api';
import { commands } from '../commands';
import { el, patchList, q, setAttr, setClass, setDisabled, setText, setTitle, store, stored } from '../dom';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';
import { attrs, type Editor, Pool, svg } from './editor';
import { key } from './geometry';

const KEY = 'formmark.outlineCheck';
const WAIT_MS = 180;
const RING = 9;
const EDGE = 24;

interface Issue { check: string; contour: number; point: number; x: number; y: number; text: string; fix: boolean }
interface Found { name: string; master: string; count: number; issues: Issue[]; titles: Record<string, string> }

const SECTION = `<section class="ui-insp-section" data-part="audit"><h3 class="ui-insp-head">Outline check</h3>
<label class="ui-check" title="Look over the outline after every change and ring what may be wrong with it"><input type="checkbox" name="acheck">Check as I draw</label>
<p class="ui-insp-note" data-read="audit" aria-live="polite"></p>
<div class="ui-audit-list" role="list" aria-label="Problems found"></div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-au="all" disabled title="Repair everything that can be repaired, as one undo step">Fix all</button><button class="ui-btn" type="button" data-au="font" title="Check every glyph of the font">Whole font...</button></div></section>`;

const idOf = (x: Issue): string => `${x.check}:${x.contour}:${x.point}:${x.text}`;

export function mountAuditPanel(ed: Editor): void {
  const section = el(SECTION);
  q(ed.section, '.ui-insp [data-part="selection"]').after(section);
  const box = q<HTMLInputElement>(section, '[name="acheck"]');
  const list = q(section, '.ui-audit-list');
  const note = q(section, '[data-read="audit"]');
  const all = q<HTMLButtonElement>(section, '[data-au="all"]');
  const layer = svg('g', { class: 'ui-audit-marks', 'data-layer': 'audit' });
  const rings = new Pool(layer, 'path', 'ui-audit-ring');
  ed.canvas.insertBefore(layer, ed.canvas.querySelector('[data-layer="overlay"]'));
  let on = stored(KEY) !== 'off';
  let found: Found | null = null;
  let hot = '';
  let timer = 0;
  let token = 0;
  box.checked = on;

  const paintMarks = (): void => {
    rings.begin();
    if (on && found && ed.mode !== 'preview' && !ed.draft) for (const x of found.issues) {
      const s = ed.camera.toScreen(x.x, x.y), r = idOf(x) === hot ? RING + 4 : RING;
      attrs(rings.take(), { d: `M${s.x - r} ${s.y}a${r} ${r} 0 1 0 ${r * 2} 0a${r} ${r} 0 1 0 ${-r * 2} 0Z`, class: `ui-audit-ring${idOf(x) === hot ? ' is-hot' : ''}${x.check === 'fraction' ? ' is-quiet' : ''}` });
    }
    rings.end();
  };
  const paint = (): void => {
    const issues = on ? found?.issues ?? [] : [];
    setText(note, !on ? 'Off' : !found ? '' : issues.length ? `${issues.length} thing${issues.length === 1 ? '' : 's'} to look at` : 'Nothing to report');
    setDisabled(all, !issues.some((x) => x.fix && x.check !== 'fraction'));
    patchList(list, issues.slice(0, 200), {
      key: idOf,
      create: () => el('<div class="ui-audit-row" role="listitem"><button class="ui-audit-go" type="button"><b></b><span></span></button><button class="ui-btn" type="button" data-fix>Fix</button></div>'),
      update: (n, x) => {
        setAttr(n, 'data-id', idOf(x));
        setText(q(n, 'b'), found?.titles[x.check] ?? x.check);
        setText(q(n, 'span'), x.text);
        setTitle(q(n, '.ui-audit-go'), 'Show it on the canvas');
        setDisabled(q<HTMLButtonElement>(n, '[data-fix]'), !x.fix);
        setClass(n, 'is-hot', idOf(x) === hot);
      },
    });
    paintMarks();
  };

  const look = (): void => {
    window.clearTimeout(timer);
    timer = window.setTimeout(async () => {
      const g = ed.glyph;
      if (!g || !on || !ed.isOpen || g.layer) { found = null; paint(); return; }
      const mine = ++token;
      try {
        const r = (await api.run('audit.glyph', { name: g.name, master: g.master })) as { result: Found };
        if (mine !== token || ed.glyph?.name !== g.name) return;
        found = r.result;
        paint();
      } catch { found = null; paint(); }
    }, WAIT_MS);
  };

  const pick = (n: HTMLElement): Issue | undefined => found?.issues.find((x) => idOf(x) === n.dataset.id);
  const show = (x: Issue): void => {
    hot = idOf(x);
    if (ed.contours[x.contour]?.[x.point]) ed.sel = new Set([key({ c: x.contour, i: x.point })]);
    const s = ed.camera.toScreen(x.x, x.y);
    if (s.x < EDGE || s.y < EDGE || s.x > ed.camera.width - EDGE || s.y > ed.camera.height - EDGE) { ed.camera.pan(ed.camera.width / 2 - s.x, ed.camera.height / 2 - s.y); ed.invalidate('view'); }
    ed.invalidate('overlay');
    paint();
  };
  const repair = async (params: Record<string, unknown>): Promise<void> => {
    const g = ed.glyph;
    if (!g) return;
    try {
      const r = (await api.run('audit.fix', { names: g.name, master: g.master, ...params })) as { result: { repaired: number; glyphs: Array<{ masters: string[] }> } };
      if (!r.result.repaired) notice('That one needs a decision by hand.', 'info');
      ed.sel.clear();
      void ed.load(g.name);
      look();
    } catch (err) { noticeError(err); }
  };

  section.addEventListener('click', (e) => {
    const t = e.target as HTMLElement;
    if (e.detail && t === box) ed.canvas.focus({ preventScroll: true });
    const row = t.closest<HTMLElement>('.ui-audit-row');
    const x = row ? pick(row) : undefined;
    if (x && t.closest('[data-fix]')) void repair({ point: `${x.contour}:${x.point}`, checks: x.check });
    else if (x) show(x);
    else if (t.closest('[data-au="all"]')) void repair({});
    else if (t.closest('[data-au="font"]')) commands.run('font.outline_audit');
  });
  list.addEventListener('pointerover', (e) => { const row = (e.target as HTMLElement).closest<HTMLElement>('.ui-audit-row'); const id = row?.dataset.id ?? ''; if (id !== hot) { hot = id; paintMarks(); } });
  list.addEventListener('pointerleave', () => { if (hot) { hot = ''; paintMarks(); } });
  const flip = (to: boolean): void => { on = to; box.checked = on; store(KEY, on ? 'on' : 'off'); if (on) look(); else { found = null; paint(); } };
  box.addEventListener('change', () => flip(box.checked));

  let shown = '';
  ed.onRender((what) => {
    if (what.has('glyph') && !ed.draft) {
      const now = `${ed.glyph?.name}@${ed.glyph?.master}`;
      if (now !== shown) { shown = now; found = null; hot = ''; paint(); }
      look();
    }
    if (what.has('view') || what.has('overlay') || what.has('glyph')) paintMarks();
  });
  projectStore.onChange(({ kind }) => { if (ed.isOpen && (kind === 'all' || kind === 'meta')) look(); });
  commands.add({
    id: 'canvas.outline_check', title: 'Check Outline as I Draw', icon: 'check', group: 'View', enabled: () => ed.isOpen, checked: () => on,
    summary: 'Ring what may be wrong with the outline after every change: missing extremes, uneven or crossed handles, almost straight lines, needless points and more, each with its repair in the inspector.',
    run: () => flip(!on),
  });
  paint();
}
