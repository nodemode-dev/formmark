import { api } from '../../io/api';
import { commands } from '../commands';
import { Dialog } from '../dialogs';
import { el, q, setText } from '../dom';
import { noticeError } from '../notice';
import { projectStore } from '../project-store';

class IconAxesDialog extends Dialog {
  constructor(private readonly kind: 'weight' | 'opsz') {
    super(kind === 'weight' ? 'Icon Weight Axis' : 'Icon Optical Sizes', 'small');
    const stroke = projectStore.doc.iconStyle?.stroke.width ?? 2;
    this.body.append(el(kind === 'weight'
      ? `<div class="ui-metrics-form"><p class="ui-insp-note">Live stroke icons get Light and Bold masters at these stroke widths, in grid cells; the set's ${stroke} stays the Regular at weight 400.</p>
<div class="ui-fontinfo-grid"><label class="ui-field">Light (weight 100)<input class="ui-input" name="wlight" inputmode="decimal" value="${Math.max(0.25, stroke / 2)}"></label><label class="ui-field">Bold (weight 900)<input class="ui-input" name="wbold" inputmode="decimal" value="${stroke * 1.75}"></label></div><p class="ui-note" aria-live="polite"></p></div>`
      : `<div class="ui-metrics-form"><p class="ui-insp-note">One master per pixel size; smaller sizes get heavier strokes so they hold up on screen.</p>
<label class="ui-field">Sizes<input class="ui-input" name="osizes" value="16, 20, 24"></label><label class="ui-field">Drawn for (the largest when blank)<input class="ui-input" name="obase" inputmode="decimal"></label><p class="ui-note" aria-live="polite"></p></div>`));
    const go = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="button">Make Masters</button>');
    this.foot.append(go);
    go.addEventListener('click', () => void this.make());
  }

  private async make(): Promise<void> {
    const v = (n: string): string => q<HTMLInputElement>(this.body, `[name="${n}"]`).value.trim();
    try {
      const r = this.kind === 'weight'
        ? await api.run('icon.weight_axis', { light: Number(v('wlight')), bold: Number(v('wbold')) })
        : await api.run('icon.optical_sizes', v('obase') ? { sizes: v('osizes'), base: Number(v('obase')) } : { sizes: v('osizes') });
      const res = (r as { result: { masters: string[]; check: { incompatible: number } } }).result;
      setText(q(this.body, '.ui-note'), `Masters: ${res.masters.join(', ')}. ${res.check.incompatible ? `${res.check.incompatible} icons need matching drawings.` : 'Every icon interpolates.'}`);
    } catch (err) { noticeError(err); }
  }
}

const icons = (): boolean => projectStore.doc.open && projectStore.doc.kind === 'icons';
commands.add(
  { id: 'icon.weight_axis_dialog', title: 'Weight Axis...', summary: 'One drawing at many stroke weights: Light and Bold masters for live stroke icons.', icon: 'settings', group: 'Icon', enabled: icons, run: () => new IconAxesDialog('weight').open() },
  { id: 'icon.optical_sizes_dialog', title: 'Optical Sizes...', summary: 'Masters for 16, 20 and 24 pixel icons from one set, heavier at small sizes.', icon: 'settings', group: 'Icon', enabled: icons, run: () => new IconAxesDialog('opsz').open() },
);
