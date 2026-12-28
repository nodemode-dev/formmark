import base64
import hashlib
import io
import math
import re
from pathlib import Path

from app.doc import fitcurve, paths, trace
from app.doc.model import ModelError

MAX_TRACE_PIXELS = 4 * 1024 * 1024
MAX_STORED_SIDE = 2048
ORIENTATION = 0x0112
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg")
HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def read_source(image: str) -> bytes:
    text = (image or "").strip()
    if not text:
        raise ModelError("Give the image as a PNG or JPEG file path or data URL.")
    if text.startswith("data:"):
        head, _, body = text.partition(",")
        if "base64" not in head or not any(k in head for k in ("image/png", "image/jpeg", "image/jpg")):
            raise ModelError("A data URL for an image is data:image/png;base64,... or data:image/jpeg;base64,...")
        try:
            return base64.b64decode(body, validate=False)
        except ValueError:
            raise ModelError("The data URL is not base64.") from None
    path = Path(text).expanduser()
    try:
        return path.read_bytes()
    except OSError as exc:
        raise ModelError("The image could not be read: %s" % (exc.strerror or exc)) from None


def _opened(raw: bytes) -> tuple:
    from PIL import Image, ImageOps

    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
        kind = img.format
        same = img.getexif().get(ORIENTATION, 1) == 1
        if not same:
            img = ImageOps.exif_transpose(img)
    except Exception:
        raise ModelError("The file is not a PNG or JPEG image FormMark can read.") from None
    if kind not in ("PNG", "JPEG", "MPO"):
        raise ModelError("FormMark places and traces PNG and JPEG images; this one is %s." % (kind or "another format"))
    if img.mode.startswith("I"):
        clear = img.info.pop("transparency", None)
        img = img.convert("I").point(lambda v: v * (1 / 257) + 0.5).convert("L")
        if isinstance(clear, int):
            img.info["transparency"] = round(clear / 257)
            img = img.convert("RGBA")
        same = False
    return img, same and kind == "PNG"


def decode(raw: bytes):
    try:
        img, _ = _opened(raw)
    except ImportError:
        return trace.png_rgba(raw)
    if img.width * img.height > MAX_TRACE_PIXELS * 4:
        raise ModelError("The image is larger than 16 million pixels.")
    rgba = img.convert("RGBA")
    return rgba.width, rgba.height, rgba.tobytes()


def stored_png(raw: bytes):
    try:
        from PIL import Image
    except ImportError:
        w, h, _ = trace.png_rgba(raw)
        return raw, w, h
    img, whole = _opened(raw)
    if img.mode not in ("RGBA", "RGB", "L", "LA"):
        img, whole = img.convert("RGBA"), False
    if max(img.size) > MAX_STORED_SIDE:
        k = MAX_STORED_SIDE / max(img.size)
        img, whole = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS), False
    if whole:
        return raw, img.width, img.height
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue(), img.width, img.height


def file_name(png: bytes) -> str:
    return "trace-%s.png" % hashlib.sha1(png).hexdigest()[:16]


def parse_colour(text: str):
    m = HEX.match((text or "").strip())
    if not m:
        raise ModelError("A colour is a hex value like #1a1a1a.")
    v = m.group(1)
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)


def field(w, h, data, threshold=128, invert=False, colour=None, spread=48):
    n = w * h
    out = [0.0] * n
    if colour is not None:
        cr, cg, cb = colour
        for i in range(n):
            o = i * 4
            a = data[o + 3] / 255
            r = data[o] * a + 255 * (1 - a)
            g = data[o + 1] * a + 255 * (1 - a)
            b = data[o + 2] * a + 255 * (1 - a)
            d = math.sqrt((r - cr) ** 2 + (g - cg) ** 2 + (b - cb) ** 2)
            out[i] = (d - spread) if invert else (spread - d)
        return out
    for i in range(n):
        o = i * 4
        a = data[o + 3] / 255
        lum = 0.2126 * data[o] + 0.7152 * data[o + 1] + 0.0722 * data[o + 2]
        eff = lum * a + 255 * (1 - a)
        out[i] = (eff - threshold) if invert else (threshold - eff)
    return out


def march(w, h, g):
    W = w + 2

    def val(x, y):
        if x < 0 or y < 0 or x >= w or y >= h:
            return -1.0
        v = g[y * w + x]
        return v if v != 0 else -1e-6

    segs = []
    for y in range(-1, h):
        rowa = [val(x, y) for x in range(-1, w + 1)]
        rowb = [val(x, y + 1) for x in range(-1, w + 1)]
        for x in range(-1, w):
            tl, tr = rowa[x + 1], rowa[x + 2]
            bl, br = rowb[x + 1], rowb[x + 2]
            st, sr, sb, sl = (tl > 0) != (tr > 0), (tr > 0) != (br > 0), (bl > 0) != (br > 0), (tl > 0) != (bl > 0)
            if not (st or sr or sb or sl):
                continue
            cx, cy = x + 0.5, y + 0.5
            pts = {}
            if st:
                t = tl / (tl - tr)
                pts["t"] = (((y + 1) * W + (x + 1)) * 2, (cx + t, cy))
            if sb:
                t = bl / (bl - br)
                pts["b"] = (((y + 2) * W + (x + 1)) * 2, (cx + t, cy + 1))
            if sl:
                t = tl / (tl - bl)
                pts["l"] = (((y + 1) * W + (x + 1)) * 2 + 1, (cx, cy + t))
            if sr:
                t = tr / (tr - br)
                pts["r"] = (((y + 1) * W + (x + 2)) * 2 + 1, (cx + 1, cy + t))
            if len(pts) == 2:
                a, b = pts.values()
                segs.append((a, b))
            else:
                centre = (tl + tr + bl + br) / 4
                if (centre > 0) == (tl > 0):
                    segs.append((pts["t"], pts["r"]))
                    segs.append((pts["b"], pts["l"]))
                else:
                    segs.append((pts["l"], pts["t"]))
                    segs.append((pts["r"], pts["b"]))
    touching: dict[int, list[int]] = {}
    where: dict[int, tuple] = {}
    for i, (a, b) in enumerate(segs):
        for k, p in (a, b):
            touching.setdefault(k, []).append(i)
            where[k] = p
    used = [False] * len(segs)
    rings = []
    for s in range(len(segs)):
        if used[s]:
            continue
        used[s] = True
        start = segs[s][0][0]
        cur = segs[s][1][0]
        ring = [where[start]]
        while cur != start:
            ring.append(where[cur])
            nxt = next((i for i in touching.get(cur, ()) if not used[i]), None)
            if nxt is None:
                break
            used[nxt] = True
            a, b = segs[nxt]
            cur = b[0] if a[0] == cur else a[0]
        if len(ring) >= 3:
            rings.append(ring)
    return rings


def ring_area(r):
    s = 0.0
    for i in range(len(r)):
        x0, y0 = r[i - 1]
        x1, y1 = r[i]
        s += x0 * y1 - x1 * y0
    return s / 2


def placement(w, h, matrix):
    xx, xy, yx, yy, dx, dy = matrix

    def to_units(p):
        x, y = p[0], h - p[1]
        return (xx * x + yx * y + dx, xy * x + yy * y + dy)

    return to_units, math.sqrt(abs(xx * yy - xy * yx)) or 1.0


def trace_contours(w, h, data, matrix, threshold=128, invert=False, colour=None, spread=48, tolerance=0.0, corner=40.0,
                   min_area=0.0, lines=True, extremes=True, curves="cubic", smooth=1):
    if w * h > MAX_TRACE_PIXELS:
        raise ModelError("Tracing reads images up to 4 million pixels; scale the image down first.")
    to_units, k = placement(w, h, matrix)
    tol = float(tolerance) if tolerance and tolerance > 0 else max(0.9 * k, 0.5)
    rings = march(w, h, field(w, h, data, threshold, invert, colour, spread))
    out = []
    for r in rings:
        a = abs(ring_area(r)) * k * k
        if a < max(0.0, float(min_area)) or a < k * k * 1.5:
            continue
        pts = [to_units(p) for p in r]
        c = fitcurve.fit_polyline(pts, closed=True, tolerance=tol, corner_deg=float(corner), lines=lines, reach=3.2 * k, step=0.7 * k, smooth=int(smooth),
                                   split_extremes=bool(extremes))
        if c:
            out.append(c)
    if out:
        out = paths.correct_direction(out)[0]
    return fitcurve.finish(out, curves, extremes, tol)
