import { onShellMounted } from '../app';
import { host, inDesktop } from '../io/host';
import { live } from '../io/live';
import { notice } from './notice';
import { openAsking } from './project-dialogs';

let busy = false;
let again = false;

async function take(): Promise<void> {
  if (busy) { again = true; return; }
  busy = true;
  try {
    do {
      again = false;
      const paths = (await host.takeOpenPaths()) ?? [];
      if (!paths.length) continue;
      const last = paths[paths.length - 1];
      if (await openAsking(last) && paths.length > 1) notice(`FormMark opens one project at a time, so it opened ${last}.`, 'info');
    } while (again);
  } finally {
    busy = false;
  }
}

onShellMounted(() => {
  if (!inDesktop()) return;
  void import('@tauri-apps/api/event').then(({ listen }) => listen('formmark-open-paths', () => { if (live.state === 'open') void take(); })).catch(() => undefined);
  live.onState((s) => { if (s === 'open') void take(); });
});
