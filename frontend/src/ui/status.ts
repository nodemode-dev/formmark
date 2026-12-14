import { onShellMounted } from '../app';
import { api } from '../io/api';
import { live, type LinkState } from '../io/live';
import { VERSION } from '../version';
import { projectStore } from './project-store';
import { q, setAttr, setText } from './dom';
import { onNotice, type Tone } from './notice';

const LINK: Record<LinkState, string> = { idle: 'Starting', connecting: 'Connecting to the engine', open: 'Engine connected', closed: 'Engine not reachable' };
const CLEAR_AFTER_MS = 6000;
const HEALTH_EVERY_MS = 15000;
const RESTART = 'The engine is running older code than is on disk: restart the app to use the new code.';

onShellMounted(({ hosts }) => {
  const bar = hosts.status;
  bar.innerHTML = '<span class="ui-status-link" data-state="idle"><span class="ui-status-dot"></span><span class="ui-status-link-text"></span></span><span class="ui-status-message" role="status" aria-live="polite"></span><span class="ui-status-rev"></span><span class="ui-status-version"></span>';
  const link = q(bar, '.ui-status-link');
  const linkText = q(bar, '.ui-status-link-text');
  const message = q(bar, '.ui-status-message');
  const rev = q(bar, '.ui-status-rev');
  setText(q(bar, '.ui-status-version'), `FormMark ${VERSION}`);

  const paintLink = (s: LinkState): void => {
    setAttr(link, 'data-state', s);
    setText(linkText, LINK[s]);
  };
  paintLink(live.state);
  live.onState(paintLink);

  projectStore.onChange(({ doc }) => setText(rev, `Revision ${doc.revision}`));

  let timer = 0;
  let stale = false;
  const rest = (): void => {
    setAttr(message, 'data-tone', stale ? 'warn' : 'info');
    setText(message, stale ? RESTART : '');
  };
  const say = (text: string, tone: Tone): void => {
    const inDialog = document.querySelector<HTMLElement>('.ui-scrim:not([hidden]) .ui-dialog-live');
    if (inDialog) { setAttr(inDialog, 'aria-live', tone === 'error' ? 'assertive' : 'polite'); setText(inDialog, text); }
    window.clearTimeout(timer);
    setAttr(message, 'data-tone', tone);
    setText(message, text);
    if (tone !== 'error') timer = window.setTimeout(rest, CLEAR_AFTER_MS);
  };
  onNotice(({ text, tone }) => say(text, tone));
  projectStore.onFailure(() => say('The project could not be read from the engine.', 'error'));
  live.onState((s) => { if (s === 'open' && message.dataset.tone === 'error') rest(); });

  const look = (): void => {
    if (live.state !== 'open') return;
    void api.health().then((h) => {
      const now = h.restart === true;
      if (now === stale) return;
      stale = now;
      if (message.dataset.tone === 'warn' || message.textContent === '') rest();
    }, () => undefined);
  };
  live.onState((s) => { if (s === 'open') look(); });
  window.setInterval(look, HEALTH_EVERY_MS);
});
