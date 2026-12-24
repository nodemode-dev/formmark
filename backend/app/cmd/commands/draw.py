import base64
import copy
import json
import re
from pathlib import Path

from app.cmd.commands.glyph import MASTER, NAME, OUTLINE_MAX, _have, add as add_glyph, name_for
from app.cmd.registry import CommandError, Param, command
from app.doc import autotrace, drawing, fitcurve, model, outline
from app.doc.model import ModelError

IMAGE = Param("image", "string", "A PNG or JPEG file path, or a data:image/png or data:image/jpeg base64 URL.", False, 24_000_000)
ALL_MASTERS = Param("all_masters", "boolean", "true does the same in every master, so the glyph stays compatible; the given or first master only when left out.", False)
CURVES = Param("curves", "string", "cubic, quadratic, or auto (quadratic when the master's outlines are mostly quadratic, as TrueType sources are); auto when left out.", False, 10)
TOLERANCE = Param("tolerance", "number", "How far the curves may stray from the input, in units; chosen from the image or zoom when left out.", False)
CORNER = Param("corner", "number", "A turn sharper than this many degrees becomes a corner point; the rest stay smooth.", False)
LINES = Param("lines", "boolean", "true (the default) makes straight runs into line segments.", False)
EXTREMES = Param("extremes", "boolean", "true adds points at the horizontal and vertical extremes of curves.", False)
TRACE_PARAMS = (
    Param("threshold", "integer", "0 to 255: pixels darker than this are ink; 128 when left out.", False),
    Param("colour", "string", "Trace the pixels near this colour instead of dark ones, as hex like #c0392b.", False, 9),
    Param("spread", "number", "With colour: how far (0 to 441, RGB distance) a pixel may be from the colour and still count; 48 when left out.", False),
    Param("invert", "boolean", "true traces the light parts (or, with colour, everything but that colour).", False),
    TOLERANCE,
    Param("corner", "number", "A turn sharper than this many degrees becomes a corner; 40 when left out.", False),
    Param("min_area", "number", "Drop specks and holes smaller than this many square units; 0.15 percent of the em squared when left out.", False),
    LINES,
    Param("extremes", "boolean", "true (the default) adds points at the extremes of curves.", False),
    CURVES,
    Param("smooth", "integer", "0 to 4 passes that soften pixel steps before fitting; 1 when left out.", False),
)
WIDTHS = ("keep", "image", "fit")


def _opts(threshold=128, colour="", spread=48.0, invert=False, tolerance=0.0, corner=40.0, min_area=None, lines=True, extremes=True, curves="auto", smooth=1):
    return {"threshold": threshold, "colour": colour, "spread": spread, "invert": invert, "tolerance": tolerance, "corner": corner,
            "min_area": min_area, "lines": lines, "extremes": extremes, "curves": curves, "smooth": smooth}


def _curve_kind(data, i, curves: str) -> str:
    kind = (curves or "auto").strip().lower()
    if kind not in ("auto", "cubic", "quadratic"):
        raise CommandError("curves is cubic, quadratic or auto.")
    if kind == "auto":
        return "quadratic" if fitcurve.is_quadratic(data["masters"][i]["glyphs"]) else "cubic"
    return kind


def _band(data, i):
    info = data["masters"][i]["info"]
    upm = info.get("unitsPerEm", 1000)
    asc = info.get("ascender", upm)
    desc = info.get("descender", 0)
    return upm, asc, desc


def _matrix(w, h, data, i, x=None, y=None, height=None):
    _, asc, desc = _band(data, i)
    tall = float(height) if height else float(asc - desc or 1000)
    k = tall / max(1, h)
    return [outline._num(round(k, 6)), 0, 0, outline._num(round(k, 6)), outline._num(round(float(x or 0), 2)), outline._num(round(float(desc if y is None else y), 2))]


def _trace(data, i, w, h, rgba, matrix, o):
    upm, _, _ = _band(data, i)
    colour = None
    if o["colour"]:
        try:
            colour = autotrace.parse_colour(o["colour"])
        except ModelError as exc:
            raise CommandError(str(exc)) from None
    min_area = (upm * 0.0015 * upm) if o["min_area"] is None else max(0.0, float(o["min_area"]))
    if not o["tolerance"]:
        o = {**o, "tolerance": max(0.9 * abs(float(matrix[0]) or 1.0), upm * 0.0018)}
    try:
        return autotrace.trace_contours(w, h, rgba, matrix, threshold=max(0, min(255, int(o["threshold"]))), invert=bool(o["invert"]), colour=colour,
                                        spread=max(0.0, min(442.0, float(o["spread"]))), tolerance=float(o["tolerance"] or 0), corner=max(5.0, min(175.0, float(o["corner"]))),
                                        min_area=min_area, lines=bool(o["lines"]), extremes=bool(o["extremes"]), curves=_curve_kind(data, i, o["curves"]),
                                        smooth=max(0, min(4, int(o["smooth"]))))
    except ModelError as exc:
        raise CommandError(str(exc)) from None


def _decode(raw: bytes):
    try:
        return autotrace.decode(raw)
    except ModelError as exc:
        raise CommandError(str(exc)) from None


def _read(image: str) -> bytes:
    try:
        return autotrace.read_source(image)
    except ModelError as exc:
        raise CommandError(str(exc)) from None


def _source(doc, name, i, image, x=None, y=None, height=None):
    data = doc.data
    if image:
        w, h, rgba = _decode(_read(image))
        return w, h, rgba, _matrix(w, h, data, i, x, y, height)
    placed = data["masters"][i]["glyphs"][name].get("image")
    stored = (data.get("images") or {}).get((placed or {}).get("fileName"))
    if not placed or not stored:
        raise CommandError("%s has no background image in %s; place one with glyph.set_image or give image." % (name, data["masters"][i]["name"]))
    w, h, rgba = _decode(base64.b64decode(stored))
    return w, h, rgba, list(placed.get("transformation") or [1, 0, 0, 1, 0, 0])


def _with_width(g, contours, mode, side, w, matrix):
    mode = (mode or "keep").lower()
    if mode not in WIDTHS:
        raise CommandError("width is keep, image or fit.")
    if mode == "image":
        g["width"] = max(0, round(matrix[4] + w * matrix[0]))
    elif mode == "fit" and contours:
        b = outline.bounds({"contours": contours, "components": []}, {})
        if b:
            shift = round(side - b[0])
            contours[:] = [[{**p, "x": outline._num(p["x"] + shift)} for p in c] for c in contours]
            g["width"] = max(0, round(b[2] - b[0] + 2 * side))
    return contours


def _apply(doc, name, i, contours, replace, width="keep", side=50.0, w=0, matrix=None):
    g = copy.deepcopy(doc.data["masters"][i]["glyphs"][name])
    contours = _with_width(g, [list(c) for c in contours], width, side, w, matrix or [1, 0, 0, 1, 0, 0])
    g["contours"] = model.clean_contours(contours) if replace else g.get("contours", []) + model.clean_contours(contours)
    doc.set(("masters", i, "glyphs", name), g)
    return g


def _summary(contours):
    return {"contours": len(contours), "points": sum(len(c) for c in contours), "onCurve": sum(1 for c in contours for p in c if p.get("type"))}


def _store_image(doc, raw: bytes):
    try:
        png, w, h = autotrace.stored_png(raw)
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    fname = autotrace.file_name(png)
    if not isinstance(doc.data.get("images"), dict):
        doc.set(("images",), {fname: base64.b64encode(png).decode("ascii")})
    elif fname not in doc.data["images"]:
        doc.set(("images", fname), base64.b64encode(png).decode("ascii"))
    return fname, w, h


def _drop_orphans(doc):
    images = doc.data.get("images")
    if not isinstance(images, dict):
        return
    used = {(g.get("image") or {}).get("fileName") for m in doc.data["masters"] for g in m["glyphs"].values()}
    for fname in list(images):
        if fname not in used:
            doc.delete(("images", fname))


def _targets(data, master, all_masters):
    return list(range(len(data["masters"]))) if all_masters else [model.master_index(data, master or None)]


@command("glyph.set_image", "Place Background Image",
         "Place a PNG or JPEG image behind a glyph to draw or trace over, saved with the project, or change the placed image's position, height, opacity or lock. Without image, only the given settings change.",
         params=(NAME, IMAGE,
                 Param("x", "number", "Units from the glyph's origin to the image's left edge; 0 for a new image.", False),
                 Param("y", "number", "Units above the baseline of the image's bottom edge; the descender for a new image.", False),
                 Param("height", "number", "The image's height in units; the ascender to descender band for a new image.", False),
                 Param("opacity", "number", "0.05 to 1; 0.35 for a new image.", False),
                 Param("locked", "boolean", "true keeps the image from moving with the select tool; true for a new image.", False),
                 MASTER, ALL_MASTERS),
         destructive=False, idempotent=True)
def set_image(doc, name: str, image: str = "", x: float | None = None, y: float | None = None, height: float | None = None, opacity: float | None = None,
              locked: bool | None = None, master: str = "", all_masters: bool = False) -> dict:
    data = doc.need()
    _have(doc, name)
    fname = w = h = None
    if image:
        fname, w, h = _store_image(doc, _read(image))
    out = None
    for i in _targets(data, master, all_masters):
        g = copy.deepcopy(data["masters"][i]["glyphs"][name])
        old = g.get("image")
        if not fname and not old:
            raise CommandError("%s has no background image in %s; give image to place one." % (name, data["masters"][i]["name"]))
        if fname:
            matrix = _matrix(w, h, data, i, x, y, height)
            rec = {"fileName": fname, "transformation": matrix, "width": w, "height": h, "opacity": 0.35, "locked": True}
            if old:
                rec["opacity"], rec["locked"] = old.get("opacity", 0.35), old.get("locked", True)
        else:
            rec = copy.deepcopy(old)
            m = list(rec.get("transformation") or [1, 0, 0, 1, 0, 0])
            if height:
                k = float(height) / max(1, rec.get("height") or 1)
                m[0] = m[3] = outline._num(round(k, 6))
            if x is not None:
                m[4] = outline._num(round(float(x), 2))
            if y is not None:
                m[5] = outline._num(round(float(y), 2))
            rec["transformation"] = m
        if opacity is not None:
            rec["opacity"] = round(max(0.05, min(1.0, float(opacity))), 3)
        if locked is not None:
            rec["locked"] = bool(locked)
        g["image"] = rec
        doc.set(("masters", i, "glyphs", name), g)
        out = rec
    _drop_orphans(doc)
    return {"name": name, "image": out}


@command("glyph.remove_image", "Remove Background Image", "Take a glyph's background image away, in one master or every master.",
         params=(NAME, MASTER, ALL_MASTERS), destructive=True, idempotent=True)
def remove_image(doc, name: str, master: str = "", all_masters: bool = False) -> dict:
    data = doc.need()
    _have(doc, name)
    removed = 0
    for i in _targets(data, master, all_masters):
        g = data["masters"][i]["glyphs"][name]
        if g.get("image"):
            g = copy.deepcopy(g)
            g.pop("image")
            doc.set(("masters", i, "glyphs", name), g)
            removed += 1
    _drop_orphans(doc)
    return {"name": name, "removed": removed}


@command("glyph.image", "Read Background Image",
         "Read a glyph's background image in one master: its placement as a transformation [xx, xy, yx, yy, dx, dy] from image pixels (y up) to font units, its size in pixels, opacity and lock, and the PNG as a data URL.",
         params=(NAME, MASTER, Param("data", "boolean", "false leaves the PNG data out; it is included when left out.", False)),
         read_only=True, destructive=False, idempotent=True)
def read_image(doc, name: str, master: str = "", data: bool = True) -> dict:
    project = doc.need()
    _have(doc, name)
    i = model.master_index(project, master or None)
    rec = project["masters"][i]["glyphs"][name].get("image")
    if not rec:
        return {"name": name, "image": None}
    out = copy.deepcopy(rec)
    stored = (project.get("images") or {}).get(rec.get("fileName"))
    if data and stored:
        out["dataUrl"] = "data:image/png;base64," + stored
    return {"name": name, "master": project["masters"][i]["name"], "image": out}


def _trace_one(doc, name, master, image, x, y, height, o):
    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    w, h, rgba, matrix = _source(doc, name, i, image, x, y, height)
    return i, w, matrix, _trace(data, i, w, h, rgba, matrix, o)


PLACE_PARAMS = (Param("x", "number", "With image: units to its left edge; 0 when left out.", False),
                Param("y", "number", "With image: units above the baseline of its bottom edge; the descender when left out.", False),
                Param("height", "number", "With image: its height in units; the ascender to descender band when left out.", False))


@command("glyph.trace_preview", "Preview Trace",
         "Answer the outline that tracing a glyph's background image (or the given image) would make, as SVG path data and contours in font units with its contour and point counts, without changing anything.",
         params=(NAME, IMAGE, *PLACE_PARAMS, *TRACE_PARAMS, MASTER), read_only=True, destructive=False, idempotent=True)
def trace_preview(doc, name: str, image: str = "", x: float | None = None, y: float | None = None, height: float | None = None, threshold: int = 128,
                  colour: str = "", spread: float = 48.0, invert: bool = False, tolerance: float = 0.0, corner: float = 40.0, min_area: float | None = None,
                  lines: bool = True, extremes: bool = True, curves: str = "auto", smooth: int = 1, master: str = "") -> dict:
    _, _, _, contours = _trace_one(doc, name, master, image, x, y, height, _opts(threshold, colour, spread, invert, tolerance, corner, min_area, lines, extremes, curves, smooth))
    return {"name": name, "svgPath": outline.svg_path({"contours": contours, "components": []}, {}), "outline": contours, **_summary(contours)}


@command("glyph.trace", "Trace Background Image",
         "Trace a glyph's background image (or the given image, placed over the em) into clean outlines, as one undo step: a threshold or a colour picks the ink, corners are found by angle, curves are fitted within the tolerance, specks under the minimum area are dropped, and straight lines and extreme points are optional.",
         params=(NAME, IMAGE, *PLACE_PARAMS, *TRACE_PARAMS,
                 Param("replace", "boolean", "true (the default) replaces the glyph's contours; false adds the traced ones.", False),
                 Param("width", "string", "keep (the default) keeps the advance width; image sets it to the image's right edge; fit puts sidebearing on each side.", False, 5),
                 Param("sidebearing", "number", "With width fit: units on each side; 50 when left out.", False),
                 MASTER),
         destructive=False, idempotent=True)
def trace_glyph(doc, name: str, image: str = "", x: float | None = None, y: float | None = None, height: float | None = None, threshold: int = 128,
                colour: str = "", spread: float = 48.0, invert: bool = False, tolerance: float = 0.0, corner: float = 40.0, min_area: float | None = None,
                lines: bool = True, extremes: bool = True, curves: str = "auto", smooth: int = 1, replace: bool = True, width: str = "keep",
                sidebearing: float = 50.0, master: str = "") -> dict:
    i, w, matrix, contours = _trace_one(doc, name, master, image, x, y, height, _opts(threshold, colour, spread, invert, tolerance, corner, min_area, lines, extremes, curves, smooth))
    if not contours:
        raise CommandError("Nothing in the image is ink at these settings; try another threshold, colour or invert.")
    g = _apply(doc, name, i, contours, replace, width, sidebearing, w, matrix)
    return {"name": name, "master": doc.data["masters"][i]["name"], "width": g["width"], **_summary(contours)}


UNI = re.compile(r"^(?:uni|u\+?|U\+?)([0-9A-Fa-f]{4,6})$")


def _glyph_for(doc, stem: str, create: bool):
    glyphs = doc.data["masters"][0]["glyphs"]
    for cand in (stem, stem.rstrip("_")):
        if cand in glyphs:
            return cand, False, ""
    s = stem.rstrip("_") or stem
    code = ord(s) if len(s) == 1 else (int(UNI.match(s).group(1), 16) if UNI.match(s) else None)
    if code is not None:
        owner = next((n for n, g in glyphs.items() if code in g.get("unicodes", [])), None)
        if owner:
            return owner, False, ""
    if not create:
        return None, False, "no glyph is named %s" % s
    try:
        if code is not None:
            made = add_glyph(doc, name=name_for(code), unicodes="%04X" % code)
        else:
            made = add_glyph(doc, name=model.check_glyph_name(s))
    except (CommandError, ModelError) as exc:
        return None, False, str(exc)
    return made["name"], True, ""


@command("font.trace_folder", "Trace Folder of Images",
         "Trace every PNG and JPEG in a folder into the glyph its file name names (A.png into A, a_.png or uni0061.png into a, a single character into the glyph with that character), as one undo step. Each image spans the ascender to descender band unless height says otherwise; missing glyphs are added unless create is false.",
         params=(Param("folder", "string", "The folder of images.", True, 4096), *TRACE_PARAMS,
                 Param("height", "number", "The height in units each image spans; the ascender to descender band when left out.", False),
                 Param("bottom", "number", "Units above the baseline of each image's bottom edge; the descender when left out.", False),
                 Param("width", "string", "image (the default) sets each advance width to the image's width; keep keeps it; fit puts sidebearing on each side.", False, 5),
                 Param("sidebearing", "number", "With width fit: units on each side; 50 when left out.", False),
                 Param("create", "boolean", "false skips images whose glyph does not exist; they are added when left out.", False),
                 Param("attach", "boolean", "true also keeps each image as its glyph's background image.", False),
                 MASTER),
         destructive=False, idempotent=False)
def trace_folder(doc, folder: str, threshold: int = 128, colour: str = "", spread: float = 48.0, invert: bool = False, tolerance: float = 0.0, corner: float = 40.0,
                 min_area: float | None = None, lines: bool = True, extremes: bool = True, curves: str = "auto", smooth: int = 1, height: float | None = None,
                 bottom: float | None = None, width: str = "image", sidebearing: float = 50.0, create: bool = True, attach: bool = False, master: str = "") -> dict:
    data = doc.need()
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise CommandError("%s is not a folder." % root)
    files = sorted(p for p in root.iterdir() if p.is_file() and p.suffix.lower() in autotrace.IMAGE_SUFFIXES)
    if not files:
        raise CommandError("%s holds no PNG or JPEG images." % root)
    i = model.master_index(data, master or None)
    o = _opts(threshold, colour, spread, invert, tolerance, corner, min_area, lines, extremes, curves, smooth)
    traced, skipped, seen = [], [], set()
    for f in files:
        gname, created, why = _glyph_for(doc, f.stem, create)
        if not gname:
            skipped.append({"file": f.name, "why": why})
            continue
        if gname in seen:
            skipped.append({"file": f.name, "why": "another image already traced %s" % gname})
            continue
        try:
            raw = f.read_bytes()
        except OSError as exc:
            skipped.append({"file": f.name, "why": exc.strerror or str(exc)})
            continue
        try:
            w, h, rgba = autotrace.decode(raw)
        except ModelError as exc:
            skipped.append({"file": f.name, "why": str(exc)})
            continue
        matrix = _matrix(w, h, doc.data, i, 0, bottom, height)
        try:
            contours = _trace(doc.data, i, w, h, rgba, matrix, o)
        except CommandError as exc:
            skipped.append({"file": f.name, "why": str(exc)})
            continue
        if not contours:
            skipped.append({"file": f.name, "why": "nothing in it is ink at these settings"})
            continue
        seen.add(gname)
        _apply(doc, gname, i, contours, True, width, sidebearing, w, matrix)
        if attach:
            fname, pw, ph = _store_image(doc, raw)
            g = copy.deepcopy(doc.data["masters"][i]["glyphs"][gname])
            k = matrix[0] * h / max(1, ph)
            g["image"] = {"fileName": fname, "transformation": [outline._num(round(k, 6)), 0, 0, outline._num(round(k, 6)), matrix[4], matrix[5]],
                          "width": pw, "height": ph, "opacity": 0.35, "locked": True}
            doc.set(("masters", i, "glyphs", gname), g)
        traced.append({"file": f.name, "glyph": gname, "created": created, **_summary(contours)})
    if not traced:
        raise CommandError("No image was traced: %s" % "; ".join("%s (%s)" % (s["file"], s["why"]) for s in skipped[:8]))
    return {"master": data["masters"][i]["name"], "traced": traced, "skipped": skipped}


def _points(text: str, what: str):
    try:
        given = json.loads(text)
    except ValueError:
        raise CommandError("%s is not valid JSON." % what) from None
    if not isinstance(given, list) or not given:
        raise CommandError("%s is a JSON list of points." % what)
    return given


def _xy(given):
    out = []
    for p in given:
        if isinstance(p, dict):
            p = [p.get("x"), p.get("y"), p.get("pressure", p.get("p"))]
        try:
            out.append((float(p[0]), float(p[1])))
        except (TypeError, ValueError, IndexError):
            raise CommandError("Each point is [x, y].") from None
    return out


def _fit(points, closed, tolerance, corner, lines, extremes, kind):
    tol = max(0.05, float(tolerance or 2.0))
    c = fitcurve.fit_polyline(_xy(points), closed=bool(closed), tolerance=tol, corner_deg=max(5.0, min(175.0, float(corner))), lines=lines, smooth=1,
                                split_extremes=bool(extremes), hand=True)
    if not c:
        return []
    return fitcurve.finish([c], kind, extremes, tol)


def _kind_for(doc, name, master, curves):
    if name and doc.data is not None and name in doc.data["masters"][0]["glyphs"]:
        return _curve_kind(doc.data, model.master_index(doc.data, master or None), curves)
    if doc.data is not None:
        return _curve_kind(doc.data, 0, curves)
    kind = (curves or "auto").lower()
    return "quadratic" if kind == "quadratic" else "cubic"


FIT_PARAMS = (Param("points", "string", "The points as JSON: [[x, y], ...] in font units, y up, in drawing order.", True, OUTLINE_MAX),
              Param("closed", "boolean", "true closes the contour.", False), TOLERANCE, CORNER, LINES, EXTREMES, CURVES)


@command("path.fit_points", "Fit Curve to Points",
         "Fit clean curves through a list of points, as a freehand pencil does: few points, corners where the line turns sharply, smooth points elsewhere, straight runs as lines. Answers the contour without changing anything; name and master only choose quadratic or cubic for curves auto.",
         params=(*FIT_PARAMS, Param("name", "string", "A glyph whose master decides curves auto.", False, 63), MASTER),
         read_only=True, destructive=False, idempotent=True)
def fit_points(doc, points: str, closed: bool = False, tolerance: float = 2.0, corner: float = 60.0, lines: bool = True, extremes: bool = False,
               curves: str = "auto", name: str = "", master: str = "") -> dict:
    cs = _fit(_points(points, "points"), closed, tolerance, corner, lines, extremes, _kind_for(doc, name, master, curves))
    return {"outline": cs, "svgPath": outline.svg_path({"contours": cs, "components": []}, {}), **_summary(cs)}


BRUSH_PARAMS = (Param("points", "string", "The stroke as JSON: [[x, y, pressure], ...] in font units, pressure 0 to 1 (1 when left out).", True, OUTLINE_MAX),
                Param("nib", "number", "The nib's width in units; 40 when left out.", False),
                Param("angle", "number", "The nib's angle in degrees; 30 when left out.", False),
                Param("roundness", "number", "0.05 (a flat nib) to 1 (a round one); 1 when left out.", False),
                Param("min_scale", "number", "The nib's size at no pressure, as a share of full size; 0.25 when left out.", False),
                TOLERANCE, CURVES)


def _brush(doc, name, master, points, nib, angle, roundness, min_scale, tolerance, curves):
    given = _points(points, "points")
    samples = []
    for p in given:
        if isinstance(p, dict):
            p = [p.get("x"), p.get("y"), p.get("pressure", 1)]
        samples.append(p)
    tol = max(0.1, float(tolerance or max(1.0, float(nib or 40) * 0.04)))
    try:
        cs = drawing.brush_outline(samples, nib or 40, angle, roundness, min_scale, tol)
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    return fitcurve.finish(cs, _kind_for(doc, name, master, curves), False, tol)


@command("path.brush_outline", "Brush Stroke Outline",
         "Answer the filled outline a brush stroke makes along the given points with an elliptical nib of the given width, angle and roundness, its size following each point's pressure, without changing anything.",
         params=(*BRUSH_PARAMS, Param("name", "string", "A glyph whose master decides curves auto.", False, 63), MASTER),
         read_only=True, destructive=False, idempotent=True)
def brush_outline(doc, points: str, nib: float = 40.0, angle: float = 30.0, roundness: float = 1.0, min_scale: float = 0.25, tolerance: float = 0.0,
                  curves: str = "auto", name: str = "", master: str = "") -> dict:
    cs = _brush(doc, name, master, points, nib, angle, roundness, min_scale, tolerance, curves)
    return {"outline": cs, "svgPath": outline.svg_path({"contours": cs, "components": []}, {}), **_summary(cs)}


def _add(doc, name, master, all_masters, contours):
    data = doc.need()
    _have(doc, name)
    clean = model.clean_contours(contours)
    for i in _targets(data, master, all_masters):
        g = copy.deepcopy(data["masters"][i]["glyphs"][name])
        g["contours"] = g.get("contours", []) + copy.deepcopy(clean)
        doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "added": len(clean), **_summary(clean)}


@command("path.draw", "Draw Path",
         "Add a drawn contour to a glyph as one undo step: tool pencil fits curves through freehand points, brush outlines a pressure stroke with a nib, polygon joins clicked points, [x, y] corners and [x, y, true] smooth points, with fitted curves. all_masters adds it to every master so the glyph stays compatible.",
         params=(NAME, Param("tool", "string", "pencil, brush or polygon.", True, 8),
                 Param("points", "string", "JSON points: [[x, y], ...] for pencil, [[x, y, pressure], ...] for brush, [[x, y, smooth], ...] for polygon.", True, OUTLINE_MAX),
                 Param("closed", "boolean", "pencil and polygon: true closes the contour.", False), TOLERANCE,
                 Param("corner", "number", "pencil: a turn sharper than this many degrees becomes a corner; 60 when left out.", False),
                 Param("nib", "number", "brush: the nib's width in units; 40 when left out.", False),
                 Param("angle", "number", "brush: the nib's angle in degrees; 30 when left out.", False),
                 Param("roundness", "number", "brush: 0.05 (flat) to 1 (round); 1 when left out.", False),
                 CURVES, MASTER, ALL_MASTERS),
         destructive=False, idempotent=False)
def draw(doc, name: str, tool: str, points: str, closed: bool = False, tolerance: float = 0.0, corner: float = 60.0, nib: float = 40.0, angle: float = 30.0,
         roundness: float = 1.0, curves: str = "auto", master: str = "", all_masters: bool = False) -> dict:
    doc.need()
    _have(doc, name)
    tool = (tool or "").lower()
    kind = _kind_for(doc, name, master, curves)
    if tool == "pencil":
        cs = _fit(_points(points, "points"), closed, tolerance or 2.0, corner, True, False, kind)
    elif tool == "brush":
        cs = _brush(doc, name, master, points, nib, angle, roundness, 0.25, tolerance, curves)
    elif tool == "polygon":
        try:
            c = drawing.polygon_contour(_points(points, "points"), closed)
        except ModelError as exc:
            raise CommandError(str(exc)) from None
        cs = fitcurve.finish([c] if c else [], kind, False, 1.0)
    else:
        raise CommandError("tool is pencil, brush or polygon.")
    if not cs:
        raise CommandError("The points make no contour; give at least two points that are apart.")
    return _add(doc, name, master, all_masters, cs)


@command("glyph.add_contours", "Add Contours",
         "Add contours to a glyph, in one master or every master as one undo step, keeping what is there: a JSON list of contours, each a list of [x, y, type, smooth] where type is move, line, curve, qcurve or null for an off-curve point.",
         params=(NAME, Param("points", "string", "Contours as JSON: [[[x, y, type, smooth], ...], ...], in font units with y up.", True, OUTLINE_MAX), MASTER, ALL_MASTERS),
         destructive=False, idempotent=False)
def add_contours(doc, name: str, points: str, master: str = "", all_masters: bool = False) -> dict:
    try:
        given = json.loads(points)
    except ValueError:
        raise CommandError("points is not valid JSON.") from None
    try:
        return _add(doc, name, master, all_masters, given)
    except ModelError as exc:
        raise CommandError(str(exc)) from None


@command("path.harmonize", "Harmonize Smooth Points",
         "Improve curvature continuity at smooth points: align each smooth point's handles on one line (G1) and slide the point along them so the curvature runs on without a jump (G2). Picks the given points, or every smooth point.",
         params=(NAME, Param("points", "string", "Points as contour:point pairs separated by commas, like 0:3,1:7; every smooth point when left out.", False, 4000),
                 Param("align", "boolean", "true (the default) first lines up handles that are not quite in line.", False), MASTER, ALL_MASTERS),
         destructive=False, idempotent=True)
def harmonize(doc, name: str, points: str = "", align: bool = True, master: str = "", all_masters: bool = False) -> dict:
    data = doc.need()
    _have(doc, name)
    picks = None
    if points.strip():
        try:
            picks = {tuple(int(v) for v in w.split(":")) for w in points.replace(" ", "").split(",") if w}
        except ValueError:
            raise CommandError("points is a list of contour:point pairs like 0:3,1:7.") from None
    total = 0
    for i in _targets(data, master, all_masters):
        g = copy.deepcopy(data["masters"][i]["glyphs"][name])
        cs, changed = drawing.harmonize(g.get("contours", []), picks, align)
        if changed:
            g["contours"] = model.clean_contours(cs)
            doc.set(("masters", i, "glyphs", name), g)
            total += changed
    return {"name": name, "changed": total}
