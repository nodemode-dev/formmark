from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, features

from app.doc.kerning import _Flat
from app.doc import outline, paths
from app.doc.model import ModelError

SUPER = 4
LEVEL = 128


def _polys(contours: list, k: float, ox: float, oy: float) -> list:
    pen = _Flat()
    outline.draw({"contours": contours, "components": []}, {}, pen)
    polys, cur, last = [], [], None
    for a, b in pen.segments:
        if last is None or a != last:
            if len(cur) > 2:
                polys.append(cur)
            cur = [a]
        cur.append(b)
        last = b
    if len(cur) > 2:
        polys.append(cur)
    return [[((x - ox) * k, (y - oy) * k) for x, y in p] for p in polys]


def _merged(polys: list) -> list:
    if not paths.available():
        return polys
    try:
        clean = paths.remove_overlap([[{"x": x, "y": y, "type": "line"} for x, y in p] for p in polys])
    except ModelError:
        return polys
    clean = [[(p["x"], p["y"]) for p in c] for c in clean if len(c) > 2]
    area = sum(paths.signed_area(p) for p in clean)
    return polys if abs(area - abs(sum(paths.signed_area(p) for p in polys))) <= 1 + area / 100000 else clean


def mask(contours: list, view: tuple, size: int, pad: float = 0.0) -> Image.Image:
    x, y, w, h = view
    side = size * SUPER
    k = side * (1 - 2 * pad) / max(w, h)
    ox = x - (side / k - w) / 2
    oy = y - (side / k - h) / 2
    winding = Image.new("L", (side, side), LEVEL)
    for poly in _merged(_polys(contours, k, ox, oy)):
        m = Image.new("L", (side, side), 0)
        ImageDraw.Draw(m).polygon(poly, fill=1)
        winding = (ImageChops.add if paths.signed_area(poly) > 0 else ImageChops.subtract)(winding, m)
    return winding.point([0 if v == LEVEL else 255 for v in range(256)]).resize((size, size), Image.LANCZOS)


def _rgb(colour: str) -> tuple:
    h = (colour or "#000000").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def render(icon: dict, size: int, colour: str = "#000000", background: str | None = None, pad: float = 0.0) -> Image.Image:
    img = Image.new("RGBA", (size, size), (*_rgb(background), 255) if background else (0, 0, 0, 0))
    layers = icon.get("layers") or [(icon["contours"], colour)]
    for contours, col in layers:
        m = mask(contours, icon["view"], size, pad)
        fill = Image.new("RGBA", (size, size), (*_rgb(col or colour), 255))
        img.paste(fill, (0, 0), m)
    return img


def save_webp(img: Image.Image, path: Path) -> None:
    if features.check("webp"):
        img.save(path)
        return
    try:
        from android.graphics import Bitmap
        from java.io import ByteArrayOutputStream
        from java.nio import ByteBuffer
    except ImportError:
        raise ModelError("FormMark cannot write WebP files here. Export PNG instead.") from None
    bitmap = Bitmap.createBitmap(img.width, img.height, Bitmap.Config.ARGB_8888)
    bitmap.setPremultiplied(False)
    bitmap.copyPixelsFromBuffer(ByteBuffer.wrap(img.convert("RGBA").tobytes()))
    out = ByteArrayOutputStream()
    if not bitmap.compress(Bitmap.CompressFormat.WEBP_LOSSLESS, 100, out):
        raise ModelError("Android could not write %s. Export PNG instead." % path.name)
    path.write_bytes(bytes(out.toByteArray()))
