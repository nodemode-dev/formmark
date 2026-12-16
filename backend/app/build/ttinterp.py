import math

from fontTools.ttLib.tables._g_l_y_f import ROUND_XY_TO_GRID, flagOnCurve

TOUCH_X = 1
TOUCH_Y = 2
MAX_STEPS = 2_000_000
MAX_CALLS = 64
TIE = 1 / 1024


class TTError(Exception):
    pass


def _sign_split(*vals):
    s = 1
    out = []
    for v in vals:
        if v < 0:
            s = -s
            v = -v
        out.append(v)
    return s, out


def mulfix(a: int, b: int) -> int:
    s, (a, b) = _sign_split(a, b)
    return s * ((a * b + 0x8000) >> 16)


def divfix(a: int, b: int) -> int:
    if b == 0:
        return 0x7FFFFFFF
    s, (a, b) = _sign_split(a, b)
    return s * (((a << 16) + (b >> 1)) // b)


def muldiv(a: int, b: int, c: int) -> int:
    if c == 0:
        return 0x7FFFFFFF
    s, (a, b, c) = _sign_split(a, b, c)
    return s * ((a * b + (c >> 1)) // c)


def muldiv_floor(a: int, b: int, c: int) -> int:
    if c == 0:
        return 0x7FFFFFFF
    s, (a, b, c) = _sign_split(a, b, c)
    return s * ((a * b) // c)


def mul14(a: int, b: int) -> int:
    s, (a, b) = _sign_split(a, b)
    return s * ((a * b + 0x2000) >> 14)


def dot14(ax: int, ay: int, bx: int, by: int) -> int:
    t = ax * bx + ay * by
    return (t + 0x2000 + (-1 if t < 0 else 0)) >> 14


def _normalize(x: int, y: int) -> tuple:
    n = math.hypot(x, y)
    if n == 0:
        return 0x4000, 0
    return int(round(x * 0x4000 / n)), int(round(y * 0x4000 / n))


def pix_round(v: int) -> int:
    return (v + 32) & -64


class Zone:
    def __init__(self, orus: list, org: list, on: list, ends: list):
        self.orus = [list(p) for p in orus]
        self.org = [list(p) for p in org]
        self.cur = [list(p) for p in org]
        self.on = list(on)
        self.touch = [0] * len(org)
        self.ends = list(ends)

    @property
    def n(self) -> int:
        return len(self.cur)


class GS:
    def __init__(self):
        self.auto_flip = True
        self.cut_in = 68
        self.delta_base = 9
        self.delta_shift = 3
        self.instruct_control = 0
        self.min_distance = 64
        self.sw_cut_in = 0
        self.sw_value = 0
        self.scan_control = False
        self.scan_type = 0
        self.reset()

    def reset(self):
        self.pv = (0x4000, 0)
        self.fv = (0x4000, 0)
        self.dv = (0x4000, 0)
        self.rp0 = self.rp1 = self.rp2 = 0
        self.gep0 = self.gep1 = self.gep2 = 1
        self.loop = 1
        self.round_state = 1
        self.period = 64
        self.phase = 0
        self.threshold = 32

    def copy(self) -> "GS":
        out = GS.__new__(GS)
        out.__dict__.update(self.__dict__)
        return out


class Machine:
    def __init__(self, font, ppem: int):
        self.font = font
        self.ppem = int(ppem)
        self.upm = font["head"].unitsPerEm
        self.scale = divfix(self.ppem << 6, self.upm)
        self.glyf = font["glyf"]
        self.funcs: dict = {}
        self.idefs: dict = {}
        self.storage: dict = {}
        self.cvt = [mulfix(v * 64, self.scale >> 6) for v in (list(font["cvt "].values) if "cvt " in font else [])]
        maxp = font["maxp"]
        self.twilight_n = getattr(maxp, "maxTwilightPoints", 0) or 0
        self.gs = GS()
        self.notes: list = []
        self.steps = 0
        self.ok = True
        self.glyph_zone = Zone([], [], [], [])
        self._zones_reset()
        if "fpgm" in font:
            self._run_top(font["fpgm"].program.getBytecode())
        self.default_gs = self.gs.copy()
        if "prep" in font:
            self.gs.reset()
            self._run_top(font["prep"].program.getBytecode())
        self.default_gs = self.gs.copy()
        self.prep_cvt = list(self.cvt)

    def _zones_reset(self):
        t = self.twilight_n
        self.twilight = Zone([(0, 0)] * t, [(0, 0)] * t, [True] * t, [])
        self.zp = [self.glyph_zone, self.glyph_zone, self.glyph_zone]

    def _zone(self, n: int) -> Zone:
        if n == 0:
            return self.twilight
        if n == 1:
            return self.glyph_zone
        raise TTError("zone %d" % n)

    def _run_top(self, code: bytes):
        self.gs.reset()
        self._zones_reset()
        self.stack: list = []
        self.depth = 0
        try:
            self._exec(bytes(code), 0, len(code), False)
        except (TTError, IndexError, ZeroDivisionError, KeyError) as exc:
            self.ok = False
            self.notes.append("bytecode stopped: %s" % (exc,))

    def _compute(self):
        g = self.gs
        if g.fv[0] == 0x4000:
            fdp = g.pv[0]
        elif g.fv[1] == 0x4000:
            fdp = g.pv[1]
        else:
            fdp = (g.pv[0] * g.fv[0] + g.pv[1] * g.fv[1]) >> 14
        if abs(fdp) < 0x400:
            fdp = 0x4000
        self.fdp = fdp

    def _project(self, ax, ay, bx=0, by=0) -> int:
        pv = self.gs.pv
        dx, dy = ax - bx, ay - by
        if pv == (0x4000, 0):
            return dx
        if pv == (0, 0x4000):
            return dy
        return dot14(dx, dy, pv[0], pv[1])

    def _dual(self, ax, ay, bx=0, by=0) -> int:
        dv = self.gs.dv
        dx, dy = ax - bx, ay - by
        if dv == (0x4000, 0):
            return dx
        if dv == (0, 0x4000):
            return dy
        return dot14(dx, dy, dv[0], dv[1])

    def _move(self, zone: Zone, p: int, d: int, touch: bool = True):
        fv = self.gs.fv
        self._compute()
        if self.fdp == 0x4000 and fv == (0x4000, 0):
            zone.cur[p][0] += d
            if touch:
                zone.touch[p] |= TOUCH_X
            return
        if self.fdp == 0x4000 and fv == (0, 0x4000):
            zone.cur[p][1] += d
            if touch:
                zone.touch[p] |= TOUCH_Y
            return
        if fv[0]:
            zone.cur[p][0] += muldiv(d, fv[0], self.fdp)
            if touch:
                zone.touch[p] |= TOUCH_X
        if fv[1]:
            zone.cur[p][1] += muldiv(d, fv[1], self.fdp)
            if touch:
                zone.touch[p] |= TOUCH_Y

    def _move_orig(self, zone: Zone, p: int, d: int):
        fv = self.gs.fv
        self._compute()
        if fv[0]:
            zone.org[p][0] += muldiv(d, fv[0], self.fdp)
        if fv[1]:
            zone.org[p][1] += muldiv(d, fv[1], self.fdp)

    def _round(self, d: int, state: int | None = None) -> int:
        g = self.gs
        s = g.round_state if state is None else state
        if s == 1:
            if d >= 0:
                v = pix_round(d)
                return max(v, 0)
            v = -pix_round(-d)
            return min(v, 0)
        if s == 0:
            if d >= 0:
                return (d & -64) + 32
            return -((-d & -64) + 32)
        if s == 2:
            if d >= 0:
                return max((d + 16) & -32, 0)
            return min(-((-d + 16) & -32), 0)
        if s == 3:
            if d >= 0:
                return d & -64
            return -(-d & -64)
        if s == 4:
            if d >= 0:
                return (d + 63) & -64
            return -((-d + 63) & -64)
        if s == 5:
            return d
        if s == 6:
            if d >= 0:
                v = ((d - g.phase + g.threshold) & -g.period) + g.phase
                return g.phase if v < 0 else v
            v = -((g.threshold - g.phase - d) & -g.period) - g.phase
            return -g.phase if v > 0 else v
        if s == 7:
            if d >= 0:
                v = ((d - g.phase + g.threshold) // g.period) * g.period + g.phase
                return g.phase if v < 0 else v
            v = -(((g.threshold - g.phase - d) // g.period) * g.period) - g.phase
            return -g.phase if v > 0 else v
        return d

    def _super(self, period_unit: int, sel: int):
        g = self.gs
        k = sel & 0xC0
        period = period_unit // 2 if k == 0 else period_unit * 2 if k == 0x80 else period_unit
        k = sel & 0x30
        phase = 0 if k == 0 else period // 4 if k == 0x10 else period // 2 if k == 0x20 else period * 3 // 4
        threshold = period - 1 if (sel & 0x0F) == 0 else ((sel & 0x0F) - 4) * period // 8
        g.period = max(1, period >> 8)
        g.phase = phase >> 8
        g.threshold = threshold >> 8

    def _pop(self) -> int:
        if not self.stack:
            raise TTError("stack underflow")
        return self.stack.pop()

    def _pops(self, n: int) -> list:
        if len(self.stack) < n:
            raise TTError("stack underflow")
        out = self.stack[-n:]
        del self.stack[-n:]
        return out

    @staticmethod
    def _skip(code: bytes, ip: int) -> int:
        op = code[ip]
        if op == 0x40:
            return ip + 2 + code[ip + 1]
        if op == 0x41:
            return ip + 2 + 2 * code[ip + 1]
        if 0xB0 <= op <= 0xB7:
            return ip + 1 + (op - 0xAF)
        if 0xB8 <= op <= 0xBF:
            return ip + 1 + 2 * (op - 0xB7)
        return ip + 1

    def _find(self, code: bytes, ip: int, end: int, stops: tuple) -> int:
        level = 0
        while ip < end:
            op = code[ip]
            if op == 0x58:
                level += 1
            elif op == 0x59:
                if level == 0 and 0x59 in stops:
                    return ip
                level -= 1
            elif op == 0x1B and level == 0 and 0x1B in stops:
                return ip
            ip = self._skip(code, ip)
        raise TTError("unterminated IF")

    def _endf(self, code: bytes, ip: int, end: int) -> int:
        while ip < end:
            if code[ip] == 0x2D:
                return ip
            ip = self._skip(code, ip)
        raise TTError("FDEF without ENDF")

    def _exec(self, code: bytes, ip: int, end: int, in_func: bool):
        g = self.gs
        st = self.stack
        while ip < end:
            self.steps += 1
            if self.steps > MAX_STEPS:
                raise TTError("too many instructions")
            op = code[ip]
            nxt = ip + 1
            if op == 0x40:
                n = code[ip + 1]
                st.extend(code[ip + 2: ip + 2 + n])
                nxt = ip + 2 + n
            elif op == 0x41:
                n = code[ip + 1]
                for k in range(n):
                    v = (code[ip + 2 + 2 * k] << 8) | code[ip + 3 + 2 * k]
                    st.append(v - 0x10000 if v >= 0x8000 else v)
                nxt = ip + 2 + 2 * n
            elif 0xB0 <= op <= 0xB7:
                n = op - 0xAF
                st.extend(code[ip + 1: ip + 1 + n])
                nxt = ip + 1 + n
            elif 0xB8 <= op <= 0xBF:
                n = op - 0xB7
                for k in range(n):
                    v = (code[ip + 1 + 2 * k] << 8) | code[ip + 2 + 2 * k]
                    st.append(v - 0x10000 if v >= 0x8000 else v)
                nxt = ip + 1 + 2 * n
            elif op <= 0x05:
                v = (0x4000, 0) if op & 1 else (0, 0x4000)
                if op <= 1:
                    g.pv = g.fv = g.dv = v
                elif op <= 3:
                    g.pv = g.dv = v
                else:
                    g.fv = v
            elif op in (0x06, 0x07, 0x08, 0x09):
                a1, a0 = self._pop(), self._pop()
                z1, z2 = self.zp[1], self.zp[2]
                p1, p2 = z1.cur[a0], z2.cur[a1]
                A, B = p1[0] - p2[0], p1[1] - p2[1]
                o = op
                if A == 0 and B == 0:
                    A, o = 0x4000, 0
                if o & 1:
                    A, B = -B, A
                v = _normalize(A, B)
                if op <= 0x07:
                    g.pv = g.dv = v
                else:
                    g.fv = v
            elif op in (0x0A, 0x0B):
                y, x = self._pop(), self._pop()
                v = _normalize(x, y)
                if op == 0x0A:
                    g.pv = g.dv = v
                else:
                    g.fv = v
            elif op == 0x0C:
                st.extend(g.pv)
            elif op == 0x0D:
                st.extend(g.fv)
            elif op == 0x0E:
                g.fv = g.pv
            elif op == 0x0F:
                b1, b0, a1, a0, p = self._pop(), self._pop(), self._pop(), self._pop(), self._pop()
                self._isect(p, a0, a1, b0, b1)
            elif op == 0x10:
                g.rp0 = self._pop()
            elif op == 0x11:
                g.rp1 = self._pop()
            elif op == 0x12:
                g.rp2 = self._pop()
            elif op in (0x13, 0x14, 0x15):
                z = self._pop()
                k = op - 0x13
                self.zp[k] = self._zone(z)
                setattr(g, "gep%d" % k, z)
            elif op == 0x16:
                z = self._pop()
                zz = self._zone(z)
                self.zp = [zz, zz, zz]
                g.gep0 = g.gep1 = g.gep2 = z
            elif op == 0x17:
                g.loop = self._pop()
            elif op == 0x18:
                g.round_state = 1
            elif op == 0x19:
                g.round_state = 0
            elif op == 0x1A:
                g.min_distance = self._pop()
            elif op == 0x1B:
                nxt = self._find(code, ip + 1, end, (0x59,)) + 1
            elif op == 0x1C:
                off = self._pop()
                nxt = ip + off
                if off == 0:
                    raise TTError("JMPR by zero")
            elif op == 0x1D:
                g.cut_in = self._pop()
            elif op == 0x1E:
                g.sw_cut_in = self._pop()
            elif op == 0x1F:
                g.sw_value = mulfix(self._pop(), self.scale)
            elif op == 0x20:
                st.append(st[-1])
            elif op == 0x21:
                self._pop()
            elif op == 0x22:
                st.clear()
            elif op == 0x23:
                st[-1], st[-2] = st[-2], st[-1]
            elif op == 0x24:
                st.append(len(st))
            elif op == 0x25:
                k = self._pop()
                st.append(st[-k])
            elif op == 0x26:
                k = self._pop()
                st.append(st.pop(-k))
            elif op == 0x27:
                p2, p1 = self._pop(), self._pop()
                d = self._project(*self.zp[0].cur[p2], *self.zp[1].cur[p1]) // 2
                self._move(self.zp[1], p1, d)
                self._move(self.zp[0], p2, -d)
            elif op == 0x29:
                p = self._pop()
                z = self.zp[0]
                if g.fv[0]:
                    z.touch[p] &= ~TOUCH_X
                if g.fv[1]:
                    z.touch[p] &= ~TOUCH_Y
            elif op == 0x2A:
                f, count = self._pop(), self._pop()
                body = self.funcs.get(f)
                if body is None:
                    raise TTError("LOOPCALL to undefined function %d" % f)
                for _ in range(max(0, count)):
                    self._call(body)
            elif op == 0x2B:
                f = self._pop()
                body = self.funcs.get(f)
                if body is None:
                    raise TTError("CALL to undefined function %d" % f)
                self._call(body)
            elif op == 0x2C:
                f = self._pop()
                stop = self._endf(code, ip + 1, end)
                self.funcs[f] = (code, ip + 1, stop)
                nxt = stop + 1
            elif op == 0x2D:
                if in_func:
                    return
                raise TTError("ENDF outside a function")
            elif op in (0x2E, 0x2F):
                p = self._pop()
                z = self.zp[0]
                d = 0
                if op & 1:
                    cur = self._project(*z.cur[p])
                    d = self._round(cur) - cur
                self._move(z, p, d)
                g.rp0 = g.rp1 = p
            elif op in (0x30, 0x31):
                self._iup(op & 1)
            elif op in (0x32, 0x33):
                dx, dy, rz, rp = self._displacement(op)
                for _ in range(max(1, g.loop)):
                    p = self._pop()
                    self._shift_point(self.zp[2], p, dx, dy, True)
                g.loop = 1
            elif op in (0x34, 0x35):
                c = self._pop()
                dx, dy, rz, rp = self._displacement(op)
                z = self.zp[2]
                start = 0 if c == 0 else z.ends[c - 1] + 1
                stop = z.ends[c] + 1
                for i in range(start, stop):
                    if rz is not z or rp != i:
                        self._shift_point(z, i, dx, dy, True)
            elif op in (0x36, 0x37):
                e = self._pop()
                dx, dy, rz, rp = self._displacement(op)
                z = self._zone(e)
                limit = z.n if e == 0 else (z.ends[-1] + 1 if z.ends else 0)
                for i in range(limit):
                    if rz is not z or rp != i:
                        self._shift_point(z, i, dx, dy, False)
            elif op == 0x38:
                d = self._pop()
                dx, dy = mul14(d, g.fv[0]), mul14(d, g.fv[1])
                for _ in range(max(1, g.loop)):
                    p = self._pop()
                    self._shift_point(self.zp[2], p, dx, dy, True)
                g.loop = 1
            elif op == 0x39:
                self._ip()
            elif op in (0x3A, 0x3B):
                d, p = self._pop(), self._pop()
                z0, z1 = self.zp[0], self.zp[1]
                if g.gep1 == 0:
                    z1.org[p] = list(z0.org[g.rp0])
                    self._move_orig(z1, p, d)
                    z1.cur[p] = list(z1.org[p])
                dist = self._project(*z1.cur[p], *z0.cur[g.rp0])
                self._move(z1, p, d - dist)
                g.rp1 = g.rp0
                g.rp2 = p
                if op & 1:
                    g.rp0 = p
            elif op == 0x3C:
                z0, z1 = self.zp[0], self.zp[1]
                for _ in range(max(1, g.loop)):
                    p = self._pop()
                    d = self._project(*z1.cur[p], *z0.cur[g.rp0])
                    self._move(z1, p, -d)
                g.loop = 1
            elif op == 0x3D:
                g.round_state = 2
            elif op in (0x3E, 0x3F):
                n, p = self._pop(), self._pop()
                z = self.zp[0]
                d = self._read_cvt(n)
                if g.gep0 == 0:
                    z.org[p] = [mul14(d, g.fv[0]), mul14(d, g.fv[1])]
                    z.cur[p] = list(z.org[p])
                org = self._project(*z.cur[p])
                if op & 1:
                    if abs(d - org) > g.cut_in:
                        d = org
                    d = self._round(d)
                self._move(z, p, d - org)
                g.rp0 = g.rp1 = p
            elif op == 0x42:
                v, k = self._pop(), self._pop()
                self.storage[k] = v
            elif op == 0x43:
                k = self._pop()
                st.append(self.storage.get(k, 0))
            elif op == 0x44:
                v, k = self._pop(), self._pop()
                self._write_cvt(k, v)
            elif op == 0x45:
                st.append(self._read_cvt(self._pop()))
            elif op in (0x46, 0x47):
                p = self._pop()
                z = self.zp[2]
                st.append(self._dual(*z.org[p]) if op & 1 else self._project(*z.cur[p]))
            elif op == 0x48:
                v, p = self._pop(), self._pop()
                z = self.zp[2]
                k = self._project(*z.cur[p])
                self._move(z, p, v - k)
                if g.gep2 == 0:
                    z.org[p] = list(z.cur[p])
            elif op in (0x49, 0x4A):
                K, L = self._pop(), self._pop()
                z0, z1 = self.zp[0], self.zp[1]
                if op & 1:
                    d = self._project(*z0.cur[L], *z1.cur[K])
                elif g.gep0 == 0 or g.gep1 == 0:
                    d = self._dual(*z0.org[L], *z1.org[K])
                else:
                    d = mulfix(self._dual(*z0.orus[L], *z1.orus[K]), self.scale)
                st.append(d)
            elif op in (0x4B, 0x4C):
                st.append(self.ppem)
            elif op == 0x4D:
                g.auto_flip = True
            elif op == 0x4E:
                g.auto_flip = False
            elif op == 0x4F:
                self._pop()
            elif 0x50 <= op <= 0x55:
                b, a = self._pop(), self._pop()
                st.append(int((a < b, a <= b, a > b, a >= b, a == b, a != b)[op - 0x50]))
            elif op == 0x56:
                st.append(int((self._round(self._pop()) & 127) == 64))
            elif op == 0x57:
                st.append(int((self._round(self._pop()) & 127) == 0))
            elif op == 0x58:
                if self._pop() == 0:
                    stop = self._find(code, ip + 1, end, (0x1B, 0x59))
                    nxt = stop + 1
            elif op == 0x59:
                pass
            elif op == 0x5A:
                b, a = self._pop(), self._pop()
                st.append(int(bool(a) and bool(b)))
            elif op == 0x5B:
                b, a = self._pop(), self._pop()
                st.append(int(bool(a) or bool(b)))
            elif op == 0x5C:
                st.append(int(not self._pop()))
            elif op in (0x5D, 0x71, 0x72):
                self._deltap({0x5D: 0, 0x71: 16, 0x72: 32}[op])
            elif op == 0x5E:
                g.delta_base = self._pop()
            elif op == 0x5F:
                g.delta_shift = self._pop()
            elif op == 0x60:
                b, a = self._pop(), self._pop()
                st.append(a + b)
            elif op == 0x61:
                b, a = self._pop(), self._pop()
                st.append(a - b)
            elif op == 0x62:
                b, a = self._pop(), self._pop()
                if b == 0:
                    raise TTError("divide by zero")
                st.append(muldiv_floor(a, 64, b))
            elif op == 0x63:
                b, a = self._pop(), self._pop()
                st.append(muldiv(a, b, 64))
            elif op == 0x64:
                st.append(abs(self._pop()))
            elif op == 0x65:
                st.append(-self._pop())
            elif op == 0x66:
                st.append(self._pop() & -64)
            elif op == 0x67:
                st.append((self._pop() + 63) & -64)
            elif 0x68 <= op <= 0x6B:
                st.append(self._round(self._pop()))
            elif 0x6C <= op <= 0x6F:
                st.append(self._pop())
            elif op == 0x70:
                v, k = self._pop(), self._pop()
                self._write_cvt(k, mulfix(v, self.scale))
            elif op in (0x73, 0x74, 0x75):
                self._deltac({0x73: 0, 0x74: 16, 0x75: 32}[op])
            elif op == 0x76:
                self._super(0x4000, self._pop())
                g.round_state = 6
            elif op == 0x77:
                self._super(0x2D41, self._pop())
                g.round_state = 7
            elif op in (0x78, 0x79):
                e, off = self._pop(), self._pop()
                if (e != 0) == (op == 0x78):
                    if off == 0:
                        raise TTError("jump by zero")
                    nxt = ip + off
            elif op == 0x7A:
                g.round_state = 5
            elif op == 0x7C:
                g.round_state = 4
            elif op == 0x7D:
                g.round_state = 3
            elif op in (0x7E, 0x7F):
                self._pop()
            elif op == 0x80:
                z = self.zp[0]
                for _ in range(max(1, g.loop)):
                    p = self._pop()
                    z.on[p] = not z.on[p]
                g.loop = 1
            elif op in (0x81, 0x82):
                k, l = self._pop(), self._pop()
                z = self.glyph_zone
                for i in range(l, k + 1):
                    z.on[i] = op == 0x81
            elif op == 0x85:
                a = self._pop()
                t = a & 0xFF
                if t == 0xFF:
                    g.scan_control = True
                elif t == 0:
                    g.scan_control = False
                else:
                    if a & 0x100 and self.ppem <= t:
                        g.scan_control = True
                    if a & 0x800 and self.ppem > t:
                        g.scan_control = False
            elif op in (0x86, 0x87):
                p1, p2 = self._pop(), self._pop()
                z1, z2 = self.zp[1], self.zp[2]
                o = op
                A, B = z1.org[p2][0] - z2.org[p1][0], z1.org[p2][1] - z2.org[p1][1]
                if A == 0 and B == 0:
                    A, o = 0x4000, 0
                if o & 1:
                    A, B = -B, A
                g.dv = _normalize(A, B)
                o = op
                A, B = z1.cur[p2][0] - z2.cur[p1][0], z1.cur[p2][1] - z2.cur[p1][1]
                if A == 0 and B == 0:
                    A, o = 0x4000, 0
                if o & 1:
                    A, B = -B, A
                g.pv = _normalize(A, B)
            elif op == 0x88:
                sel = self._pop()
                st.append(40 if sel & 1 else 0)
            elif op == 0x89:
                f = self._pop()
                stop = self._endf(code, ip + 1, end)
                self.idefs[f] = (code, ip + 1, stop)
                nxt = stop + 1
            elif op == 0x8A:
                a, b, c = st[-3], st[-2], st[-1]
                st[-3], st[-2], st[-1] = b, c, a
            elif op == 0x8B:
                b, a = self._pop(), self._pop()
                st.append(max(a, b))
            elif op == 0x8C:
                b, a = self._pop(), self._pop()
                st.append(min(a, b))
            elif op == 0x8D:
                a = self._pop()
                if a >= 0:
                    g.scan_type = a & 0xFFFF
            elif op == 0x8E:
                k, l = self._pop(), self._pop()
                if 1 <= k <= 3:
                    mask = 1 << (k - 1)
                    g.instruct_control = (g.instruct_control & ~mask) | (l & mask)
            elif 0xC0 <= op <= 0xDF:
                self._mdrp(op)
            elif op >= 0xE0:
                self._mirp(op)
            elif op in self.idefs:
                self._call(self.idefs[op])
            else:
                raise TTError("unknown instruction 0x%02X" % op)
            ip = nxt

    def _call(self, body):
        self.depth += 1
        if self.depth > MAX_CALLS:
            raise TTError("calls nested too deep")
        code, start, stop = body
        self._exec(code, start, stop + 1, True)
        self.depth -= 1

    def _read_cvt(self, k: int) -> int:
        if not 0 <= k < len(self.cvt):
            raise TTError("CVT index %d" % k)
        return self.cvt[k]

    def _write_cvt(self, k: int, v: int):
        if not 0 <= k < len(self.cvt):
            raise TTError("CVT index %d" % k)
        self.cvt[k] = v

    def _displacement(self, op: int) -> tuple:
        g = self.gs
        if op & 1:
            z, p = self.zp[0], g.rp1
        else:
            z, p = self.zp[1], g.rp2
        d = self._project(*z.cur[p], *z.org[p])
        self._compute()
        return muldiv(d, g.fv[0], self.fdp), muldiv(d, g.fv[1], self.fdp), z, p

    def _shift_point(self, z: Zone, p: int, dx: int, dy: int, touch: bool):
        fv = self.gs.fv
        if fv[0]:
            z.cur[p][0] += dx
            if touch:
                z.touch[p] |= TOUCH_X
        if fv[1]:
            z.cur[p][1] += dy
            if touch:
                z.touch[p] |= TOUCH_Y

    def _isect(self, p, a0, a1, b0, b1):
        z0, z1, z2 = self.zp[0], self.zp[1], self.zp[2]
        dbx = z0.cur[b1][0] - z0.cur[b0][0]
        dby = z0.cur[b1][1] - z0.cur[b0][1]
        dax = z1.cur[a1][0] - z1.cur[a0][0]
        day = z1.cur[a1][1] - z1.cur[a0][1]
        dx = z0.cur[b0][0] - z1.cur[a0][0]
        dy = z0.cur[b0][1] - z1.cur[a0][1]
        disc = muldiv(dax, -dby, 0x40) + muldiv(day, dbx, 0x40)
        dotp = muldiv(dax, dbx, 0x40) + muldiv(day, dby, 0x40)
        if 19 * abs(disc) > abs(dotp):
            val = muldiv(dx, -dby, 0x40) + muldiv(dy, dbx, 0x40)
            z2.cur[p] = [z1.cur[a0][0] + muldiv(val, dax, disc), z1.cur[a0][1] + muldiv(val, day, disc)]
        else:
            z2.cur[p] = [(z1.cur[a0][0] + z1.cur[a1][0] + z0.cur[b0][0] + z0.cur[b1][0]) // 4,
                         (z1.cur[a0][1] + z1.cur[a1][1] + z0.cur[b0][1] + z0.cur[b1][1]) // 4]
        z2.touch[p] |= TOUCH_X | TOUCH_Y

    def _ip(self):
        g = self.gs
        z0, z1, z2 = self.zp
        twilight = g.gep0 == 0 or g.gep1 == 0 or g.gep2 == 0
        base_o = z0.org[g.rp1] if twilight else z0.orus[g.rp1]
        base_c = z0.cur[g.rp1]
        if twilight:
            old_range = self._dual(*z1.org[g.rp2], *base_o)
        else:
            old_range = self._dual(*z1.orus[g.rp2], *base_o)
        cur_range = self._project(*z1.cur[g.rp2], *base_c)
        for _ in range(max(1, g.loop)):
            p = self._pop()
            org = self._dual(*(z2.org[p] if twilight else z2.orus[p]), *base_o)
            cur = self._project(*z2.cur[p], *base_c)
            if org:
                new = muldiv(org, cur_range, old_range) if old_range else cur
            else:
                new = 0
            self._move(z2, p, new - cur)
        g.loop = 1

    def _iup(self, axis: int):
        z = self.glyph_zone
        mask = TOUCH_X if axis else TOUCH_Y
        a = 0 if axis else 1
        first = 0
        for end in z.ends:
            p = first
            while p <= end and not z.touch[p] & mask:
                p += 1
            if p <= end:
                first_t = cur_t = p
                p += 1
                while p <= end:
                    if z.touch[p] & mask:
                        self._iup_interp(z, a, cur_t + 1, p - 1, cur_t, p)
                        cur_t = p
                    p += 1
                if cur_t == first_t:
                    d = z.cur[cur_t][a] - z.org[cur_t][a]
                    if d:
                        for i in range(first, end + 1):
                            if i != cur_t:
                                z.cur[i][a] += d
                else:
                    self._iup_interp(z, a, cur_t + 1, end, cur_t, first_t)
                    if first_t > first:
                        self._iup_interp(z, a, first, first_t - 1, cur_t, first_t)
            first = end + 1

    @staticmethod
    def _iup_interp(z: Zone, a: int, p1: int, p2: int, r1: int, r2: int):
        if p1 > p2:
            return
        o1, o2 = z.orus[r1][a], z.orus[r2][a]
        if o1 > o2:
            o1, o2 = o2, o1
            r1, r2 = r2, r1
        org1, org2 = z.org[r1][a], z.org[r2][a]
        cur1, cur2 = z.cur[r1][a], z.cur[r2][a]
        d1, d2 = cur1 - org1, cur2 - org2
        if cur1 == cur2 or o1 == o2:
            for i in range(p1, p2 + 1):
                x = z.org[i][a]
                z.cur[i][a] = x + d1 if x <= org1 else x + d2 if x >= org2 else cur1
            return
        scale = None
        for i in range(p1, p2 + 1):
            x = z.org[i][a]
            if x <= org1:
                x += d1
            elif x >= org2:
                x += d2
            else:
                if scale is None:
                    scale = divfix(cur2 - cur1, o2 - o1)
                x = cur1 + mulfix(z.orus[i][a] - o1, scale)
            z.cur[i][a] = x

    def _deltap(self, extra: int):
        g = self.gs
        n = self._pop()
        z = self.zp[0]
        for _ in range(n):
            p = self._pop()
            arg = self._pop()
            if not 0 <= p < z.n:
                continue
            c = ((arg & 0xF0) >> 4) + extra + g.delta_base
            if c == self.ppem:
                b = (arg & 0xF) - 8
                if b >= 0:
                    b += 1
                self._move(z, p, b * (1 << (6 - g.delta_shift)))

    def _deltac(self, extra: int):
        g = self.gs
        n = self._pop()
        for _ in range(n):
            k = self._pop()
            arg = self._pop()
            c = ((arg & 0xF0) >> 4) + extra + g.delta_base
            if c == self.ppem and 0 <= k < len(self.cvt):
                b = (arg & 0xF) - 8
                if b >= 0:
                    b += 1
                self.cvt[k] += b * (1 << (6 - g.delta_shift))

    def _mdrp(self, op: int):
        g = self.gs
        p = self._pop()
        z0, z1 = self.zp[0], self.zp[1]
        if g.gep0 == 0 or g.gep1 == 0:
            org = self._dual(*z1.org[p], *z0.org[g.rp0])
        else:
            org = mulfix(self._dual(*z1.orus[p], *z0.orus[g.rp0]), self.scale)
        if abs(org - g.sw_value) < g.sw_cut_in:
            org = g.sw_value if org >= 0 else -g.sw_value
        d = self._round(org) if op & 4 else org
        if op & 8:
            if org >= 0:
                d = max(d, g.min_distance)
            else:
                d = min(d, -g.min_distance)
        cur = self._project(*z1.cur[p], *z0.cur[g.rp0])
        self._move(z1, p, d - cur)
        g.rp1 = g.rp0
        g.rp2 = p
        if op & 16:
            g.rp0 = p

    def _mirp(self, op: int):
        g = self.gs
        n, p = self._pop(), self._pop()
        z0, z1 = self.zp[0], self.zp[1]
        cvt = 0 if n == -1 else self._read_cvt(n)
        if abs(cvt - g.sw_value) < g.sw_cut_in:
            cvt = g.sw_value if cvt >= 0 else -g.sw_value
        if g.gep1 == 0:
            z1.org[p] = [z0.org[g.rp0][0] + mul14(cvt, g.fv[0]), z0.org[g.rp0][1] + mul14(cvt, g.fv[1])]
            z1.cur[p] = list(z1.org[p])
        org = self._dual(*z1.org[p], *z0.org[g.rp0])
        cur = self._project(*z1.cur[p], *z0.cur[g.rp0])
        if g.auto_flip and (org ^ cvt) < 0:
            cvt = -cvt
        if op & 4:
            if g.gep0 == g.gep1 and abs(cvt - org) > g.cut_in:
                cvt = org
            d = self._round(cvt)
        else:
            d = cvt
        if op & 8:
            if org >= 0:
                d = max(d, g.min_distance)
            else:
                d = min(d, -g.min_distance)
        self._move(z1, p, d - cur)
        g.rp1 = g.rp0
        if op & 16:
            g.rp0 = p
        g.rp2 = p

    def run_glyph(self, zone: Zone, code: bytes):
        self.glyph_zone = zone
        self.cvt = list(self.prep_cvt)
        self.gs = self.default_gs.copy()
        if self.gs.instruct_control & 1 or not code:
            return
        self._run_top(code)


def _phantoms(font, name: str, xmin: int) -> list:
    adv, lsb = font["hmtx"][name]
    x0 = xmin - lsb
    return [(x0, 0), (x0 + adv, 0), (0, 0), (0, 0)]


def load(machine: Machine | None, font, name: str, hinted: bool, depth: int = 0) -> tuple:
    glyf = font["glyf"]
    g = glyf[name]
    scale = machine.scale if machine else divfix(PPEM_DEFAULT << 6, font["head"].unitsPerEm)
    if g.isComposite():
        pts, on, ends = [], [], []
        if depth > 8:
            return pts, on, ends
        for comp in g.components:
            sp, so, se = load(machine, font, comp.glyphName, hinted, depth + 1)
            if hasattr(comp, "transform"):
                (xx, xy), (yx, yy) = comp.transform
                sp = [[round(x * xx + y * yx), round(x * xy + y * yy)] for x, y in sp]
            dx, dy = mulfix(comp.x, scale), mulfix(comp.y, scale)
            if hinted and comp.flags & ROUND_XY_TO_GRID:
                dy = pix_round(dy)
            base = len(pts)
            pts += [[x + dx, y + dy] for x, y in sp]
            on += so
            ends += [e + base for e in se]
        return pts, on, ends
    if not getattr(g, "numberOfContours", 0):
        return [], [], []
    coords, ends, flags = g.getCoordinates(glyf)
    orus = [(int(x), int(y)) for x, y in coords] + _phantoms(font, name, g.xMin)
    org = [[mulfix(x, scale), mulfix(y, scale)] for x, y in orus]
    on = [bool(f & flagOnCurve) for f in flags] + [True] * 4
    n = len(coords)
    if hinted and machine is not None:
        zone = Zone(orus, org, on, list(ends))
        for k in (n, n + 1):
            zone.cur[k][0] = pix_round(zone.cur[k][0])
        for k in (n + 2, n + 3):
            zone.cur[k][1] = pix_round(zone.cur[k][1])
        prog = g.program.getBytecode() if hasattr(g, "program") and g.program else b""
        machine.run_glyph(zone, prog)
        return [list(p) for p in zone.cur[:n]], zone.on[:n], list(ends)
    return [list(p) for p in org[:n]], on[:n], list(ends)


PPEM_DEFAULT = 16


def _flatten(pts: list, on: list, ends: list) -> list:
    segs = []
    start = 0
    for end in ends:
        cp = [(pts[i][0] / 64.0, pts[i][1] / 64.0) for i in range(start, end + 1)]
        co = on[start:end + 1]
        start = end + 1
        if len(cp) < 2:
            continue
        k = next((i for i, f in enumerate(co) if f), None)
        if k is None:
            first = ((cp[0][0] + cp[-1][0]) / 2, (cp[0][1] + cp[-1][1]) / 2)
            seq = [(first, True)] + list(zip(cp, co))
        else:
            seq = list(zip(cp[k:] + cp[:k], co[k:] + co[:k]))
        seq.append(seq[0])
        cur = seq[0][0]
        ctrl = None
        own: list = []
        for p, is_on in seq[1:]:
            if is_on:
                if ctrl is None:
                    own.append((cur, p))
                else:
                    _quad(own, cur, ctrl, p)
                    ctrl = None
                cur = p
            else:
                if ctrl is not None:
                    mid = ((ctrl[0] + p[0]) / 2, (ctrl[1] + p[1]) / 2)
                    _quad(own, cur, ctrl, mid)
                    cur = mid
                ctrl = p
        segs.append(own)
    return segs


def _quad(segs: list, a, b, c):
    segs.append((a, b, c))


def _pieces(seg: tuple, k: int) -> list:
    if len(seg) == 2:
        return [seg]
    a, b, c = seg
    den = a[k] - 2 * b[k] + c[k]
    t = (a[k] - b[k]) / den if den else -1.0
    if not 0 < t < 1:
        return [seg]
    ab = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    bc = (b[0] + (c[0] - b[0]) * t, b[1] + (c[1] - b[1]) * t)
    m = (ab[0] + (bc[0] - ab[0]) * t, ab[1] + (bc[1] - ab[1]) * t)
    return [(a, ab, m), (m, bc, c)]


def _hit(seg: tuple, at: float, k: int):
    j = 1 - k
    if len(seg) == 2:
        (p, q) = seg
        return p[j] + (at - p[k]) * (q[j] - p[j]) / (q[k] - p[k])
    a, b, c = seg
    qa = a[k] - 2 * b[k] + c[k]
    qb = 2 * (b[k] - a[k])
    qc = a[k] - at
    if abs(qa) < 1e-12:
        t = -qc / qb if qb else 0.0
    else:
        root = math.sqrt(max(0.0, qb * qb - 4 * qa * qc))
        t1, t2 = (-qb + root) / (2 * qa), (-qb - root) / (2 * qa)
        t = t1 if -1e-9 <= t1 <= 1 + 1e-9 else t2
    t = min(max(t, 0.0), 1.0)
    u = 1 - t
    return u * u * a[j] + 2 * u * t * b[j] + t * t * c[j]


def chains(contours: list, vertical: bool) -> list:
    k = 0 if vertical else 1
    out = []
    for segs in contours:
        run: list = []
        for seg in segs:
            for piece in _pieces(seg, k):
                d = (piece[-1][k] > piece[0][k]) - (piece[-1][k] < piece[0][k])
                if d == 0:
                    continue
                if run and run[-1][0] == d:
                    run[-1][1].append(piece)
                else:
                    run.append([d, [piece]])
        if len(run) > 1 and run[0][0] == run[-1][0]:
            run[0][1][:0] = run.pop()[1]
        for d, pieces in run:
            vals = [p[0][k] for p in pieces] + [pieces[-1][-1][k]]
            out.append((d, pieces, min(vals), max(vals)))
    return out


def _spans(found: list, at: float, vertical: bool) -> list:
    hits = []
    k = 0 if vertical else 1
    for d, pieces, lo, hi in found:
        if not lo <= at <= hi:
            continue
        for piece in pieces:
            a0, a1 = piece[0][k], piece[-1][k]
            if min(a0, a1) <= at <= max(a0, a1):
                hits.append((_hit(piece, at, k), d))
                break
    hits.sort()
    out, wind, start = [], 0, 0.0
    for b, w in hits:
        was = wind
        wind += w
        if was == 0 and wind != 0:
            start = b
        elif was != 0 and wind == 0:
            out.append((start, b))
    return out


def raster(pts: list, on: list, ends: list, dropout: bool = True) -> dict:
    contours = _flatten(pts, on, ends)
    if not any(contours):
        return {"x0": 0, "y0": 0, "width": 0, "height": 0, "rows": []}
    by_row, by_col = chains(contours, False), chains(contours, True)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, x1 = (min(xs) + 32) >> 6, (max(xs) + 32) >> 6
    y0, y1 = (min(ys) + 32) >> 6, (max(ys) + 32) >> 6
    x1 += x1 == x0
    y1 += y1 == y0
    w, h = x1 - x0, y1 - y0
    grid = [[False] * w for _ in range(h)]
    drops = []
    for r in range(h):
        yc = y0 + r + 0.5
        for a, b in _spans(by_row, yc, False):
            lo, hi = math.ceil(a - 0.5), math.floor(b - 0.5)
            if lo <= hi:
                for i in range(max(lo, x0), min(hi, x1 - 1) + 1):
                    grid[r][i - x0] = True
            elif dropout:
                drops.append((r, math.floor((a + b) / 2 - TIE) - x0, lo - x0, hi - x0, True))
    if dropout:
        for c in range(w):
            xc = x0 + c + 0.5
            for a, b in _spans(by_col, xc, True):
                lo, hi = math.ceil(a - 0.5), math.floor(b - 0.5)
                if lo > hi:
                    drops.append((math.floor((a + b) / 2 - TIE) - y0, c, lo - y0, hi - y0, False))
        for r, c, lo, hi, row in drops:
            if row:
                if not 0 <= r < h:
                    continue
                c = lo if c < 0 else hi if c >= w else c
                other = hi if c == lo else lo
                if 0 <= other < w and grid[r][other] or not 0 <= c < w:
                    continue
                grid[r][c] = True
            else:
                if not 0 <= c < w:
                    continue
                r = lo if r < 0 else hi if r >= h else r
                other = hi if r == lo else lo
                if 0 <= other < h and grid[other][c] or not 0 <= r < h:
                    continue
                grid[r][c] = True
    rows = ["".join("#" if grid[r][i] else "." for i in range(w)) for r in range(h - 1, -1, -1)]
    return {"x0": x0, "y0": y1, "width": w, "height": h, "rows": rows}


def outline_path(pts: list, on: list, ends: list) -> str:
    out = []
    start = 0
    for end in ends:
        cp = [(pts[i][0] / 64.0, pts[i][1] / 64.0) for i in range(start, end + 1)]
        co = on[start:end + 1]
        start = end + 1
        if len(cp) < 2:
            continue
        k = next((i for i, f in enumerate(co) if f), None)
        if k is None:
            seq = [(((cp[0][0] + cp[-1][0]) / 2, (cp[0][1] + cp[-1][1]) / 2), True)] + list(zip(cp, co))
        else:
            seq = list(zip(cp[k:] + cp[:k], co[k:] + co[:k]))
        f = lambda v: ("%.3f" % v).rstrip("0").rstrip(".")
        out.append("M%s %s" % (f(seq[0][0][0]), f(seq[0][0][1])))
        seq.append(seq[0])
        ctrl = None
        for p, is_on in seq[1:]:
            if is_on:
                out.append("L%s %s" % (f(p[0]), f(p[1])) if ctrl is None else "Q%s %s %s %s" % (f(ctrl[0]), f(ctrl[1]), f(p[0]), f(p[1])))
                ctrl = None
            else:
                if ctrl is not None:
                    mid = ((ctrl[0] + p[0]) / 2, (ctrl[1] + p[1]) / 2)
                    out.append("Q%s %s %s %s" % (f(ctrl[0]), f(ctrl[1]), f(mid[0]), f(mid[1])))
                ctrl = p
        out.append("Z")
    return "".join(out)


def render(font, name: str, ppem: int, hinted: bool = True, machine: Machine | None = None) -> dict:
    m = machine if machine is not None else (Machine(font, ppem) if hinted else None)
    if not hinted:
        m0 = _Scale(font, ppem)
        pts, on, ends = load(m0, font, name, False)
    else:
        pts, on, ends = load(m, font, name, True)
    dropout = bool(m and m.gs.scan_control) if hinted else True
    out = raster(pts, on, ends, dropout)
    out["path"] = outline_path(pts, on, ends)
    out["points"] = [[round(x / 64.0, 3), round(y / 64.0, 3)] for x, y in pts]
    adv = font["hmtx"][name][0]
    scale = m.scale if (hinted and m) else divfix(ppem << 6, font["head"].unitsPerEm)
    a = mulfix(adv, scale)
    out["advance"] = (pix_round(a) if hinted else a) / 64.0
    if hinted and m is not None and m.notes:
        out["notes"] = list(dict.fromkeys(m.notes))[:6]
    return out


class _Scale:
    def __init__(self, font, ppem: int):
        self.scale = divfix(int(ppem) << 6, font["head"].unitsPerEm)
