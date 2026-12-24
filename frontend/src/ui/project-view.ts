import { onShellMounted } from '../app';
import type { GlyphSummary, ProjectDoc } from '../io/api';
import { nameOf, onAndroid, placeText } from './android';
import { commands } from './commands';
import { el, patchList, q, setAttr, setClass, setDisabled, setHidden, setText, setTitle } from './dom';
import { icon } from './icons';
import { notice } from './notice';
import { openNew, openOpen, openRecent } from './project-dialogs';
import { projectStore } from './project-store';
import { runCommand } from './run';

const DEMOS = [
  { id: 'FormMark-Demo-Icons', title: 'Demo icon set', about: '20 icons on the 24 grid' },
  { id: 'FormMark-Demo-Sans', title: 'Demo Sans', about: 'Two masters on a weight axis' },
  { id: 'FormMark-Demo-Duo', title: 'Demo Duo', about: 'The smallest variable font' },
];

const FORMATS = ['FMARK', 'UFO', 'DESIGNSPACE', 'GLYPHS', 'OTF', 'TTF', 'WOFF', 'WOFF2', 'SVG'];

const VIEW = `<section class="ui-start" aria-label="Start">
<div class="ui-start-inner">
<div class="ui-start-head"><div><h1 class="ui-start-greet">Hello</h1>
<p class="ui-start-intro">Draw icons and glyphs on one grid, keep them in a library, and build icon sets, icon fonts and OpenType fonts.</p></div>
<div class="ui-start-head-actions"><button class="ui-btn" type="button" data-start="open">${icon('open')}<span>Open or Import</span></button><button class="ui-btn" type="button" data-cmd="library.open_view">${icon('library')}<span>Icon Library</span></button></div></div>
<div class="ui-start-hero"><span class="ui-start-hero-icon">${icon('toolPen')}</span>
<div class="ui-start-hero-text"><h2 class="ui-start-title">Make icons and type</h2>
<p class="ui-start-lead">Start an icon set or a font, or open a .fmark project. UFO, designspace, Glyphs files and OTF, TTF and WOFF fonts import as new projects, and SVG drops onto the grid.</p>
<div class="ui-start-formats">${FORMATS.map((f) => `<span class="ui-start-format">${f}</span>`).join('')}</div></div>
<div class="ui-start-actions"><button class="ui-btn ui-btn-primary" type="button" data-start="icons">${icon('add')}<span>New Icon Set</span></button><button class="ui-btn" type="button" data-start="font">${icon('add')}<span>New Font</span></button><button class="ui-btn ui-btn-ghost" type="button" data-cmd="dock.toggle">${icon('terminal')}<span>Use your agent</span></button></div></div>
<section class="ui-start-sec" data-recent-head hidden><div class="ui-start-sec-head"><h2 class="ui-start-sub">Recent projects</h2></div><ol class="ui-recent ui-start-recent" aria-label="Recent projects" hidden></ol></section>
<section class="ui-start-sec"><div class="ui-start-sec-head"><h2 class="ui-start-sub" id="ui-demos-head">Demos</h2><span class="ui-start-meta">Each opens as an unsaved copy</span></div><ul class="ui-demos" aria-labelledby="ui-demos-head">${DEMOS.map((d) => `<li><button class="ui-demo" type="button" data-demo="${d.id}"><span class="ui-demo-preview"><img src="/demos/${d.id}.png" alt="" width="320" height="120"></span><span class="ui-demo-title">${d.title}</span><span class="ui-demo-about">${d.about}</span></button></li>`).join('')}</ul></section>
</div></section>
<section class="ui-project" aria-label="Project" hidden>
<div class="ui-project-head"><h1 class="ui-project-name"></h1><span class="ui-project-kind"></span><span class="ui-project-count"></span><span class="ui-project-dirty" title="Unsaved changes" hidden></span><span class="ui-project-path"></span>
<button class="ui-btn" type="button" data-save>${icon('save')}<span>Save</span></button></div>
<form class="ui-project-add"><input class="ui-input" name="glyph" maxlength="400" autocomplete="off" spellcheck="false" placeholder="Add a glyph: a name like A or arrow-right, or a Unicode value like U+2318" aria-label="New glyph"><button class="ui-btn ui-btn-primary" type="submit">${icon('add')}<span>Add</span></button></form>
<div class="ui-grid-scroll"><div class="ui-grid" role="listbox" aria-label="Glyphs" aria-multiselectable="true"></div><p class="ui-grid-empty" hidden>No glyphs yet. Add one above, or ask an agent in the dock to draw one.</p></div>
</section>`;

const CELL = '<div class="ui-cell" role="option" tabindex="-1" aria-selected="false"><svg class="ui-cell-art" aria-hidden="true" preserveAspectRatio="xMidYMid meet"><path transform="scale(1 -1)"></path></svg><span class="ui-cell-name"></span><span class="ui-cell-code"></span></div>';
const CODE_POINT = /^(?:U\+|0x)?([0-9A-Fa-f]{4,6})$/;

onShellMounted(({ hosts }) => {
  const main = hosts.main;
  main.setAttribute('aria-label', 'Project');
  main.innerHTML = VIEW;
  const start = q(main, '.ui-start');
  const hour = new Date().getHours();
  setText(q(main, '.ui-start-greet'), hour < 5 ? 'Good evening' : hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening');
  const recent = q(main, '.ui-start-recent');
  const recentHead = q(main, '[data-recent-head]');
  const project = q(main, '.ui-project');
  const name = q(main, '.ui-project-name');
  const kind = q(main, '.ui-project-kind');
  const count = q(main, '.ui-project-count');
  const dirty = q(main, '.ui-project-dirty');
  const path = q(main, '.ui-project-path');
  const save = q<HTMLButtonElement>(main, '[data-save]');
  const form = q<HTMLFormElement>(main, '.ui-project-add');
  const input = q<HTMLInputElement>(form, 'input');
  const add = q<HTMLButtonElement>(form, 'button');
  const grid = q(main, '.ui-grid');
  const empty = q(main, '.ui-grid-empty');
  let selected = '';
  let box = '';
  let toldRestored = false;

  const seen = new IntersectionObserver((entries) => {
    const names: string[] = [];
    for (const e of entries) if (e.isIntersecting) { const n = (e.target as HTMLElement).dataset.key; if (n) names.push(n); }
    if (names.length) projectStore.want(names);
  }, { root: q(main, '.ui-grid-scroll'), rootMargin: '200px 0px' });

  const paintArt = (cell: HTMLElement, g: GlyphSummary): void => {
    const p = projectStore.preview(g.name);
    if (!p) return;
    const paths = cell.querySelectorAll<SVGPathElement>('path');
    const d = paths[0];
    if (d && d.getAttribute('d') !== p.path) d.setAttribute('d', p.path);
    const layers = p.layers ?? [];
    const art = cell.querySelector('svg');
    if (!art || (!layers.length && paths.length === 1)) return;
    for (let i = 0; i < Math.max(layers.length, paths.length - 1); i++) {
      let node = paths[i + 1];
      const l = layers[i];
      if (!l) { node?.remove(); continue; }
      if (!node) { node = document.createElementNS('http://www.w3.org/2000/svg', 'path'); node.setAttribute('transform', 'scale(1 -1)'); art.appendChild(node); }
      if (node.getAttribute('d') !== l.path) node.setAttribute('d', l.path);
      if (node.getAttribute('fill') !== (l.colour || 'currentColor')) node.setAttribute('fill', l.colour || 'currentColor');
    }
  };

  const viewBox = (doc: ProjectDoc): string => {
    const upm = doc.unitsPerEm ?? 1000;
    const top = doc.ascender ?? upm;
    const bottom = doc.descender ?? 0;
    const height = Math.max(1, top - bottom);
    return `${-height * 0.1} ${-top - height * 0.1} ${height * 1.2} ${height * 1.2}`;
  };

  const paintCell = (cell: HTMLElement, g: GlyphSummary): void => {
    setText(q(cell, '.ui-cell-name'), g.name);
    setText(q(cell, '.ui-cell-code'), g.unicodes.length ? `U+${g.unicodes[0]}` : '');
    setTitle(cell, `${g.name}${g.unicodes.length ? ` · U+${g.unicodes.join(' U+')}` : ''} · width ${g.width} · ${g.points} points`);
    const art = cell.querySelector('svg');
    if (art && box && art.getAttribute('viewBox') !== box) art.setAttribute('viewBox', box);
    paintArt(cell, g);
  };

  const extra = new Set<string>();
  const mark = (key: string, on: boolean): void => {
    const cell = grid.querySelector<HTMLElement>(`[data-key="${CSS.escape(key)}"]`);
    if (cell) { setAttr(cell, 'aria-selected', String(on)); setClass(cell, 'is-selected', on); }
  };
  const clearExtra = (keep: string): void => { for (const k of extra) if (k !== keep) mark(k, false); extra.clear(); };
  const toggle = (key: string): void => {
    if (!selected) { select(key, true); return; }
    if (key === selected) return;
    if (extra.has(key)) { extra.delete(key); mark(key, false); } else { extra.add(key); mark(key, true); }
  };
  document.addEventListener('formmark:select-glyphs', (e) => {
    const names = ((e as CustomEvent<string[]>).detail ?? []).filter((n) => grid.querySelector(`[data-key="${CSS.escape(n)}"]`));
    if (!names.length) return;
    select(names[0], true);
    for (const n of names.slice(1)) { extra.add(n); mark(n, true); }
    grid.querySelector<HTMLElement>(`[data-key="${CSS.escape(names[0])}"]`)?.scrollIntoView({ block: 'nearest' });
  });
  const select = (key: string, focus: boolean): void => {
    if (extra.size) clearExtra(key);
    if (selected === key && !focus) return;
    const was = selected ? grid.querySelector<HTMLElement>(`[data-key="${CSS.escape(selected)}"]`) : null;
    if (was) { setAttr(was, 'aria-selected', 'false'); setClass(was, 'is-selected', false); was.tabIndex = -1; }
    selected = key;
    const now = key ? grid.querySelector<HTMLElement>(`[data-key="${CSS.escape(key)}"]`) : null;
    if (now) { setAttr(now, 'aria-selected', 'true'); setClass(now, 'is-selected', true); now.tabIndex = 0; if (focus) now.focus(); }
  };

  const paintRecent = (doc: ProjectDoc): void => {
    const list = doc.recent ?? [];
    patchList(recent, list, {
      key: (p) => p,
      create: () => el(`<li class="ui-recent-row" role="button" tabindex="0"><span class="ui-recent-art">${icon('glyph')}</span><span class="ui-recent-name"></span><span class="ui-recent-path"></span></li>`),
      update: (node, p) => { setText(q(node, '.ui-recent-name'), p.split(/[\\/]/).filter(Boolean).pop() ?? p); setText(q(node, '.ui-recent-path'), placeText(p)); },
    });
    setHidden(recentHead, !list.length);
    setHidden(recent, !list.length);
  };

  const paintHead = (doc: ProjectDoc): void => {
    setText(name, doc.name ?? '');
    setText(kind, doc.kind === 'icons' ? `Icon set${doc.grid ? ` · ${doc.grid} grid` : ''}` : `Font · ${doc.unitsPerEm ?? 1000} units`);
    const n = doc.glyphCount ?? 0;
    setText(count, n === 1 ? '1 glyph' : `${n} glyphs`);
    setHidden(dirty, !doc.dirty);
    setText(path, doc.path ? (onAndroid() ? nameOf(doc.path) : doc.path) : 'Not saved yet');
    setTitle(path, placeText(doc.path ?? ''));
  };

  projectStore.onChange(({ doc, kind: what, names }) => {
    if (doc.restored && !toldRestored) { toldRestored = true; notice('Unsaved changes from the last session were kept and are open again.', 'info'); }
    setHidden(start, doc.open);
    setHidden(project, !doc.open);
    paintRecent(doc);
    if (!doc.open) { selected = ''; extra.clear(); return; }
    paintHead(doc);
    if (what === 'meta') return;
    const glyphs = doc.glyphs ?? [];
    if (what === 'previews' || what === 'glyphs') {
      for (const n of names) {
        const cell = grid.querySelector<HTMLElement>(`[data-key="${CSS.escape(n)}"]`);
        const g = glyphs.find((x) => x.name === n);
        if (cell && g) paintCell(cell, g);
      }
      return;
    }
    box = viewBox(doc);
    patchList(grid, glyphs, {
      key: (g) => g.name,
      create: () => { const c = el(CELL); seen.observe(c); return c; },
      update: (cell, g) => paintCell(cell, g),
    });
    setHidden(empty, glyphs.length > 0);
    if (selected && !glyphs.some((g) => g.name === selected)) selected = '';
    const visible = Array.from(grid.children).slice(0, 120).map((c) => (c as HTMLElement).dataset.key ?? '').filter(Boolean);
    projectStore.want(visible);
  });

  main.addEventListener('click', (e) => {
    const target = e.target as HTMLElement;
    const startButton = target.closest<HTMLElement>('[data-start]');
    if (startButton) {
      const what = startButton.dataset.start;
      if (what === 'open') openOpen(); else openNew(what === 'font' ? 'font' : 'icons');
      return;
    }
    const demo = target.closest<HTMLElement>('[data-demo]');
    if (demo?.dataset.demo) { void runCommand('project.open_demo', { id: demo.dataset.demo }); return; }
    const row = target.closest<HTMLElement>('.ui-start-recent .ui-recent-row');
    if (row?.dataset.key) { openRecent(row.dataset.key); return; }
    const cell = target.closest<HTMLElement>('.ui-cell');
    if (cell?.dataset.key) { if (e.shiftKey || e.metaKey || e.ctrlKey) toggle(cell.dataset.key); else select(cell.dataset.key, true); }
  });

  save.addEventListener('click', () => { commands.run('file.save'); });

  grid.addEventListener('keydown', (e) => {
    if (!selected) return;
    const cells = Array.from(grid.children) as HTMLElement[];
    const at = cells.findIndex((c) => c.dataset.key === selected);
    const across = Math.max(1, Math.round(grid.clientWidth / Math.max(1, cells[0]?.offsetWidth ?? 1)));
    const go = (i: number): void => { const c = cells[Math.max(0, Math.min(cells.length - 1, i))]; if (c?.dataset.key) { e.preventDefault(); select(c.dataset.key, true); } };
    if (e.key === 'ArrowRight') go(at + 1);
    else if (e.key === 'ArrowLeft') go(at - 1);
    else if (e.key === 'ArrowDown') go(at + across);
    else if (e.key === 'ArrowUp') go(at - across);
    else if (e.key === 'Home') go(0);
    else if (e.key === 'End') go(cells.length - 1);
    else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); void runCommand('glyph.delete', { name: selected }); }
    else if (e.key === 'Enter') { e.preventDefault(); commands.run('glyph.edit'); }
  });

  grid.addEventListener('dblclick', (e) => {
    const cell = (e.target as HTMLElement).closest<HTMLElement>('.ui-cell');
    if (cell?.dataset.key) { select(cell.dataset.key, false); commands.run('glyph.edit'); }
  });

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    const code = CODE_POINT.exec(text);
    const hex = !!code && (/^(U\+|0x)/i.test(text) || /\d/.test(text));
    const params = hex && code ? { unicodes: code[1] } : { name: text };
    setDisabled(add, true);
    void runCommand('glyph.add', params).then((ok) => {
      setDisabled(add, false);
      if (ok && input.value.trim() === text) input.value = '';
      input.focus();
    });
  });
});
