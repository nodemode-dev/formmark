import { api } from '../../io/api';
import { el, q, setAttr, setDisabled, setText } from '../dom';
import { noticeError } from '../notice';
import type { Editor } from './editor';

const SECTION = `<section class="ui-insp-section" data-part="trace"><h3 class="ui-insp-head">Background image</h3>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-tr="place">Place image</button><button class="ui-btn" type="button" data-tr="remove">Remove</button></div>
<label class="ui-row">Opacity<input type="range" name="bgopacity" min="0.05" max="1" step="0.05" value="0.35"></label>
<label class="ui-row">Size<input type="range" name="bgscale" min="0.25" max="2" step="0.05" value="1"></label>
<label class="ui-check" title="A locked image does not move with the select tool"><input type="checkbox" name="bglock" checked>Locked</label>
<h3 class="ui-insp-head">Trace</h3>
<div class="ui-insp-grid">
<label class="ui-insp-field" title="0 to 255: pixels darker than this are ink"><span>Threshold</span><input class="ui-input" name="tthreshold" inputmode="numeric" value="128" autocomplete="off"></label>
<label class="ui-insp-field" title="How far curves may stray from the image, in units; empty chooses from the image"><span>Tolerance</span><input class="ui-input" name="ttol" inputmode="decimal" placeholder="auto" autocomplete="off"></label>
<label class="ui-insp-field" title="A turn sharper than this many degrees becomes a corner"><span>Corner</span><input class="ui-input" name="tcorner" inputmode="decimal" value="40" autocomplete="off"></label>
<label class="ui-insp-field" title="Specks and holes smaller than this many square units are dropped; empty chooses from the em"><span>Min area</span><input class="ui-input" name="tarea" inputmode="decimal" placeholder="auto" autocomplete="off"></label>
</div>
<div class="ui-trace-colour"><label class="ui-check" title="Trace the pixels near a colour instead of the dark ones"><input type="checkbox" name="tbycolour">By colour</label><input type="color" name="tcolour" value="#000000" aria-label="Colour to trace"><label class="ui-insp-field" title="How far a pixel's colour may be from it, 0 to 441"><span>Spread</span><input class="ui-input" name="tspread" inputmode="decimal" value="48" autocomplete="off"></label></div>
<label class="ui-check"><input type="checkbox" name="tlines" checked>Straight lines</label>
<label class="ui-check"><input type="checkbox" name="textremes" checked>Points at extremes</label>
<label class="ui-check"><input type="checkbox" name="tinvert">Invert</label>
<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-tr="preview" aria-pressed="false">Preview</button><button class="ui-btn ui-btn-primary" type="button" data-tr="trace">Trace</button></div>
<p class="ui-insp-note" data-read="trace" aria-live="polite"></p>
<input type="file" accept="image/png,image/jpeg" hidden name="bgfile"></section>`;

export function mountTracePanel(ed: Editor): void {
  const insp = q(ed.section, '.ui-insp');
  const section = el(SECTION);
  q(insp, '[data-part="view"]').after(section);
  const input = (n: string): HTMLInputElement => q<HTMLInputElement>(section, `[name="${n}"]`);
  const button = (n: string): HTMLButtonElement => q<HTMLButtonElement>(section, `[data-tr="${n}"]`);
  const note = q(section, '[data-read="trace"]');
  const urls = new Map<string, string>();
  let previewing = false;
  let fetching = '';
  let timer = 0;
  let token = 0;

  const band = (): number => Math.max(1, ed.ascender - ed.descender);
  const controls = (): Array<HTMLButtonElement | HTMLInputElement> => [button('remove'), button('preview'), button('trace'), ...Array.from(section.querySelectorAll<HTMLInputElement>('input:not([type="file"])'))];

  const showPreview = (on: boolean): void => {
    previewing = on;
    setAttr(button('preview'), 'aria-pressed', String(on));
    if (!on) { token++; window.clearTimeout(timer); ed.preview(null); }
  };

  const sync = (): void => {
    const g = ed.glyph;
    const img = g?.image ?? null;
    for (const c of controls()) setDisabled(c, !img);
    if (!img) {
      if (ed.background) { ed.background = null; ed.invalidate('bg'); }
      if (previewing) showPreview(false);
      return;
    }
    const m = img.transformation ?? [1, 0, 0, 1, 0, 0];
    const w = img.width ?? 1, h = img.height ?? 1;
    const fields = { opacity: img.opacity ?? 0.35, locked: img.locked !== false, x: m[4], y: m[5], scale: (h * m[3]) / band(), ratio: w / Math.max(1, h), file: img.fileName };
    const url = urls.get(img.fileName);
    if (url) {
      const next = { url, ...fields };
      if (JSON.stringify(next) !== JSON.stringify(ed.background)) { ed.background = next; ed.invalidate('bg'); }
    } else if (fetching !== img.fileName) {
      fetching = img.fileName;
      void api.run('glyph.image', { name: g!.name, master: g!.master }).then((r) => {
        const got = (r as { result: { image: { dataUrl?: string; fileName: string } | null } }).result.image;
        if (got?.dataUrl) urls.set(got.fileName, got.dataUrl);
        fetching = '';
        sync();
      }, (err) => { fetching = ''; noticeError(err); });
    }
    const setv = (i: HTMLInputElement, v: string): void => { if (document.activeElement !== i && i.value !== v) i.value = v; };
    setv(input('bgopacity'), String(fields.opacity));
    setv(input('bgscale'), String(Math.round(fields.scale * 100) / 100));
    if (input('bglock').checked !== fields.locked) input('bglock').checked = fields.locked;
  };

  const params = (): Record<string, unknown> => {
    const g = ed.glyph!;
    const num = (n: string): number | undefined => { const v = input(n).value.trim().replace(',', '.'); const x = Number(v); return v && Number.isFinite(x) ? x : undefined; };
    const out: Record<string, unknown> = { name: g.name, master: g.master, threshold: Math.round(Math.max(0, Math.min(255, num('tthreshold') ?? 128))), corner: num('tcorner') ?? 40,
      lines: input('tlines').checked, extremes: input('textremes').checked, invert: input('tinvert').checked };
    const tol = num('ttol'), area = num('tarea');
    if (tol !== undefined && tol > 0) out.tolerance = tol;
    if (area !== undefined) out.min_area = area;
    if (input('tbycolour').checked) { out.colour = input('tcolour').value; out.spread = num('tspread') ?? 48; }
    return out;
  };

  const refresh = (): void => {
    window.clearTimeout(timer);
    if (!previewing || !ed.glyph?.image) return;
    timer = window.setTimeout(() => {
      if (!previewing) return;
      const mine = ++token;
      setText(note, 'Tracing a preview...');
      void api.run('glyph.trace_preview', params()).then((r) => {
        if (mine !== token || !previewing) return;
        const res = (r as { result: { svgPath: string; contours: number; onCurve: number } }).result;
        ed.preview(res.svgPath || null);
        setText(note, `Preview: ${res.contours} contour${res.contours === 1 ? '' : 's'}, ${res.onCurve} on-curve points.`);
      }, (err) => { if (mine === token) { setText(note, err instanceof Error ? err.message : String(err)); ed.preview(null); } });
    }, 120);
  };

  section.addEventListener('click', (e) => {
    const t = (e.target as HTMLElement).closest<HTMLElement>('[data-tr]');
    const g = ed.glyph;
    if (!t || !g) return;
    switch (t.dataset.tr) {
      case 'place': input('bgfile').click(); break;
      case 'remove': showPreview(false); void api.run('glyph.remove_image', { name: g.name, master: g.master }).then(() => ed.load(g.name), noticeError); break;
      case 'preview': showPreview(!previewing); if (previewing) refresh(); else setText(note, ''); break;
      case 'trace': {
        const p = params();
        setText(note, 'Tracing...');
        void api.run('glyph.trace', p).then((r) => {
          const res = (r as { result: { contours: number; onCurve: number } }).result;
          showPreview(false);
          setText(note, `Traced: ${res.contours} contour${res.contours === 1 ? '' : 's'}, ${res.onCurve} on-curve points.`);
          ed.sel.clear();
          void ed.load(g.name);
        }, (err) => { setText(note, ''); noticeError(err); });
        break;
      }
    }
  });
  input('bgfile').addEventListener('change', () => {
    const file = input('bgfile').files?.[0];
    const g = ed.glyph;
    input('bgfile').value = '';
    if (!file || !g) return;
    const reader = new FileReader();
    reader.onload = () => {
      setText(note, 'Placing the image...');
      void api.run('glyph.set_image', { name: g.name, master: g.master, image: String(reader.result) }).then(() => { setText(note, ''); void ed.load(g.name); }, (err) => { setText(note, ''); noticeError(err); });
    };
    reader.readAsDataURL(file);
  });
  input('bgopacity').addEventListener('input', () => { if (ed.background) { ed.background.opacity = Number(input('bgopacity').value); ed.invalidate('bg'); } });
  input('bgopacity').addEventListener('change', () => void ed.commitBackground({ opacity: Number(input('bgopacity').value) }));
  input('bgscale').addEventListener('input', () => { if (ed.background) { ed.background.scale = Number(input('bgscale').value); ed.invalidate('bg'); } });
  input('bgscale').addEventListener('change', () => void ed.commitBackground({ height: Math.round(Number(input('bgscale').value) * band() * 100) / 100 }));
  input('bglock').addEventListener('change', () => { if (ed.background) ed.background.locked = input('bglock').checked; void ed.commitBackground({ locked: input('bglock').checked }); });
  section.addEventListener('change', (e) => { if ((e.target as HTMLInputElement).name?.startsWith('t')) refresh(); });
  section.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.target as HTMLInputElement).name?.startsWith('t')) { e.preventDefault(); refresh(); } e.stopPropagation(); });

  let shown = '';
  ed.onRender((what) => {
    if (!what.has('glyph')) return;
    const name = ed.glyph?.name ?? '';
    if (name !== shown) { shown = name; showPreview(false); setText(note, ''); }
    sync();
  });
  sync();
}
