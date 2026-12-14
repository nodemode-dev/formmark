export type PointType = 'move' | 'line' | 'curve' | 'qcurve';
export interface Pt { x: number; y: number; type?: PointType; smooth?: boolean }
export type Contour = Pt[];
export interface Box { x0: number; y0: number; x1: number; y1: number }
export type Mat = [number, number, number, number, number, number];
export interface Ref { c: number; i: number }

const KAPPA = 0.5522847498;

export const key = (r: Ref): string => `${r.c}:${r.i}`;
export const unkey = (k: string): Ref => { const [c, i] = k.split(':').map(Number); return { c, i }; };
export const isOn = (p: Pt): boolean => !!p.type;
export const isClosed = (c: Contour): boolean => c.length > 0 && c[0].type !== 'move';
export const round = (v: number): number => Math.round(v * 100) / 100;
export const copyContours = (cs: Contour[]): Contour[] => cs.map((c) => c.map((p) => ({ ...p })));

export function apply(m: Mat, x: number, y: number): { x: number; y: number } {
  return { x: m[0] * x + m[2] * y + m[4], y: m[1] * x + m[3] * y + m[5] };
}

export function about(m: Mat, cx: number, cy: number): Mat {
  return [m[0], m[1], m[2], m[3], cx - m[0] * cx - m[2] * cy + m[4], cy - m[1] * cx - m[3] * cy + m[5]];
}

export const scale = (sx: number, sy: number): Mat => [sx, 0, 0, sy, 0, 0];
export const rotate = (deg: number): Mat => { const a = (deg * Math.PI) / 180; return [Math.cos(a), Math.sin(a), -Math.sin(a), Math.cos(a), 0, 0]; };
export const skew = (degX: number, degY: number): Mat => [1, Math.tan((degY * Math.PI) / 180), Math.tan((degX * Math.PI) / 180), 1, 0, 0];

export function nextIndex(c: Contour, i: number): number | null {
  if (i + 1 < c.length) return i + 1;
  return isClosed(c) ? 0 : null;
}

export function prevIndex(c: Contour, i: number): number | null {
  if (i > 0) return i - 1;
  return isClosed(c) ? c.length - 1 : null;
}

export function pathD(contours: Contour[]): string {
  const out: string[] = [];
  const f = (v: number): string => String(round(v));
  for (const c of contours) {
    if (!c.length) continue;
    const closed = isClosed(c);
    let start = closed ? c.findIndex(isOn) : 0;
    if (start < 0) {
      const mids = c.map((p, i) => { const q = c[(i + 1) % c.length]; return { x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 }; });
      out.push(`M${f(mids[c.length - 1].x)} ${f(mids[c.length - 1].y)}`);
      for (let i = 0; i < c.length; i++) out.push(`Q${f(c[i].x)} ${f(c[i].y)} ${f(mids[i].x)} ${f(mids[i].y)}`);
      out.push('Z');
      continue;
    }
    const order = closed ? [...c.slice(start + 1), ...c.slice(0, start + 1)] : c.slice(1);
    const first = c[start];
    out.push(`M${f(first.x)} ${f(first.y)}`);
    let offs: Pt[] = [];
    for (const p of order) {
      if (!isOn(p)) { offs.push(p); continue; }
      if (p.type === 'line' || p.type === 'move' || !offs.length) out.push(`L${f(p.x)} ${f(p.y)}`);
      else if (p.type === 'curve') {
        if (offs.length === 1) out.push(`Q${f(offs[0].x)} ${f(offs[0].y)} ${f(p.x)} ${f(p.y)}`);
        else out.push(`C${f(offs[0].x)} ${f(offs[0].y)} ${f(offs[offs.length - 1].x)} ${f(offs[offs.length - 1].y)} ${f(p.x)} ${f(p.y)}`);
      } else {
        for (let k = 0; k < offs.length; k++) {
          const end = k === offs.length - 1 ? p : { x: (offs[k].x + offs[k + 1].x) / 2, y: (offs[k].y + offs[k + 1].y) / 2 };
          out.push(`Q${f(offs[k].x)} ${f(offs[k].y)} ${f(end.x)} ${f(end.y)}`);
        }
      }
      offs = [];
    }
    if (closed) out.push('Z');
  }
  return out.join('');
}

export function boundsOf(pts: Array<{ x: number; y: number }>): Box | null {
  if (!pts.length) return null;
  const b = { x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity };
  for (const p of pts) { b.x0 = Math.min(b.x0, p.x); b.y0 = Math.min(b.y0, p.y); b.x1 = Math.max(b.x1, p.x); b.y1 = Math.max(b.y1, p.y); }
  return b;
}

export function allPoints(cs: Contour[]): Pt[] { return cs.flat(); }

export function selected(cs: Contour[], sel: Set<string>): Pt[] {
  const out: Pt[] = [];
  for (const k of sel) { const r = unkey(k); const p = cs[r.c]?.[r.i]; if (p) out.push(p); }
  return out;
}

export function hitPoint(cs: Contour[], x: number, y: number, tol: number): Ref | null {
  let best: Ref | null = null;
  let bestD = tol;
  cs.forEach((c, ci) => c.forEach((p, i) => {
    const d = Math.hypot(p.x - x, p.y - y);
    if (d <= bestD || (d === bestD && best && !isOn(cs[best.c][best.i]) && isOn(p))) { bestD = d; best = { c: ci, i }; }
  }));
  return best;
}

export function pointsIn(cs: Contour[], b: Box): Ref[] {
  const out: Ref[] = [];
  cs.forEach((c, ci) => c.forEach((p, i) => { if (p.x >= b.x0 && p.x <= b.x1 && p.y >= b.y0 && p.y <= b.y1) out.push({ c: ci, i }); }));
  return out;
}

export function withHandles(cs: Contour[], sel: Set<string>): Set<string> {
  const out = new Set(sel);
  for (const k of sel) {
    const { c, i } = unkey(k);
    const contour = cs[c];
    if (!contour || !isOn(contour[i])) continue;
    for (const n of [prevIndex(contour, i), nextIndex(contour, i)]) if (n !== null && !isOn(contour[n])) out.add(key({ c, i: n }));
  }
  return out;
}

export function movePoints(cs: Contour[], sel: Set<string>, dx: number, dy: number): Contour[] {
  const next = copyContours(cs);
  for (const k of withHandles(cs, sel)) { const { c, i } = unkey(k); const p = next[c]?.[i]; if (p) { p.x = round(p.x + dx); p.y = round(p.y + dy); } }
  return next;
}

export function transformPoints(cs: Contour[], sel: Set<string>, m: Mat): Contour[] {
  const next = copyContours(cs);
  const targets = sel.size ? withHandles(cs, sel) : new Set(cs.flatMap((c, ci) => c.map((_, i) => key({ c: ci, i }))));
  for (const k of targets) { const { c, i } = unkey(k); const p = next[c]?.[i]; if (p) { const q = apply(m, p.x, p.y); p.x = round(q.x); p.y = round(q.y); } }
  return next;
}

export function moveHandle(cs: Contour[], ref: Ref, x: number, y: number): Contour[] {
  const next = copyContours(cs);
  const c = next[ref.c];
  const h = c[ref.i];
  h.x = round(x);
  h.y = round(y);
  if (isOn(h)) return next;
  for (const toward of [prevIndex(c, ref.i), nextIndex(c, ref.i)]) {
    if (toward === null || !isOn(c[toward]) || !c[toward].smooth) continue;
    const node = c[toward];
    const other = toward === prevIndex(c, ref.i) ? prevIndex(c, toward) : nextIndex(c, toward);
    if (other === null || other === ref.i) continue;
    if (isOn(c[other])) {
      const line = { x: node.x - c[other].x, y: node.y - c[other].y };
      const len = Math.hypot(line.x, line.y);
      if (len > 0) {
        const ux = line.x / len, uy = line.y / len;
        const along = Math.max(0, (h.x - node.x) * ux + (h.y - node.y) * uy);
        h.x = round(node.x + ux * along);
        h.y = round(node.y + uy * along);
      }
      continue;
    }
    const o = c[other];
    const len = Math.hypot(o.x - node.x, o.y - node.y);
    const ang = Math.atan2(node.y - h.y, node.x - h.x);
    if (len > 0) { o.x = round(node.x + Math.cos(ang) * len); o.y = round(node.y + Math.sin(ang) * len); }
  }
  return next;
}

export function bez(p0: Pt, p1: Pt, p2: Pt, p3: Pt, t: number): { x: number; y: number } {
  const u = 1 - t;
  return { x: u * u * u * p0.x + 3 * u * u * t * p1.x + 3 * u * t * t * p2.x + t * t * t * p3.x, y: u * u * u * p0.y + 3 * u * u * t * p1.y + 3 * u * t * t * p2.y + t * t * t * p3.y };
}

export function splitCubic(p0: Pt, p1: Pt, p2: Pt, p3: Pt, t: number): [Pt, Pt, Pt, Pt, Pt] {
  const l = (a: Pt, b: Pt): Pt => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t });
  const a = l(p0, p1), b = l(p1, p2), c = l(p2, p3), d = l(a, b), e = l(b, c), m = l(d, e);
  return [a, d, m, e, c];
}

export interface SegHit { c: number; from: number; to: number; t: number; x: number; y: number; d: number }

export function hitSegment(cs: Contour[], x: number, y: number, tol: number): SegHit | null {
  let best: SegHit | null = null;
  cs.forEach((c, ci) => {
    c.forEach((p, i) => {
      if (!isOn(p)) return;
      let j = nextIndex(c, i);
      const offs: number[] = [];
      while (j !== null && j !== i && !isOn(c[j])) { offs.push(j); j = nextIndex(c, j); }
      if (j === null || j === i && !offs.length) return;
      const end = c[j];
      const ctrl = offs.length === 2 && end.type === 'curve' ? [c[offs[0]], c[offs[1]]] : offs.length === 0 ? [p, end] : null;
      if (!ctrl) return;
      for (let s = 0; s <= 64; s++) {
        const t = s / 64;
        const q = bez(p, ctrl[0], ctrl[1], end, t);
        const d = Math.hypot(q.x - x, q.y - y);
        if (d <= tol && (!best || d < best.d)) best = { c: ci, from: i, to: j, t, x: q.x, y: q.y, d };
      }
    });
  });
  return best;
}

export function insertPoint(cs: Contour[], hit: SegHit): { contours: Contour[]; at: Ref } {
  const next = copyContours(cs);
  const c = next[hit.c];
  const p = c[hit.from];
  const end = c[hit.to];
  const offs: number[] = [];
  let j = nextIndex(c, hit.from);
  while (j !== null && j !== hit.to) { offs.push(j); j = nextIndex(c, j); }
  if (!offs.length) {
    const point: Pt = { x: round(hit.x), y: round(hit.y), type: 'line' };
    const at = hit.to === 0 ? c.length : hit.from + 1;
    c.splice(at, 0, point);
    return { contours: next, at: { c: hit.c, i: at } };
  }
  const [a, d, m, e, cc] = splitCubic(p, c[offs[0]], c[offs[1]], end, hit.t);
  c[offs[0]].x = round(a.x); c[offs[0]].y = round(a.y);
  c[offs[1]].x = round(cc.x); c[offs[1]].y = round(cc.y);
  const fresh: Pt[] = [{ x: round(d.x), y: round(d.y) }, { x: round(m.x), y: round(m.y), type: 'curve', smooth: true }, { x: round(e.x), y: round(e.y) }];
  const insertAt = offs[0] + 1 <= c.length ? offs[0] + 1 : c.length;
  c.splice(insertAt, 0, ...fresh);
  return { contours: next, at: { c: hit.c, i: insertAt + 1 } };
}

export function deletePoints(cs: Contour[], sel: Set<string>): Contour[] {
  const next: Contour[] = [];
  cs.forEach((c, ci) => {
    const dead = new Set<number>();
    c.forEach((p, i) => {
      if (!sel.has(key({ c: ci, i })) || !isOn(p)) return;
      dead.add(i);
      let j = prevIndex(c, i);
      while (j !== null && !isOn(c[j]) && !dead.has(j)) { dead.add(j); j = prevIndex(c, j); }
    });
    c.forEach((p, i) => { if (sel.has(key({ c: ci, i })) && !isOn(p)) dead.add(i); });
    const kept = c.filter((_, i) => !dead.has(i)).map((p) => ({ ...p }));
    const ons = kept.filter(isOn);
    if (ons.length >= (isClosed(c) ? 2 : 1)) {
      for (let i = 0; i < kept.length; i++) {
        const p = kept[i];
        const prev = i > 0 ? kept[i - 1] : isClosed(c) ? kept[kept.length - 1] : undefined;
        if (p.type === 'curve' && prev && isOn(prev)) p.type = 'line';
      }
      if (!isClosed(c) && kept[0]) kept[0].type = 'move';
      next.push(kept);
    }
  });
  return next;
}

export function rectContour(x0: number, y0: number, x1: number, y1: number, r = 0): Contour {
  const [l, b, rr, t] = [Math.min(x0, x1), Math.min(y0, y1), Math.max(x0, x1), Math.max(y0, y1)];
  const rad = Math.max(0, Math.min(r, (rr - l) / 2, (t - b) / 2));
  if (!rad) return [{ x: l, y: b }, { x: rr, y: b }, { x: rr, y: t }, { x: l, y: t }].map((p) => ({ x: round(p.x), y: round(p.y), type: 'line' as PointType }));
  const k = rad * (1 - KAPPA);
  const pts: Pt[] = [
    { x: l, y: b + rad, type: 'line' }, { x: l, y: t - rad, type: 'line' }, { x: l, y: t - k }, { x: l + k, y: t }, { x: l + rad, y: t, type: 'curve', smooth: true },
    { x: rr - rad, y: t, type: 'line' }, { x: rr - k, y: t }, { x: rr, y: t - k }, { x: rr, y: t - rad, type: 'curve', smooth: true },
    { x: rr, y: b + rad, type: 'line' }, { x: rr, y: b + k }, { x: rr - k, y: b }, { x: rr - rad, y: b, type: 'curve', smooth: true },
    { x: l + rad, y: b, type: 'line' }, { x: l + k, y: b }, { x: l, y: b + k }, { x: l, y: b + rad, type: 'curve', smooth: true },
  ];
  pts.shift();
  return reverseContour(pts.map((p) => ({ ...p, x: round(p.x), y: round(p.y) })));
}

export function ellipseContour(x0: number, y0: number, x1: number, y1: number): Contour {
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, rx = Math.abs(x1 - x0) / 2, ry = Math.abs(y1 - y0) / 2;
  const kx = rx * KAPPA, ky = ry * KAPPA;
  const pts: Pt[] = [
    { x: cx - kx, y: cy + ry }, { x: cx - rx, y: cy + ky }, { x: cx - rx, y: cy, type: 'curve', smooth: true },
    { x: cx - rx, y: cy - ky }, { x: cx - kx, y: cy - ry }, { x: cx, y: cy - ry, type: 'curve', smooth: true },
    { x: cx + kx, y: cy - ry }, { x: cx + rx, y: cy - ky }, { x: cx + rx, y: cy, type: 'curve', smooth: true },
    { x: cx + rx, y: cy + ky }, { x: cx + kx, y: cy + ry }, { x: cx, y: cy + ry, type: 'curve', smooth: true },
  ];
  return pts.map((p) => ({ ...p, x: round(p.x), y: round(p.y) }));
}

export function polygonContour(cx: number, cy: number, r: number, sides: number, inner = 0, turn = 0): Contour {
  const n = Math.max(3, Math.min(64, Math.round(sides)));
  const out: Pt[] = [];
  const steps = inner > 0 ? n * 2 : n;
  for (let k = 0; k < steps; k++) {
    const a = Math.PI / 2 + turn + (k * 2 * Math.PI) / steps;
    const rad = inner > 0 && k % 2 === 1 ? inner : r;
    out.push({ x: round(cx + Math.cos(a) * rad), y: round(cy + Math.sin(a) * rad), type: 'line' });
  }
  return out;
}

export function smoothThrough(on: Array<{ x: number; y: number }>, closed: boolean, tension = 1 / 6): Contour {
  const n = on.length;
  if (n < 2) return on.map((p) => ({ x: round(p.x), y: round(p.y), type: (closed ? 'line' : 'move') as PointType }));
  const at = (i: number): { x: number; y: number } => (closed ? on[(i + n) % n] : on[Math.max(0, Math.min(n - 1, i))]);
  const out: Pt[] = [];
  const last = closed ? n : n - 1;
  if (!closed) out.push({ x: round(on[0].x), y: round(on[0].y), type: 'move' });
  for (let i = 0; i < last; i++) {
    const p0 = at(i - 1), p1 = at(i), p2 = at(i + 1), p3 = at(i + 2);
    out.push({ x: round(p1.x + (p2.x - p0.x) * tension), y: round(p1.y + (p2.y - p0.y) * tension) });
    out.push({ x: round(p2.x - (p3.x - p1.x) * tension), y: round(p2.y - (p3.y - p1.y) * tension) });
    out.push({ x: round(p2.x), y: round(p2.y), type: 'curve', smooth: true });
  }
  if (closed) out.unshift(out.pop() as Pt);
  return out;
}

export function reverseContour(c: Contour): Contour {
  const n = c.length;
  const closed = isClosed(c);
  const out = c.slice().reverse().map((p) => ({ ...p }));
  for (let i = 0; i < n; i++) {
    if (!isOn(out[i])) continue;
    if (!closed && i === 0) { out[i].type = 'move'; continue; }
    let k = (n - i) % n;
    for (let step = 0; step < n && !isOn(c[k]); step++) k = (k + 1) % n;
    out[i].type = c[k].type === 'move' ? 'line' : c[k].type;
  }
  return out;
}

export function setStart(c: Contour, i: number): Contour {
  if (!isClosed(c) || !isOn(c[i])) return c.map((p) => ({ ...p }));
  return [...c.slice(i + 1), ...c.slice(0, i + 1)].map((p) => ({ ...p }));
}

export function openAt(c: Contour, i: number): Contour {
  if (!isClosed(c) || !isOn(c[i])) return c.map((p) => ({ ...p }));
  const r = [...c.slice(i), ...c.slice(0, i)].map((p) => ({ ...p }));
  const end = { ...r[0] };
  r[0] = { ...r[0], type: 'move', smooth: false };
  r.push(end);
  return r;
}

function intersect(a: Pt, b: Pt, c: Pt, d: Pt): { x: number; y: number } | null {
  const den = (a.x - b.x) * (c.y - d.y) - (a.y - b.y) * (c.x - d.x);
  if (Math.abs(den) < 1e-9) return null;
  const t = ((a.x - c.x) * (c.y - d.y) - (a.y - c.y) * (c.x - d.x)) / den;
  return { x: a.x + t * (b.x - a.x), y: a.y + t * (b.y - a.y) };
}

export function harmonize(cs: Contour[], sel: Set<string>): { contours: Contour[]; changed: number } {
  const next = copyContours(cs);
  let changed = 0;
  next.forEach((c, ci) => c.forEach((n, i) => {
    if (!isOn(n) || !n.smooth || (sel.size && !sel.has(key({ c: ci, i })))) return;
    const ip = prevIndex(c, i), io = nextIndex(c, i);
    if (ip === null || io === null || isOn(c[ip]) || isOn(c[io])) return;
    const ip2 = prevIndex(c, ip), io2 = nextIndex(c, io);
    if (ip2 === null || io2 === null || isOn(c[ip2]) || isOn(c[io2])) return;
    const p0 = c[ip2], p1 = c[ip], p2 = c[io], p3 = c[io2];
    const x = intersect(p0, p1, p2, p3);
    if (!x) return;
    const r0 = Math.hypot(p0.x - p1.x, p0.y - p1.y) / Math.max(1e-9, Math.hypot(p1.x - x.x, p1.y - x.y));
    const r1 = Math.hypot(x.x - p2.x, x.y - p2.y) / Math.max(1e-9, Math.hypot(p2.x - p3.x, p2.y - p3.y));
    const ratio = Math.sqrt(r0 * r1);
    if (!Number.isFinite(ratio)) return;
    const t = ratio / (ratio + 1);
    n.x = round(p1.x + t * (p2.x - p1.x));
    n.y = round(p1.y + t * (p2.y - p1.y));
    changed++;
  }));
  return { contours: next, changed };
}

export function setTension(cs: Contour[], sel: Set<string>, k: number): { contours: Contour[]; changed: number } {
  const next = copyContours(cs);
  let changed = 0;
  next.forEach((c, ci) => c.forEach((end, j) => {
    if (end.type !== 'curve') return;
    const h2 = prevIndex(c, j), h1 = h2 === null ? null : prevIndex(c, h2), s = h1 === null ? null : prevIndex(c, h1);
    if (h1 === null || h2 === null || s === null || isOn(c[h1]) || isOn(c[h2]) || !isOn(c[s])) return;
    if (sel.size && !(sel.has(key({ c: ci, i: j })) && sel.has(key({ c: ci, i: s })))) return;
    const x = intersect(c[s], c[h1], end, c[h2]);
    if (!x) return;
    c[h1].x = round(c[s].x + k * (x.x - c[s].x)); c[h1].y = round(c[s].y + k * (x.y - c[s].y));
    c[h2].x = round(end.x + k * (x.x - end.x)); c[h2].y = round(end.y + k * (x.y - end.y));
    changed++;
  }));
  return { contours: next, changed };
}

export function joinContours(cs: Contour[], a: Ref, b: Ref): Contour[] | null {
  const ca = cs[a.c], cb = cs[b.c];
  if (!ca || !cb || isClosed(ca) || isClosed(cb)) return null;
  const endA = a.i === ca.length - 1, startA = a.i === 0, endB = b.i === cb.length - 1, startB = b.i === 0;
  if (!(endA || startA) || !(endB || startB)) return null;
  if (a.c === b.c) return cs.map((c, i) => (i === a.c ? closeContour(c) : c.map((p) => ({ ...p }))));
  const first = endA ? ca.map((p) => ({ ...p })) : reverseContour(ca);
  const second = startB ? cb.map((p) => ({ ...p })) : reverseContour(cb);
  const head = second[0];
  const tail = first[first.length - 1];
  const joined = Math.hypot(head.x - tail.x, head.y - tail.y) < 0.5 ? [...first, ...second.slice(1)] : [...first, { ...head, type: 'line' as PointType }, ...second.slice(1)];
  return cs.filter((_, i) => i !== a.c && i !== b.c).map((c) => c.map((p) => ({ ...p }))).concat([joined]);
}

export function duplicateContours(cs: Contour[], which: number[], dx: number, dy: number): { contours: Contour[]; added: number[] } {
  const next = copyContours(cs);
  const added: number[] = [];
  for (const i of which) { next.push(cs[i].map((p) => ({ ...p, x: round(p.x + dx), y: round(p.y + dy) }))); added.push(next.length - 1); }
  return { contours: next, added };
}

export function closeContour(c: Contour): Contour {
  if (isClosed(c) || c.length < 2) return c.map((p) => ({ ...p }));
  const r = c.map((p) => ({ ...p }));
  const first = r[0];
  const last = r[r.length - 1];
  if (Math.hypot(first.x - last.x, first.y - last.y) < 0.5 && isOn(last)) {
    r.shift();
    return r;
  }
  first.type = 'line';
  return [...r.slice(1), first];
}
