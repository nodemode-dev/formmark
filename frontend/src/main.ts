import { startApp } from './app';
import './ui/themes';
import './ui/topbar';
import './ui/menu';
import './ui/side-panel';
import './ui/notes-view';
import './ui/status';
import './dock-adapter';
import { claimKey } from './io/api';

void claimKey().finally(startApp);
