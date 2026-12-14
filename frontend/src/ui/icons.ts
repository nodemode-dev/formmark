const s = (body: string): string => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${body}</svg>`;

export const ICONS: Record<string, string> = {
  menu: s('<path d="M4 7h16M4 12h16M4 17h16"/>'),
  chevronRight: s('<path d="M10 7l5 5-5 5"/>'),
  chevronLeft: s('<path d="M14 7l-5 5 5 5"/>'),
  back: s('<path d="M10 6l-6 6 6 6"/><path d="M4 12h16"/>'),
  toolSelect: s('<path d="M6 4l12 7.5-5.3 1.2L10 18z"/>'),
  toolPen: s('<path d="M12 3.5l6 7-2.5 6h-7L6 10.5z"/><path d="M12 3.5V11"/><circle cx="12" cy="12" r="1.3"/><path d="M8.5 16.5h7v3h-7z"/>'),
  toolCurve: s('<path d="M4 18c3-11 13-11 16 0"/><circle cx="4" cy="18" r="1.6"/><circle cx="12" cy="9.8" r="1.6"/><circle cx="20" cy="18" r="1.6"/>'),
  toolRect: s('<rect x="4.5" y="6" width="15" height="12" rx="1"/>'),
  toolEllipse: s('<ellipse cx="12" cy="12" rx="8" ry="6.5"/>'),
  toolPolygon: s('<path d="M12 4l7.6 5.5-2.9 9H7.3l-2.9-9z"/>'),
  toolMeasure: s('<path d="M3.5 15.5l12-12 5 5-12 12z"/><path d="M7.5 11.5l2 2M10.5 8.5l2 2M13.5 5.5l2 2"/>'),
  toolHand: s('<path d="M8 12V6.5a1.5 1.5 0 0 1 3 0V11M11 10.5V5a1.5 1.5 0 0 1 3 0v5.5M14 10.5V6.5a1.5 1.5 0 0 1 3 0V14a6 6 0 0 1-6 6h-.5a6 6 0 0 1-4.6-2.2L4.3 15a1.5 1.5 0 0 1 2.3-1.9L8 14.5"/>'),
  toolZoom: s('<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5"/>'),
  keyboard: s('<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10h.01M10.5 10h.01M14 10h.01M17.5 10h.01M8 14h8"/>'),
  open: s('<path d="M3.5 7V5.5a1 1 0 0 1 1-1h4.2l2 2.2h8.8a1 1 0 0 1 1 1V9"/><path d="M3.5 19.5l2.6-9.2a1 1 0 0 1 1-.8h13.4a1 1 0 0 1 1 1.3l-2.4 8a1 1 0 0 1-1 .7z"/>'),
  save: s('<path d="M5 4h11.5L20 7.5V19a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z"/><path d="M8 4v5h7V4M7.5 20v-6h9v6"/>'),
  glyph: s('<rect x="3.5" y="3.5" width="17" height="17" rx="2"/><path d="M8 17l4-10 4 10M9.5 13.5h5"/>'),
  search: s('<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5"/>'),
  command: s('<rect x="3.5" y="5" width="17" height="14" rx="2"/><path d="M7.5 10l2.5 2-2.5 2M12 14h4.5"/>'),
  undo: s('<path d="M9 5L4 10l5 5"/><path d="M4 10h10.5a5.5 5.5 0 0 1 0 11H11"/>'),
  redo: s('<path d="M15 5l5 5-5 5"/><path d="M20 10H9.5a5.5 5.5 0 0 0 0 11H13"/>'),
  add: s('<path d="M12 5v14M5 12h14"/>'),
  delete: s('<path d="M5 7h14M10 7V4.5h4V7M7 7l.8 12.5h8.4L17 7M10.5 11v5M13.5 11v5"/>'),
  clear: s('<path d="M4.4 14.6l9.9-9.9a2 2 0 0 1 2.8 0l3.2 3.2a2 2 0 0 1 0 2.8L12.4 18.6 7 20l-2.6-2.6a2 2 0 0 1 0-2.8z"/><path d="M7 20h13"/><path d="M9.2 9.8l6 6"/>'),
  close: s('<path d="M6 6l12 12M18 6L6 18"/>'),
  note: s('<path d="M6 3.5h8.5L19 8v12.5H6z"/><path d="M14 3.5V8.5h5"/><path d="M9 12.5h7M9 16h5"/>'),
  sun: s('<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6"/>'),
  moon: s('<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>'),
  terminal: s('<rect x="3" y="4.5" width="18" height="15" rx="2"/><path d="M7 9.5l3 2.5-3 2.5M12.5 15h4.5"/>'),
  info: s('<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5"/><path d="M12 7.6v.01"/>'),
  zoomIn: s('<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5M8 10.5h5M10.5 8v5"/>'),
  zoomOut: s('<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5M8 10.5h5"/>'),
  actualSize: s('<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M9 9.5l2-1.5v8M13.5 9.5l2-1.5v8"/>'),
  settings: s('<circle cx="12" cy="12" r="3"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M5.5 18.5l1.7-1.7M16.8 7.2l1.7-1.7"/>'),
  palette: s('<path d="M12 3.5a8.5 8.5 0 1 0 0 17c1.4 0 2-1 1.6-2.1-.5-1.3.4-2.4 1.8-2.4H17a3.5 3.5 0 0 0 3.5-3.5c0-5-3.8-9-8.5-9z"/><circle cx="7.8" cy="11" r="1"/><circle cx="10.5" cy="7.5" r="1"/><circle cx="15" cy="8" r="1"/>'),
};

export function icon(name: string): string {
  const svg = ICONS[name] ?? ICONS.info;
  return `<span class="ui-icon" aria-hidden="true">${svg}</span>`;
}
