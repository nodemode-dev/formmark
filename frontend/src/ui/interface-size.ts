import { onShellMounted } from '../app';
import { commands } from './commands';
import { readScale, syncScale, UI_SCALE_EVENT, zoomIn, zoomOut, zoomReset } from './ui-scale';

const MIN_WIDTH = 720;
const MIN_HEIGHT = 480;

async function followMinimum(scale: number): Promise<void> {
  if (!('__TAURI_INTERNALS__' in window)) return;
  try {
    const { getCurrentWindow, LogicalSize } = await import('@tauri-apps/api/window');
    await getCurrentWindow().setMinSize(new LogicalSize(Math.round(MIN_WIDTH * scale), Math.round(MIN_HEIGHT * scale)));
  } catch {
    return;
  }
}

commands.add(
  {
    id: 'view.zoom_in',
    title: 'Zoom In',
    summary: 'Make the whole interface 10% larger, up to 200%. The canvas keeps its own zoom keys, so this is in the View menu only.',
    icon: 'zoomIn',
    group: 'View',
    run: () => { void zoomIn(); },
  },
  {
    id: 'view.zoom_out',
    title: 'Zoom Out',
    summary: 'Make the whole interface 10% smaller, down to 50%.',
    icon: 'zoomOut',
    group: 'View',
    run: () => { void zoomOut(); },
  },
  {
    id: 'view.actual_size',
    title: 'Actual Size',
    summary: 'Set the whole interface back to 100%.',
    icon: 'actualSize',
    group: 'View',
    run: () => { void zoomReset(); },
  },
);

onShellMounted(() => {
  void syncScale().then(followMinimum);
  document.addEventListener(UI_SCALE_EVENT, (e) => {
    const scale = (e as CustomEvent<{ scale: number }>).detail?.scale ?? readScale();
    void followMinimum(scale);
  });
});
