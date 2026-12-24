import { api } from '../../io/api';
import { commands } from '../commands';
import { el, q, setAttr, setHidden, setText, store, stored } from '../dom';
import { axesOf, locationText } from '../font/masters';
import { projectStore } from '../project-store';
import { contextGlyphs } from './context';
import { attrs, type Editor, Pool } from './editor';
import { pathD } from './geometry';
import { drawnAt, type LiveModel, normalised, type Place, withOutline } from './live-model';
import type { Variation } from './variation-state';

const KEY = 'formmark.variationStrip';
const TEXT_KEY = 'formmark.variationText';
const STEPS = 7;
const MOST = 40;
const ROOM = 0.08;
const SAMPLE = 'Hamburgefonstiv';

const MARKUP = `<div class="ui-vstrip" role="group" aria-label="Variation preview" hidden><div class="ui-vstrip-bar">
<div class="ui-seg"><button class="ui-btn" type="button" data-show="text" aria-pressed="true" title="The text at the place on the axes">Text</button><button class="ui-btn" type="button" data-show="steps" aria-pressed="false" title="This glyph in seven steps along the line on the map">Steps</button></div>
<label class="ui-vstrip-text"><span class="ui-sr-only">Preview text</span><input class="ui-input" name="vtext" maxlength="120" autocomplete="off" spellcheck="false" placeholder="Text, or /a/b for glyphs by name"></label>
<span class="ui-vstrip-at" aria-live="off"></span><button class="ui-btn" type="button" data-act="close">Close</button></div>
<svg class="ui-vstrip-svg" aria-hidden="true" preserveAspectRatio="xMidYMid meet"><g></g></svg></div>`;

interface Placed { d: string; x: number; width: number }

export interface Strip { steps(): boolean; open(): boolean; toggle(): void; paint(): void }

export function mountVariationStrip(ed: Editor, variation: Variation, live: LiveModel, changed: () => void): Strip {
  const root = el(MARKUP);
  ed.stage.append(root);
  const view = q<SVGSVGElement>(root, '.ui-vstrip-svg');
  const pool = new Pool(q<SVGGElement>(view, 'g'), 'path', 'ui-vstrip-glyph');
  const text = q<HTMLInputElement>(root, '[name="vtext"]');
  const note = q(root, '.ui-vstrip-at');
  let on = stored(KEY) === 'on';
  let steps = false;
  let frame = 0;
  let asked = '';
  const slow = new Map<string, { path: string; width: number }>();
  text.value = stored(TEXT_KEY) ?? '';

  const usable = (): boolean => on && axesOf().length > 0;
  const names = (): string[] => {
    const own = text.value.trim();
    const list = contextGlyphs(own || SAMPLE).after;
    const g = ed.glyph?.name;
    if (!own && g && !list.includes(g)) list.unshift(g);
    return list.slice(0, MOST);
  };

  const one = (name: string, at: Place): { d: string; width: number } | null => {
    const known = live.get(name);
    if (!known) return null;
    if (!known.live) return slow.has(name) ? { d: slow.get(name)!.path, width: slow.get(name)!.width } : null;
    const g = ed.glyph;
    const mine = g && g.name === name && !g.layer && !g.stroke ? withOutline(known, g.master, ed.contours, g.width) : known;
    const r = drawnAt(mine, normalised(live.axes, at));
    return { d: pathD(r.contours), width: r.width };
  };

  const askSlow = (list: string[]): void => {
    const need = list.filter((n) => live.get(n) && !live.get(n)!.live);
    const at = locationText(variation.at);
    const key = `${need.join(' ')}@${at}@${projectStore.doc.revision}`;
    if (!need.length || key === asked || variation.playing.size) return;
    asked = key;
    void api.run('interp.previews', { names: need.join(' '), location: at }).then((r) => {
      if (key !== asked) return;
      for (const [n, v] of Object.entries((r as { result: { glyphs: Record<string, { path: string; width: number }> } }).result.glyphs)) slow.set(n, v);
      paint();
    }, () => undefined);
  };

  const draw = (): void => {
    frame = 0;
    setHidden(root, !usable());
    if (!usable() || !ed.isOpen) return;
    const list = steps && ed.glyph ? [ed.glyph.name] : names();
    live.want(ed.glyph ? [...new Set([...list, ed.glyph.name])] : list);
    if (!steps) askSlow(list);
    const items: Placed[] = [];
    let x = 0;
    const add = (r: { d: string; width: number } | null): void => { if (r) { items.push({ d: r.d, x, width: r.width }); x += r.width; } };
    if (steps && ed.glyph) {
      for (let k = 0; k < STEPS; k++) {
        const t = k / (STEPS - 1);
        add(one(ed.glyph.name, Object.fromEntries(axesOf().map((a) => [a.name, variation.from[a.name] + (variation.to[a.name] - variation.from[a.name]) * t]))));
      }
    } else for (const n of list) add(one(n, variation.at));
    pool.begin();
    for (const i of items) attrs(pool.take(), { d: i.d || 'M0 0', transform: `translate(${i.x} 0)` });
    pool.end();
    const top = ed.ascender, tall = ed.ascender - ed.descender;
    const wide = steady(Math.max(x, tall));
    attrs(view, { viewBox: `${-tall * ROOM} ${-top - tall * ROOM} ${wide + tall * ROOM * 2} ${tall * (1 + ROOM * 2)}` });
    setText(note, steps ? 'From one end of the line to the other' : locationText(Object.fromEntries(Object.entries(variation.at).map(([k, v]) => [k, Math.round(v)]))));
  };
  let widest = 0;
  const steady = (w: number): number => { widest = variation.playing.size ? Math.max(widest, w) : w; return widest; };
  const paint = (): void => { if (!frame) frame = requestAnimationFrame(draw); };

  const toggle = (): void => { on = !on; store(KEY, on ? 'on' : 'off'); draw(); changed(); };
  root.addEventListener('click', (e) => {
    const b = (e.target as HTMLElement).closest<HTMLElement>('[data-show], [data-act]');
    if (!b) return;
    if (b.dataset.act) { toggle(); return; }
    steps = b.dataset.show === 'steps';
    root.querySelectorAll<HTMLElement>('[data-show]').forEach((x) => setAttr(x, 'aria-pressed', String((x.dataset.show === 'steps') === steps)));
    text.disabled = steps;
    paint();
    changed();
  });
  text.addEventListener('input', () => { store(TEXT_KEY, text.value); paint(); });
  text.addEventListener('keydown', (e) => e.stopPropagation());
  ed.onRender((what) => { if (what.has('glyph')) paint(); });
  variation.onChange(paint);
  live.onChange(paint);
  projectStore.onChange(({ kind }) => { if (kind === 'all' || kind === 'meta') paint(); });

  commands.add({
    id: 'canvas.variation_strip', title: 'Variation Preview', icon: 'play', group: 'View', enabled: () => ed.isOpen && axesOf().length > 0, checked: () => on,
    summary: 'Show a strip under the canvas with text at the chosen place on the axes, or this glyph in steps from one place to another, following every change as you make it.',
    run: toggle,
  });
  return { steps: () => steps && on, open: () => on, toggle, paint };
}
