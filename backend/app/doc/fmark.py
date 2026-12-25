import copy
import json
import os
import re
import shutil
import stat
import tempfile
import threading
import time
import zipfile
import zlib
from contextlib import suppress
from pathlib import Path

import ufoLib2
from fontTools.designspaceLib import AxisDescriptor, DesignSpaceDocument, InstanceDescriptor, RuleDescriptor, SourceDescriptor
from ufoLib2.objects import Anchor, Guideline

from app.doc import booleans, model, outline, tthints
from app.doc.model import ModelError

SUFFIX = ".fmark"
MANIFEST = "formmark.json"
DESIGNSPACE = "project.designspace"
MASTERS = "masters"
LAST = ".last-save"
FONT_SUFFIXES = (".otf", ".ttf", ".woff", ".woff2")
PACKED_FILES = 400_000
PACKED_BYTES = 2 << 30
IMPORT_KINDS = ("fmark", "packed", "ufo", "designspace", "glyphs", "vfj", "binary")
ICON_LIB = "ai.formmark.icon"
KEYS_LIB = "ai.formmark.metricsKeys"
COMPONENTS_LIB = "ai.formmark.components"
AXES_LIB = "ai.formmark.axes"
LOCAL_LIB = "ai.formmark.localMasters"
SKINS_LIB = "ai.formmark.skins"
IMAGE_LIB = "ai.formmark.image"
MAGNETS_LIB = "ai.formmark.magnetGuides"
_disk = threading.RLock()


def safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_") or "Master"


def _varc_from_lib(lib, components: list) -> dict:
    out = {}
    extra = lib.get(COMPONENTS_LIB)
    if isinstance(extra, list):
        for c, more in zip(components, extra):
            if isinstance(more, dict):
                if isinstance(more.get("location"), dict) and more["location"]:
                    c["location"] = {str(k): outline._num(v) for k, v in more["location"].items() if isinstance(v, (int, float))}
                if isinstance(more.get("parts"), dict):
                    c["parts"] = {k: outline._num(v) for k, v in more["parts"].items() if isinstance(v, (int, float))}
    if isinstance(lib.get(AXES_LIB), list) and lib[AXES_LIB]:
        out["axes"] = [dict(a) for a in lib[AXES_LIB] if isinstance(a, dict)]
    if isinstance(lib.get(LOCAL_LIB), list) and lib[LOCAL_LIB]:
        out["localMasters"] = [_plain(x) for x in lib[LOCAL_LIB] if isinstance(x, dict)]
    if isinstance(lib.get(SKINS_LIB), list) and lib[SKINS_LIB]:
        out["skins"] = [{"contour": int(s["contour"]), "skin": str(s["skin"])} for s in lib[SKINS_LIB] if isinstance(s, dict) and "contour" in s and "skin" in s]
    return out


def _plain(v):
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, float):
        return outline._num(v)
    return v


def _varc_to_lib(data: dict, lib) -> None:
    comps = data.get("components", [])
    if any(c.get("location") or c.get("parts") for c in comps):
        lib[COMPONENTS_LIB] = [{k: copy.deepcopy(c[k]) for k in ("location", "parts") if c.get(k)} for c in comps]
    if data.get("axes"):
        lib[AXES_LIB] = copy.deepcopy(data["axes"])
    if data.get("localMasters"):
        lib[LOCAL_LIB] = [{k: copy.deepcopy(v) for k, v in lm.items() if k != "skinOutline"} for lm in data["localMasters"]]
    if data.get("skins"):
        lib[SKINS_LIB] = copy.deepcopy(data["skins"])


def glyph_from_ufo(g) -> dict:
    collect = outline.Collect()
    g.drawPoints(collect)
    more = _varc_from_lib(g.lib, collect.components)
    magnets = set(g.lib[MAGNETS_LIB]) if isinstance(g.lib.get(MAGNETS_LIB), list) and all(isinstance(k, int) for k in g.lib[MAGNETS_LIB]) else set()
    return {
        **more,
        "unicodes": list(g.unicodes), "width": outline._num(g.width or 0), "contours": collect.contours, "components": collect.components,
        "anchors": [{"name": a.name or "", "x": outline._num(a.x), "y": outline._num(a.y)} for a in g.anchors],
        "guidelines": [{"name": gl.name or "", "x": outline._num(gl.x or 0), "y": outline._num(gl.y or 0), "angle": outline._num(gl.angle or 0),
                        **({"magnet": True} if k in magnets else {})} for k, gl in enumerate(g.guidelines)],
        "note": g.note or "",
        **({"icon": copy.deepcopy(g.lib[ICON_LIB])} if isinstance(g.lib.get(ICON_LIB), dict) else {}),
        **({"mark": _mark_hex(g.lib["public.markColor"])} if isinstance(g.lib.get("public.markColor"), str) else {}),
        **({"metricsKeys": dict(g.lib[KEYS_LIB])} if isinstance(g.lib.get(KEYS_LIB), dict) else {}),
        **({"ttHints": tthints.loose_hints(g.lib[tthints.GLYPH_LIB])} if isinstance(g.lib.get(tthints.GLYPH_LIB), list) and g.lib[tthints.GLYPH_LIB] else {}),
        **({"image": _image_from_ufo(g)} if g.image is not None and g.image.fileName else {}),
        **({"booleans": _stack(g.lib[booleans.LIB])} if g.lib.get(booleans.LIB) and _stack(g.lib[booleans.LIB]) else {}),
    }


def _stack(value) -> list:
    try:
        return booleans.clean_stack(value)
    except ModelError:
        return []


def _image_from_ufo(g) -> dict:
    extra = g.lib.get(IMAGE_LIB) if isinstance(g.lib.get(IMAGE_LIB), dict) else {}
    out = {"fileName": g.image.fileName, "transformation": [outline._num(round(float(v), 6)) for v in tuple(g.image.transformation)],
           "opacity": float(extra.get("opacity", 0.35)), "locked": bool(extra.get("locked", True))}
    if isinstance(extra.get("width"), int) and isinstance(extra.get("height"), int):
        out.update(width=extra["width"], height=extra["height"])
    return out


def _images_of(font, glyphs: dict) -> dict:
    import base64

    out, raws = {}, {}
    for g in glyphs.values():
        name = (g.get("image") or {}).get("fileName")
        if not name:
            continue
        if name not in raws:
            try:
                raws[name] = font.images[name]
            except Exception:
                raws[name] = None
        raw = raws[name]
        if raw is None:
            g.pop("image", None)
            continue
        if name not in out:
            out[name] = base64.b64encode(raw).decode("ascii")
        if "width" not in g["image"] and raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) >= 24:
            g["image"]["width"], g["image"]["height"] = int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")
    return out


def _mark_hex(text: str) -> str:
    try:
        r, gr, b = (max(0, min(255, round(float(v) * 255))) for v in text.split(",")[:3])
    except ValueError:
        return ""
    return "#%02x%02x%02x" % (r, gr, b)


def _mark_ufo(hexcode: str) -> str:
    return "%s,%s,%s,1" % tuple(outline._num(round(int(hexcode[k:k + 2], 16) / 255, 3)) for k in (1, 3, 5))


def master_from_ufo(font, name: str, location: dict) -> dict:
    info = {}
    for field in model.INFO_FIELDS:
        value = getattr(font.info, field, None)
        if value is not None:
            info[field] = value
    info.setdefault("unitsPerEm", 1000)
    kerning: dict = {}
    for (left, right), value in font.kerning.items():
        kerning.setdefault(left, {})[right] = outline._num(value)
    skip = set(font.lib.get("public.skipExportGlyphs") or [])
    glyphs = {g.name: glyph_from_ufo(g) for g in font}
    for n in skip & set(glyphs):
        glyphs[n]["export"] = False
    out = {"name": name, "location": dict(location), "info": info, "glyphs": glyphs, "kerning": kerning}
    hinting = tthints.loose_settings(font.lib.get(tthints.FONT_LIB))
    if hinting is not None:
        out["ttHinting"] = hinting
    return out


def ufo_from_master(master: dict, project: dict):
    font = ufoLib2.Font()
    for field, value in master["info"].items():
        if field in model.INFO_FIELDS:
            setattr(font.info, field, value)
    for name in project["glyphOrder"]:
        data = master["glyphs"][name]
        g = font.newGlyph(name)
        g.width = data.get("width", 0)
        g.unicodes = list(data.get("unicodes", []))
        outline.draw_points(data, g.getPointPen())
        for a in data.get("anchors", []):
            g.anchors.append(Anchor(x=a["x"], y=a["y"], name=a.get("name") or None))
        for gl in data.get("guidelines", []):
            g.guidelines.append(Guideline(x=gl.get("x", 0), y=gl.get("y", 0), angle=gl.get("angle", 0), name=gl.get("name") or None))
        if any(gl.get("magnet") for gl in data.get("guidelines", [])):
            g.lib[MAGNETS_LIB] = [k for k, gl in enumerate(data["guidelines"]) if gl.get("magnet")]
        if data.get("note"):
            g.note = data["note"]
        if data.get("icon"):
            g.lib[ICON_LIB] = copy.deepcopy(data["icon"])
        if data.get("mark"):
            g.lib["public.markColor"] = _mark_ufo(data["mark"])
        if data.get("metricsKeys"):
            g.lib[KEYS_LIB] = dict(data["metricsKeys"])
        if data.get("booleans"):
            g.lib[booleans.LIB] = copy.deepcopy(data["booleans"])
        if data.get("ttHints"):
            g.lib[tthints.GLYPH_LIB] = copy.deepcopy(data["ttHints"])
        _varc_to_lib(data, g.lib)
        image = data.get("image")
        stored = (project.get("images") or {}).get((image or {}).get("fileName"))
        if image and stored:
            import base64

            if image["fileName"] not in font.images:
                font.images[image["fileName"]] = base64.b64decode(stored)
            g.image.fileName = image["fileName"]
            g.image.transformation = tuple(image.get("transformation") or (1, 0, 0, 1, 0, 0))
            g.lib[IMAGE_LIB] = {"opacity": image.get("opacity", 0.35), "locked": bool(image.get("locked", True)),
                                **({"width": image["width"], "height": image["height"]} if "width" in image else {})}
    if isinstance(master.get("ttHinting"), dict):
        font.lib[tthints.FONT_LIB] = copy.deepcopy(master["ttHinting"])
    skip = [n for n in project["glyphOrder"] if master["glyphs"][n].get("export") is False]
    if skip:
        font.lib["public.skipExportGlyphs"] = skip
    if project.get("skins"):
        font.lib[SKINS_LIB] = copy.deepcopy(project["skins"])
    for left, rights in master.get("kerning", {}).items():
        for right, value in rights.items():
            font.kerning[(left, right)] = value
    for group, members in project.get("groups", {}).items():
        font.groups[group] = list(members)
    font.features.text = project.get("features", "")
    font.lib["public.glyphOrder"] = list(project["glyphOrder"])
    fea = model.clean_fea(project.get("fea"))
    if fea != model.default_fea():
        font.lib[model.FEA_LIB] = fea
    return font


def _fill(masters: list[dict]) -> None:
    names: list[str] = []
    for m in masters:
        for n in m["glyphs"]:
            if n not in names:
                names.append(n)
    for m in masters:
        for n in names:
            m["glyphs"].setdefault(n, model.new_glyph())


def project_from_fonts(kind: str, name: str, fonts: list, axes: list[dict] | None = None, order=None, icons=None) -> dict:
    masters = []
    images: dict = {}
    used: set[str] = set()
    for font, mname, location in fonts:
        mname = mname or "Master"
        while mname in used:
            mname += " copy"
        used.add(mname)
        masters.append(master_from_ufo(font, mname, location))
        images.update(_images_of(font, masters[-1]["glyphs"]))
    if not masters:
        raise ModelError("The file holds no font.")
    _fill(masters)
    first = fonts[0][0]
    glyph_order = list(order or first.lib.get("public.glyphOrder") or [])
    project = {
        "format": model.FORMAT, "version": model.FORMAT_VERSION, "kind": kind, "name": model.check_name(name[:model.NAME_MAX]),
        "axes": axes or [], "masters": masters, "glyphOrder": glyph_order,
        "groups": {k: list(v) for k, v in first.groups.items()}, "features": first.features.text or "",
        "fea": model.clean_fea(first.lib.get(model.FEA_LIB)),
        "icons": icons if icons is not None else (model.default_icons(24) if kind == "icons" else {}),
    }
    if isinstance(first.lib.get(SKINS_LIB), list) and first.lib[SKINS_LIB]:
        project["skins"] = _plain(first.lib[SKINS_LIB])
    if images:
        project["images"] = images
    project = model.check_project(project)
    from app.doc import skins

    skins.refresh_all(project)
    return project


def _move(source: Path, target: Path) -> None:
    for wait in (0.05, 0.1, 0.25, 0.6) if os.name == "nt" else ():
        try:
            source.rename(target)
            return
        except PermissionError:
            time.sleep(wait)
    source.rename(target)


def _remove(folder: Path) -> None:
    def again(func, path, _) -> None:
        if func in (os.unlink, os.rmdir) and not os.path.islink(path):
            with suppress(OSError):
                os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
                func(path)

    shutil.rmtree(folder, onexc=again)


def put_back(folder: Path) -> None:
    last = folder.with_name(folder.name + LAST)
    with _disk:
        if not (last / MANIFEST).is_file() or (folder / MANIFEST).is_file():
            return
        try:
            if not folder.exists():
                _move(last, folder)
                return
            if (last / MASTERS).exists():
                _remove(folder / MASTERS)
                (folder / DESIGNSPACE).unlink(missing_ok=True)
            for name in (MASTERS, DESIGNSPACE, MANIFEST):
                if (last / name).exists():
                    _move(last / name, folder / name)
        except OSError as exc:
            raise ModelError("The last save of %s is in %s and could not be put back: %s." % (folder.name, last, exc.strerror or exc)) from None
        _remove(last)


def _keep_others(folder: Path, work: Path) -> None:
    found = list((folder / MASTERS).iterdir()) if (folder / MASTERS).is_dir() else []
    try:
        ours = {str(m["file"]).rsplit("/", 1)[-1].lower() for m in json.loads((folder / MANIFEST).read_text(encoding="utf-8"))["masters"]}
    except (OSError, ValueError, KeyError, TypeError):
        ours = {p.name.lower() for p in found if p.suffix.lower() == ".ufo"}
    for path in found:
        target = work / MASTERS / path.name
        if path.name.lower() in ours or target.exists():
            continue
        if path.is_dir() and not path.is_symlink():
            shutil.copytree(path, target, symlinks=True)
        else:
            shutil.copy2(path, target, follow_symlinks=False)


def _swap(work: Path, folder: Path, replace: bool) -> None:
    last = folder.with_name(folder.name + LAST)
    with _disk:
        _remove(last)
        if not folder.exists():
            _move(work, folder)
            return
        try:
            if replace:
                _move(folder, last)
                _move(work, folder)
            else:
                _keep_others(folder, work)
                last.mkdir()
                for name in (MANIFEST, DESIGNSPACE, MASTERS):
                    if (folder / name).exists():
                        _move(folder / name, last / name)
                for name in (MASTERS, DESIGNSPACE, MANIFEST):
                    if (work / name).exists():
                        _move(work / name, folder / name)
        except OSError:
            put_back(folder)
            _remove(last)
            raise
        with suppress(OSError):
            (last / MANIFEST).unlink()
        _remove(last)


def place(folder: Path) -> Path:
    folder = Path(folder)
    if not folder.name:
        raise ModelError("Give the project folder a name, like My Font.fmark.")
    return folder if folder.suffix == SUFFIX else folder.with_name(folder.name + SUFFIX)


def contents(folder: Path) -> tuple[str, list[str]]:
    try:
        name = json.loads((folder / MANIFEST).read_text(encoding="utf-8")).get("name")
    except (OSError, ValueError, AttributeError):
        name = None
    return str(name or folder.stem), sorted(p.name for p in folder.iterdir() if p.name not in (MANIFEST, DESIGNSPACE, MASTERS, ".DS_Store", "Thumbs.db", "desktop.ini"))


def listed(names: list, most: int = 6) -> str:
    return ", ".join(names[:most]) + (" and %d more" % (len(names) - most) if len(names) > most else "")


def save(project: dict, folder: Path, replace: bool = False) -> Path:
    folder = place(folder)
    model.check_project(project)
    put_back(folder)
    if folder.exists() and not (folder / MANIFEST).is_file():
        raise ModelError("%s exists and is not a FormMark project folder, so it was left alone." % folder)
    work = folder.with_name(folder.name + ".saving")
    _remove(work)
    try:
        _write(project, work)
        _swap(work, folder, replace)
    except OSError as exc:
        raise ModelError("%s could not be saved: %s.%s" % (folder, exc.strerror or exc, " What was there before is untouched." if os.path.exists(folder) else "")) from None
    finally:
        _remove(work)
    return folder


def _write(project: dict, work: Path) -> None:
    (work / MASTERS).mkdir(parents=True)
    ds = DesignSpaceDocument()
    for axis in project["axes"]:
        ds.addAxis(AxisDescriptor(name=axis["name"], tag=axis["tag"], minimum=axis["minimum"], default=axis["default"], maximum=axis["maximum"],
                                  map=[tuple(p) for p in axis.get("map", [])], hidden=bool(axis.get("hidden"))))
    entries = []
    used: set[str] = set()
    default = _default_index(project)
    default_rel = ""
    for index, master in enumerate(project["masters"]):
        file = safe_name(master["name"])
        while file.lower() in used:
            file += "_"
        used.add(file.lower())
        rel = "%s/%s.ufo" % (MASTERS, file)
        font = ufo_from_master(master, project)
        if index == default:
            default_rel = rel
            for n, sparse in enumerate(project.get("sparse") or []):
                layer = font.layers.newLayer(sparse.get("name") or "sparse.%d" % (n + 1))
                for gname, data in sparse["glyphs"].items():
                    g = layer.newGlyph(gname)
                    g.width = data.get("width", 0)
                    outline.draw_points(data, g.getPointPen())
                    for a in data.get("anchors", []):
                        g.anchors.append(Anchor(x=a["x"], y=a["y"], name=a.get("name") or None))
        font.save(work / rel, overwrite=True)
        ds.addSource(SourceDescriptor(filename=rel, path=str(work / rel), location=dict(master["location"]),
                                      styleName=master["info"].get("styleName"), familyName=master["info"].get("familyName"), name=master["name"]))
        entries.append({"name": master["name"], "file": rel, "location": master["location"]})
    family = project["masters"][default]["info"].get("familyName") or project["name"]
    for n, sparse in enumerate(project.get("sparse") or []):
        ds.addSource(SourceDescriptor(filename=default_rel, path=str(work / default_rel), layerName=sparse.get("name") or "sparse.%d" % (n + 1),
                                      location=dict(sparse["location"]), familyName=family, name="sparse.%d" % (n + 1)))
    for inst in project.get("instances") or []:
        ds.addInstance(InstanceDescriptor(name=inst["name"], familyName=family, styleName=inst["name"], designLocation=dict(inst["location"]),
                                          filename="instances/%s-%s.ufo" % (safe_name(family), safe_name(inst["name"])),
                                          lib={"ai.formmark.export": {"static": inst.get("static", True), "variable": inst.get("variable", True)}}))
    for rule in project.get("rules") or []:
        ds.addRule(RuleDescriptor(name=rule["name"], conditionSets=[[{"name": c["axis"], "minimum": c["minimum"], "maximum": c["maximum"]} for c in rule["conditions"]]],
                                  subs=[tuple(s) for s in rule["subs"]]))
    if project["axes"]:
        ds.write(str(work / DESIGNSPACE))
    manifest = {"format": model.FORMAT, "version": model.FORMAT_VERSION, "kind": project["kind"], "name": project["name"],
                "axes": project["axes"], "masters": entries, "icons": project.get("icons", {}), "exportPresets": project.get("exportPresets") or {}}
    if project.get("selections"):
        manifest["selections"] = project["selections"]
    if isinstance(project.get("hinting"), dict) and any(project["hinting"].values()):
        manifest["hinting"] = {k: project["hinting"].get(k) is True for k in ("otf", "ttf")}
    (work / MANIFEST).write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_master(entry) -> bool:
    return (isinstance(entry, dict) and isinstance(entry.get("file"), str) and isinstance(entry.get("name") or "", str)
            and isinstance(entry.get("location") or {}, dict) and all(map(_number, (entry.get("location") or {}).values())))


def _is_axis(entry) -> bool:
    pairs = entry.get("map") or [] if isinstance(entry, dict) else None
    return (isinstance(pairs, list) and {"name", "tag"} <= set(entry) and all(_number(entry.get(k)) for k in ("minimum", "default", "maximum"))
            and all(isinstance(p, list) and len(p) == 2 and all(map(_number, p)) for p in pairs))


def _check_manifest(name: str, manifest: dict) -> None:
    version = str(manifest.get("version", 0))
    if version.isdigit() and int(version) > model.FORMAT_VERSION:
        raise ModelError("%s was saved by a newer FormMark; update FormMark to open it." % name)
    masters, axes = manifest.get("masters", []), manifest.get("axes") or []
    wrong = [field for field, right in (
        ("version", version.isdigit()), ("name", isinstance(manifest.get("name") or "", str)),
        ("masters", isinstance(masters, list) and all(map(_is_master, masters))), ("axes", isinstance(axes, list) and all(map(_is_axis, axes)))) if not right]
    if wrong:
        raise ModelError("The formmark.json of %s is damaged (%s), so the project was not opened." % (name, ", ".join(wrong)))


def open_fmark(folder: Path) -> dict:
    folder = Path(folder)
    try:
        manifest = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ModelError("%s has no readable formmark.json, so it is not a FormMark project." % folder.name) from None
    if not isinstance(manifest, dict) or manifest.get("format") != model.FORMAT:
        raise ModelError("%s is not a FormMark project." % folder.name)
    _check_manifest(folder.name, manifest)
    fonts = []
    for entry in manifest.get("masters", []):
        path = (folder / entry["file"]).resolve()
        if folder.resolve() not in path.parents:
            raise ModelError("A master of %s points outside the project." % folder.name)
        fonts.append((_open_ufo(path), entry.get("name"), entry.get("location") or {}))
    project = project_from_fonts(manifest.get("kind", "font"), manifest.get("name") or folder.stem, fonts, manifest.get("axes") or [],
                                 icons=manifest.get("icons") if isinstance(manifest.get("icons"), dict) else None)
    if isinstance(manifest.get("exportPresets"), dict):
        project["exportPresets"] = manifest["exportPresets"]
    if isinstance(manifest.get("selections"), list):
        project["selections"] = manifest["selections"]
    if isinstance(manifest.get("hinting"), dict):
        project["hinting"] = {k: manifest["hinting"].get(k) is True for k in ("otf", "ttf")}
    if (folder / DESIGNSPACE).is_file():
        try:
            ds = DesignSpaceDocument.fromfile(str(folder / DESIGNSPACE))
        except Exception as exc:
            raise ModelError("%s has a designspace that could not be read: %s" % (folder.name, exc)) from None
        project["axes"] = axes_of(ds) or project["axes"]
        project = _extras(ds, project)
    return project


def pack(project: dict, file: Path) -> Path:
    file = Path(file)
    if file.suffix != SUFFIX:
        file = file.with_name(file.name + SUFFIX)
    if file.is_dir():
        raise ModelError("%s is a project folder, so it was left alone. Give the packed copy another name." % file)
    file.parent.mkdir(parents=True, exist_ok=True)
    work = file.with_name(file.name + ".packing")
    with tempfile.TemporaryDirectory(prefix="formmark-pack-") as temp:
        folder = save(project, Path(temp) / file.name)
        with zipfile.ZipFile(work, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(p for p in folder.rglob("*") if p.is_file()):
                archive.write(path, "%s/%s" % (file.name, path.relative_to(folder).as_posix()))
    work.replace(file)
    return file


def open_packed(file: Path) -> dict:
    file = Path(file)
    try:
        archive = zipfile.ZipFile(file)
    except (OSError, zipfile.BadZipFile):
        raise ModelError("%s is not a FormMark project." % file.name) from None
    with archive, tempfile.TemporaryDirectory(prefix="formmark-open-") as temp:
        entries = archive.infolist()
        if len(entries) > PACKED_FILES or sum(e.file_size for e in entries) > PACKED_BYTES:
            raise ModelError("%s is too large to open." % file.name)
        found = [e.filename for e in entries if e.filename.rsplit("/", 1)[-1] == MANIFEST and e.filename.count("/") <= 1]
        if len(found) != 1:
            raise ModelError("%s is not a FormMark project." % file.name)
        try:
            archive.extractall(temp)
        except (OSError, RuntimeError, zipfile.BadZipFile, zlib.error) as exc:
            raise ModelError("%s is damaged and could not be opened: %s" % (file.name, exc)) from None
        return open_fmark((Path(temp) / found[0]).parent)


def _open_ufo(path: Path):
    try:
        return ufoLib2.Font.open(path)
    except Exception as exc:
        raise ModelError("%s could not be read as a UFO: %s" % (Path(path).name, exc)) from None


def import_ufo(path: Path) -> dict:
    font = _open_ufo(path)
    name = font.info.familyName or Path(path).stem
    return project_from_fonts("font", name, [(font, font.info.styleName or "Regular", {})])


def axes_of(ds) -> list[dict]:
    out = []
    for a in ds.axes:
        if a.minimum is None or a.maximum is None:
            continue
        axis = {"name": a.name, "tag": a.tag, "minimum": a.minimum, "default": a.default, "maximum": a.maximum}
        if a.map:
            axis["map"] = [[float(u), float(d)] for u, d in a.map]
        if a.hidden:
            axis["hidden"] = True
        out.append(axis)
    return out


def _extras(ds, project: dict, folder: Path | None = None) -> dict:
    names = {a["name"] for a in project["axes"]}
    project["instances"] = []
    for inst in ds.instances:
        loc = dict(inst.getFullDesignLocation(ds)) if hasattr(inst, "getFullDesignLocation") else dict(inst.location or {})
        flags = (inst.lib or {}).get("ai.formmark.export", {})
        project["instances"].append({"name": inst.styleName or inst.name or "Instance", "location": {k: v for k, v in loc.items() if k in names},
                                     "static": flags.get("static", True), "variable": flags.get("variable", True)})
    project["rules"] = []
    called = {rule.name for rule in ds.rules}
    for rule in ds.rules:
        name, n = rule.name or "alternate", 1
        for cs in rule.conditionSets:
            conds = [{"axis": c["name"], "minimum": -1e9 if c.get("minimum") is None else c["minimum"], "maximum": 1e9 if c.get("maximum") is None else c["maximum"]} for c in cs]
            if not cs and project["axes"]:
                conds = [{"axis": project["axes"][0]["name"], "minimum": -1e9, "maximum": 1e9}]
            project["rules"].append({"name": name, "conditions": conds, "subs": [list(s) for s in rule.subs]})
            called.add(name)
            while name in called:
                n += 1
                name = "%s %d" % (rule.name or "alternate", n)
    project["sparse"] = []
    for source in ds.sources:
        if not source.layerName:
            continue
        font = source.font if getattr(source, "font", None) is not None else _open_ufo(Path(source.path))
        if source.layerName not in font.layers:
            continue
        layer = font.layers[source.layerName]
        glyphs = {g.name: glyph_from_ufo(g) for g in layer if g.name in project["masters"][0]["glyphs"]}
        if glyphs:
            project["sparse"].append({"name": source.layerName, "location": {k: v for k, v in dict(source.location).items() if k in names}, "glyphs": glyphs})
    return model.check_project(project)


def _default_index(project: dict) -> int:
    defaults = {a["name"]: a["default"] for a in project["axes"]}
    for i, m in enumerate(project["masters"]):
        if all(abs(m["location"].get(k, v) - _design(project, k, v)) < 1e-6 for k, v in defaults.items()):
            return i
    return 0


def _design(project: dict, axis_name: str, user: float) -> float:
    axis = next((a for a in project["axes"] if a["name"] == axis_name), None)
    if not axis or not axis.get("map"):
        return user
    pts = axis["map"]
    if user <= pts[0][0]:
        return pts[0][1]
    for (u0, d0), (u1, d1) in zip(pts, pts[1:]):
        if u0 <= user <= u1:
            return d0 + (d1 - d0) * (user - u0) / ((u1 - u0) or 1)
    return pts[-1][1]


def _from_designspace(ds, name: str) -> dict:
    fonts = []
    for source in ds.sources:
        if source.layerName:
            continue
        font = source.font if getattr(source, "font", None) is not None else _open_ufo(Path(source.path))
        fonts.append((font, source.styleName or source.name or font.info.styleName, dict(source.location)))
    return _extras(ds, project_from_fonts("font", name, fonts, axes_of(ds)))


def import_designspace(path: Path) -> dict:
    try:
        ds = DesignSpaceDocument.fromfile(str(path))
    except Exception as exc:
        raise ModelError("%s could not be read as a designspace: %s" % (Path(path).name, exc)) from None
    family = next((s.familyName for s in ds.sources if s.familyName), None)
    return _from_designspace(ds, family or Path(path).stem)


def import_glyphs(path: Path) -> dict:
    try:
        import glyphsLib
    except ImportError:
        from app.core import config

        raise ModelError(config.not_on_android("Importing .glyphs and .glyphspackage files", "Export the font as a UFO, OTF or TTF and import that.")
                         if config.on_android() else "Importing .glyphs files needs glyphsLib, which is missing from this install; run ./formmark install.") from None
    try:
        gs = glyphsLib.GSFont(str(path))
        ds = glyphsLib.to_designspace(gs, ufo_module=ufoLib2, minimal=True, write_skipexportglyphs=True)
        from app.export.sourcefiles import glyphs_extras

        glyphs_extras(gs, ds)
    except Exception as exc:
        raise ModelError("%s could not be read as a Glyphs file: %s" % (Path(path).name, exc)) from None
    return _from_designspace(ds, gs.familyName or Path(path).stem)


def import_binary(path: Path, cubic: bool = False) -> dict:
    from fontTools.pens.pointPen import SegmentToPointPen
    from fontTools.ttLib import TTFont

    try:
        tt = TTFont(str(path), lazy=False)
    except Exception as exc:
        raise ModelError("%s could not be read as a font: %s" % (Path(path).name, exc)) from None
    glyph_set = tt.getGlyphSet()
    cmap: dict[str, list[int]] = {}
    for code, gname in sorted((tt.getBestCmap() or {}).items()):
        cmap.setdefault(gname, []).append(code)
    font = ufoLib2.Font()
    names = tt["name"]

    def text(*ids):
        for i in ids:
            rec = names.getDebugName(i)
            if rec:
                return rec
        return None

    head, hhea = tt["head"], tt["hhea"]
    os2 = tt["OS/2"] if "OS/2" in tt else None
    font.info.familyName = text(16, 1) or Path(path).stem
    font.info.styleName = text(17, 2) or "Regular"
    font.info.unitsPerEm = head.unitsPerEm
    font.info.ascender = os2.sTypoAscender if os2 is not None else hhea.ascent
    font.info.descender = os2.sTypoDescender if os2 is not None else hhea.descent
    if os2 is not None and getattr(os2, "version", 0) >= 2:
        font.info.xHeight = os2.sxHeight or None
        font.info.capHeight = os2.sCapHeight or None
    font.info.copyright = text(0)
    font.info.trademark = text(7)
    font.info.openTypeNameDesigner = text(9)
    font.info.openTypeNameLicense = text(13)
    font.info.openTypeNameLicenseURL = text(14)
    version = float(head.fontRevision)
    font.info.versionMajor = int(version)
    font.info.versionMinor = int(round((version - int(version)) * 1000))
    order = tt.getGlyphOrder()
    for gname in order:
        g = font.newGlyph(gname)
        g.width = tt["hmtx"][gname][0]
        g.unicodes = cmap.get(gname, [])
        source = glyph_set[gname]
        collect = outline.Collect()
        if cubic:
            source.draw(outline.QuadToCubic(SegmentToPointPen(collect)))
        elif hasattr(source, "drawPoints"):
            source.drawPoints(collect)
        else:
            source.draw(SegmentToPointPen(collect))
        outline.draw_points({"contours": collect.contours, "components": collect.components}, g.getPointPen())
    font.lib["public.glyphOrder"] = order
    return project_from_fonts("font", font.info.familyName, [(font, font.info.styleName, {})], order=order)


def kind_of(path: Path) -> str:
    p = Path(path)
    if p.suffix == SUFFIX or (p.is_dir() and (p / MANIFEST).is_file()):
        return "fmark"
    if p.suffix.lower() == ".ufo":
        return "ufo"
    if p.suffix.lower() == ".designspace":
        return "designspace"
    if p.suffix.lower() in (".glyphs", ".glyphspackage"):
        return "glyphs"
    if p.suffix.lower() in FONT_SUFFIXES:
        return "binary"
    if p.suffix.lower() == ".vfj":
        return "vfj"
    raise ModelError("FormMark opens .fmark projects and imports .ufo, .designspace, .glyphs, .glyphspackage, .vfj, .otf, .ttf, .woff and .woff2; %s is none of them." % p.name)


def load(path: Path, cubic: bool = False) -> tuple[dict, str]:
    p = Path(path).expanduser()
    if p.suffix == SUFFIX:
        put_back(p)
    if not p.exists():
        old = p.with_name(p.name + ".old")
        if p.suffix == SUFFIX and (old / MANIFEST).is_file():
            raise ModelError("%s does not exist, but the project is in %s, where a stopped save left it. Give that folder the name %s and open it." % (p, old, p.name))
        raise ModelError("%s does not exist." % p)
    kind = kind_of(p)
    if kind == "fmark" and p.is_file():
        return open_packed(p), "packed"
    if kind == "fmark":
        return open_fmark(p), kind
    if kind == "ufo":
        return import_ufo(p), kind
    if kind == "designspace":
        return import_designspace(p), kind
    if kind == "glyphs":
        return import_glyphs(p), kind
    if kind == "vfj":
        from app.export.sourcefiles import import_vfj

        return import_vfj(p), kind
    return import_binary(p, cubic), kind
