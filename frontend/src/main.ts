import { bootScale } from './ui/ui-scale';
import { startApp } from './app';
import './ui/themes';
import './ui/interface-size';
import './ui/desktop-entry';
import './ui/settings';
import './ui/about';
import './ui/topbar';
import './ui/menubar';
import './ui/side-panel';
import './ui/project-dialogs';
import './ui/project-view';
import './ui/open-from-system';
import './ui/status';
import './dock-adapter';
import { claimKey } from './io/api';

bootScale();
void claimKey().finally(startApp);
