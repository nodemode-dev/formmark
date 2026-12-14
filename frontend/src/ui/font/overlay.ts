import { anyDialogOpen } from '../dialogs';

export const openOverlay = (): boolean => anyDialogOpen() || !!document.querySelector('.ui-pop:not([hidden])');
