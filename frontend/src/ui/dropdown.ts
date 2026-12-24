import { el, setAttr, setClass, setHidden, setText } from './dom';
import { icon } from './icons';
import { typingIn, whenNarrowed } from './typing';

const SKIP = ':not(.ui-dd-native):not([multiple]):not([size]):not([data-native])';
const PICK = `select${SKIP}`;
const LONG = 15;
const PAD = 4;
let count = 0;

/** Shows a native select as the app's own list: a button with the chosen label, and a card with the options, a tick on the
 * chosen one and a search field when the list is long. The select stays underneath and stays the truth: a choice sets its
 * value and fires its change event, and values, options or states set in code show on the button. */
export function enhanceSelect(select: HTMLSelectElement): void {
  const btn = el<HTMLButtonElement>(`<button class="ui-dd-btn" type="button" aria-haspopup="listbox" aria-expanded="false"><span class="ui-dd-label"></span>${icon('chevronDown')}</button>`);
  const words = btn.querySelector('.ui-dd-label');
  for (const c of Array.from(select.classList)) btn.classList.add(c);
  let pop: HTMLElement | null = null;
  let shut = (): void => undefined;

  const paint = (): void => {
    const chosen = select.selectedOptions[0];
    setText(words, chosen?.textContent ?? '');
    if (btn.disabled !== select.disabled) btn.disabled = select.disabled;
    setHidden(btn, !!select.hidden);
    if (btn.title !== select.title) btn.title = select.title;
    const name = select.getAttribute('aria-label') ?? select.labels?.[0]?.querySelector('span')?.textContent?.trim() ?? '';
    setAttr(btn, 'aria-label', [name, chosen?.textContent ?? ''].filter(Boolean).join(': '));
  };

  const open = (): void => {
    const total = select.options.length;
    const id = `ui-dd-${++count}`;
    const card = el(`<div class="ui-dd-pop">${total > LONG ? '<input class="ui-input ui-dd-search" type="search" placeholder="Search" aria-label="Search" spellcheck="false" autocomplete="off">' : ''}<div class="ui-dd-list" role="listbox" id="${id}" tabindex="-1"></div></div>`);
    const list = card.querySelector('.ui-dd-list') as HTMLElement;
    const search = card.querySelector<HTMLInputElement>('.ui-dd-search');
    const rows: Array<{ node: HTMLButtonElement; option: HTMLOptionElement; head: HTMLElement | null }> = [];
    let picked = 0;
    let typed = '';
    let typedAt = 0;
    const row = (option: HTMLOptionElement, head: HTMLElement | null): void => {
      if (option.hidden) return;
      const node = el<HTMLButtonElement>(`<button class="ui-dd-item" type="button" role="option" tabindex="-1"><span class="ui-dd-text"></span>${icon('check')}</button>`);
      setText(node.querySelector('.ui-dd-text'), option.textContent ?? '');
      const on = option.selected;
      setClass(node, 'is-chosen', on);
      setAttr(node, 'aria-selected', String(on));
      node.disabled = option.disabled;
      node.addEventListener('pointerenter', () => mark(shown().findIndex((r) => r.node === node), false));
      node.addEventListener('click', () => {
        close(true);
        if (select.value === option.value) return;
        select.value = option.value;
        select.dispatchEvent(new Event('input', { bubbles: true }));
        select.dispatchEvent(new Event('change', { bubbles: true }));
      });
      list.append(node);
      rows.push({ node, option, head });
    };
    for (const child of Array.from(select.children)) {
      if (child instanceof HTMLOptGroupElement) {
        const head = el('<div class="ui-dd-head" role="presentation"></div>');
        setText(head, child.label);
        list.append(head);
        for (const o of Array.from(child.children)) if (o instanceof HTMLOptionElement) row(o, head);
      } else if (child instanceof HTMLOptionElement) row(child, null);
    }
    const shown = (): typeof rows => rows.filter((r) => !r.node.hidden && !r.node.disabled);
    const mark = (n: number, scroll: boolean): void => {
      const all = shown();
      if (!all.length) return;
      picked = (n + all.length) % all.length;
      for (const r of rows) setClass(r.node, 'is-picked', r === all[picked]);
      if (scroll) all[picked].node.scrollIntoView({ block: 'nearest' });
    };
    const outside = (e: Event): void => { if (!card.contains(e.target as Node) && !btn.contains(e.target as Node) && !(e.type === 'scroll' && typingIn(card))) close(false); };
    const leave = (): void => close(false);
    const resized = whenNarrowed(leave, () => place());
    const close = (back: boolean): void => {
      if (pop !== card) return;
      pop = null;
      card.remove();
      setAttr(btn, 'aria-expanded', 'false');
      document.removeEventListener('pointerdown', outside, true);
      document.removeEventListener('scroll', outside, true);
      window.removeEventListener('resize', resized);
      window.removeEventListener('blur', leave);
      if (back && btn.isConnected) btn.focus({ preventScroll: true });
    };
    shut = () => close(true);
    search?.addEventListener('input', () => {
      const want = search.value.trim().toLowerCase();
      for (const r of rows) setHidden(r.node, !!want && !(r.option.textContent ?? '').toLowerCase().includes(want));
      for (const h of new Set(rows.map((r) => r.head))) if (h) setHidden(h, !rows.some((r) => r.head === h && !r.node.hidden));
      mark(0, true);
    });
    card.addEventListener('keydown', (e) => {
      e.stopPropagation();
      if (e.key === 'Escape' || e.key === 'Tab') { e.preventDefault(); close(true); return; }
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); mark(picked + (e.key === 'ArrowDown' ? 1 : -1), true); return; }
      if (e.key === 'Enter' || (e.key === ' ' && !search)) { e.preventDefault(); shown()[picked]?.node.click(); return; }
      if (search) return;
      if (e.key === 'Home' || e.key === 'End') { e.preventDefault(); mark(e.key === 'Home' ? 0 : -1, true); return; }
      if (e.key.length !== 1 || e.ctrlKey || e.metaKey || e.altKey) return;
      const now = performance.now();
      typed = now - typedAt < 700 ? typed + e.key.toLowerCase() : e.key.toLowerCase();
      typedAt = now;
      const hit = shown().findIndex((r) => (r.option.textContent ?? '').trim().toLowerCase().startsWith(typed));
      if (hit >= 0) mark(hit, true);
    });
    card.style.visibility = 'hidden';
    (document.getElementById('overlay-root') ?? document.body).append(card);
    pop = card;
    setAttr(btn, 'aria-expanded', 'true');
    setAttr(btn, 'aria-controls', id);
    const place = (): void => {
      const at = btn.getBoundingClientRect();
      card.style.minWidth = `${Math.round(at.width)}px`;
      const { width: w, height: h } = card.getBoundingClientRect();
      const below = at.bottom + PAD + h <= window.innerHeight - PAD;
      card.style.left = `${Math.round(Math.max(PAD, Math.min(at.left, window.innerWidth - w - PAD)))}px`;
      card.style.top = `${Math.round(below ? at.bottom + PAD : Math.max(PAD, Math.min(at.top - PAD - h, window.innerHeight - PAD - h)))}px`;
    };
    place();
    mark(Math.max(0, shown().findIndex((r) => r.option.selected)), true);
    card.style.visibility = '';
    (search ?? list).focus({ preventScroll: true });
    document.addEventListener('pointerdown', outside, true);
    document.addEventListener('scroll', outside, true);
    window.addEventListener('resize', resized);
    window.addEventListener('blur', leave);
  };

  const value = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value');
  Object.defineProperty(select, 'value', { configurable: true, get: () => value?.get?.call(select) as string, set: (v: string) => { value?.set?.call(select, v); paint(); } });
  select.addEventListener('change', paint);
  new MutationObserver(paint).observe(select, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['hidden', 'disabled', 'title', 'aria-label', 'label'] });
  btn.addEventListener('click', () => { if (pop) shut(); else open(); });
  btn.addEventListener('keydown', (e) => {
    if (!['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(e.key) || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === 'Enter' && !pop && btn.closest('form')) return;
    e.stopPropagation();
    if (e.key.startsWith('Arrow') && !pop) { e.preventDefault(); open(); }
  });
  if (select.name) btn.dataset.name = select.name;
  select.classList.add('ui-dd-native');
  select.tabIndex = -1;
  setAttr(select, 'aria-hidden', 'true');
  select.addEventListener('focus', () => btn.focus());
  select.after(btn);
  paint();
}

/** Every select in the window, those there now and any added later. One can opt out with data-native. */
export function enhanceAllSelects(): void {
  const within = (n: ParentNode): void => { for (const s of Array.from(n.querySelectorAll<HTMLSelectElement>(PICK))) enhanceSelect(s); };
  within(document);
  new MutationObserver((records) => {
    for (const r of records) for (const node of Array.from(r.addedNodes)) {
      if (!(node instanceof HTMLElement)) continue;
      if (node.matches(PICK)) enhanceSelect(node as HTMLSelectElement);
      else within(node);
    }
  }).observe(document.body, { childList: true, subtree: true });
}
