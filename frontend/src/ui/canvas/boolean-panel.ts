import { api } from '../../io/api';
import { commands } from '../commands';
import { el, q, setClass, setDisabled, setHidden, setText, setTitle } from '../dom';
import { icon } from '../icons';
import { notice, noticeError } from '../notice';
import type { BoolOp, Editor } from './editor';
import { selectedContours } from './tools';

const OPS: Array<[string, string, string]> = [
  ['union', 'Union', 'pathUnion'], ['subtract', 'Subtract', 'pathSubtract'], ['intersect', 'Intersect', 'pathIntersect'], ['exclude', 'Exclude', 'pathExclude'],
];

const SECTION = `<section class="ui-insp-section" data-part="booleans"><h3 class="ui-insp-head">Live booleans</h3>
<div class="ui-bool-box" data-list="bool-ops"><div class="ui-insp-note" data-read="bool-empty">None yet. Select contours, tick components, then pick an operation; the operands stay editable and builds use the result.</div></div>
<label class="ui-insp-field ui-bool-operands"><span>Operands</span><input class="ui-input" name="boperands" placeholder="c0 c1 k0" autocomplete="off" spellcheck="false" maxlength="400" title="In order, the first is what the others act on: c for a contour, k for a component, r for an earlier operation's result, numbered from 0"></label>
<div class="ui-bool-box is-comps" data-list="bool-comps"><div class="ui-insp-note" data-read="bool-nocomps">No components to use.</div></div>
<div class="ui-insp-buttons" data-bool-ops>${OPS.map(([op, label, ic]) => `<button class="ui-icon-btn" type="button" data-bool-add="${op}" title="Live ${label.toLowerCase()} of the operands" aria-label="Live ${label.toLowerCase()}">${icon(ic)}</button>`).join('')}</div>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-bool-do="apply" title="Make the result the glyph's outline in every master and drop the stack">Apply</button><button class="ui-btn" type="button" data-bool-do="release" title="Drop the stack and keep the operands as drawn">Release</button></div>
<div class="ui-insp-note ui-bool-notes" data-read="bool-notes" aria-live="polite"></div></section>`;

interface OpRow { box: HTMLElement; op: HTMLSelectElement; refs: HTMLElement }
interface CompRow { box: HTMLElement; tick: HTMLInputElement; label: HTMLElement }

const refText = (r: string, ed: Editor): string => {
  const n = Number(r.slice(1));
  if (r[0] === 'c') return `contour ${n}`;
  if (r[0] === 'k') return `${ed.glyph?.components[n]?.base ?? 'component'} (k${n})`;
  return `result ${n + 1}`;
};

export function mountBooleanPanel(ed: Editor): void {
  const insp = q(ed.section, '.ui-insp');
  const section = el(SECTION);
  q(insp, '[data-part="transform"]').before(section);
  const opsList = q(section, '[data-list="bool-ops"]');
  const compsList = q(section, '[data-list="bool-comps"]');
  const empty = q(section, '[data-read="bool-empty"]');
  const noComps = q(section, '[data-read="bool-nocomps"]');
  const notes = q(section, '[data-read="bool-notes"]');
  const operands = q<HTMLInputElement>(section, '[name="boperands"]');
  const applyBtn = q<HTMLButtonElement>(section, '[data-bool-do="apply"]');
  const releaseBtn = q<HTMLButtonElement>(section, '[data-bool-do="release"]');
  const opRows: OpRow[] = [];
  const compRows: CompRow[] = [];
  let typed = false;

  const opRow = (): OpRow => {
    const box = el(`<div class="ui-parts-row is-bool"><select class="ui-input" name="bop" aria-label="Operation">${OPS.map(([op, label]) => `<option value="${op}">${label}</option>`).join('')}</select><span class="ui-insp-note" data-refs></span><button class="ui-icon-btn" type="button" data-bool-drop title="Remove this operation" aria-label="Remove this operation">${icon('close')}</button></div>`);
    const row = { box, op: q<HTMLSelectElement>(box, 'select'), refs: q(box, '[data-refs]') };
    opsList.append(box);
    return row;
  };
  const compRow = (): CompRow => {
    const box = el('<label class="ui-check ui-bool-comp"><input type="checkbox" name="bcomp"><span></span></label>');
    const row = { box, tick: q<HTMLInputElement>(box, 'input'), label: q(box, 'span') };
    compsList.append(box);
    return row;
  };

  const suggested = (): string => {
    const g = ed.glyph;
    if (!g) return '';
    const used = new Set(g.booleans.stack.flatMap((b) => b.operands));
    const cs = selectedContours(ed).map((c) => `c${c}`).filter((r) => !used.has(r));
    const ks = compRows.map((r, i) => (r.tick.checked && !r.box.hidden ? `k${i}` : '')).filter((r) => r && !used.has(r));
    return [...cs, ...ks].join(' ');
  };
  const syncOperands = (): void => { if (!typed && document.activeElement !== operands) { const s = suggested(); if (operands.value !== s) operands.value = s; } };

  const paint = (): void => {
    const g = ed.glyph;
    if (!g) return;
    const stack = g.booleans.stack;
    while (opRows.length < stack.length) opRows.push(opRow());
    opRows.forEach((r, i) => {
      const b = stack[i];
      setHidden(r.box, !b);
      if (!b) return;
      if (r.op.value !== b.op && document.activeElement !== r.op) r.op.value = b.op;
      const text = `${i + 1}. ${b.operands.map((x) => refText(x, ed)).join(', ')}`;
      setText(r.refs, text);
      setTitle(r.refs, b.operands.join(' '));
    });
    while (compRows.length < g.components.length) compRows.push(compRow());
    compRows.forEach((r, i) => {
      const c = g.components[i];
      setHidden(r.box, !c);
      if (!c) { if (r.tick.checked) r.tick.checked = false; return; }
      setText(r.label, `k${i} ${c.base}${g.booleans.components.includes(i) ? ' (operand)' : ''}`);
    });
    setHidden(empty, stack.length > 0);
    setHidden(noComps, g.components.length > 0);
    setDisabled(applyBtn, !stack.length);
    setDisabled(releaseBtn, !stack.length);
    const lines = [...g.booleans.notes];
    if (stack.length && !g.booleans.compatible && !lines.length) lines.push('The result is not compatible across masters.');
    setText(notes, lines.join(' '));
    setClass(notes, 'is-warning', lines.length > 0);
    syncOperands();
  };
  ed.onRender((what) => { if (what.has('glyph')) paint(); else if (what.has('overlay')) syncOperands(); });

  const reload = async (): Promise<void> => { const g = ed.glyph; if (g) await ed.load(g.name); };
  const run = async (cmd: string, params: Record<string, unknown>, done?: string): Promise<boolean> => {
    try {
      const r = await api.run(cmd, params) as { result?: { notes?: string[]; compatible?: boolean; incompatible?: string[] } };
      await reload();
      const warn = r.result?.compatible === false || (r.result?.incompatible?.length ?? 0) > 0;
      if (warn) notice('The live boolean result is not point-compatible across masters; variable builds refuse it until it is.', 'error');
      else if (done) notice(done, 'ok');
      return true;
    } catch (err) {
      noticeError(err);
      paint();
      return false;
    }
  };

  const add = async (op: string): Promise<void> => {
    const g = ed.glyph;
    if (!g) return;
    const refs = operands.value.trim() || suggested();
    if (refs.split(/[\s,]+/).filter(Boolean).length < 2) { notice('Select two or more contours, or tick components, or type operands like c0 c1.', 'info'); return; }
    if (await run('boolean.add', { name: g.name, op, operands: refs }, `Live ${op} added; edit the operands and the result follows.`)) {
      typed = false;
      operands.value = '';
      for (const r of compRows) r.tick.checked = false;
      syncOperands();
    }
  };
  const setOp = (i: number, op: string): void => {
    const g = ed.glyph;
    if (!g) return;
    const stack: BoolOp[] = g.booleans.stack.map((b, k) => ({ op: k === i ? op : b.op, operands: b.operands }));
    void run('boolean.set', { name: g.name, stack: JSON.stringify(stack) });
  };
  const flatten = (cmd: 'boolean.apply' | 'boolean.release'): void => {
    const g = ed.glyph;
    if (!g?.booleans.stack.length) { notice('This glyph has no live booleans.', 'info'); return; }
    void run(cmd, { names: g.name }, cmd === 'boolean.apply' ? 'The result is now the outline in every master.' : 'Released: the operands are plain contours again.');
  };

  operands.addEventListener('input', () => { typed = operands.value.trim() !== ''; });
  operands.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); void add('union'); } e.stopPropagation(); });
  compsList.addEventListener('change', () => syncOperands());
  opsList.addEventListener('change', (e) => {
    const s = (e.target as HTMLElement).closest('select');
    const at = opRows.findIndex((r) => r.op === s);
    if (s && at >= 0) setOp(at, s.value);
  });
  opsList.addEventListener('click', (e) => {
    const drop = (e.target as HTMLElement).closest('[data-bool-drop]');
    const g = ed.glyph;
    if (!drop || !g) return;
    const at = opRows.findIndex((r) => r.box.contains(drop));
    if (at >= 0) void run('boolean.remove', { name: g.name, index: at });
  });
  section.addEventListener('click', (e) => {
    const t = (e.target as HTMLElement).closest<HTMLElement>('[data-bool-add], [data-bool-do]');
    if (!t) return;
    if (t.dataset.boolAdd) void add(t.dataset.boolAdd);
    else if (t.dataset.boolDo === 'apply') flatten('boolean.apply');
    else if (t.dataset.boolDo === 'release') flatten('boolean.release');
  });

  const editing = (): boolean => ed.isOpen && !!ed.glyph;
  commands.add(
    ...OPS.map(([op, label, ic]) => ({
      id: `boolean.live_${op}`, title: `Live ${label}`, summary: `Add a live, non-destructive ${op} of the selected contours (and ticked components) in every master; the operands stay editable and builds use the result.`,
      icon: ic, group: 'Path', enabled: editing, run: () => void add(op),
    })),
    { id: 'boolean.apply_here', title: 'Apply Live Booleans', summary: 'Make this glyph\'s live boolean result its outline in every master and drop the stack.', icon: 'pathUnion', group: 'Path', enabled: () => editing() && !!ed.glyph?.booleans.stack.length, run: () => flatten('boolean.apply') },
    { id: 'boolean.release_here', title: 'Release Live Booleans', summary: 'Drop this glyph\'s live booleans and keep the operands as drawn.', icon: 'pathExclude', group: 'Path', enabled: () => editing() && !!ed.glyph?.booleans.stack.length, run: () => flatten('boolean.release') },
  );
}
