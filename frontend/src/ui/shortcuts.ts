import { TOOLS } from './canvas/index';
import { commands, keyLabel } from './commands';
import { Dialog } from './dialogs';
import { el, escapeHtml, isMac } from './dom';

const MOD = isMac ? 'Cmd' : 'Ctrl';
const ALT = isMac ? 'Option' : 'Alt';

const CANVAS: Array<[string, string]> = [
  ['Nudge selected points by 1, 10 or 100 units', 'Arrows, Shift, Shift and ' + MOD],
  ['Select every point', `${MOD} A`],
  ['Flip the selection left to right', 'W'],
  ['Flip the selection top to bottom', 'E (nothing selected: Ellipse tool)'],
  ['Ellipse tool while something is selected', 'Shift E'],
  ['Turn, scale or slant the selection', 'Hold T, S or L and drag'],
  ['The same in steps: 15 degrees, 5 percent, 5 degrees', 'Hold Shift as well'],
  ['Delete selected points', 'Delete'],
  ['Smooth or corner point', 'Double-click the point'],
  ['Pull handles out of a point', `Hold ${ALT} and drag the point; Shift keeps 45 degree steps`],
  ['Slide a point along its outline, keeping the shape', `Hold ${ALT} and Shift, then drag the point`],
  ['Move both handles of a selected curve together', 'Drag its dashed Tunni line; Shift evens them out'],
  ['Balance the handles of a selected curve', 'Double-click its Tunni line'],
  ['Add a point on a segment', `${ALT} click the segment`],
  ['Move without snapping', `Hold ${MOD} while dragging`],
  ['Next or previous snap suggestion', 'Tab, Shift Tab while dragging'],
  ['Snap to one kind only: grid, nodes, handles, extremes, stems, metrics, guides, other masters, neighbours', '1 to 9 while dragging, 0 for all'],
  ['Measure the drag: offset, stem and sidebearing change', `Press ${ALT} once the drag has started`],
  ['Measure between two points', `Point at one, then the other; hold ${ALT} to measure from the first`],
  ['Thickness under the pointer, or the angle of the segment under it', `Measure tool (M), or hold ${ALT} in any tool`],
  ['Measure line at 0, 45 or 90 degrees or the italic angle', 'Measure tool, hold Shift while dragging'],
  ['Constrain to horizontal or vertical', 'Hold Shift while dragging'],
  ['Pan', 'Space and drag, middle button, or scroll'],
  ['Zoom at the pointer', `${MOD} and scroll`],
  ['Zoom in, out', `${MOD} =, ${MOD} -`],
  ['Fit glyph, zoom to selection, 100 percent', `${MOD} 0, ${MOD} ${ALT} 0, ${MOD} 1`],
  ['Finish the pen or curvature contour', 'Enter or Escape'],
  ['Clear the selection, then leave the canvas', 'Escape'],
  ['Previous or next glyph', 'Page Up, Page Down'],
  ['Duplicate contours', `${MOD} D`],
  ['Copy, cut and paste as SVG', `${MOD} C, ${MOD} X, ${MOD} V`],
  ['New guide', 'Drag from a ruler; drag it off the canvas to remove'],
  ['Make a guide hold the points on it, or let them go', 'Double-click the guide'],
  ['Move a guide without the points it holds', `Hold ${MOD} and drag the guide`],
  ['Redraw part of an outline', `Pencil tool (N), from the outline back to it; ${MOD} draws a new contour`],
];

const LIBRARY: Array<[string, string]> = [
  ['Move through the icons', 'Arrows'],
  ['Quick preview at six sizes', 'Space'],
  ['Place the icon in the open set', 'Enter'],
  ['Place it and edit the copy', 'Double-click the icon'],
  ['Drag the icon out as SVG', 'Drag it to another app'],
  ['Change a set or a smart set', 'Double-click it in the sidebar'],
  ['Move a set to another group', 'Drag it onto the group'],
  ['Close the library', 'Escape'],
];

let sheet: Dialog | null = null;

function open(): void {
  if (!sheet) {
    sheet = new Dialog('Keyboard Shortcuts', 'keys');
    const own = commands.all().filter((c) => c.keys).map((c) => `<tr><td>${escapeHtml(c.title)}</td><td>${escapeHtml(keyLabel(c.keys))}</td></tr>`).join('');
    const tools = TOOLS.map((t) => `<tr><td>${escapeHtml(t.title)}</td><td>${t.key}</td></tr>`).join('');
    const canvas = CANVAS.map(([what, keys]) => `<tr><td>${escapeHtml(what)}</td><td>${escapeHtml(keys)}</td></tr>`).join('');
    const library = LIBRARY.map(([what, keys]) => `<tr><td>${escapeHtml(what)}</td><td>${escapeHtml(keys)}</td></tr>`).join('');
    sheet.body.append(el(`<table class="ui-keys-table"><tbody><tr><th colspan="2">Commands</th></tr>${own}<tr><th colspan="2">Canvas tools</th></tr>${tools}<tr><th colspan="2">On the canvas</th></tr>${canvas}<tr><th colspan="2">In the icon library</th></tr>${library}</tbody></table>`));
  }
  sheet.open();
}

commands.add({ id: 'help.shortcuts', title: 'Keyboard Shortcuts', summary: 'Every command with a key, the canvas tools and the canvas keys.', icon: 'keyboard', group: 'Help', keys: 'Mod+/', run: open });
