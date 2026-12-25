import { el, q, setText } from './dom';
import { icon } from './icons';

let openCount = 0;
export const anyDialogOpen = (): boolean => openCount > 0;

export class Dialog {
  readonly scrim: HTMLElement;
  readonly frame: HTMLElement;
  readonly body: HTMLElement;
  readonly foot: HTMLElement;
  private readonly title: HTMLElement;
  private lastFocus: HTMLElement | null = null;
  onClose: (() => void) | null = null;

  constructor(title: string, kind = '') {
    this.scrim = el(
      `<div class="ui-scrim" hidden><div class="ui-dialog${kind ? ` ui-dialog-${kind}` : ''}" role="dialog" aria-modal="true" tabindex="-1">` +
      `<div class="ui-dialog-head"><span class="ui-dialog-title"></span>` +
      `<button class="ui-icon-btn" type="button" data-close title="Close" aria-label="Close">${icon('close')}</button></div>` +
      `<div class="ui-dialog-body"></div><div class="ui-dialog-foot"></div><p class="ui-sr-only ui-dialog-live" role="status" aria-live="polite"></p></div></div>`);
    this.frame = q(this.scrim, '.ui-dialog');
    this.title = q(this.scrim, '.ui-dialog-title');
    this.body = q(this.scrim, '.ui-dialog-body');
    this.foot = q(this.scrim, '.ui-dialog-foot');
    setText(this.title, title);
    this.frame.setAttribute('aria-label', title);
    q(this.scrim, '[data-close]').addEventListener('click', () => this.close());
    this.scrim.addEventListener('pointerdown', (e) => { if (e.target === this.scrim) this.close(); });
    this.scrim.addEventListener('keydown', (e) => {
      e.stopPropagation();
      if (e.key === 'Escape') { e.preventDefault(); this.close(); }
    });
    (document.getElementById('overlay-root') ?? document.body).appendChild(this.scrim);
  }

  get isOpen(): boolean { return !this.scrim.hidden; }

  setTitle(title: string): void {
    setText(this.title, title);
    this.frame.setAttribute('aria-label', title);
  }

  open(focus?: HTMLElement): void {
    if (this.isOpen) return;
    this.lastFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (this.scrim.nextElementSibling) this.scrim.parentElement?.append(this.scrim);
    this.scrim.hidden = false;
    openCount++;
    (focus ?? this.frame).focus();
  }

  close(): void {
    if (!this.isOpen) return;
    this.scrim.hidden = true;
    openCount = Math.max(0, openCount - 1);
    this.onClose?.();
    this.lastFocus?.focus();
    this.lastFocus = null;
    if (openCount && (document.activeElement === document.body || this.scrim.contains(document.activeElement))) Array.from(document.querySelectorAll<HTMLElement>('.ui-scrim:not([hidden]) > .ui-dialog')).pop()?.focus();
  }
}
