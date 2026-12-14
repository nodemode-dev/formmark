import { api } from '../../io/api';
import { commands } from '../commands';
import { Dialog } from '../dialogs';
import { el, q, setText } from '../dom';
import { notice, noticeError } from '../notice';
import { projectStore } from '../project-store';

type Field = [string, string, 'text' | 'number' | 'list'];

const SECTIONS: Array<[string, Field[]]> = [
  ['Names', [['familyName', 'Family name', 'text'], ['styleName', 'Style name', 'text'], ['styleMapFamilyName', 'Style map family', 'text'], ['styleMapStyleName', 'Style map style (regular, italic, bold, bold italic)', 'text'],
    ['openTypeNameDesigner', 'Designer', 'text'], ['openTypeNameDesignerURL', 'Designer URL', 'text'], ['openTypeNameManufacturer', 'Manufacturer', 'text'], ['openTypeNameManufacturerURL', 'Manufacturer URL', 'text'],
    ['copyright', 'Copyright', 'text'], ['trademark', 'Trademark', 'text'], ['openTypeNameLicense', 'Licence', 'text'], ['openTypeNameLicenseURL', 'Licence URL', 'text'], ['openTypeNameDescription', 'Description', 'text']]],
  ['Version and classes', [['versionMajor', 'Version major', 'number'], ['versionMinor', 'Version minor', 'number'], ['openTypeOS2WeightClass', 'Weight class (100 to 900)', 'number'], ['openTypeOS2WidthClass', 'Width class (1 to 9)', 'number']]],
  ['Metrics', [['unitsPerEm', 'Units per em', 'number'], ['ascender', 'Ascender', 'number'], ['descender', 'Descender', 'number'], ['xHeight', 'x-height', 'number'], ['capHeight', 'Cap height', 'number'], ['openTypeHheaLineGap', 'Line gap', 'number']]],
  ['OS/2 and hhea', [['openTypeOS2TypoAscender', 'Typo ascender', 'number'], ['openTypeOS2TypoDescender', 'Typo descender', 'number'], ['openTypeOS2TypoLineGap', 'Typo line gap', 'number'], ['openTypeOS2WinAscent', 'Win ascent', 'number'], ['openTypeOS2WinDescent', 'Win descent', 'number'], ['openTypeHheaAscender', 'hhea ascender', 'number'], ['openTypeHheaDescender', 'hhea descender', 'number']]],
  ['Italic, underline and stems', [['italicAngle', 'Italic angle', 'number'], ['postscriptUnderlinePosition', 'Underline position', 'number'], ['postscriptUnderlineThickness', 'Underline thickness', 'number'], ['postscriptStemSnapH', 'Horizontal stems (like 80 92)', 'list'], ['postscriptStemSnapV', 'Vertical stems', 'list']]],
];

class FontInfoDialog extends Dialog {
  private readonly inputs = new Map<string, HTMLInputElement>();
  private readonly status = el('<p class="ui-note" aria-live="polite"></p>');
  private values: Record<string, unknown> = {};
  constructor() {
    super('Font Info', 'fontinfo');
    for (const [title, fields] of SECTIONS) {
      const sec = el(`<section class="ui-fontinfo-section"><h3 class="ui-insp-head">${title}</h3><div class="ui-fontinfo-grid"></div></section>`);
      const grid = q(sec, '.ui-fontinfo-grid');
      for (const [key, label, kind] of fields) {
        const f = el(`<label class="ui-field">${label}<input class="ui-input" name="${key}" autocomplete="off" spellcheck="false"${kind === 'number' ? ' inputmode="decimal"' : ''}></label>`);
        const input = q<HTMLInputElement>(f, 'input');
        this.inputs.set(key, input);
        grid.append(f);
      }
      if (title === 'OS/2 and hhea') sec.append(el('<div class="ui-insp-buttons"><button class="ui-btn" type="button" data-sync>Set OS/2 and hhea from the metrics</button></div>'));
      this.body.append(sec);
    }
    this.body.append(this.status);
    const done = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Done</button>');
    this.foot.append(done);
    done.addEventListener('click', () => this.close());
    this.body.addEventListener('change', (e) => { const t = e.target as HTMLInputElement; if (t.name) void this.save(t); });
    this.body.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target instanceof HTMLInputElement) { e.preventDefault(); e.target.blur(); } });
    this.body.addEventListener('click', (e) => { if ((e.target as HTMLElement).closest('[data-sync]')) void this.sync(); });
  }
  async show(): Promise<void> {
    try {
      const r = await api.run('font.get_info', {}) as { result: { info: Record<string, unknown> } };
      this.values = r.result.info;
    } catch (err) { noticeError(err); return; }
    for (const [key, input] of this.inputs) {
      const v = this.values[key];
      input.value = Array.isArray(v) ? v.join(' ') : v === undefined || v === null ? '' : String(v);
    }
    setText(this.status, '');
    this.open(this.inputs.get('familyName'));
  }
  private async save(input: HTMLInputElement): Promise<void> {
    try {
      await api.run('font.set_info', { field: input.name, value: input.value });
      setText(this.status, `Saved ${input.name}.`);
    } catch (err) { noticeError(err); }
  }
  private async sync(): Promise<void> {
    try {
      const r = await api.run('font.set_metrics', { sync: true }) as { result: Record<string, number> };
      for (const [k, v] of Object.entries(r.result)) { const i = this.inputs.get(k); if (i && v !== null && v !== undefined) i.value = String(v); }
      notice('OS/2 and hhea now match the metrics; win ascent and descent cover the tallest and lowest glyphs.', 'ok');
    } catch (err) { noticeError(err); }
  }
}

let dialog: FontInfoDialog | null = null;
commands.add({
  id: 'font.info_dialog', title: 'Font Info...', summary: 'Names, designer and licence, version, weight and width classes, vertical metrics with OS/2 and hhea in step, italic angle, underline and stems.', icon: 'info', group: 'Font', keys: 'Mod+Alt+I',
  enabled: () => projectStore.doc.open && projectStore.doc.kind === 'font', run: () => { dialog ??= new FontInfoDialog(); void dialog.show(); },
});
