import { bez, type Contour, copyContours, isClosed, isOn, key, type Pt, type Ref, round, splitCubic, unkey, withHandles } from './geometry';

export interface XY { x: number; y: number }
export interface Span { s: number; offs: number[]; e: number }
export type Cubic = [XY, XY, XY, XY];
export interface HandleLine { c: number; span: number; p: Cubic; meet: XY; a: number; b: number }

const THIRD = 1 / 3;
const TOUCH = 0.05;
const FIT_ROUNDS = 24;
const SAMPLES = 14;
const LEAST = 0.02;

const sub = (a: XY, b: XY): XY => ({ x: a.x - b.x, y: a.y - b.y });
const dot = (a: XY, b: XY): number => a.x * b.x + a.y * b.y;
const gap = (a: XY, b: XY): number => Math.hypot(a.x - b.x, a.y - b.y);
const towards = (a: XY, b: XY, t: number): XY => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t });
const along = (p: XY, way: XY, d: number): XY => ({ x: p.x + way.x * d, y: p.y + way.y * d });
const unit = (v: XY): XY => { const d = Math.hypot(v.x, v.y); return d > 1e-9 ? { x: v.x / d, y: v.y / d } : { x: 0, y: 0 }; };
const off = (p: XY): Pt => ({ x: round(p.x), y: round(p.y) });

export function spans(c: Contour): Span[] {
  const on = c.flatMap((p, i) => (isOn(p) ? [i] : []));
  const out: Span[] = [];
  on.forEach((s, k) => {
    if (k + 1 === on.length && !isClosed(c)) return;
    const e = on[(k + 1) % on.length];
    const offs: number[] = [];
    for (let j = (s + 1) % c.length; j !== e; j = (j + 1) % c.length) offs.push(j);
    out.push({ s, offs, e });
  });
  return out;
}

export function cubicOf(c: Contour, sp: Span): Cubic | null {
  const a = c[sp.s], b = c[sp.e];
  if (!sp.offs.length) return [a, towards(a, b, THIRD), towards(b, a, THIRD), b];
  return sp.offs.length === 2 && b.type === 'curve' ? [a, c[sp.offs[0]], c[sp.offs[1]], b] : null;
}

export const isCubic = (c: Contour): boolean => c.every((p) => p.type !== 'qcurve');

export function rebuilt(c: Contour, offs: Map<number, Pt[]>, ons: Map<number, Pt> = new Map()): { contour: Contour; at: Map<number, number> } {
  const parts = spans(c);
  if (!parts.length) return { contour: c.map((p) => ({ ...p })), at: new Map(c.map((_, i) => [i, i])) };
  const out: Contour = [];
  const from: number[] = [];
  const put = (i: number): void => { out.push({ ...(ons.get(i) ?? c[i]) }); from.push(i); };
  let tail = 0;
  parts.forEach((sp, k) => {
    put(sp.s);
    const middle = offs.get(k) ?? sp.offs.map((j) => ({ ...c[j] }));
    middle.forEach((p, m) => { out.push(p); from.push(offs.has(k) ? -1 : sp.offs[m]); });
    tail = middle.length;
  });
  const closed = isClosed(c);
  if (!closed) put(parts[parts.length - 1].e);
  const turn = closed && !isOn(c[0]) ? out.length - tail : 0;
  const contour = [...out.slice(turn), ...out.slice(0, turn)];
  const order = [...from.slice(turn), ...from.slice(0, turn)];
  contour.forEach((p, i) => {
    if ((p.type !== 'line' && p.type !== 'curve') || (!i && !closed)) return;
    p.type = isOn(contour[(i + contour.length - 1) % contour.length]) ? 'line' : 'curve';
  });
  return { contour, at: new Map(order.flatMap((i, k) => (i >= 0 ? [[i, k] as [number, number]] : []))) };
}

interface Sides { parts: Span[]; into: number; away: number }

function sidesOf(c: Contour, i: number): Sides {
  const parts = spans(c);
  return { parts, into: parts.findIndex((sp) => sp.e === i), away: parts.findIndex((sp) => sp.s === i) };
}

function bare(c: Contour, sp: Span | undefined, atStart: boolean): boolean {
  if (!sp || sp.s === sp.e) return false;
  if (!sp.offs.length) return gap(c[sp.s], c[sp.e]) > TOUCH;
  if (sp.offs.length !== 2) return false;
  return atStart ? gap(c[sp.s], c[sp.offs[0]]) <= TOUCH : gap(c[sp.e], c[sp.offs[1]]) <= TOUCH;
}

export function canPull(cs: Contour[], ref: Ref): boolean {
  const c = cs[ref.c];
  if (!c || !isOn(c[ref.i]) || !isCubic(c)) return false;
  const { parts, into, away } = sidesOf(c, ref.i);
  return bare(c, parts[into], false) || bare(c, parts[away], true);
}

function withEnd(c: Contour, sp: Span, atStart: boolean, h: XY): Pt[] {
  const p = cubicOf(c, sp) as Cubic;
  return atStart ? [off(h), off(p[2])] : [off(p[1]), off(h)];
}

export function pullHandles(cs: Contour[], ref: Ref, to: XY): { contours: Contour[]; at: Ref } | null {
  const c = cs[ref.c], p = c[ref.i];
  const { parts, into, away } = sidesOf(c, ref.i);
  const freeIn = bare(c, parts[into], false), freeOut = bare(c, parts[away], true);
  if (!freeIn && !freeOut) return null;
  const pull = sub(to, p);
  const offs = new Map<number, Pt[]>();
  const ons = new Map<number, Pt>();
  if (freeIn && freeOut) {
    const ahead = dot(pull, unit(sub(c[parts[away].e], p))) >= dot(pull, unit(sub(c[parts[into].s], p)));
    const mirror = { x: p.x - pull.x, y: p.y - pull.y };
    offs.set(away, withEnd(c, parts[away], true, ahead ? to : mirror));
    offs.set(into, withEnd(c, parts[into], false, ahead ? mirror : to));
    ons.set(ref.i, { ...p, smooth: true });
  } else {
    const k = freeOut ? away : into;
    const other = parts[freeOut ? into : away];
    let h = to;
    if (p.smooth && other?.offs.length === 2) {
      const way = unit(sub(p, c[freeOut ? other.offs[1] : other.offs[0]]));
      h = along(p, way, Math.max(0, dot(pull, way)));
    }
    offs.set(k, withEnd(c, parts[k], freeOut, h));
  }
  const made = rebuilt(c, offs, ons);
  return { contours: cs.map((x, i) => (i === ref.c ? made.contour : x.map((q) => ({ ...q })))), at: { c: ref.c, i: made.at.get(ref.i) ?? ref.i } };
}

export function setSmooth(cs: Contour[], refs: Ref[], on: boolean): { contours: Contour[]; at: Ref[] } {
  let next = copyContours(cs);
  const at = refs.map((r) => ({ ...r }));
  at.forEach((ref, n) => {
    const c = next[ref.c], p = c[ref.i];
    if (!isOn(p)) return;
    p.smooth = on;
    if (!on || !isCubic(c)) return;
    const { parts, into, away } = sidesOf(c, ref.i);
    const a = parts[into], b = parts[away];
    if (!a || !b || a.s === a.e) return;
    const lineIn = bare(c, a, false), lineOut = bare(c, b, true);
    if (lineIn && lineOut) {
      let way = unit(sub(c[b.e], c[a.s]));
      if (!way.x && !way.y) { const u = unit(sub(p, c[a.s])); way = { x: -u.y, y: u.x }; }
      const offs = new Map<number, Pt[]>([[into, withEnd(c, a, false, along(p, way, -gap(p, c[a.s]) / 3))]]);
      const first = rebuilt(c, offs);
      const mid = first.contour, i = first.at.get(ref.i) ?? ref.i;
      const again = sidesOf(mid, i);
      const second = rebuilt(mid, new Map([[again.away, withEnd(mid, again.parts[again.away], true, along(p, way, gap(p, c[b.e]) / 3))]]));
      next = next.map((x, k) => (k === ref.c ? second.contour : x));
      const move = (j: number): number => { const m = first.at.get(j); return m === undefined ? j : second.at.get(m) ?? m; };
      for (let k = 0; k < at.length; k++) if (k !== n && at[k].c === ref.c) at[k].i = move(at[k].i);
      ref.i = move(ref.i);
      return;
    }
    const hi = a.offs.length === 2 && !lineIn ? c[a.offs[1]] : null, ho = b.offs.length === 2 && !lineOut ? c[b.offs[0]] : null;
    let way: XY;
    if (hi && ho) {
      const u = sub(p, hi), v = sub(ho, p);
      const flat = [u, v].find((w) => (w.x === 0) !== (w.y === 0));
      way = unit(flat ?? { x: u.x + v.x, y: u.y + v.y });
    } else way = hi ? unit(sub(c[b.e], p)) : unit(sub(p, c[a.s]));
    if (hi) Object.assign(hi, off(along(p, way, -gap(p, hi))));
    if (ho) Object.assign(ho, off(along(p, way, gap(p, ho))));
  });
  return { contours: next, at };
}

function chosen(c: Contour, ci: number, sel: Set<string>, want: (sp: Span) => boolean): number[] {
  const parts = spans(c);
  const good = parts.flatMap((sp, k) => (want(sp) ? [k] : []));
  const has = (i: number): boolean => sel.has(key({ c: ci, i }));
  const both = good.filter((k) => has(parts[k].s) && has(parts[k].e));
  return both.length ? both : good.filter((k) => [parts[k].s, ...parts[k].offs, parts[k].e].some(has));
}

export function addHandles(cs: Contour[], sel: Set<string>): { contours: Contour[]; sel: Set<string>; changed: number } {
  const keep = new Set<string>();
  let changed = 0;
  const contours = cs.map((c, ci) => {
    const parts = spans(c);
    const offs = new Map<number, Pt[]>();
    if (isCubic(c)) for (const k of chosen(c, ci, sel, (sp) => !sp.offs.length && gap(c[sp.s], c[sp.e]) > TOUCH)) { const p = cubicOf(c, parts[k]) as Cubic; offs.set(k, [off(p[1]), off(p[2])]); }
    changed += offs.size;
    const made = rebuilt(c, offs);
    c.forEach((_, i) => { const m = made.at.get(i); if (sel.has(key({ c: ci, i })) && m !== undefined) keep.add(key({ c: ci, i: m })); });
    return made.contour;
  });
  return { contours, sel: keep, changed };
}

function onChord(a: XY, b: XY, p: XY): boolean {
  const way = unit(sub(b, a)), v = sub(p, a), t = dot(v, way);
  return Math.abs(v.x * way.y - v.y * way.x) <= TOUCH && t >= 0 && t <= gap(a, b);
}

export function removeHandles(cs: Contour[], sel: Set<string>): { contours: Contour[]; sel: Set<string>; changed: number } {
  const keep = new Set<string>();
  let changed = 0;
  const contours = cs.map((c, ci) => {
    const has = (i: number): boolean => sel.has(key({ c: ci, i }));
    const offs = new Map<number, Pt[]>();
    spans(c).forEach((sp, k) => {
      if (sp.offs.length !== 2 || c[sp.e].type !== 'curve') return;
      const one = has(sp.offs[0]) || has(sp.s), two = has(sp.offs[1]) || has(sp.e);
      const rest = c[sp.offs[one ? 1 : 0]];
      if ((one && two) || ((one || two) && onChord(c[sp.s], c[sp.e], rest))) offs.set(k, []);
      else if (one) offs.set(k, [off(c[sp.s]), { ...c[sp.offs[1]] }]);
      else if (two) offs.set(k, [{ ...c[sp.offs[0]] }, off(c[sp.e])]);
      changed += Number(one) + Number(two);
    });
    const made = rebuilt(c, offs);
    if (offs.size) made.contour.forEach((p, i) => {
      if (!p.smooth) return;
      const n = made.contour.length, a = made.contour[(i + n - 1) % n], b = made.contour[(i + 1) % n];
      const u = unit(sub(p, a)), v = unit(sub(b, p));
      if (Math.abs(u.x * v.y - u.y * v.x) > 0.05 || dot(u, v) <= 0) p.smooth = false;
    });
    c.forEach((_, i) => { const m = made.at.get(i); if (has(i) && m !== undefined) keep.add(key({ c: ci, i: m })); });
    return made.contour;
  });
  return { contours, sel: keep, changed };
}

export function crossingOf(p: Cubic): { meet: XY; a: number; b: number } | null {
  const u = sub(p[1], p[0]), v = sub(p[2], p[3]), d = sub(p[3], p[0]);
  const den = u.x * v.y - u.y * v.x;
  if (Math.abs(den) < 1e-6 * Math.max(1, Math.hypot(u.x, u.y) * Math.hypot(v.x, v.y))) return null;
  const s = (d.x * v.y - d.y * v.x) / den, t = (d.x * u.y - d.y * u.x) / den;
  return s > 1e-6 && t > 1e-6 ? { meet: along(p[0], u, s), a: 1 / s, b: 1 / t } : null;
}

export function handleLines(cs: Contour[]): HandleLine[] {
  const out: HandleLine[] = [];
  cs.forEach((c, ci) => spans(c).forEach((sp, k) => {
    if (sp.offs.length !== 2) return;
    const p = cubicOf(c, sp);
    const x = p && gap(p[1], p[2]) > TOUCH ? crossingOf(p) : null;
    if (p && x) out.push({ c: ci, span: k, p, ...x });
  }));
  return out;
}

const share = (v: number): number => Math.max(LEAST, Math.min(1, v));

export function lineShares(l: HandleLine, by: XY, even: boolean): [number, number] {
  const way = even ? sub(l.p[3], l.p[0]) : sub(l.p[2], l.p[1]);
  const through = { x: (l.p[1].x + l.p[2].x) / 2 + by.x, y: (l.p[1].y + l.p[2].y) / 2 + by.y };
  const cut = (from: XY): number => {
    const u = sub(l.meet, from), d = sub(through, from);
    const den = u.x * way.y - u.y * way.x;
    return Math.abs(den) < 1e-9 ? NaN : (d.x * way.y - d.y * way.x) / den;
  };
  const a = cut(l.p[0]), b = cut(l.p[3]);
  if (!Number.isFinite(a) || !Number.isFinite(b)) return [l.a, l.b];
  return even ? [share((a + b) / 2), share((a + b) / 2)] : [share(a), share(b)];
}

export function setShares(cs: Contour[], l: HandleLine, a: number, b: number): Contour[] {
  const next = copyContours(cs);
  const c = next[l.c], sp = spans(c)[l.span];
  const old: [XY, XY] = [{ ...c[sp.offs[0]] }, { ...c[sp.offs[1]] }];
  Object.assign(c[sp.offs[0]], off(towards(l.p[0], l.meet, a)));
  Object.assign(c[sp.offs[1]], off(towards(l.p[3], l.meet, b)));
  return old[0].x === c[sp.offs[0]].x && old[0].y === c[sp.offs[0]].y && old[1].x === c[sp.offs[1]].x && old[1].y === c[sp.offs[1]].y ? cs : next;
}

export function balanced(cs: Contour[], sel: Set<string>): { contours: Contour[]; changed: number } {
  let next = cs;
  let changed = 0;
  cs.forEach((c, ci) => {
    const parts = spans(c);
    const picked = sel.size ? new Set(chosen(c, ci, sel, (sp) => sp.offs.length === 2)) : new Set(parts.map((_, k) => k));
    for (const l of handleLines(cs)) {
      if (l.c !== ci || !picked.has(l.span) || Math.abs(l.a - l.b) < 0.001) continue;
      const t = Math.min(1, (l.a + l.b) / 2);
      next = setShares(next, l, t, t);
      changed++;
    }
  });
  return { contours: next, changed };
}

function solve(pts: XY[], u: number[], t1: XY, t2: XY): Cubic {
  const a = pts[0], b = pts[pts.length - 1];
  let c00 = 0, c01 = 0, c11 = 0, x0 = 0, x1 = 0;
  pts.forEach((p, i) => {
    const t = u[i], v = 1 - t, b0 = v * v * v, b1 = 3 * t * v * v, b2 = 3 * t * t * v, b3 = t * t * t;
    const p1 = { x: t1.x * b1, y: t1.y * b1 }, p2 = { x: t2.x * b2, y: t2.y * b2 };
    c00 += dot(p1, p1); c01 += dot(p1, p2); c11 += dot(p2, p2);
    const rest = { x: p.x - (a.x * (b0 + b1) + b.x * (b2 + b3)), y: p.y - (a.y * (b0 + b1) + b.y * (b2 + b3)) };
    x0 += dot(p1, rest); x1 += dot(p2, rest);
  });
  const den = c00 * c11 - c01 * c01, size = gap(a, b);
  let l = Math.abs(den) > 1e-12 ? (x0 * c11 - x1 * c01) / den : 0, r = Math.abs(den) > 1e-12 ? (c00 * x1 - c01 * x0) / den : 0;
  if (l < 1e-3 * size || r < 1e-3 * size || l > 3 * size || r > 3 * size) l = r = size / 3;
  return [a, along(a, t1, l), along(b, t2, r), b];
}

function nearer(q: Cubic, p: XY, t: number): number {
  const v = 1 - t, at = bez(q[0], q[1], q[2], q[3], t);
  const d = [0, 1, 2].map((k) => ({ x: 3 * (q[k + 1].x - q[k].x), y: 3 * (q[k + 1].y - q[k].y) }));
  const one = { x: d[0].x * v * v + 2 * d[1].x * v * t + d[2].x * t * t, y: d[0].y * v * v + 2 * d[1].y * v * t + d[2].y * t * t };
  const two = { x: 2 * ((d[1].x - d[0].x) * v + (d[2].x - d[1].x) * t), y: 2 * ((d[1].y - d[0].y) * v + (d[2].y - d[1].y) * t) };
  const off2 = sub(at, p), den = dot(one, one) + dot(off2, two);
  return Math.abs(den) < 1e-12 ? t : Math.min(1, Math.max(0, t - dot(off2, one) / den));
}

function fitted(pts: XY[], t1: XY, t2: XY): Cubic {
  const u = [0];
  for (let i = 1; i < pts.length; i++) u.push(u[i - 1] + gap(pts[i], pts[i - 1]));
  const total = u[u.length - 1] || 1;
  let ts = u.map((v) => v / total);
  let q = solve(pts, ts, t1, t2);
  for (let k = 0; k < FIT_ROUNDS; k++) { ts = ts.map((t, i) => nearer(q, pts[i], t)); q = solve(pts, ts, t1, t2); }
  return q;
}

const sampled = (q: Cubic, skip = 0): XY[] => Array.from({ length: SAMPLES + 1 - skip }, (_, i) => bez(q[0], q[1], q[2], q[3], (i + skip) / SAMPLES));
const leaving = (q: Cubic): XY => unit(sub([q[1], q[2], q[3]].find((h) => gap(h, q[0]) > TOUCH) ?? q[3], q[0]));
const turned = (q: Cubic): Cubic => [q[3], q[2], q[1], q[0]];

function nearestOn(q: Cubic, p: XY): { t: number; d: number } {
  let best = { t: 0, d: Infinity };
  for (let i = 0; i <= 48; i++) { const d = gap(bez(q[0], q[1], q[2], q[3], i / 48), p); if (d < best.d) best = { t: i / 48, d }; }
  for (let k = 0; k < 4; k++) { const t = nearer(q, p, best.t), d = gap(bez(q[0], q[1], q[2], q[3], t), p); if (d < best.d) best = { t, d }; }
  return best;
}

export function slidePoint(cs: Contour[], ref: Ref, to: XY): { contours: Contour[]; amount: number } {
  const c = cs[ref.c], p = c[ref.i];
  const { parts, into, away } = sidesOf(c, ref.i);
  if (into < 0 || away < 0 || into === away) return { contours: cs, amount: 0 };
  const before = cubicOf(c, parts[into]), after = cubicOf(c, parts[away]);
  if (!before || !after) return { contours: cs, amount: 0 };
  const lines = !parts[into].offs.length && !parts[away].offs.length;
  const ahead = nearestOn(after, to), behind = nearestOn(turned(before), to);
  const forward = ahead.d <= behind.d;
  const k = forward ? away : into, o = forward ? into : away;
  const path = forward ? after : turned(before), rest = forward ? before : turned(after);
  const t = Math.min(1 - LEAST, forward ? ahead.t : behind.t);
  if (t < LEAST) return { contours: cs, amount: 0 };
  const [h1, h2, m, h3, h4] = splitCubic(path[0], path[1], path[2], path[3], t);
  const offs = new Map<number, Pt[]>();
  if (parts[k].offs.length) offs.set(k, forward ? [off(h3), off(h4)] : [off(h4), off(h3)]);
  if (!p.smooth) {
    if (parts[o].offs.length) { const h = { x: rest[2].x + m.x - p.x, y: rest[2].y + m.y - p.y }; offs.set(o, forward ? [off(rest[1]), off(h)] : [off(h), off(rest[1])]); }
  } else if (!lines) {
    const near: Cubic = [path[0], h1, h2, m];
    const q = fitted([...sampled(rest), ...sampled(near, 1)], leaving(rest), leaving(turned(near)));
    offs.set(o, forward ? [off(q[1]), off(q[2])] : [off(q[2]), off(q[1])]);
  }
  const made = rebuilt(c, offs, new Map([[ref.i, { ...p, x: round(m.x), y: round(m.y) }]]));
  return { contours: cs.map((x, i) => (i === ref.c ? made.contour : x)), amount: forward ? t : -t };
}

export const slidRef = (before: Contour[], after: Contour[], ref: Ref): Ref => {
  const n = before[ref.c].slice(0, ref.i + 1).filter(isOn).length;
  let seen = 0;
  const i = after[ref.c].findIndex((p) => isOn(p) && ++seen === n);
  return { c: ref.c, i: i < 0 ? ref.i : i };
};

function turns(c: Contour, i: number, axis: 'x' | 'y'): boolean {
  const a = c[(i + c.length - 1) % c.length], b = c[(i + 1) % c.length];
  const u = c[i][axis] - a[axis], v = b[axis] - c[i][axis];
  return Math.abs(u) <= TOUCH || Math.abs(v) <= TOUCH || u * v < 0;
}

function run(c: Contour, start: number, step: 1 | -1, picked: (i: number) => boolean, fixed: (i: number) => boolean): { points: number[]; end: number; held: boolean } {
  const parts = spans(c);
  const points: number[] = [];
  let at = start;
  for (let n = 0; n < parts.length; n++) {
    const sp = parts.find((x) => (step > 0 ? x.s : x.e) === at);
    if (!sp || !sp.offs.length) return { points, end: at, held: false };
    points.push(...(step > 0 ? sp.offs : [...sp.offs].reverse()));
    at = step > 0 ? sp.e : sp.s;
    if (at === start || picked(at)) return { points, end: at, held: true };
    const next = parts.find((x) => (step > 0 ? x.s : x.e) === at);
    if (!c[at].smooth || !next?.offs.length || fixed(at)) return { points, end: at, held: false };
    points.push(at);
  }
  return { points, end: at, held: true };
}

export function moveAdaptive(cs: Contour[], sel: Set<string>, dx: number, dy: number): Contour[] {
  const next = copyContours(cs);
  const whole = withHandles(cs, sel);
  const by = new Map<string, XY>();
  const give = (c: number, i: number, axis: 'x' | 'y', v: number): void => {
    const k = key({ c, i });
    if (whole.has(k)) return;
    const have = by.get(k) ?? { x: 0, y: 0 };
    if (Math.abs(v) > Math.abs(have[axis])) have[axis] = v;
    by.set(k, have);
  };
  for (const k of sel) {
    const { c: ci, i } = unkey(k);
    const c = cs[ci];
    if (!c || !isOn(c[i])) continue;
    for (const step of [1, -1] as const) for (const axis of ['x', 'y'] as const) {
      const d = axis === 'x' ? dx : dy;
      if (!d) continue;
      const r = run(c, i, step, (j) => sel.has(key({ c: ci, i: j })), (j) => turns(c, j, axis));
      const wide = c[i][axis] - c[r.end][axis];
      r.points.forEach((j, n) => {
        const part = r.held ? 1 : Math.abs(wide) < 1e-6 ? 1 - (n + 1) / (r.points.length + 1) : Math.max(0, Math.min(1, (c[j][axis] - c[r.end][axis]) / wide));
        give(ci, j, axis, d * part);
      });
    }
  }
  for (const k of whole) { const { c, i } = unkey(k); const p = next[c]?.[i]; if (p) { p.x = round(p.x + dx); p.y = round(p.y + dy); } }
  for (const [k, v] of by) { const { c, i } = unkey(k); const p = next[c][i]; if (v.x) p.x = round(p.x + v.x); if (v.y) p.y = round(p.y + v.y); }
  return next;
}
