import { commands } from './commands';
import { desktopEntry, onDesktopEntry, setDesktopEntry } from './desktop-entry';
import { Dialog } from './dialogs';
import { el, escapeHtml, q, setAttr, setHidden, setText } from './dom';
import { THEMES } from './theme-list';
import { DEFAULT_ACCENT, readLook, setLook, shownAccent } from './themes';
import { clampScale, readScale, setScale, UI_SCALE_EVENT, UI_SCALE_MAX, UI_SCALE_MIN, UI_SCALE_PRESETS, UI_SCALE_STEP } from './ui-scale';

const pct = (scale: number): string => `${Math.round(scale * 100)}%`;

class SettingsDialog {
  private readonly dialog = new Dialog('Preferences', 'settings');
  private readonly presets: HTMLButtonElement[] = [];
  private readonly range: HTMLInputElement;
  private readonly readout: HTMLElement;
  private readonly swatches: HTMLButtonElement[] = [];
  private readonly accent: HTMLInputElement;
  private readonly appMenu: HTMLElement;
  private readonly appMenuBox: HTMLInputElement;

  constructor() {
    const looks = Object.entries(THEMES).map(([id, t]) =>
      `<button class="ui-swatch" type="button" data-look="${id}" aria-pressed="false" title="${escapeHtml(t.label)}">` +
      `<i style="background:${t.vars['--bg-secondary']}"></i><span>${escapeHtml(t.label)}</span></button>`).join('');
    const presets = UI_SCALE_PRESETS.map((v) => `<button class="ui-btn" type="button" data-scale="${v}" aria-pressed="false">${pct(v)}</button>`).join('');
    this.dialog.body.append(el(
      `<div class="ui-settings-body">` +
      `<section class="ui-settings-section"><span class="ui-settings-head">Interface size</span>` +
      `<div class="ui-seg">${presets}</div>` +
      `<label class="ui-row">Custom<input type="range" min="${UI_SCALE_MIN}" max="${UI_SCALE_MAX}" step="${UI_SCALE_STEP}" aria-label="Interface size"><output></output></label>` +
      `<span class="ui-field-note">Changes the size of the whole interface. The canvas zoom is separate.</span></section>` +
      `<section class="ui-settings-section"><span class="ui-settings-head">Theme</span><div class="ui-swatches">${looks}</div>` +
      `<label class="ui-row">Accent<input type="color" aria-label="Accent color"><button class="ui-btn" type="button" data-accent-reset>Default gold</button></label></section>` +
      `<section class="ui-settings-section" data-app-menu hidden><span class="ui-settings-head">Desktop</span>` +
      `<label class="ui-check"><input type="checkbox">Add to the applications menu (AppImage)</label></section>` +
      `</div>`));
    const body = this.dialog.body;
    body.querySelectorAll<HTMLButtonElement>('[data-scale]').forEach((b) => {
      this.presets.push(b);
      b.addEventListener('click', () => void setScale(Number(b.dataset.scale)));
    });
    this.range = q<HTMLInputElement>(body, 'input[type="range"]');
    this.readout = q(body, 'output');
    this.range.addEventListener('input', () => setText(this.readout, pct(clampScale(Number(this.range.value)))));
    this.range.addEventListener('change', () => void setScale(Number(this.range.value)));
    body.querySelectorAll<HTMLButtonElement>('[data-look]').forEach((b) => {
      this.swatches.push(b);
      b.addEventListener('click', () => setLook({ theme: b.dataset.look ?? '' }));
    });
    this.accent = q<HTMLInputElement>(body, 'input[type="color"]');
    this.accent.addEventListener('change', () => setLook({ accent: this.accent.value }));
    q(body, '[data-accent-reset]').addEventListener('click', () => setLook({ accent: DEFAULT_ACCENT }));
    this.appMenu = q(body, '[data-app-menu]');
    this.appMenuBox = q<HTMLInputElement>(this.appMenu, 'input');
    this.appMenuBox.addEventListener('change', () => void setDesktopEntry(this.appMenuBox.checked));
    document.addEventListener(UI_SCALE_EVENT, () => this.paintScale());
    document.addEventListener('formmark:look', () => this.paintLook());
    onDesktopEntry(() => this.paintDesktop());
  }

  open(): void {
    this.paintScale();
    this.paintLook();
    this.paintDesktop();
    this.dialog.open();
  }

  private paintScale(): void {
    const scale = readScale();
    for (const b of this.presets) setAttr(b, 'aria-pressed', String(Math.abs(Number(b.dataset.scale) - scale) < 0.001));
    if (this.range.value !== String(scale)) this.range.value = String(scale);
    setText(this.readout, pct(scale));
  }

  private paintLook(): void {
    const look = readLook();
    for (const b of this.swatches) setAttr(b, 'aria-pressed', String(b.dataset.look === look.theme));
    const shown = shownAccent(look);
    if (this.accent.value !== shown) this.accent.value = shown;
  }

  private paintDesktop(): void {
    const status = desktopEntry();
    setHidden(this.appMenu, !status?.appimage);
    this.appMenuBox.checked = !!status?.enabled;
  }
}

let settings: SettingsDialog | null = null;

export function openSettings(): void {
  settings ??= new SettingsDialog();
  settings.open();
}

commands.add({
  id: 'app.settings',
  title: 'Preferences',
  summary: 'Interface size, theme and accent, and whether FormMark is in the applications menu when run as an AppImage.',
  icon: 'settings',
  group: 'File',
  keys: 'Mod+,',
  run: openSettings,
});
