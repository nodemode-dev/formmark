type Hb = typeof import('harfbuzzjs');
type Bidi = ReturnType<typeof import('bidi-js').default>;

export interface Placed { gid: number; x: number; y: number; cluster: number; rtl: boolean }
export interface Line { glyphs: Placed[]; width: number; rtl: boolean }

let hb: Hb | null = null;
let bidi: Bidi | null = null;
let loading: Promise<void> | null = null;

export function loadShaper(): Promise<void> {
  loading ??= Promise.all([import('harfbuzzjs'), import('bidi-js')]).then(([h, b]) => { hb = h; bidi = b.default(); });
  return loading;
}

export class ShapedFont {
  readonly upem: number;
  private readonly font: InstanceType<Hb['Font']>;

  constructor(bytes: Uint8Array, index = 0) {
    if (!hb) throw new Error('The shaper is not loaded.');
    const face = new hb.Face(new hb.Blob(bytes), index);
    this.font = new hb.Font(face);
    this.upem = face.upem || 1000;
  }

  glyphPath(gid: number): string { return this.font.glyphToPath(gid); }

  glyphName(gid: number): string { return this.font.glyphName(gid); }

  private run(text: string, start: number, end: number, rtl: boolean, features: string[], tracking: number): { glyphs: Placed[]; advance: number } {
    const h = hb!;
    const buf = new h.Buffer();
    buf.addText(text, start, end - start);
    buf.setDirection(rtl ? h.Direction.RTL : h.Direction.LTR);
    buf.guessSegmentProperties();
    h.shape(this.font, buf, features.filter((t) => /^-?[a-z0-9]{4}$/.test(t)).map((t) => new h.Feature(t.replace('-', ''), t.startsWith('-') ? 0 : 1)));
    let x = 0;
    const glyphs = buf.getGlyphInfosAndPositions().map((g) => {
      const out = { gid: g.codepoint, x: x + (g.xOffset ?? 0), y: g.yOffset ?? 0, cluster: g.cluster, rtl };
      x += (g.xAdvance ?? 0) + tracking;
      return out;
    });
    return { glyphs, advance: x };
  }

  shapeLine(text: string, tracking = 0, features: string[] = []): Line {
    if (!bidi || !text) return { glyphs: [], width: 0, rtl: false };
    const levels = bidi.getEmbeddingLevels(text);
    const runs: Array<{ start: number; end: number; level: number }> = [];
    for (let i = 0; i < text.length; i++) {
      const lv = levels.levels[i];
      const last = runs[runs.length - 1];
      if (last && last.level === lv) last.end = i + 1;
      else runs.push({ start: i, end: i + 1, level: lv });
    }
    const max = Math.max(...runs.map((r) => r.level));
    const odd = runs.map((r) => r.level).filter((l) => l % 2 === 1);
    const lowest = odd.length ? Math.min(...odd) : max + 1;
    let order = runs.map((_, i) => i);
    for (let lv = max; lv >= lowest; lv--) {
      const next: number[] = [];
      for (let i = 0; i < order.length;) {
        if (runs[order[i]].level >= lv) {
          let j = i;
          while (j < order.length && runs[order[j]].level >= lv) j++;
          next.push(...order.slice(i, j).reverse());
          i = j;
        } else { next.push(order[i]); i++; }
      }
      order = next;
    }
    const glyphs: Placed[] = [];
    let x = 0;
    for (const k of order) {
      const r = runs[k];
      const shaped = this.run(text, r.start, r.end, r.level % 2 === 1, features, tracking);
      for (const g of shaped.glyphs) glyphs.push({ ...g, x: x + g.x });
      x += shaped.advance;
    }
    return { glyphs, width: x, rtl: (levels.paragraphs[0]?.level ?? 0) % 2 === 1 };
  }
}
