import { ApiError } from '../io/api';
import { activeProvider, heldProviders, listModels, loadProviders, saveKey, saveProviders, watchProviders, type Provider, type ProvidersView } from '../io/providers';
import { el, escapeHtml, q, setAttr, setClass, setHidden, setText } from './dom';
import { notice, noticeError } from './notice';

const BODY = `<section class="ui-prefs-group"><h3 class="ui-prefs-gtitle">Assistant</h3><div class="ui-prefs-rows">
<label class="ui-prefs-field is-check"><span class="ui-prefs-label">Turn the Assistant on</span><input type="checkbox" data-pv="assistant"></label>
<p class="ui-prefs-note">The Assistant is a tab of the agent dock (Window, Assistant). You ask it in words, and it runs FormMark's own commands on the project open here, where you see each change and can undo it. Saving, exporting, building and opening or closing a project stay yours, from the menus. It is off until you turn it on here, and it uses the provider below.</p>
</div></section>
<section class="ui-prefs-group ui-prefs-providers"><h3 class="ui-prefs-gtitle">Language Model Provider</h3><div class="ui-prefs-rows">
<label class="ui-prefs-field"><span class="ui-prefs-label">Provider</span><select class="ui-input" data-pv="active" aria-label="Provider"></select></label>
<label class="ui-prefs-field" data-row="name"><span class="ui-prefs-label">Name</span><input class="ui-input" type="text" spellcheck="false" autocomplete="off" data-pv="name" aria-label="Provider name"></label>
<label class="ui-prefs-field"><span class="ui-prefs-label">Address</span><input class="ui-input" type="text" spellcheck="false" autocomplete="off" data-pv="base" aria-label="Provider address"></label>
<label class="ui-prefs-field"><span class="ui-prefs-label">Model</span><input class="ui-input" type="text" spellcheck="false" autocomplete="off" list="ui-prefs-models" data-pv="model" aria-label="Model"></label>
<datalist id="ui-prefs-models"></datalist>
<div class="ui-prefs-field is-run"><span class="ui-prefs-note" data-note="models">&nbsp;</span><button class="ui-btn" type="button" data-act="models">List Models</button></div>
<label class="ui-prefs-field"><span class="ui-prefs-label">Key</span><input class="ui-input" type="password" spellcheck="false" autocomplete="off" placeholder="Paste a key" data-pv="key" aria-label="Key"></label>
<div class="ui-prefs-field is-run"><span class="ui-prefs-note" data-note="key">&nbsp;</span><span class="ui-prefs-pv-acts"><button class="ui-btn" type="button" data-act="key">Save Key</button><button class="ui-btn" type="button" data-act="clear">Clear</button></span></div>
<div class="ui-prefs-field is-run"><span class="ui-prefs-pv-acts"><button class="ui-btn" type="button" data-act="add">Add Your Own Provider</button></span><span class="ui-prefs-pv-acts"><button class="ui-btn ui-prefs-danger" type="button" data-act="remove">Remove This Provider</button></span></div>
<p class="ui-prefs-note" data-note="kept">&nbsp;</p>
<p class="ui-prefs-note">OpenCode, OpenCode Go, Anthropic, OpenAI, xAI, Google, OpenRouter, Ollama and LM Studio are ready to use; your own is any OpenAI-compatible address, with a key and a model typed or picked from its list. Ollama and LM Studio run on this computer or your network and usually need no key.</p>
</div></section>`;

const message = (err: unknown): string => (err instanceof ApiError || err instanceof Error ? err.message : 'Something went wrong');

const setValue = (node: HTMLInputElement | HTMLSelectElement, value: string): void => {
  if (node.value !== value && document.activeElement !== node) node.value = value;
};

export function providersSection(): HTMLElement {
  const host = el(`<div class="ui-prefs-pv">${BODY}</div>`);
  const pick = <T extends HTMLElement>(sel: string): T => q<T>(host, sel);
  const assistant = pick<HTMLInputElement>('[data-pv="assistant"]');
  const active = pick<HTMLSelectElement>('[data-pv="active"]');
  const name = pick<HTMLInputElement>('[data-pv="name"]');
  const nameRow = pick('[data-row="name"]');
  const base = pick<HTMLInputElement>('[data-pv="base"]');
  const model = pick<HTMLInputElement>('[data-pv="model"]');
  const models = pick<HTMLDataListElement>('datalist');
  const key = pick<HTMLInputElement>('[data-pv="key"]');
  const keyNote = pick('[data-note="key"]');
  const modelsNote = pick('[data-note="models"]');
  const kept = pick('[data-note="kept"]');
  const remove = pick<HTMLButtonElement>('[data-act="remove"]');
  let view: ProvidersView | null = null;

  const current = (): Provider | undefined => (view ? activeProvider(view) : undefined);

  const paint = (v: ProvidersView): void => {
    view = v;
    const ids = v.providers.list.map((p) => `${p.id}=${p.name}`).join('|');
    if (active.dataset.ids !== ids) {
      active.dataset.ids = ids;
      active.innerHTML = v.providers.list.map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`).join('');
    }
    setValue(active, v.providers.active);
    if (assistant.checked !== v.assistant.enabled) assistant.checked = v.assistant.enabled;
    setText(kept, v.kept);
    const p = activeProvider(v);
    if (!p) return;
    const local = p.kind === 'custom' || !!v.presets.find((x) => x.id === p.id)?.local;
    setValue(base, p.base_url);
    if (base.readOnly === local) base.readOnly = !local;
    setClass(base, 'is-readonly', !local);
    setValue(model, p.model);
    setValue(name, p.name);
    setHidden(nameRow, p.kind !== 'custom');
    setHidden(remove, p.kind !== 'custom');
    const k = v.keys.find((x) => x.id === p.id);
    setText(keyNote, k?.error ? k.error : k?.present ? `A key is kept${k.last4 ? `, ending ${k.last4}` : ''}. It is sent only to ${p.base_url || 'this provider'}.` : local ? 'No key: a server on your computer or network usually needs none.' : 'No key yet. Paste it here and press Save Key.');
  };

  const run = async (step: () => Promise<ProvidersView>): Promise<void> => {
    try {
      paint(await step());
    } catch (err) {
      noticeError(err);
      const was = heldProviders();
      if (was) paint(was);
    }
  };

  const change = (patch: Partial<ProvidersView['providers']>): Promise<void> => {
    const v = view;
    return v ? run(() => saveProviders({ providers: { ...v.providers, ...patch } })) : Promise.resolve();
  };

  const edit = (patch: Partial<Provider>): Promise<void> => {
    const v = view;
    const p = current();
    return v && p ? change({ list: v.providers.list.map((x) => (x.id === p.id ? { ...x, ...patch } : x)) }) : Promise.resolve();
  };

  assistant.addEventListener('change', () => { void run(() => saveProviders({ assistant: { enabled: assistant.checked } })); });
  active.addEventListener('change', () => { setText(modelsNote, ' '); models.replaceChildren(); void change({ active: active.value }); });
  name.addEventListener('change', () => { void edit({ name: name.value.trim() }); });
  base.addEventListener('change', () => { void edit({ base_url: base.value.trim() }); });
  model.addEventListener('change', () => { void edit({ model: model.value.trim() }); });
  host.addEventListener('click', (e) => {
    const b = (e.target as HTMLElement).closest<HTMLButtonElement>('button[data-act]');
    const p = current();
    const v = view;
    if (!b || !p || !v) return;
    const act = b.dataset.act;
    if (act === 'key' || act === 'clear') {
      const given = act === 'key' ? key.value : '';
      if (act === 'key' && !given.trim()) return;
      void run(() => saveKey(p.id, given)).then(() => { key.value = ''; });
    } else if (act === 'add') {
      let n = 1;
      while (v.providers.list.some((x) => x.id === `custom-${n}`)) n += 1;
      const id = `custom-${n}`;
      void change({ active: id, list: [...v.providers.list, { id, kind: 'custom', name: `My provider ${n}`, base_url: '', model: '', key_ref: `provider:${id}` }] });
    } else if (act === 'remove' && p.kind === 'custom') {
      void saveKey(p.id, '').catch(() => undefined).then(() => change({ active: 'opencode-zen', list: v.providers.list.filter((x) => x.id !== p.id) }));
    } else if (act === 'models') {
      b.disabled = true;
      setText(modelsNote, 'Asking...');
      listModels(p.id)
        .then((rows) => {
          models.innerHTML = rows.map((m) => `<option value="${escapeHtml(m.id)}"></option>`).join('');
          setText(modelsNote, rows.length ? `${p.name} offers ${rows.length} models: pick one in Model.` : `${p.name} listed no models; type one in Model.`);
          if (rows.length) model.focus();
        })
        .catch((err: unknown) => { setText(modelsNote, message(err)); notice(message(err), 'error'); })
        .finally(() => { b.disabled = false; });
    }
  });
  setAttr(key, 'autocomplete', 'off');
  watchProviders(paint);
  void loadProviders().catch(() => undefined);
  return host;
}
