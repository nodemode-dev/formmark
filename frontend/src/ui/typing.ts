const FIELD = 'input:not([type="checkbox"], [type="radio"], [type="range"], [type="button"], [type="color"], [type="file"]), textarea, select, [contenteditable="true"]';

export function typingIn(within: Node): HTMLElement | null {
  const at = document.activeElement;
  return at instanceof HTMLElement && at.matches(FIELD) && within.contains(at) ? at : null;
}

export function whenNarrowed(close: () => void, place: () => void): () => void {
  let wide = window.innerWidth;
  return () => {
    if (window.innerWidth === wide) { place(); return; }
    wide = window.innerWidth;
    close();
  };
}

window.addEventListener('resize', () => {
  const field = typingIn(document.body);
  if (field) requestAnimationFrame(() => { if (document.activeElement === field) field.scrollIntoView({ block: 'nearest', inline: 'nearest' }); });
});
