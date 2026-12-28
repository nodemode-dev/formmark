import copy
import json
import os
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path

from fontTools.designspaceLib import DesignSpaceDocument

from app.build import fonts, iconfont, jobs, validate
from app.core import config
from app.doc import events, fmark
from app.doc.model import ModelError
from app.export import bdf, eot, sfd, sourcefiles

FILE = "export-profiles.json"
FORMAT = "formmark-export-profiles"
OUTPUTS = ("otf", "ttf", "woff", "woff2", "variable", "cff2", "ufo", "glyphs", "vfj", "sfd", "bdf", "eot", "iconfont")
FONT_OUTPUTS = ("otf", "ttf", "woff", "woff2", "variable", "cff2", "sfd", "bdf", "eot")
HINTING = ("none", "auto", "project")
COLOURS = ("none", "colr0", "colr1")
NAME_TOKENS = ("family", "style", "version", "project", "date", "format", "profile", "size")
FOLDER_TOKENS = ("family", "version", "project", "date", "profile")
NAMING = "{family}-{style}"
PROFILES_MAX = 100
SOURCES_MAX = 200
NAME_MAX = 60
BAD_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')
TOKEN = re.compile(r"\{([a-z]+)\}")


class Cancelled(BaseException):
    pass


class ProfileError(ValueError):
    pass


def _path() -> Path:
    return Path(config.data_dir()) / FILE


def _words(value) -> list:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [w.strip() for w in re.split(r"[,\n]+", str(value or "")) if w.strip()]


def _pattern(text: str, allowed: tuple, what: str, folder: bool) -> str:
    text = str(text or "").strip()
    unknown = sorted({t for t in TOKEN.findall(text) if t not in allowed})
    if unknown:
        raise ProfileError("The %s uses {%s}; it can use %s." % (what, "}, {".join(unknown), ", ".join("{%s}" % t for t in allowed)))
    if not folder and re.search(r"[\\/]", text):
        raise ProfileError("The file naming pattern is a file name; put folders in the destination.")
    if BAD_CHARS.search(text.replace(":\\", "").replace(":/", "") if folder else text):
        raise ProfileError("The %s has a character file names cannot hold." % what)
    return text


def clean_profile(raw) -> dict:
    if not isinstance(raw, dict):
        raise ProfileError("A profile is an object with a name and outputs.")
    name = str(raw.get("name") or "").strip()
    if not name or len(name) > NAME_MAX or any(ord(c) < 32 for c in name):
        raise ProfileError("A profile's name is 1 to %d characters on one line." % NAME_MAX)
    outputs = [o.lower() for o in _words(raw.get("outputs"))]
    bad = [o for o in outputs if o not in OUTPUTS]
    if bad:
        raise ProfileError("Unknown outputs: %s. They are %s." % (", ".join(bad), ", ".join(OUTPUTS)))
    if not outputs:
        raise ProfileError("A profile needs at least one output.")
    hint = str(raw.get("hinting") or "none")
    if hint not in HINTING:
        raise ProfileError("hinting is none, auto or project.")
    colour = str(raw.get("colour") or "none")
    if colour not in COLOURS:
        raise ProfileError("colour is none, colr0 or colr1.")
    inst = raw.get("instances", "all")
    if isinstance(inst, str) and inst.strip().lower() in ("all", "masters", ""):
        instances = inst.strip().lower() or "all"
    else:
        instances = _words(inst)[:200]
        if not instances:
            instances = "all"
    sizes = []
    for s in _words(raw.get("bdfSizes", raw.get("bdf_sizes", ""))) or ["16"]:
        try:
            px = int(s)
        except ValueError:
            raise ProfileError("BDF sizes are whole pixel sizes like 12, 16, 24.") from None
        if not 4 <= px <= 512:
            raise ProfileError("A BDF size is 4 to 512 pixels.")
        sizes.append(px)
    version = int(raw.get("glyphsVersion", raw.get("glyphs_version", 3)) or 3)
    if version not in (2, 3):
        raise ProfileError("The .glyphs version is 3 or 2.")
    prefix = str(raw.get("prefix") or "icon")
    if not re.match(r"^[a-z][a-z0-9-]{0,39}$", prefix):
        raise ProfileError("The icon font's CSS prefix is lowercase letters, digits and hyphens, starting with a letter.")
    return {
        "name": name, "outputs": [o for o in OUTPUTS if o in outputs], "hinting": hint, "download": raw.get("download") is True,
        "colour": colour, "svg": raw.get("svg") is True,
        "naming": _pattern(raw.get("naming") or NAMING, NAME_TOKENS, "file naming pattern", False) or NAMING,
        "folder": _pattern(raw.get("folder") or "", FOLDER_TOKENS, "destination", True)[:1000],
        "instances": instances, "bdfSizes": list(dict.fromkeys(sizes))[:12], "glyphsVersion": version, "prefix": prefix,
    }


def load_profiles() -> list:
    try:
        body = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for raw in body.get("profiles", []) if isinstance(body, dict) else []:
        try:
            out.append(clean_profile(raw))
        except ProfileError:
            continue
    return out[:PROFILES_MAX]


_store_lock = threading.Lock()


def _store(items: list) -> None:
    target = _path()
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part-%d" % os.getpid())
    part.write_text(json.dumps({"format": FORMAT, "version": 1, "profiles": items}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(part, target)


def save_profile(raw: dict, replace: bool = True) -> dict:
    p = clean_profile(raw)
    with _store_lock:
        items = load_profiles()
        at = next((i for i, x in enumerate(items) if x["name"] == p["name"]), -1)
        if at >= 0 and not replace:
            raise ProfileError("There is already a profile %s." % p["name"])
        if at >= 0:
            items[at] = p
        elif len(items) >= PROFILES_MAX:
            raise ProfileError("FormMark keeps at most %d export profiles; delete one first." % PROFILES_MAX)
        else:
            items.append(p)
        _store(items)
    return {"profile": p, "replaced": at >= 0}


def delete_profile(name: str) -> dict:
    with _store_lock:
        items = load_profiles()
        kept = [p for p in items if p["name"] != name.strip()]
        if len(kept) == len(items):
            raise ProfileError("There is no profile %s." % name)
        _store(kept)
    return {"deleted": name.strip()}


def find_profiles(names: list) -> list:
    items = {p["name"]: p for p in load_profiles()}
    missing = [n for n in names if n not in items]
    if missing:
        raise ProfileError("There is no profile %s; export.profiles_list lists them." % ", ".join(missing[:8]))
    if not names:
        raise ProfileError("Name at least one profile.")
    return [items[n] for n in dict.fromkeys(names)]


def _safe(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "", str(text or "").replace(" ", "")) or ""


def version_of(data: dict) -> str:
    info = data["masters"][0]["info"]
    return "%d.%03d" % (int(info.get("versionMajor") or 0), int(info.get("versionMinor") or 0))


def tokens_of(data: dict, profile: dict, project_name: str) -> dict:
    return {"family": fonts.safe(fonts.family(data)), "version": version_of(data), "project": _safe(project_name) or fonts.safe(data.get("name", "")),
            "date": time.strftime("%Y-%m-%d"), "profile": _safe(profile["name"]) or "profile"}


def render(pattern: str, values: dict) -> str:
    text = TOKEN.sub(lambda m: str(values.get(m.group(1), "")), pattern)
    text = re.sub(r"([-_ .])[-_ .]*(?=[-_ .])", "", text)
    return BAD_CHARS.sub("-", text).strip("-_ .") or "font"


def destination(profile: dict, tokens: dict, override: str, base: Path) -> Path:
    given = override or profile["folder"]
    if given:
        rendered = TOKEN.sub(lambda m: str(tokens.get(m.group(1), "")), given)
        return Path(rendered).expanduser()
    return base / tokens["profile"] / tokens["family"]


def _opens(path: Path) -> tuple:
    suffix = path.suffix.lower()
    try:
        if suffix in (".otf", ".ttf", ".woff", ".woff2"):
            from fontTools.ttLib import TTFont

            font = TTFont(str(path))
            count = len(font.getGlyphOrder())
            font.close()
            return True, "%d glyphs" % count
        if suffix == ".ufo":
            import ufoLib2

            return True, "%d glyphs" % len(ufoLib2.Font.open(path))
        if suffix == ".designspace":
            from fontTools.designspaceLib import DesignSpaceDocument

            ds = DesignSpaceDocument.fromfile(str(path))
            return True, "%d sources, %d instances" % (len(ds.sources), len(ds.instances))
        if suffix == ".glyphs":
            import glyphsLib

            with open(path, encoding="utf-8") as f:
                return True, "%d glyphs" % len(glyphsLib.load(f).glyphs)
        if suffix == ".vfj":
            body = json.loads(path.read_text(encoding="utf-8"))
            return True, "%d glyphs" % len(body.get("font", {}).get("glyphs", []))
        if suffix == ".sfd":
            ok = path.read_text(encoding="utf-8", errors="replace")[:20].startswith("SplineFontDB:")
            return ok, "SFD source" if ok else "not an SFD file"
        if suffix == ".bdf":
            text = path.read_text(encoding="latin-1")
            ok = text.startswith("STARTFONT") and text.rstrip().endswith("ENDFONT")
            return ok, "%d glyphs" % text.count("STARTCHAR") if ok else "not a BDF file"
        if suffix == ".eot":
            head = path.read_bytes()[:12]
            ok = len(head) == 12 and int.from_bytes(head[8:12], "little") in (0x00010000, 0x00020001, 0x00020002)
            return ok, "EOT %d bytes" % path.stat().st_size if ok else "not an EOT file"
        return path.exists(), ""
    except Exception as exc:
        return False, str(exc)[:200]


def _hint(data: dict, profile: dict, fmt: str) -> bool:
    if profile["hinting"] == "auto":
        return True
    if profile["hinting"] == "project":
        from app.cmd.commands.autohint import project_hinting

        return project_hinting(data)[fmt]
    return False


def _statics(data: dict, profile: dict) -> dict:
    inst = profile["instances"]
    if inst == "all":
        return data
    staged = copy.deepcopy(data)
    if inst == "masters":
        staged["instances"] = []
        return staged
    have = [i["name"] for i in staged.get("instances") or []]
    if not staged.get("axes") or not have:
        return staged
    if not any(n in have for n in inst):
        raise ModelError("None of the instances %s are in this font; it has %s." % (", ".join(inst[:6]), ", ".join(have[:12])))
    staged["instances"] = [{**i, "static": i["name"] in inst} for i in staged["instances"]]
    return staged


def _outputs(data: dict, profile: dict, tmp: Path, step) -> tuple:
    want = set(profile["outputs"])
    cv = {"none": None, "colr0": 0, "colr1": 1}[profile["colour"]]
    made, notes, errors = [], [], []
    font_kind = data.get("kind") == "font"

    def group(label, fn):
        try:
            fn()
        except Exception as exc:
            errors.append("%s: %s" % (label, str(exc)[:300] or type(exc).__name__))

    font_wanted = want & set(FONT_OUTPUTS)
    if font_wanted:
        report = validate.check(data)
        if report["errors"]:
            errors.append("Fonts not built: %s" % "; ".join(e["text"] for e in report["errors"][:4]))
            font_wanted = set()
    statics = None
    if font_wanted & {"otf", "ttf", "woff", "woff2", "bdf", "eot"}:
        try:
            statics = _statics(data, profile)
        except ModelError as exc:
            errors.append(str(exc))
            font_wanted -= {"otf", "ttf", "woff", "woff2", "bdf", "eot"}
    fmts = [f for f in ("otf", "ttf") if f in font_wanted]
    woff, woff2 = "woff" in font_wanted, "woff2" in font_wanted

    def static():
        out = tmp / "static"
        out.mkdir()
        for fmt in fmts:
            web = fmt == "ttf" or "ttf" not in fmts
            r = fonts.build_static(statics, out, fmt, _hint(data, profile, fmt), woff and web, woff2 and web, profile["download"], step, cv, profile["svg"])
            made.extend(("static", Path(f)) for f in r["files"])
            notes.extend(r["notes"])
        if not fmts and (woff or woff2):
            r = fonts.build_static(statics, out, "ttf", _hint(data, profile, "ttf"), woff, woff2, profile["download"], step, cv, profile["svg"])
            made.extend(("static", Path(f)) for f in r["files"] if not f.endswith(".ttf"))
            notes.extend(r["notes"])

    if fmts or woff or woff2:
        group("Static fonts", static)
    for fmt, kind in (("variable", "ttf"), ("cff2", "otf")):
        if fmt in font_wanted:
            def variable(kind=kind, fmt=fmt):
                out = tmp / fmt
                out.mkdir()
                web = fmt == "variable" or "variable" not in font_wanted
                r = fonts.build_variable(data, out, kind, woff and web, woff2 and web, step, cv, profile["svg"])
                made.extend(("variable", Path(f)) for f in r["files"])
                notes.extend(r["notes"])
            group("Variable font" if fmt == "variable" else "Variable CFF2 font", variable)
    if "eot" in font_wanted:
        def make_eot():
            out = tmp / "eot"
            out.mkdir()
            built = fonts.build_static(statics, out, "ttf", _hint(data, profile, "ttf"), False, False, profile["download"], step)
            r = eot.export([f for f in built["files"] if f.endswith(".ttf")], step)
            made.extend(("eot", Path(f)) for f in r["files"])
            notes.extend(n for n in built["notes"] if "hinted" in n)
        group("EOT", make_eot)
    if "bdf" in font_wanted:
        def make_bdf():
            work, out = tmp / "bdf-ttf", tmp / "bdf"
            work.mkdir()
            out.mkdir()
            built = fonts.build_static(statics, work, "ttf", False, False, False, False, step)
            r = bdf.export([f for f in built["files"] if f.endswith(".ttf")], profile["bdfSizes"], out, step)
            made.extend(("bdf", Path(f)) for f in r["files"])
        group("BDF", make_bdf)
    if "sfd" in font_wanted:
        if not font_kind:
            errors.append("SFD: this export is for fonts, not icon sets.")
        else:
            def make_sfd():
                out = tmp / "sfd"
                out.mkdir()
                r = sfd.export(data, out, step)
                made.extend(("sfd", Path(f)) for f in r["files"])
                notes.extend(r["notes"])
            group("SFD", make_sfd)
    for kind in ("ufo", "glyphs", "vfj"):
        if kind in want:
            def source(kind=kind):
                out = tmp / kind
                out.mkdir()
                step("Writing %s" % {"ufo": "UFO", "glyphs": ".glyphs file", "vfj": "VFJ"}[kind])
                r = sourcefiles.export(data, kind, out, profile["glyphsVersion"])
                made.extend((kind, Path(f)) for f in r["files"])
                notes.extend("%s: %s" % (kind.upper(), n) for n in r["notCarried"])
            group({"ufo": "UFO", "glyphs": ".glyphs", "vfj": "VFJ"}[kind], source)
    if "iconfont" in want:
        if data.get("kind") != "icons":
            errors.append("Icon font: this output is for icon sets.")
        else:
            def make_icons():
                out = tmp / "iconfont"
                out.mkdir()
                r = iconfont.build(data, out, profile["prefix"], cv if cv is not None else 0, profile["svg"], step)
                made.extend(("iconfont", Path(f)) for f in r["files"])
            group("Icon font", make_icons)
    return made, notes, errors


def _final_name(kind: str, src: Path, profile: dict, tokens: dict) -> str | None:
    if kind in ("ufo", "iconfont"):
        return None
    suffix = src.suffix.lower()
    fam = tokens["family"]
    stem = src.stem
    style = stem[len(fam) + 1:] if stem.startswith(fam + "-") else stem
    values = {**tokens, "format": suffix.lstrip("."), "style": "", "size": ""}
    if kind in ("glyphs", "vfj"):
        values["style"] = ""
    elif kind == "bdf":
        found = re.match(r"^(.*)-(\d+)px$", style)
        if found:
            values["style"], values["size"] = found.group(1), found.group(2)
        name = render(profile["naming"], values)
        if "{size}" not in profile["naming"] and values["size"]:
            name += "-%spx" % values["size"]
        return name + suffix
    else:
        values["style"] = style
    return render(profile["naming"], values) + suffix


def _key(path: Path) -> str:
    return os.path.abspath(path).lower()


def _targets(made: list, profile: dict, tokens: dict, dest: Path, taken: set) -> tuple:
    out, notes, linked = [], [], {}
    for kind, src in made:
        name = _final_name(kind, src, profile, tokens)
        if name is None:
            if kind not in linked:
                folder, n = dest, 2
                while any(_key(folder / s.name) in taken for k, s in made if k == kind):
                    folder, n = dest / ("%s-%d" % (tokens["family"], n)), n + 1
                linked[kind] = folder
                if folder != dest:
                    notes.append("%s in the folder %s, because this batch already uses the file names" % ({"ufo": "The UFO sources are", "iconfont": "The icon font is"}[kind], folder.name))
            target = linked[kind] / src.name
        else:
            base, ext = (name[: -len(src.suffix)], src.suffix) if src.suffix and name.endswith(src.suffix) else (name, "")
            target, n = dest / name, 2
            while _key(target) in taken:
                target, n = dest / ("%s-%d%s" % (base, n, ext)), n + 1
            if target.name != name:
                notes.append("%s has a number, because this batch already uses the name %s" % (target.name, name))
        taken.add(_key(target))
        out.append((kind, src, target))
    return out, notes


def _marks(path: Path) -> set:
    marks = {os.path.normcase(os.path.realpath(path))}
    try:
        found = os.stat(path)
    except OSError:
        return marks
    return marks | {(found.st_dev, found.st_ino)}


def _origins(sources: list) -> set:
    marks = set()
    for path in (Path(s["path"]).expanduser() for s in sources if s.get("path")):
        marks |= _marks(path)
        if path.suffix.lower() == ".designspace":
            try:
                marks = marks.union(*(_marks(Path(s.path)) for s in DesignSpaceDocument.fromfile(str(path)).sources if s.path))
            except Exception:
                continue
    return marks


def _refusals(targets: list, dest: Path, origins: set, overwrite: bool) -> tuple:
    own = [t for _, _, t in targets if origins & _marks(t)]
    kept = [] if overwrite else [t for _, _, t in targets if t not in own and os.path.lexists(t)]
    errors = []
    if own:
        errors.append("Nothing was written: it would replace %s in %s, which this batch reads. Choose another destination or file naming." % (fmark.listed([t.name for t in own]), dest))
    if kept:
        errors.append("Nothing was written: %s already has %s." % (dest, fmark.listed([os.path.relpath(t, dest) for t in kept])))
    return errors, [str(t) for t in kept]


def _place(targets: list) -> tuple:
    out = []
    for kind, src, target in targets:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
            shutil.move(str(src), str(target))
        except OSError as exc:
            return out, ["%s could not be written: %s" % (target, exc.strerror or exc)]
        ok, note = _opens(target)
        out.append({"path": str(target), "name": target.name, "kind": kind, "ok": ok, "note": note})
    return out, []


_lock = threading.Lock()
_cancel = threading.Event()
_job: dict = {"id": "", "running": False}


def state() -> dict:
    with _lock:
        return copy.deepcopy(_job)


def running() -> bool:
    with _lock:
        return bool(_job.get("running"))


def _publish(final: bool = False) -> None:
    with _lock:
        msg = {"type": "batch", "id": _job["id"], "running": _job["running"], "done": _job["done"], "total": _job["total"], "stage": _job["stage"],
               "rows": [{"status": r["status"], "files": len(r["files"])} for r in _job["rows"]], "final": final, "cancelled": _job.get("cancelled", False)}
    events.publish(msg)


def _set(**kw) -> None:
    with _lock:
        _job.update(kw)


def _row(i: int, **kw) -> None:
    with _lock:
        _job["rows"][i].update(kw)


def start(sources: list, profiles: list, override: str, overwrite: bool = False) -> dict:
    if not sources:
        raise ProfileError("Give files to export, or include the open project.")
    if len(sources) > SOURCES_MAX:
        raise ProfileError("A batch takes at most %d files." % SOURCES_MAX)
    if override:
        _pattern(override, FOLDER_TOKENS, "destination", True)
    with _lock:
        if _job.get("running"):
            raise ProfileError("A batch export is running; cancel it or wait for it to finish.")
        if jobs.state()["running"]:
            raise ProfileError("A %s is running; FormMark builds one thing at a time." % jobs.state()["running"])
        rows = [{"source": s["label"], "path": s.get("path") or "", "profile": p["name"], "status": "waiting", "files": [], "kept": [], "notes": [], "errors": [], "folder": ""}
                for s in sources for p in profiles]
        job_id = "batch-%d" % int(time.time() * 1000)
        _cancel.clear()
        _job.clear()
        _job.update(id=job_id, running=True, done=0, total=len(rows), stage="Starting", rows=rows, started=time.time(), finished=None, cancelled=False,
                    profiles=[p["name"] for p in profiles], base="")
    base = Path(config.data_dir()) / "builds" / ("Batch-%s" % time.strftime("%Y%m%d-%H%M%S"))
    _set(base=str(base))
    threading.Thread(target=_thread, args=(sources, profiles, override, base, overwrite), name="formmark-batch", daemon=True).start()
    _publish()
    return state()


def cancel() -> dict:
    with _lock:
        live = bool(_job.get("running"))
    if live:
        _cancel.set()
        _set(stage="Cancelling")
        _publish()
    return {"cancelling": live, **state()}


def _step(text: str) -> None:
    if _cancel.is_set():
        raise Cancelled()
    _set(stage=text)
    _publish()


def _thread(sources: list, profiles: list, override: str, base: Path, overwrite: bool) -> None:
    try:
        jobs.run("batch export", lambda progress: _work(sources, profiles, override, base, overwrite))
    except Cancelled:
        pass
    except jobs.Busy as exc:
        with _lock:
            for r in _job["rows"]:
                if r["status"] == "waiting":
                    r.update(status="failed", errors=[str(exc)])
    except Exception as exc:
        with _lock:
            for r in _job["rows"]:
                if r["status"] in ("waiting", "running"):
                    r.update(status="failed", errors=r["errors"] + [str(exc)[:300]])
    finally:
        with _lock:
            cancelled = _cancel.is_set()
            for r in _job["rows"]:
                if r["status"] in ("waiting", "running"):
                    r["status"] = "cancelled" if cancelled else "failed"
            _job.update(running=False, finished=time.time(), cancelled=cancelled,
                        stage="Cancelled" if cancelled else "Finished: %d of %d done" % (sum(1 for r in _job["rows"] if r["status"] == "done"), len(_job["rows"])))
        _publish(final=True)


def _work(sources: list, profiles: list, override: str, base: Path, overwrite: bool) -> dict:
    index = 0
    taken: set = set()
    origins = _origins(sources)
    for s in sources:
        rows = range(index, index + len(profiles))
        index += len(profiles)
        _step("Reading %s" % s["label"])
        data = s.get("data")
        if data is None:
            try:
                data, _ = fmark.load(Path(s["path"]))
            except (ModelError, OSError) as exc:
                for i in rows:
                    _row(i, status="failed", errors=[str(exc)])
                with _lock:
                    _job["done"] += len(profiles)
                continue
        for i, profile in zip(rows, profiles):
            _row(i, status="running")
            _step("%s · %s" % (s["label"], profile["name"]))
            tokens = tokens_of(data, profile, s.get("project") or data.get("name", ""))
            dest = destination(profile, tokens, override, base)
            with tempfile.TemporaryDirectory(prefix="formmark-batch-") as tmp:
                made, notes, errors = _outputs(data, profile, Path(tmp), _step)
                if _cancel.is_set():
                    raise Cancelled()
                targets, named = _targets(made, profile, tokens, dest, taken)
                refused, kept = _refusals(targets, dest, origins, overwrite)
                files, unwritten = ([], []) if refused else _place(targets)
            notes += named if files else []
            errors += refused + unwritten
            bad = [f for f in files if not f["ok"]]
            errors += ["%s did not open again: %s" % (f["name"], f["note"]) for f in bad]
            _row(i, status="done" if not errors else ("partial" if files else "failed"), files=files, kept=kept, notes=notes[:40], errors=errors[:20], folder=str(dest))
            with _lock:
                _job["done"] += 1
            _publish()
    return {"files": []}
