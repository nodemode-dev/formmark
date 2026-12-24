import type { CatalogueCommand, CommandParam } from '../io/catalogue';
import { systemPlaces } from '../io/device';
import { pathOf, setPath } from './android';
import { Dialog } from './dialogs';
import { el, q, setHidden, setText } from './dom';
import { madeBy, placeOf, type Place } from './param-places';
import type { Made } from './ready-files';

interface Row { box: HTMLElement; label: HTMLElement; input: HTMLInputElement; choose: HTMLButtonElement; note: HTMLElement; place: Place | null }

const NUMERIC = new Set(['number', 'integer', 'int', 'float']);

function value(p: CommandParam, raw: string): unknown {
  if (NUMERIC.has(p.type)) return raw.trim() === '' ? undefined : Number(raw);
  if (p.type === 'boolean' || p.type === 'bool') return /^(1|true|yes|on)$/i.test(raw.trim());
  return raw;
}

export class ParamForm extends Dialog {
  private readonly rows: Row[] = [];
  private readonly summary = el<HTMLParagraphElement>('<p class="ui-note"></p>');
  private readonly form = el<HTMLFormElement>('<form class="ui-param-form"></form>');
  private readonly submit = el<HTMLButtonElement>('<button class="ui-btn ui-btn-primary" type="submit">Run</button>');
  private current: CatalogueCommand | null = null;

  constructor(private readonly send: (name: string, params: Record<string, unknown>, made?: Made) => Promise<boolean>) {
    super('Command');
    this.form.id = 'ui-param-form';
    this.submit.setAttribute('form', this.form.id);
    const cancel = el<HTMLButtonElement>('<button class="ui-btn" type="button">Cancel</button>');
    cancel.addEventListener('click', () => this.close());
    this.body.append(this.summary, this.form);
    this.foot.append(cancel, this.submit);
    this.form.addEventListener('submit', (e) => { e.preventDefault(); void this.go(); });
  }

  show(cmd: CatalogueCommand): void {
    this.current = cmd;
    this.setTitle(cmd.title);
    setText(this.summary, cmd.summary);
    setHidden(this.summary, !cmd.summary);
    while (this.rows.length < cmd.params.length) this.rows.push(this.row());
    this.rows.forEach((r, i) => {
      const p = cmd.params[i];
      r.place = p && systemPlaces() ? placeOf(cmd, p) : null;
      setHidden(r.box, !p || r.place?.hidden === true);
      if (!p) return;
      setHidden(r.choose, !r.place);
      setText(r.choose, r.place?.button ?? '');
      setPath(r.input, '');
      r.input.readOnly = r.place !== null;
      setText(r.label, p.name);
      setText(r.note, p.summary);
      setHidden(r.note, !p.summary);
      r.input.type = NUMERIC.has(p.type) ? 'number' : 'text';
      r.input.required = p.required && !r.place?.hidden;
      if (p.maxLength) r.input.maxLength = p.maxLength;
      else r.input.removeAttribute('maxlength');
      r.input.name = p.name;
      r.input.value = '';
    });
    this.open(this.rows.find((r) => !r.box.hidden && !r.place)?.input);
  }

  private row(): Row {
    const box = el('<label class="ui-field"><span></span><input class="ui-input" autocomplete="off" spellcheck="false"><button class="ui-btn" type="button" hidden></button><span class="ui-field-note"></span></label>');
    const row: Row = { box, label: q(box, 'span'), input: q<HTMLInputElement>(box, 'input'), choose: q<HTMLButtonElement>(box, 'button'), note: q(box, '.ui-field-note'), place: null };
    row.choose.addEventListener('click', () => void this.pick(row));
    this.form.append(box);
    return row;
  }

  private async pick(row: Row): Promise<boolean> {
    const path = await row.place?.pick();
    if (path) setPath(row.input, path);
    return Boolean(path);
  }

  private async go(): Promise<void> {
    const cmd = this.current;
    if (!cmd) return;
    const missing = this.rows.find((r, i) => cmd.params[i]?.required && r.place && !r.place.hidden && !r.input.value);
    if (missing && !(await this.pick(missing))) return;
    const params: Record<string, unknown> = {};
    cmd.params.forEach((p, i) => {
      const row = this.rows[i];
      if (!row || row.place?.hidden) return;
      const v = value(p, row.place ? pathOf(row.input) : row.input.value);
      if (v !== undefined && !(v === '' && !p.required)) params[p.name] = v;
    });
    this.submit.disabled = true;
    const made = systemPlaces() ? await madeBy(cmd, params) : null;
    const ok = await this.send(cmd.name, params, made ?? undefined);
    this.submit.disabled = false;
    if (ok) this.close();
  }
}
