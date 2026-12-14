import { onShellMounted } from '../app';
import { host, inDesktop } from '../io/host';
import { live } from '../io/live';
import { notice } from './notice';
import { runCommand } from './run';

let busy = false;

async function take(): Promise<void> {
  if (busy) return;
  busy = true;
  try {
    const paths = (await host.takeOpenPaths()) ?? [];
    if (!paths.length) return;
    if (paths.length > 1) notice(`FormMark opens one project at a time, so it opened ${paths[paths.length - 1]}.`, 'info');
    await runCommand('project.open', { path: paths[paths.length - 1] });
  } finally {
    busy = false;
  }
}

onShellMounted(() => {
  if (!inDesktop()) return;
  void import('@tauri-apps/api/event').then(({ listen }) => listen('formmark-open-paths', () => { if (live.state === 'open') void take(); })).catch(() => undefined);
  live.onState((s) => { if (s === 'open') void take(); });
});
