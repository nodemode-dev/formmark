import { api } from '../io/api';
import { catalogue, type CatalogueCommand } from '../io/catalogue';
import { onAndroid, systemPlaces } from '../io/device';
import { showAnswer } from './answer';
import { runAsking } from './ask';
import { noticeError } from './notice';
import { ParamForm } from './param-form';
import { placeOf } from './param-places';
import type { Made } from './ready-files';

export async function runCommand(name: string, params: Record<string, unknown> = {}, made?: Made): Promise<boolean> {
  try {
    const reply = await runAsking(name, params);
    if (reply === null) return false;
    const cmd = catalogue.find(name);
    if (cmd && made) { (await import('./ready-files')).showReady(cmd.title, made); return true; }
    if (cmd && onAndroid() && (await import('./ready-files')).offerFiles(cmd.title, reply)) return true;
    if (cmd?.readOnly) showAnswer(cmd, reply);
    return true;
  } catch (err) {
    noticeError(err);
    return false;
  }
}

export async function undo(): Promise<void> {
  try { await api.undo(); } catch (err) { noticeError(err); }
}

export async function redo(): Promise<void> {
  try { await api.redo(); } catch (err) { noticeError(err); }
}

const OPENING: Record<string, string> = { 'project.new': 'the new project', 'project.open': 'the other project', 'project.open_demo': 'the demo' };

async function invokeAsking(name: string, params: Record<string, unknown> = {}, made?: Made): Promise<boolean> {
  if (name === 'project.revert') return (await import('./project-dialogs')).revertAsking();
  if (params.discard === true || !(name in OPENING || name === 'project.close')) return runCommand(name, params, made);
  const { mayOpen, mayShut } = await import('./project-dialogs');
  const go = await (name === 'project.close' ? mayShut() : mayOpen(OPENING[name]));
  return go ? runCommand(name, { ...params, discard: go.discard }) : false;
}

let form: ParamForm | null = null;

export function invoke(cmd: CatalogueCommand): void {
  if (!cmd.params.length || (systemPlaces() && cmd.params.every((p) => placeOf(cmd, p)?.hidden))) { void invokeAsking(cmd.name); return; }
  form ??= new ParamForm(invokeAsking);
  form.show(cmd);
}
