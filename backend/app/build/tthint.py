import array
import copy

from fontTools.misc.roundTools import otRound
from fontTools.ttLib import newTable
from fontTools.ttLib.tables.ttProgram import Program
from ufo2ft.postProcessor import PostProcessor

from app.build import ttauto, ttinterp
from app.doc import tthints

FN_OVERSHOOT = 0
FN_DOUBLE = 1
STORAGE = 7
SUPPRESS = 48

FPGM = [
    "PUSH[ ] %d" % FN_OVERSHOOT, "FDEF[ ]",
    "DUP[ ]", "ABS[ ]", "PUSH[ ] %d" % SUPPRESS, "LT[ ]", "IF[ ]", "POP[ ]", "PUSH[ ] 0", "ELSE[ ]", "ROUND[01]", "EIF[ ]",
    "ENDF[ ]",
    "PUSH[ ] %d" % FN_DOUBLE, "FDEF[ ]",
    "PUSH[ ] 2", "SWAP[ ]", "WS[ ]", "PUSH[ ] 1", "SWAP[ ]", "WS[ ]", "PUSH[ ] 0", "SWAP[ ]", "WS[ ]",
    "PUSH[ ] 3 0", "RS[ ]", "GC[1]", "WS[ ]",
    "PUSH[ ] 4 1", "RS[ ]", "GC[1]", "WS[ ]",
    "PUSH[ ] 5 4", "RS[ ]", "PUSH[ ] 3", "RS[ ]", "SUB[ ]", "ABS[ ]",
    "PUSH[ ] 2", "RS[ ]", "PUSH[ ] 0", "LT[ ]",
    "IF[ ]", "ELSE[ ]",
    "PUSH[ ] 2", "RS[ ]", "RCVT[ ]", "DUP[ ]", "PUSH[ ] 3", "CINDEX[ ]", "SUB[ ]", "ABS[ ]", "PUSH[ ] 68", "GT[ ]",
    "IF[ ]", "POP[ ]", "ELSE[ ]", "SWAP[ ]", "POP[ ]", "EIF[ ]",
    "EIF[ ]",
    "ROUND[01]", "PUSH[ ] 64", "MAX[ ]", "WS[ ]",
    "PUSH[ ] 4", "RS[ ]", "PUSH[ ] 3", "RS[ ]", "LT[ ]",
    "IF[ ]", "PUSH[ ] 5 5", "RS[ ]", "NEG[ ]", "WS[ ]", "EIF[ ]",
    "PUSH[ ] 0", "RS[ ]", "PUSH[ ] 3", "RS[ ]", "PUSH[ ] 4", "RS[ ]", "ADD[ ]", "PUSH[ ] 5", "RS[ ]", "SUB[ ]",
    "PUSH[ ] 128", "DIV[ ]", "ROUND[01]",
    "DUP[ ]", "PUSH[ ] 6", "SWAP[ ]", "WS[ ]", "SCFS[ ]",
    "PUSH[ ] 1", "RS[ ]", "PUSH[ ] 6", "RS[ ]", "PUSH[ ] 5", "RS[ ]", "ADD[ ]", "SCFS[ ]",
    "ENDF[ ]",
]


def layout(settings: dict) -> tuple:
    cvt, zones, stems = [], {}, {}
    for z in settings["zones"]:
        zones[z["name"]] = {"flat": len(cvt), "over": len(cvt) + 1, "pos": z["pos"], "overshoot": z["overshoot"], "axis": z["axis"]}
        cvt += [otRound(z["pos"]), otRound(z["pos"] + z["overshoot"])]
    for s in settings["stems"]:
        stems[s["name"]] = {"index": len(cvt), "axis": s["axis"], "width": s["width"]}
        cvt.append(otRound(s["width"]))
    return cvt, zones, stems


def prep_lines(zones: dict, stems: dict) -> list:
    out = ["PUSH[ ] 511", "SCANCTRL[ ]", "PUSH[ ] 4", "SCANTYPE[ ]"]
    for z in zones.values():
        f, o = z["flat"], z["over"]
        out += ["PUSH[ ] %d %d %d" % (o, o, f), "RCVT[ ]", "SWAP[ ]", "RCVT[ ]", "SWAP[ ]", "SUB[ ]", "PUSH[ ] %d" % FN_OVERSHOOT, "CALL[ ]",
                "PUSH[ ] %d" % f, "RCVT[ ]", "ROUND[01]", "ADD[ ]", "WCVTP[ ]",
                "PUSH[ ] %d %d" % (f, f), "RCVT[ ]", "ROUND[01]", "WCVTP[ ]"]
    for s in stems.values():
        out += ["PUSH[ ] %d %d" % (s["index"], s["index"]), "RCVT[ ]", "ROUND[01]", "PUSH[ ] 64", "MAX[ ]", "WCVTP[ ]"]
    return out


def _delta_lines(p: int, h: dict) -> list:
    s = round(h["shift"] * 8)
    code = s + 8 if s < 0 else s + 7
    left = list(range(h["ppem"][0], h["ppem"][1] + 1))
    out = []
    while left:
        base = left[0]
        chunk = [v for v in left if v < base + 48]
        left = [v for v in left if v >= base + 48]
        out += ["PUSH[ ] %d" % base, "SDB[ ]"]
        for k, op in enumerate(("DELTAP1[ ]", "DELTAP2[ ]", "DELTAP3[ ]")):
            part = [v for v in chunk if base + 16 * k <= v < base + 16 * (k + 1)]
            if not part:
                continue
            vals = []
            for v in part:
                vals += [((v - base - 16 * k) << 4) | code, p]
            out += ["PUSH[ ] %s %d" % (" ".join(str(x) for x in vals), len(part)), op]
    return out


def compile_hints(hints: list, index, source: dict, zones: dict, stems: dict) -> tuple:
    lines, dropped, used = [], 0, 0
    finals = {"x": [], "y": []}
    for axis in ("y", "x"):
        body = []
        touched = set()
        for h in hints:
            if h["axis"] != axis:
                continue
            pts = [index(h[k]) for k in tthints.POINTS[h["cmd"]]]
            if any(p is None for p in pts):
                dropped += 1
                continue
            cmd = h["cmd"]
            if cmd == "align":
                z = zones.get(h["zone"])
                if z is None or z["axis"] != axis:
                    dropped += 1
                    continue
                sp = tthints.point_at(source, h["pt"])
                v = sp[axis] if sp else z["pos"]
                k = z["over"] if z["overshoot"] and abs(v - (z["pos"] + z["overshoot"])) < abs(v - z["pos"]) else z["flat"]
                body += ["PUSH[ ] %d %d" % (pts[0], k), "MIAP[1]"]
                touched.add(pts[0])
            elif cmd in ("anchor", "round"):
                body += ["PUSH[ ] %d" % pts[0], "MDAP[%d]" % (1 if cmd == "round" else 0)]
                touched.add(pts[0])
            elif cmd == "link":
                a, b = pts
                body += ["PUSH[ ] %d" % a, "MDAP[1]" if a not in touched else "SRP0[ ]"]
                touched.update((a, b))
                st = stems.get(h.get("stem", ""))
                flags = "0%d%d%s" % (int(h.get("min", True)), int(h.get("round", True)), "01" if st else "00")
                if st and st["axis"] == axis:
                    body += ["PUSH[ ] %d %d" % (b, st["index"]), "MIRP[%s]" % flags]
                else:
                    body += ["PUSH[ ] %d" % b, "MDRP[%s]" % flags]
            elif cmd == "double":
                st = stems.get(h.get("stem", ""))
                c = st["index"] if st and st["axis"] == axis else -1
                body += ["PUSH[ ] %d %d %d %d" % (pts[0], pts[1], c, FN_DOUBLE), "CALL[ ]"]
                touched.update(pts)
            elif cmd == "interpolate":
                p, a, b = pts
                body += ["PUSH[ ] %d %d %d" % (p, b, a), "SRP1[ ]", "SRP2[ ]", "IP[ ]"]
                touched.add(p)
            elif cmd == "shift":
                p, r = pts
                body += ["PUSH[ ] %d %d" % (p, r), "SRP1[ ]", "SHP[1]"]
                touched.add(p)
            elif cmd == "delta":
                if h["phase"] == "final":
                    finals[axis] += _delta_lines(pts[0], h)
                    used += 1
                    continue
                body += _delta_lines(pts[0], h)
            used += 1
        if body:
            lines += ["SVTCA[%d]" % (0 if axis == "y" else 1)] + body
    if lines or finals["x"] or finals["y"]:
        lines += ["IUP[0]", "IUP[1]"]
        for axis in ("y", "x"):
            if finals[axis]:
                lines += ["SVTCA[%d]" % (0 if axis == "y" else 1)] + finals[axis]
    return lines, used, dropped


def point_index(source: dict, coords, flags):
    exact: dict = {}
    for k, (x, y) in enumerate(coords):
        exact.setdefault((int(x), int(y)), []).append(k)

    def find(ref):
        p = tthints.point_at(source, ref)
        if p is None:
            return None
        want_on = bool(p.get("type"))
        key = (otRound(p["x"]), otRound(p["y"]))
        hits = exact.get(key, [])
        on = [k for k in hits if bool(flags[k] & 1) == want_on]
        if on or hits:
            return (on or hits)[0]
        best, gap = None, 2.25
        for k, (x, y) in enumerate(coords):
            d = (x - p["x"]) ** 2 + (y - p["y"]) ** 2
            if d <= gap and bool(flags[k] & 1) == want_on:
                best, gap = k, d
        return best

    return find


def program(lines: list) -> Program:
    p = Program()
    if lines:
        p.fromAssembly(lines)
    else:
        p.fromBytecode(b"")
    return p


def _push_peak(lines: list) -> int:
    peak = 0
    for ln in lines:
        if ln.startswith("PUSH[ ]"):
            peak = max(peak, len(ln.split()) - 2)
    return peak


def apply(font, source: dict, i: int, names=None, auto: bool = True, revision=None) -> dict:
    settings, _ = tthints.effective(source, i, revision)
    cvt, zones, stems = layout(settings)
    glyphs = source["masters"][i]["glyphs"]
    upm = float(source["masters"][i]["info"].get("unitsPerEm", 1000))
    table = newTable("cvt ")
    table.values = array.array("h", cvt or [0])
    font["cvt "] = table
    for tag, lines in (("fpgm", FPGM), ("prep", prep_lines(zones, stems))):
        t = newTable(tag)
        t.program = program(lines)
        font[tag] = t
    glyf = font["glyf"]
    manual = autohinted = dropped = 0
    longest, peak = 0, 0
    for name in list(names) if names is not None else glyf.keys():
        if name not in glyf:
            continue
        g = glyf[name]
        src = glyphs.get(name)
        lines: list = []
        if src is not None and not g.isComposite() and getattr(g, "numberOfContours", 0) > 0:
            hints = tthints.loose_hints(src.get("ttHints"))
            if hints:
                manual += 1
            elif auto:
                hints = ttauto.autohint(src, glyphs, settings, upm)
                autohinted += 1 if hints else 0
            if hints:
                coords, _, flags = g.getCoordinates(glyf)
                lines, _, lost = compile_hints(hints, point_index(src, coords, flags), src, zones, stems)
                dropped += lost
        g.program = program(lines)
        size = len(g.program.getBytecode())
        longest = max(longest, size)
        peak = max(peak, _push_peak(lines))
    maxp = font["maxp"]
    maxp.maxTwilightPoints = getattr(maxp, "maxTwilightPoints", 0) or 0
    maxp.maxZones = 2 if maxp.maxTwilightPoints else 1
    maxp.maxStorage = max(getattr(maxp, "maxStorage", 0) or 0, STORAGE)
    maxp.maxFunctionDefs = max(getattr(maxp, "maxFunctionDefs", 0) or 0, 2)
    maxp.maxInstructionDefs = getattr(maxp, "maxInstructionDefs", 0) or 0
    maxp.maxStackElements = max(getattr(maxp, "maxStackElements", 0) or 0, peak + 16, 32)
    maxp.maxSizeOfInstructions = max(longest, len(font["fpgm"].program.getBytecode()), len(font["prep"].program.getBytecode()))
    font["head"].flags |= 1 << 3
    gasp = newTable("gasp")
    gasp.version = 1
    gasp.gaspRange = {0xFFFF: 0x000F}
    font["gasp"] = gasp
    for tag in ("hdmx", "LTSH", "VDMX"):
        if tag in font:
            del font[tag]
    return {"manual": manual, "auto": autohinted, "dropped": dropped, "cvt": len(cvt), "zones": len(zones), "stems": len(stems)}


def post_processor(source: dict, i: int, report: dict, auto: bool = True, names=None, revision=None):
    class Hinted(PostProcessor):
        def process(self, *args, **kwargs):
            report.update(apply(self.otf, source, i, names, auto, revision))
            return super().process(*args, **kwargs)

    return Hinted


def note(name: str, r: dict) -> str:
    parts = ["%s hinted by FormMark" % name, "%d glyphs from their own hints" % r.get("manual", 0), "%d by FormMark's autohinter" % r.get("auto", 0)]
    if r.get("dropped"):
        parts.append("%d hints skipped because their points are not in the built outline" % r["dropped"])
    return ", ".join(parts)


def closure(glyphs: dict, name: str) -> list:
    out, todo = [], [name]
    while todo:
        n = todo.pop()
        if n in out or n not in glyphs:
            continue
        out.append(n)
        todo += [c["base"] for c in glyphs[n].get("components", [])]
    return out


_fonts: dict = {}


def mini_font(project: dict, i: int, name: str, revision=None, auto: bool = True):
    import ufo2ft

    from app.build import overlaps
    from app.doc import fmark, paths

    key = (id(project), revision, i, name, auto)
    if revision is not None and key in _fonts:
        return _fonts[key]
    master = project["masters"][i]
    names = closure(master["glyphs"], name)
    part = {"info": master["info"], "glyphs": {n: dict(master["glyphs"][n], export=True) for n in names}, "kerning": {}}
    ufo = fmark.ufo_from_master(part, {"glyphOrder": names, "groups": {}, "features": ""})
    ufo.info.familyName = "Preview"
    ufo.info.styleName = "Regular"
    report: dict = {}
    font = ufo2ft.compileTTF(ufo, removeOverlaps=paths.available(), featureWriters=[], useProductionNames=False, preProcessorClass=overlaps.pre_processor("ttf", []),
                             postProcessorClass=post_processor(project, i, report, auto, names, revision))
    if revision is not None:
        if len(_fonts) > 24:
            _fonts.clear()
        _fonts[key] = (font, report)
    return font, report


def preview(project: dict, i: int, name: str, ppem: int, revision=None) -> dict:
    font, report = mini_font(project, i, name, revision)
    m = ttinterp.Machine(font, ppem)
    hinted = ttinterp.render(font, name, ppem, True, m)
    plain = ttinterp.render(font, name, ppem, False)
    own = bool(tthints.loose_hints(project["masters"][i]["glyphs"][name].get("ttHints")))
    return {"name": name, "ppem": ppem, "hinted": hinted, "unhinted": plain, "source": "manual" if own else "auto",
            "dropped": report.get("dropped", 0), "ok": m.ok}


def assembly(project: dict, i: int, name: str, revision=None) -> dict:
    font, report = mini_font(project, i, name, revision)
    g = font["glyf"][name]
    return {"name": name, "glyph": g.program.getAssembly() if hasattr(g, "program") else [],
            "fpgm": font["fpgm"].program.getAssembly(), "prep": font["prep"].program.getAssembly(),
            "cvt": list(font["cvt "].values), "dropped": report.get("dropped", 0)}


def settings_view(project: dict, i: int, revision=None) -> dict:
    s, auto = tthints.effective(project, i, revision)
    return {**copy.deepcopy(s), "auto": auto}
