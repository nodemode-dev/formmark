import { onShellMounted } from '../app';
import { catalogue, type CatalogueCommand } from '../io/catalogue';
import { el, patchList, q, setHidden, setText, setTitle } from './dom';
import { icon } from './icons';
import { invoke } from './run';

const ROW = `<button class="ui-panel-row" type="button"><span class="ui-panel-icon">${icon('command')}</span><span class="ui-panel-text"><span class="ui-panel-title"></span><span class="ui-panel-name"></span></span></button>`;

function fill(node: HTMLElement, c: CatalogueCommand): void {
  setText(q(node, '.ui-panel-title'), c.params.length ? `${c.title}...` : c.title);
  setText(q(node, '.ui-panel-name'), c.name);
  setTitle(node, c.summary);
}

onShellMounted(({ hosts }) => {
  const panel = hosts.panel;
  panel.innerHTML = '<div class="ui-home-brand"><img src="/formmark-mark.png" alt="" width="26" height="26"><span class="ui-home-brand-text" translate="no"><b>FormMark</b><span>by nodemode.ai</span></span></div><div class="ui-panel-head">Commands</div><div class="ui-panel-list"></div><p class="ui-note ui-panel-empty">Waiting for the engine\'s commands.</p>';
  const list = q(panel, '.ui-panel-list');
  const empty = q(panel, '.ui-panel-empty');
  const paint = (all: CatalogueCommand[]): void => {
    patchList(list, all, { key: (c) => c.name, create: () => el(ROW), update: fill });
    setHidden(empty, all.length > 0);
  };
  list.addEventListener('click', (e) => {
    const row = (e.target as HTMLElement).closest<HTMLElement>('.ui-panel-row');
    const cmd = row?.dataset.key ? catalogue.find(row.dataset.key) : undefined;
    if (cmd) invoke(cmd);
  });
  catalogue.onChange(paint);
  paint(catalogue.all());
});
