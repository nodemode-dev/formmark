from app.doc import outline

FLAT = 0.09
MAX_STEM = {"x": 0.35, "y": 0.3}


def _segments_of(glyph: dict, glyphs: dict) -> list:
    from app.doc.kerning import _Flat

    pen = _Flat()
    try:
        outline.draw(glyph, glyphs, pen)
    except ValueError:
        return []
    return pen.segments


def _inside(segs: list, x: float, y: float) -> bool:
    wind = 0
    for (x0, y0), (x1, y1) in segs:
        if (y0 <= y < y1) or (y1 <= y < y0):
            xc = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
            if xc > x:
                wind += 1 if y1 > y0 else -1
    return wind != 0


def _flat(dx: float, dy: float, axis: str) -> bool:
    along, across = (dx, dy) if axis == "y" else (dy, dx)
    return abs(along) > 0 and abs(across) <= FLAT * abs(along)


def edges(glyph: dict, glyphs: dict, axis: str, upm: float) -> list:
    contours = glyph.get("contours") or []
    segs = _segments_of(glyph, glyphs)
    if not segs:
        return []
    k_pos, k_run = (1, 0) if axis == "y" else (0, 1)
    tol = max(0.5, upm * 0.002)
    eps = max(1.0, upm * 0.004)
    out = []
    for c, pts in enumerate(contours):
        n = len(pts)
        if n < 2:
            continue
        closed = pts[0].get("type") != "move"
        used = set()
        for k in range(n):
            p = pts[k]
            if not p.get("type") or k in used:
                continue
            run = [k]
            j = k
            while True:
                nj = (j + 1) % n if closed else j + 1
                if nj >= n or nj == k:
                    break
                q = pts[nj]
                if q.get("type") not in ("line",) or not _flat(q["x"] - pts[j]["x"], q["y"] - pts[j]["y"], axis) or abs(q[("x", "y")[k_pos]] - p[("x", "y")[k_pos]]) > tol:
                    break
                run.append(nj)
                j = nj
            back = k
            while closed:
                pj = (back - 1) % n
                if pj in run or pj == k:
                    break
                q = pts[pj]
                cur = pts[back]
                if cur.get("type") != "line" or not q.get("type") or not _flat(cur["x"] - q["x"], cur["y"] - q["y"], axis) or abs(q[("x", "y")[k_pos]] - p[("x", "y")[k_pos]]) > tol:
                    break
                run.insert(0, pj)
                back = pj
            key = ("x", "y")[k_pos]
            other = ("x", "y")[k_run]
            if len(run) >= 2:
                used.update(run)
                vals = [pts[r][other] for r in run]
                out.append({"points": [[c, r] for r in run], "pos": sum(pts[r][key] for r in run) / len(run), "range": (min(vals), max(vals)), "straight": True})
                continue
            prv = pts[(k - 1) % n] if closed or k > 0 else None
            nxt = pts[(k + 1) % n] if closed or k + 1 < n else None
            if prv is None or nxt is None:
                continue
            fi = _flat(p["x"] - prv["x"], p["y"] - prv["y"], axis)
            fo = _flat(nxt["x"] - p["x"], nxt["y"] - p["y"], axis)
            if fi and fo and (not prv.get("type") or not nxt.get("type")):
                reach = max(abs(p[other] - prv[other]), abs(nxt[other] - p[other]), eps)
                out.append({"points": [[c, k]], "pos": p[key], "range": (p[other] - reach, p[other] + reach), "straight": False})
                used.add(k)
    for e in out:
        mid = (e["range"][0] + e["range"][1]) / 2
        if axis == "y":
            plus, minus = _inside(segs, mid, e["pos"] + eps), _inside(segs, mid, e["pos"] - eps)
        else:
            plus, minus = _inside(segs, e["pos"] + eps, mid), _inside(segs, e["pos"] - eps, mid)
        e["kind"] = "low" if plus and not minus else "high" if minus and not plus else ""
    return [e for e in out if e["kind"]]


def _stem_name(settings: dict, axis: str, width: float) -> str:
    best, gap = "", None
    for s in settings["stems"]:
        if s["axis"] != axis:
            continue
        d = abs(s["width"] - width)
        if d <= max(2.0, 0.25 * s["width"]) and (gap is None or d < gap):
            best, gap = s["name"], d
    return best


def _zone_for(settings: dict, axis: str, e: dict, upm: float):
    tol = max(2.0, upm * 0.006)
    best, gap = None, None
    for z in settings["zones"]:
        if z["axis"] != axis:
            continue
        lo, hi = sorted((z["pos"], z["pos"] + z["overshoot"]))
        if not lo - tol <= e["pos"] <= hi + tol:
            continue
        if z["overshoot"] < 0 and e["kind"] != "low" or z["overshoot"] > 0 and e["kind"] != "high":
            continue
        d = abs(e["pos"] - z["pos"])
        if gap is None or d < gap:
            best, gap = z["name"], d
    return best


def _axis_hints(axis: str, found: list, settings: dict, segs: list, upm: float) -> list:
    hints = []
    touched: dict = {}

    def follow(e, lead):
        for p in e["points"]:
            if p != lead:
                hints.append({"cmd": "shift", "axis": axis, "pt": p, "ref": lead})

    for idx, e in enumerate(found):
        z = _zone_for(settings, axis, e, upm)
        if z:
            for p in e["points"]:
                hints.append({"cmd": "align", "axis": axis, "pt": p, "zone": z})
            touched[idx] = e["points"][0]
    limit = upm * MAX_STEM[axis]
    cands = []
    for i, lo in enumerate(found):
        if lo["kind"] != "low":
            continue
        for j, hi in enumerate(found):
            if hi["kind"] != "high" or hi["pos"] <= lo["pos"]:
                continue
            w = hi["pos"] - lo["pos"]
            a, b = max(lo["range"][0], hi["range"][0]), min(lo["range"][1], hi["range"][1])
            if w > limit or b < a:
                continue
            mid = (a + b) / 2
            at = (lo["pos"] + hi["pos"]) / 2
            if not (_inside(segs, mid, at) if axis == "y" else _inside(segs, at, mid)):
                continue
            cands.append((w, i, j))
    cands.sort()
    paired = set()
    for w, i, j in cands:
        if i in paired or j in paired:
            continue
        paired.update((i, j))
        lo, hi = found[i], found[j]
        stem = _stem_name(settings, axis, w)
        extra = {"stem": stem} if stem else {}
        if i in touched and j in touched:
            continue
        if i in touched:
            hints.append({"cmd": "link", "axis": axis, "from": touched[i], "to": hi["points"][0], "round": True, "min": True, **extra})
            touched[j] = hi["points"][0]
            follow(hi, hi["points"][0])
        elif j in touched:
            hints.append({"cmd": "link", "axis": axis, "from": touched[j], "to": lo["points"][0], "round": True, "min": True, **extra})
            touched[i] = lo["points"][0]
            follow(lo, lo["points"][0])
        else:
            hints.append({"cmd": "double", "axis": axis, "a": lo["points"][0], "b": hi["points"][0], **extra})
            touched[i], touched[j] = lo["points"][0], hi["points"][0]
            follow(lo, lo["points"][0])
            follow(hi, hi["points"][0])
    rest = sorted((idx for idx in range(len(found)) if idx not in touched), key=lambda k: found[k]["pos"])
    for idx in rest:
        e = found[idx]
        lead = e["points"][0]
        below = max((k for k in touched if found[k]["pos"] < e["pos"]), key=lambda k: found[k]["pos"], default=None)
        above = min((k for k in touched if found[k]["pos"] > e["pos"]), key=lambda k: found[k]["pos"], default=None)
        if below is not None and above is not None:
            hints.append({"cmd": "interpolate", "axis": axis, "pt": lead, "a": touched[below], "b": touched[above]})
            if e["straight"]:
                hints.append({"cmd": "round", "axis": axis, "pt": lead})
        elif below is not None or above is not None:
            ref = below if below is not None else above
            hints.append({"cmd": "link", "axis": axis, "from": touched[ref], "to": lead, "round": True, "min": False})
        else:
            continue
        touched[idx] = lead
        follow(e, lead)
    return hints


def autohint(glyph: dict, glyphs: dict, settings: dict, upm: float) -> list:
    if not glyph.get("contours"):
        return []
    segs = _segments_of(glyph, glyphs)
    if not segs:
        return []
    out = []
    for axis in ("y", "x"):
        out += _axis_hints(axis, edges(glyph, glyphs, axis, upm), settings, segs, upm)
    return out
