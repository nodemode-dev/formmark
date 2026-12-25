import { api } from '../../io/api';
import { live } from '../../io/live';
import { runAsking } from '../ask';
import { commands } from '../commands';
import { Dialog } from '../dialogs';
import { onAndroid, saveFolderToDevice, saveToDevice, shareFromDevice } from '../android';
import { el, escapeHtml, patchList, q, setHidden, setText } from '../dom';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';

const FONT_FORMATS: Array<[string, string]> = [['otf', 'OTF (CFF)'], ['ttf', 'TTF'], ['variable', 'Variable TTF'], ['cff2', 'Variable OTF (CFF2)'], ['woff2', 'WOFF2'], ['woff', 'WOFF']];
const SFD_BDF_EOT: Array<[string, string]> = [['sfd', 'SFD source'], ['bdf', 'BDF bitmaps'], ['eot', 'EOT']];
const SOURCE_FORMATS: Array<[string, string]> = [['ufo', 'UFO 3 and designspace'], ['glyphs', '.glyphs file (version 3)'], ['vfj', 'VFJ']];
const ICON_FORMATS: Array<[string, string]> = [['svg', 'SVG'], ['png', 'PNG'], ['webp', 'WebP'], ['jpg', 'JPEG'], ['pdf', 'PDF'], ['ico', 'ICO'], ['icns', 'ICNS'], ['xcode', 'Xcode asset catalogue'], ['android', 'Android vectors'],
  ['adaptive', 'Android adaptive icon'], ['sfsymbols', 'SF Symbols'], ['ts', 'TypeScript'], ['react', 'React'], ['vue', 'Vue'], ['svelte', 'Svelte'], ['sprite', 'SVG sprite'], ['web', 'Web favicons']];

const KEPT = 'The files that were already in the folder were kept, and the new ones of those names were not written';

interface Result { folder: string; files: string[]; notes?: string[]; warnings?: string[]; icons?: number; zip?: string }

class BuildDialog extends Dialog {
  constructor(private readonly mode: 'font' | 'icons' | 'export') {
    super(mode === 'font' ? 'Build Font' : mode === 'icons' ? 'Build Icon Font' : 'Export Icons', mode === 'export' ? 'export' : 'build');
    const checks = (list: Array<[string, string]>, on: string[]): string => `<div class="ui-build-formats">${list.map(([v, t]) => `<label class="ui-check"><input type="checkbox" data-fmt="${v}"${on.includes(v) ? ' checked' : ''}>${t}</label>`).join('')}</div>`;
    const body = mode === 'font'
      ? `${checks(FONT_FORMATS, ['otf', 'ttf', 'woff2'])}<label class="ui-check"><input type="checkbox" name="bvarc">Keep variable components in the variable TTF (VARC table)</label><label class="ui-field">Hinting<select class="ui-input" name="bhinter"><option value="none">None</option><option value="ttfautohint">ttfautohint for TTF (otfautohint for OTF)</option><option value="formmark">FormMark TrueType hints for TTF (otfautohint for OTF)</option></select></label><label class="ui-check"><input type="checkbox" name="bdownload">Download FormMark's checked ttfautohint if TrueType hinting needs it</label>
<label class="ui-field">Colour layers<select class="ui-input" name="bcolour"><option value="none">None</option><option value="colr0">COLR v0</option><option value="colr1">COLR v1</option></select></label>
<div class="ui-build-formats">${SFD_BDF_EOT.map(([v, t]) => `<label class="ui-check"><input type="checkbox" data-xfmt="${v}">${t}</label>`).join('')}</div>
<div class="ui-build-formats">${SOURCE_FORMATS.map(([v, t]) => `<label class="ui-check"><input type="checkbox" data-xfmt="${v}">${t}</label>`).join('')}</div><label class="ui-field">BDF sizes (px)<input class="ui-input" name="bsizes" value="12, 16, 24" spellcheck="false"></label>`
      : mode === 'icons'
        ? `<label class="ui-field">CSS class prefix<input class="ui-input" name="bprefix" value="icon"></label><label class="ui-field">Colour layers<select class="ui-input" name="bcolour"><option value="colr0">COLR v0</option><option value="colr1">COLR v1</option><option value="none">None</option></select></label><label class="ui-check"><input type="checkbox" name="bsvg">Add an SVG table</label>`
        : `${checks(ICON_FORMATS, ['svg'])}<div class="ui-fontinfo-grid"><label class="ui-field">From<select class="ui-input" name="esource"><option value="project">This project</option><option value="basket">The export basket</option></select></label>
<label class="ui-field">Preset<select class="ui-input" name="epreset"><option value="">None</option></select></label><label class="ui-field">Sizes (px)<input class="ui-input" name="esizes" value="24"></label><label class="ui-field">Scales<input class="ui-input" name="escales" value="1"></label>
<label class="ui-field">Prefix<input class="ui-input" name="eprefix"></label><label class="ui-field">Suffix<input class="ui-input" name="esuffix"></label><label class="ui-field">Names<select class="ui-input" name="ecase"><option value="kebab">kebab-case</option><option value="snake">snake_case</option><option value="camel">camelCase</option><option value="pascal">PascalCase</option><option value="keep">as drawn</option></select></label>
<label class="ui-field">Colour<input class="ui-input" name="ecolour" value="#000000"></label><label class="ui-field">At a place on the axes<input class="ui-input" name="eplace" placeholder="Weight=600"></label></div><label class="ui-check"><input type="checkbox" name="ezip">Zip the result</label><label class="ui-field">Save these settings as a preset<input class="ui-input" name="epname" placeholder="Name"></label>`;
    this.body.append(el(`<div class="ui-metrics-form">${body}<label class="ui-field">Folder (blank for FormMark's builds folder)<input class="ui-input" name="bfolder" spellcheck="false"></label>
<p class="ui-note ui-build-stage" aria-live="polite"></p><button class="ui-btn" type="button" data-saveall hidden>Save All to This Device...</button><div class="ui-build-files" role="list"></div></div>`));
    const go = el<HTMLButtonElement>(`<button class="ui-btn ui-btn-primary" type="button">${mode === 'export' ? 'Export' : 'Build'}</button>`);
    this.foot.append(go);
    go.addEventListener('click', () => void this.run(go));
    if (onAndroid()) for (const name of ['bdownload', 'bfolder']) this.body.querySelector<HTMLInputElement>(`[name="${name}"]`)?.closest('label')?.setAttribute('hidden', '');
    this.body.addEventListener('click', (e) => {
      const t = e.target as HTMLElement;
      const saved = t.closest<HTMLElement>('[data-save]')?.dataset.save;
      const shared = t.closest<HTMLElement>('[data-share]')?.dataset.share;
      const all = t.closest<HTMLElement>('[data-saveall]')?.dataset.folder;
      if (saved) { void saveToDevice(saved); return; }
      if (shared) { void shareFromDevice(shared); return; }
      if (all) { void saveFolderToDevice(all); return; }
      const p = t.closest<HTMLElement>('[data-install]')?.dataset.install;
      if (p) void api.run('build.install', { path: p }).then((r) => setText(q(this.body, '.ui-build-stage'), `Installed ${(r as { result: { name: string } }).result.name} for testing.`), noticeError);
    });
    live.on('build', (m) => { if (!this.scrim.hidden) setText(q(this.body, '.ui-build-stage'), String(m.stage ?? '')); });
  }

  show(): void {
    this.open();
    if (this.mode === 'font') void api.run('font.hinting', {}).then((r) => {
      const h = (r as { result: { otf: boolean; ttf: boolean } }).result;
      const pick = q<HTMLSelectElement>(this.body, '[name="bhinter"]');
      if (pick.value === 'none' && (h.otf || h.ttf)) pick.value = 'ttfautohint';
    }, () => undefined);
    if (this.mode === 'font') void Promise.all([api.run('build.validate', {}), api.run('build.hinters', {})]).then(([v, h]) => {
      const val = (v as { result: { errors: Array<{ text: string }>; warnings: Array<{ text: string }> } }).result;
      const hin = (h as { result: { otfautohint: { available: boolean }; ttfautohint: { available: boolean; downloadable: boolean } } }).result;
      const tt = hin.ttfautohint.available ? 'ttfautohint ready' : hin.ttfautohint.downloadable ? 'ttfautohint can be downloaded' : 'ttfautohint not published for this computer yet';
      const head = val.errors.length ? `Fix first: ${val.errors.map((e) => e.text).slice(0, 4).join(' ')}` : val.warnings.length ? `${val.warnings.length} things the build will fix, such as: ${val.warnings[0].text}` : 'The project is ready to build.';
      setText(q(this.body, '.ui-build-stage'), `${head} Hinting: ${hin.otfautohint.available ? 'otfautohint ready' : 'otfautohint missing'}, ${tt}, FormMark TrueType hints ready.`);
    }, () => undefined);
    if (this.mode === 'export') void api.run('export.presets', {}).then((r) => {
      const sel = q<HTMLSelectElement>(this.body, '[name="epreset"]');
      const names = Object.keys((r as { result: { presets: Record<string, unknown> } }).result.presets);
      patchList(sel, ['', ...names], { key: (n) => n || '-', create: (n) => el(`<option value="${escapeHtml(n)}">${n ? escapeHtml(n) : 'None'}</option>`), update: () => undefined });
    }, () => undefined);
  }

  private v(name: string): string { return q<HTMLInputElement>(this.body, `[name="${name}"]`).value.trim(); }
  private on(name: string): boolean { return q<HTMLInputElement>(this.body, `[name="${name}"]`).checked; }
  private formats(): string { return [...this.body.querySelectorAll<HTMLInputElement>('[data-fmt]:checked')].map((b) => b.dataset.fmt).join(','); }

  private async buildFont(): Promise<{ result: Result }> {
    const extra = [...this.body.querySelectorAll<HTMLInputElement>('[data-xfmt]:checked')].map((b) => b.dataset.xfmt ?? '');
    const all: Result = { folder: this.v('bfolder'), files: [], notes: [], warnings: [] };
    const take = (r: unknown): void => {
      if (r === null) { all.notes!.push(KEPT); return; }
      const got = (r as { result: Result }).result;
      all.folder = all.folder || got.folder;
      all.files.push(...got.files);
      all.notes!.push(...(got.notes ?? []));
      all.warnings!.push(...(got.warnings ?? []));
    };
    const hinter = this.v('bhinter');
    if (this.formats() || !extra.length) take(await runAsking('build.font', { formats: this.formats(), folder: all.folder, hint: hinter !== 'none', hinter, download: this.on('bdownload'), colour: this.v('bcolour'), varc: this.on('bvarc') }));
    for (const x of extra) {
      const more = x === 'bdf' ? { sizes: this.v('bsizes') } : x === 'eot' ? { hint: hinter === 'ttfautohint', download: this.on('bdownload'), ttf: !this.formats().split(',').includes('ttf') } : {};
      take(await runAsking(`export.${x}`, { folder: all.folder, ...more }));
    }
    return { result: all };
  }

  private async run(go: HTMLButtonElement): Promise<void> {
    go.disabled = true;
    setText(q(this.body, '.ui-build-stage'), 'Starting');
    try {
      let r: unknown;
      if (this.mode === 'font') r = await this.buildFont();
      else if (this.mode === 'icons') r = await runAsking('build.iconfont', { folder: this.v('bfolder'), prefix: this.v('bprefix') || 'icon', colour: this.v('bcolour'), svg: this.on('bsvg') });
      else {
        const list = (s: string): number[] => s.split(/[\s,]+/).map(Number).filter((n) => n > 0);
        const options = { sizes: list(this.v('esizes')), scales: list(this.v('escales')), prefix: this.v('eprefix'), suffix: this.v('esuffix'), case: this.v('ecase'), colour: this.v('ecolour'), zip: this.on('ezip') };
        if (this.v('epname')) await api.run('export.preset', { name: this.v('epname'), formats: this.formats(), options: JSON.stringify(options) });
        const place = this.v('eplace') ? { location: this.v('eplace') } : {};
        r = await runAsking('export.icons', this.v('epreset') ? { preset: this.v('epreset'), source: this.v('esource'), folder: this.v('bfolder'), ...place } : { formats: this.formats(), source: this.v('esource'), folder: this.v('bfolder'), options: JSON.stringify(options), ...place });
      }
      const res = r === null ? { folder: '', files: [], notes: [KEPT] } : (r as { result: Result }).result;
      let verified = '';
      if (this.mode !== 'export' && res.files.some((f) => /\.(otf|ttf|woff2?)$/.test(f))) {
        const v = await api.run('build.verify', { paths: res.folder }) as { result: { ok: boolean; fonts: Array<{ ok: boolean }> } };
        verified = v.result.ok ? `All ${v.result.fonts.length} fonts reopen and round trip through TTX` : `${v.result.fonts.filter((f) => !f.ok).length} fonts failed to round trip`;
      }
      setText(q(this.body, '.ui-build-stage'), [!res.files.length && res.notes?.includes(KEPT) ? '' : onAndroid() ? `${res.files.length} file${res.files.length === 1 ? '' : 's'} ready. Save them to this device, or only FormMark can see them` : `${res.files.length} files in ${res.folder}`, verified, ...(res.notes ?? []), ...(res.warnings ?? []).slice(0, 5)].filter(Boolean).join('. '));
      const saveAll = q<HTMLButtonElement>(this.body, '[data-saveall]');
      saveAll.dataset.folder = res.folder;
      setHidden(saveAll, !onAndroid());
      const acts = (f: string): string => onAndroid()
        ? `<span class="ui-build-file-acts"><button class="ui-btn" type="button" data-save="${escapeHtml(f)}">Save...</button><button class="ui-btn" type="button" data-share="${escapeHtml(f)}">Share...</button></span>`
        : /\.(otf|ttf)$/.test(f) ? `<button class="ui-btn" type="button" data-install="${escapeHtml(f)}">Install for testing</button>` : '';
      patchList(q(this.body, '.ui-build-files'), res.files.slice(0, 60), {
        key: (f) => f,
        create: (f) => el(`<div class="ui-build-file" role="listitem"><span>${escapeHtml(f.split(/[\\/]/).pop() ?? f)}</span>${acts(f)}</div>`),
        update: () => undefined,
      });
    } catch (err) { setText(q(this.body, '.ui-build-stage'), ''); noticeError(err); }
    go.disabled = false;
    go.focus();
  }
}

const dialogs = new Map<string, BuildDialog>();
const open = (mode: 'font' | 'icons' | 'export'): void => { if (!dialogs.has(mode)) dialogs.set(mode, new BuildDialog(mode)); dialogs.get(mode)!.show(); };
commands.add(
  { id: 'build.font_dialog', title: 'Build Font...', summary: 'Build OTF, TTF, variable fonts, WOFF and WOFF2, with hinting and colour tables, after checking the project, and export SFD sources, BDF bitmaps or EOT, or UFO, .glyphs and VFJ sources with a report of anything the format cannot carry.', icon: 'save', group: 'File', keys: 'Mod+B', enabled: () => projectStore.doc.open && projectStore.doc.kind === 'font', run: () => open('font') },
  { id: 'build.iconfont_dialog', title: 'Build Icon Font...', summary: 'Build the icon set as an icon font with stable code points, CSS, JSON and a cheatsheet.', icon: 'save', group: 'File', keys: 'Mod+Alt+B', enabled: () => projectStore.doc.open && projectStore.doc.kind === 'icons', run: () => open('icons') },
  { id: 'export.icons_dialog', title: 'Export Icons...', summary: 'Export icons as SVG, PNG and other images, app icon sets for Xcode and Android, SF Symbols, code components, a sprite or web favicons.', icon: 'save', group: 'File', keys: 'Mod+Shift+E', enabled: () => projectStore.doc.open, run: () => open('export') },
);
