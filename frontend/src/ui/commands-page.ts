import { onShellMounted } from '../app';
import { catalogue, type CatalogueCommand } from '../io/catalogue';
import { commands } from './commands';
import { el, patchList, q, setHidden, setText, setTitle } from './dom';
import { icon } from './icons';
import { invoke } from './run';

const VIEW = `<section class="ui-commands-page" aria-label="Commands" hidden>
<div class="ui-commands-head"><h1 class="ui-commands-title">Commands</h1><p class="ui-commands-lead">Every command of FormMark's engine, the same list its MCP tools, its command line and its skill packs are made from. Choose one to run it; one that needs more asks first.</p>
<input class="ui-input ui-commands-filter" type="search" placeholder="Filter commands" aria-label="Filter commands" autocomplete="off" spellcheck="false"></div>
<div class="ui-panel-list" role="list"></div><p class="ui-note ui-panel-empty">Waiting for the engine's commands.</p></section>`;

const ROW = `<button class="ui-panel-row" type="button" role="listitem"><span class="ui-panel-icon">${icon('command')}</span><span class="ui-panel-text"><span class="ui-panel-title"></span><span class="ui-panel-name"></span></span></button>`;

function fill(node: HTMLElement, c: CatalogueCommand): void {
  setText(q(node, '.ui-panel-title'), c.params.length ? `${c.title}...` : c.title);
  setText(q(node, '.ui-panel-name'), c.name);
  setTitle(node, c.summary);
}

onShellMounted(({ hosts }) => {
  const main = hosts.main;
  const page = el(VIEW);
  main.append(page);
  const list = q(page, '.ui-panel-list');
  const empty = q(page, '.ui-panel-empty');
  const filter = q<HTMLInputElement>(page, '.ui-commands-filter');
  const shown = (): CatalogueCommand[] => {
    const words = filter.value.trim().toLowerCase();
    const all = catalogue.all();
    return words ? all.filter((c) => `${c.title} ${c.name} ${c.summary}`.toLowerCase().includes(words)) : all;
  };
  const paint = (): void => {
    const items = shown();
    patchList(list, items, { key: (c) => c.name, create: () => el(ROW), update: fill });
    setText(empty, catalogue.all().length ? 'No command matches.' : 'Waiting for the engine\'s commands.');
    setHidden(empty, items.length > 0);
  };
  const close = (): void => {
    if (page.hidden) return;
    page.hidden = true;
    delete main.dataset.commands;
  };
  const open = (): void => {
    document.dispatchEvent(new CustomEvent('formmark:view', { detail: 'commands' }));
    main.dataset.commands = '';
    page.hidden = false;
    paint();
    filter.focus();
  };
  document.addEventListener('formmark:view', (e) => { if ((e as CustomEvent).detail !== 'commands') close(); });
  list.addEventListener('click', (e) => {
    const row = (e.target as HTMLElement).closest<HTMLElement>('.ui-panel-row');
    const cmd = row?.dataset.key ? catalogue.find(row.dataset.key) : undefined;
    if (cmd) invoke(cmd);
  });
  filter.addEventListener('input', paint);
  page.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !e.defaultPrevented) { e.preventDefault(); close(); } });
  catalogue.onChange(paint);
  paint();
  commands.add({
    id: 'view.commands',
    title: 'Commands',
    summary: 'A page with every command of the engine, filtered as you type; choose one to run it.',
    icon: 'command',
    group: 'View',
    run: () => { if (page.hidden) open(); else close(); },
  });
});
