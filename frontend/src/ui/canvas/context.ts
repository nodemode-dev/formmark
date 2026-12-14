import { projectStore } from '../project-store';
import { attrs, type Editor, svg } from './editor';

export function contextGlyphs(text: string): { before: string[]; after: string[] } {
  const byCode = new Map<number, string>();
  for (const g of projectStore.doc.glyphs ?? []) for (const u of g.unicodes) byCode.set(parseInt(u, 16), g.name);
  const at = text.indexOf('@');
  const names = (s: string): string[] => {
    const out: string[] = [];
    for (const word of s.split(/(\/[A-Za-z0-9_.-]+\s?)/).filter(Boolean)) {
      if (word.startsWith('/')) { out.push(word.slice(1).trim()); continue; }
      for (const ch of word) { const n = byCode.get(ch.codePointAt(0) ?? -1); if (n) out.push(n); }
    }
    return out;
  };
  return at < 0 ? { before: [], after: names(text) } : { before: names(text.slice(0, at)), after: names(text.slice(at + 1)) };
}

export function mountContext(ed: Editor): void {
  const paint = (): void => {
    const host = ed.layers.context;
    const g = ed.glyph;
    if (!g || !ed.context.trim()) { if (host.childElementCount) host.replaceChildren(); return; }
    const { before, after } = contextGlyphs(ed.context);
    const width = (n: string): number => projectStore.doc.glyphs?.find((x) => x.name === n)?.width ?? 0;
    const placed: Array<[string, number]> = [];
    let x = 0;
    for (let i = before.length - 1; i >= 0; i--) { x -= width(before[i]); placed.push([before[i], x]); }
    x = g.width;
    for (const n of after) { placed.push([n, x]); x += width(n); }
    projectStore.want(placed.map(([n]) => n));
    const nodes = Array.from(host.querySelectorAll('path'));
    placed.forEach(([n, at], i) => {
      let node = nodes[i];
      if (!node) { node = svg('path', { class: 'ui-context-glyph' }); host.appendChild(node); }
      const d = projectStore.preview(n)?.path;
      if (d !== undefined) attrs(node, { d: d || 'M0 0' });
      attrs(node, { transform: `translate(${at} 0)` });
      if (node.style.display) node.style.display = '';
    });
    for (let i = placed.length; i < nodes.length; i++) if (nodes[i].style.display !== 'none') nodes[i].style.display = 'none';
  };
  ed.onRender((what) => { if (what.has('context') || what.has('glyph')) paint(); });
  projectStore.onChange(({ kind }) => { if (ed.isOpen && (kind === 'previews' || kind === 'glyphs')) paint(); });
}
