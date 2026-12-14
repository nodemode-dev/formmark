import { VERSION } from '../version';
import { commands } from './commands';
import { Dialog } from './dialogs';
import { el } from './dom';

let about: Dialog | null = null;

function openAbout(): void {
  if (!about) {
    about = new Dialog('About FormMark', 'about');
    about.body.append(el(
      `<div class="ui-about"><img class="ui-about-mark" src="/formmark-mark.png" alt="" width="56" height="56">` +
      `<div><div class="ui-about-name">FormMark</div><div class="ui-about-version">Version ${VERSION}</div></div>` +
      `<p class="ui-about-text">The icon and font studio from the FormAI family: draw icons and glyphs on one grid, keep a searchable library, and build icon sets, icon fonts and OpenType fonts. Runs on this computer, with no account.</p>` +
      `<p class="ui-field-note">Copyright NodeAgentc, Inc. Free and open source under the Apache License 2.0.</p>` +
      `<p class="ui-field-note">The icon library includes Lucide (ISC), Tabler, Phosphor, Bootstrap Icons, Heroicons, Iconoir, Boxicons and Myna UI (MIT), Remix Icon (Apache-2.0), and Solar icons by 480 Design (CC BY 4.0).</p></div>`));
  }
  about.open();
}

commands.add({
  id: 'help.about',
  title: 'About FormMark',
  summary: 'The version of FormMark and its licence.',
  icon: 'info',
  group: 'Help',
  run: openAbout,
});
