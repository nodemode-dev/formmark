import { comboOf } from './commands';

const DOCK = '.ft-dock';
const OPENERS = '[data-cmd^="dock."]';

export interface PageFocus {
  invite(): void;
}

const within = (node: EventTarget | null, selector: string): boolean => node instanceof Element && node.closest(selector) !== null;

const isChord = (e: KeyboardEvent): boolean => comboOf(e) === 'Mod+J';

export function holdPageFocus(): PageFocus {
  let invited = false;
  let lastOnPage: HTMLElement | null = null;

  document.addEventListener('pointerdown', (e) => {
    invited = within(e.target, DOCK) || within(e.target, OPENERS);
  }, true);

  document.addEventListener('keydown', (e) => {
    invited = e.key === 'Tab' || isChord(e) || within(e.target, DOCK);
  }, true);

  document.addEventListener('focusin', (e) => {
    const target = e.target;
    if (!within(target, DOCK)) {
      if (target instanceof HTMLElement && target !== document.body) lastOnPage = target;
      return;
    }
    if (invited) return;
    if (lastOnPage && lastOnPage.isConnected && lastOnPage.getClientRects().length > 0) lastOnPage.focus({ preventScroll: true });
    else if (target instanceof HTMLElement) target.blur();
  });

  return {
    invite: () => {
      invited = true;
    },
  };
}
