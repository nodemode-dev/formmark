import base64
import math
import struct
import zlib

from app.doc.model import ModelError

CORNER_DEG = 32
FIT_ITERATIONS = 4
MAX_PIXELS = 1024 * 1024


def png_rgba(raw: bytes):
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ModelError("The image is not a PNG.")
    pos, chunks, palette, trns = 8, [], None, None
    width = height = depth = ctype = interlace = None
    while pos + 8 <= len(raw):
        size, kind = struct.unpack(">I4s", raw[pos:pos + 8])
        body = raw[pos + 8:pos + 8 + size]
        pos += 12 + size
        if kind == b"IHDR":
            width, height, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = [tuple(body[i:i + 3]) for i in range(0, len(body), 3)]
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            chunks.append(body)
        elif kind == b"IEND":
            break
    if not width or depth != 8 or interlace:
        raise ModelError("FormMark reads 8-bit, non-interlaced PNG images; save the image that way or trace it from the window.")
    if width * height > MAX_PIXELS:
        raise ModelError("The image is larger than one million pixels.")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if channels is None:
        raise ModelError("The PNG's colour type is not supported.")
    data = zlib.decompress(b"".join(chunks))
    stride = width * channels
    rows, prev, at = [], bytearray(stride), 0
    for _ in range(height):
        f = data[at]
        line = bytearray(data[at + 1:at + 1 + stride])
        at += 1 + stride
        for i in range(stride):
            a = line[i - channels] if i >= channels else 0
            b = prev[i]
            c = prev[i - channels] if i >= channels else 0
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + ((a + b) >> 1)) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    out = bytearray(width * height * 4)
    k = 0
    for line in rows:
        for x in range(width):
            if ctype == 6:
                r, g, b, al = line[x * 4:x * 4 + 4]
            elif ctype == 2:
                r, g, b = line[x * 3:x * 3 + 3]
                al = 255
            elif ctype == 0:
                r = g = b = line[x]
                al = 255
            elif ctype == 4:
                r = g = b = line[x * 2]
                al = line[x * 2 + 1]
            else:
                idx = line[x]
                r, g, b = palette[idx] if palette and idx < len(palette) else (0, 0, 0)
                al = trns[idx] if trns and idx < len(trns) else 255
            out[k:k + 4] = bytes((r, g, b, al))
            k += 4
    return width, height, bytes(out)


def decode(image: str = "", pixels: str = "", width: int = 0, height: int = 0):
    if pixels:
        try:
            data = base64.b64decode(pixels, validate=True)
        except ValueError:
            raise ModelError("pixels is not base64.") from None
        if width <= 0 or height <= 0 or width * height > MAX_PIXELS or len(data) != width * height * 4:
            raise ModelError("pixels is width times height RGBA bytes, at most one million pixels.")
        return width, height, data
    text = image.strip()
    if text.startswith("data:"):
        head, _, body = text.partition(",")
        if "image/png" not in head or "base64" not in head:
            raise ModelError("Give the image as a PNG data URL, a PNG file path or pixels.")
        return png_rgba(base64.b64decode(body))
    try:
        from pathlib import Path
        return png_rgba(Path(text).expanduser().read_bytes())
    except OSError as exc:
        raise ModelError("The image could not be read: %s" % exc.strerror) from None


def binarize(w, h, data, threshold=128, invert=False):
    mask = bytearray(w * h)
    for i in range(w * h):
        o = i * 4
        a = data[o + 3]
        if a < 16:
            continue
        lum = 0.2126 * data[o] + 0.7152 * data[o + 1] + 0.0722 * data[o + 2]
        eff = lum * (a / 255) + 255 * (1 - a / 255)
        ink = eff < threshold
        mask[i] = 1 if ink != invert else 0
    return mask


def trace_binary(mask, w, h):
    K = w + 1
    out: dict[int, list[int]] = {}

    def at(x, y):
        return 0 if x < 0 or y < 0 or x >= w or y >= h else mask[y * w + x]

    def edge(x1, y1, x2, y2):
        out.setdefault(y1 * K + x1, []).append(y2 * K + x2)

    for y in range(h):
        row = y * w
        for x in range(w):
            if not mask[row + x]:
                continue
            if not at(x, y - 1):
                edge(x, y, x + 1, y)
            if not at(x, y + 1):
                edge(x + 1, y + 1, x, y + 1)
            if not at(x - 1, y):
                edge(x, y + 1, x, y)
            if not at(x + 1, y):
                edge(x + 1, y, x + 1, y + 1)

    def direction(a, b):
        dx, dy = b % K - a % K, b // K - a // K
        return 0 if dx == 1 else 1 if dy == 1 else 2 if dx == -1 else 3

    rings = []
    while out:
        start = next(iter(out))
        ring, cur, d = [], start, -1
        guard = (w + 2) * (h + 2) * 4
        while guard > 0:
            guard -= 1
            ring.append((cur % K, cur // K))
            nxt = out.get(cur)
            if not nxt:
                break
            pick = 0
            if len(nxt) > 1 and d >= 0:
                rank = {1: 0, 0: 1, 3: 2, 2: 3}
                pick = min(range(len(nxt)), key=lambda j: rank[(direction(cur, nxt[j]) - d) % 4])
            to = nxt.pop(pick)
            if not nxt:
                del out[cur]
            d = direction(cur, to)
            cur = to
            if cur == start:
                rings.append(_collinear(ring))
                break
    return rings


def _collinear(ring):
    n = len(ring)
    if n < 3:
        return ring
    out = []
    for i in range(n):
        a, b, c = ring[i - 1], ring[i], ring[(i + 1) % n]
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]):
            out.append(b)
    return out if len(out) >= 3 else ring


def area(r):
    s = 0.0
    for i in range(len(r)):
        x0, y0 = r[i - 1]
        x1, y1 = r[i]
        s += x0 * y1 - x1 * y0
    return s / 2


def _pins(ring):
    n = len(ring)
    pins = [False] * n
    for i in range(n):
        a, b, c = ring[i - 1], ring[i], ring[(i + 1) % n]
        l1, l2 = math.dist(a, b), math.dist(b, c)
        if l1 < 2.2 or l2 < 2.2:
            continue
        cos = ((b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1])) / (l1 * l2)
        if math.degrees(math.acos(max(-1, min(1, cos)))) > 60:
            pins[i] = True
    return pins


def _cut(pts, pins):
    n = len(pts)
    out, outp = [], []
    for i in range(n):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        if pins[i]:
            out.append(b)
            outp.append(True)
            continue
        li, lo = math.dist(a, b), math.dist(b, c)
        if li < 1e-12 or lo < 1e-12:
            continue
        ti, to = min(0.25, 1 / li), min(0.25, 1 / lo)
        out += [(b[0] + (a[0] - b[0]) * ti, b[1] + (a[1] - b[1]) * ti), (b[0] + (c[0] - b[0]) * to, b[1] + (c[1] - b[1]) * to)]
        outp += [False, False]
    return out, outp


def _norm(v):
    length = math.hypot(*v)
    return (0.0, 0.0) if length < 1e-12 else (v[0] / length, v[1] / length)


def _bez(b, t):
    u = 1 - t
    return (u ** 3 * b[0][0] + 3 * u * u * t * b[1][0] + 3 * u * t * t * b[2][0] + t ** 3 * b[3][0],
            u ** 3 * b[0][1] + 3 * u * u * t * b[1][1] + 3 * u * t * t * b[2][1] + t ** 3 * b[3][1])


def _generate(pts, u, t1, t2):
    first, last = pts[0], pts[-1]
    c00 = c01 = c11 = x0 = x1 = 0.0
    for p, t in zip(pts, u):
        v = 1 - t
        b0, b1, b2, b3 = v ** 3, 3 * t * v * v, 3 * t * t * v, t ** 3
        a1, a2 = (t1[0] * b1, t1[1] * b1), (t2[0] * b2, t2[1] * b2)
        c00 += a1[0] * a1[0] + a1[1] * a1[1]
        c01 += a1[0] * a2[0] + a1[1] * a2[1]
        c11 += a2[0] * a2[0] + a2[1] * a2[1]
        tmp = (p[0] - (first[0] * (b0 + b1) + last[0] * (b2 + b3)), p[1] - (first[1] * (b0 + b1) + last[1] * (b2 + b3)))
        x0 += a1[0] * tmp[0] + a1[1] * tmp[1]
        x1 += a2[0] * tmp[0] + a2[1] * tmp[1]
    det = c00 * c11 - c01 * c01
    al = (x0 * c11 - x1 * c01) / det if det else 0
    ar = (c00 * x1 - c01 * x0) / det if det else 0
    seg = math.dist(first, last)
    if al < 1e-6 * seg or ar < 1e-6 * seg:
        al = ar = seg / 3
    return (first, (first[0] + t1[0] * al, first[1] + t1[1] * al), (last[0] + t2[0] * ar, last[1] + t2[1] * ar), last)


def _error(pts, b, u):
    worst, split = 0.0, len(pts) // 2
    for i in range(1, len(pts) - 1):
        q = _bez(b, u[i])
        e = (q[0] - pts[i][0]) ** 2 + (q[1] - pts[i][1]) ** 2
        if e > worst:
            worst, split = e, i
    return math.sqrt(worst), split


def _newton(b, p, t):
    q = _bez(b, t)
    d1 = [(3 * (b[k + 1][0] - b[k][0]), 3 * (b[k + 1][1] - b[k][1])) for k in range(3)]
    v = 1 - t
    qp = (d1[0][0] * v * v + d1[1][0] * 2 * v * t + d1[2][0] * t * t, d1[0][1] * v * v + d1[1][1] * 2 * v * t + d1[2][1] * t * t)
    d2 = [(2 * (d1[1][0] - d1[0][0]), 2 * (d1[1][1] - d1[0][1])), (2 * (d1[2][0] - d1[1][0]), 2 * (d1[2][1] - d1[1][1]))]
    qpp = (d2[0][0] * v + d2[1][0] * t, d2[0][1] * v + d2[1][1] * t)
    diff = (q[0] - p[0], q[1] - p[1])
    num = diff[0] * qp[0] + diff[1] * qp[1]
    den = qp[0] ** 2 + qp[1] ** 2 + diff[0] * qpp[0] + diff[1] * qpp[1]
    return t if abs(den) < 1e-12 else min(1.0, max(0.0, t - num / den))


def _fit(pts, t1, t2, tol, out):
    if len(pts) == 2:
        d = math.dist(pts[0], pts[1]) / 3
        out.append((((pts[0][0] + t1[0] * d, pts[0][1] + t1[1] * d)), (pts[1][0] + t2[0] * d, pts[1][1] + t2[1] * d), pts[1]))
        return
    u = [0.0]
    for i in range(1, len(pts)):
        u.append(u[-1] + math.dist(pts[i], pts[i - 1]))
    total = u[-1] or 1
    u = [x / total for x in u]
    b = _generate(pts, u, t1, t2)
    err, split = _error(pts, b, u)
    if err < tol:
        out.append(b[1:])
        return
    if err < tol * 16:
        for _ in range(FIT_ITERATIONS):
            u = [_newton(b, p, t) for p, t in zip(pts, u)]
            b = _generate(pts, u, t1, t2)
            err, split = _error(pts, b, u)
            if err < tol:
                out.append(b[1:])
                return
    tc = _norm((pts[split - 1][0] - pts[split + 1][0], pts[split - 1][1] - pts[split + 1][1]))
    if tc == (0.0, 0.0):
        tc = _norm((pts[split - 1][0] - pts[split][0], pts[split - 1][1] - pts[split][1]))
    _fit(pts[:split + 1], t1, tc, tol, out)
    _fit(pts[split:], (-tc[0], -tc[1]), t2, tol, out)


def _straight(pts, tol):
    if len(pts) <= 2:
        return True
    a, b = pts[0], pts[-1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    if length < 1e-12:
        return False
    return all(abs((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) / length <= tol for p in pts[1:-1])


def fit_ring(ring, tol, corner_deg=CORNER_DEG):
    n = len(ring)
    if n < 3:
        return None
    corners = []
    for i in range(n):
        a, b, c = ring[i - 1], ring[i], ring[(i + 1) % n]
        d1, d2 = _norm((b[0] - a[0], b[1] - a[1])), _norm((c[0] - b[0], c[1] - b[1]))
        if math.degrees(math.acos(max(-1, min(1, d1[0] * d2[0] + d1[1] * d2[1])))) > corner_deg:
            corners.append(i)
    if not corners:
        far = max(range(1, n), key=lambda i: math.dist(ring[i], ring[0]))
        corners = sorted([0, far])
    points = []
    for k, start in enumerate(corners):
        end = corners[(k + 1) % len(corners)]
        run, i = [], start
        while True:
            run.append(ring[i])
            if i == end and len(run) > 1:
                break
            i = (i + 1) % n
            if len(run) > n + 1:
                break
        if _straight(run, tol * 0.35):
            points.append({"x": run[-1][0], "y": run[-1][1], "type": "line"})
            continue
        ctrl = []
        _fit(run, _norm((run[1][0] - run[0][0], run[1][1] - run[0][1])), _norm((run[-2][0] - run[-1][0], run[-2][1] - run[-1][1])), tol, ctrl)
        for c1, c2, p in ctrl:
            points += [{"x": c1[0], "y": c1[1]}, {"x": c2[0], "y": c2[1]}, {"x": p[0], "y": p[1], "type": "curve"}]
    return points


def rings_to_contours(rings, smooth, size):
    tol = max(size * 2e-3, 0.85)
    out = []
    for r in rings:
        pts, pins = r, _pins(r)
        for _ in range(smooth):
            pts, pins = _cut(pts, pins)
        c = fit_ring(pts, tol, 40)
        if c:
            out.append(c)
    return out


def trace(w, h, data, threshold=128, invert=False, smooth=3, min_area=4):
    rings = [r for r in trace_binary(binarize(w, h, data, threshold, invert), w, h) if abs(area(r)) >= min_area]
    return rings_to_contours(rings, smooth, max(w, h)), rings


def quantize(w, h, data, k):
    n = w * h
    stride = max(1, n // 24000)
    px = [(data[i * 4], data[i * 4 + 1], data[i * 4 + 2]) for i in range(0, n, stride) if data[i * 4 + 3] >= 128]
    if not px:
        return [], [-1] * n
    boxes = [px]
    while len(boxes) < k:
        best, bi, ch = -1, -1, 0
        for i, box in enumerate(boxes):
            if len(box) < 2:
                continue
            for c in range(3):
                vals = [p[c] for p in box]
                if max(vals) - min(vals) > best:
                    best, bi, ch = max(vals) - min(vals), i, c
        if bi < 0 or best < 8:
            break
        box = sorted(boxes[bi], key=lambda p: p[ch])
        mid = len(box) // 2
        boxes[bi:bi + 1] = [box[:mid], box[mid:]]
    pal = [tuple(round(sum(p[c] for p in b) / len(b)) for c in range(3)) for b in boxes]
    for _ in range(4):
        sums = [[0, 0, 0, 0] for _ in pal]
        for p in px:
            j = min(range(len(pal)), key=lambda q: (p[0] - pal[q][0]) ** 2 + (p[1] - pal[q][1]) ** 2 + (p[2] - pal[q][2]) ** 2)
            s = sums[j]
            s[0] += p[0]; s[1] += p[1]; s[2] += p[2]; s[3] += 1
        moved = 0
        for j, s in enumerate(sums):
            if s[3]:
                nxt = (round(s[0] / s[3]), round(s[1] / s[3]), round(s[2] / s[3]))
                moved += sum(abs(a - b) for a, b in zip(nxt, pal[j]))
                pal[j] = nxt
        if moved < 3:
            break
    index = [-1] * n
    for i in range(n):
        o = i * 4
        if data[o + 3] < 128:
            continue
        r, g, b = data[o], data[o + 1], data[o + 2]
        index[i] = min(range(len(pal)), key=lambda q: (r - pal[q][0]) ** 2 + (g - pal[q][1]) ** 2 + (b - pal[q][2]) ** 2)
    return pal, index


def trace_colours(w, h, data, colours, smooth=3, min_area=4):
    pal, index = quantize(w, h, data, max(2, min(8, colours)) + 1)
    if not pal:
        return []
    border = [index[x] for x in range(w)] + [index[(h - 1) * w + x] for x in range(w)] + [index[y * w] for y in range(h)] + [index[y * w + w - 1] for y in range(h)]
    bg = max(set(border), key=border.count)
    layers = []
    for j, (r, g, b) in enumerate(pal):
        if j == bg:
            continue
        mask = bytearray(1 if v == j else 0 for v in index)
        filled = sum(mask)
        if filled < min_area:
            continue
        rings = [ring for ring in trace_binary(mask, w, h) if abs(area(ring)) >= min_area]
        if rings:
            layers.append({"colour": "#%02x%02x%02x" % (r, g, b), "area": filled, "contours": rings_to_contours(rings, smooth, max(w, h)), "rings": rings})
    layers.sort(key=lambda layer: -layer["area"])
    return layers


def bounds(rings):
    xs = [p[0] for r in rings for p in r]
    ys = [p[1] for r in rings for p in r]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def place(contours, box, upm, padding, fit=True):
    from app.doc import outline

    if not box or not contours:
        return []
    x0, y0, x1, y1 = box
    room = upm - 2 * padding
    k = room / max(x1 - x0, y1 - y0, 1) if fit else 1.0
    ox = padding + (room - (x1 - x0) * k) / 2 if fit else 0
    oy = padding + (room - (y1 - y0) * k) / 2 if fit else 0
    return [outline.reversed_direction([{**p, "x": outline._num(round(ox + (p["x"] - x0) * k, 2)), "y": outline._num(round(upm - (oy + (p["y"] - y0) * k), 2))} for p in c])
            for c in contours]
