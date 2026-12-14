import { onShellMounted } from '../app';
import { host, inDesktop, type DesktopEntryStatus } from '../io/host';
import { el, q } from './dom';
import { icon } from './icons';
import { notice } from './notice';

const ADDED = 'FormMark was added to your applications menu. You can remove it now, or turn this off at any time in Preferences.';

let known: DesktopEntryStatus | null = null;
const listeners = new Set<(status: DesktopEntryStatus | null) => void>();

export const desktopEntry = (): DesktopEntryStatus | null => known;

export function onDesktopEntry(fn: (status: DesktopEntryStatus | null) => void): () => void {
  listeners.add(fn);
  return () => { listeners.delete(fn); };
}

async function refresh(): Promise<void> {
  known = await host.desktopEntryStatus();
  for (const fn of listeners) fn(known);
}

export async function setDesktopEntry(on: boolean): Promise<void> {
  await host.desktopEntrySet(on);
  await refresh();
  notice(known?.enabled ? 'FormMark is in your applications menu.' : 'FormMark left your applications menu.', 'ok');
}

function showCard(): void {
  const card = el(
    `<div class="ui-card" role="status" aria-live="polite"><span class="ui-card-text"></span>` +
    `<span class="ui-card-actions"><button class="ui-btn" type="button" data-remove>Remove</button>` +
    `<button class="ui-icon-btn" type="button" data-dismiss title="Dismiss" aria-label="Dismiss">${icon('close')}</button></span></div>`);
  q(card, '.ui-card-text').textContent = ADDED;
  const done = (): void => card.remove();
  q(card, '[data-dismiss]').addEventListener('click', done);
  q(card, '[data-remove]').addEventListener('click', () => { done(); void setDesktopEntry(false); });
  (document.getElementById('overlay-root') ?? document.body).appendChild(card);
}

onShellMounted(() => {
  if (!inDesktop()) return;
  void refresh().then(() => { if (known?.outcome === 'added') showCard(); });
});
