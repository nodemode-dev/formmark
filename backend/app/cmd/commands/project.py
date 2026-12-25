import os
from pathlib import Path

from app.cmd.registry import CommandError, Exists, Param, command
from app.doc import fmark, model

PATH_MAX = 4096
DISCARD = Param("discard", "boolean", "true to drop unsaved changes in the open project; without it, a project with unsaved changes is kept and the command refuses.", False)
PACKED = Param("revision", "integer", "When a packed copy is the person's file: the revision project.pack answered for it. Changes made since then stay marked as unsaved. Left out in every other case.", False)


def _guard(doc, discard: bool) -> None:
    if doc.dirty and not discard:
        raise CommandError("%s has unsaved changes. Save it with project.save, or pass discard: true to drop them." % doc.data["name"])


def _where(path: str) -> Path:
    text = str(path or "").strip()
    if not text:
        raise CommandError("Give the path of a file or folder.")
    return Path(text).expanduser()


def _still_open(doc, revision: int | None) -> None:
    if revision is not None and not doc.opened <= revision <= doc.revision:
        raise CommandError("%s is not the project that was packed at revision %d, so it was not saved." % (doc.data["name"], revision))


def other_project(doc, where: Path) -> str:
    fmark.put_back(where)
    if not (where / fmark.MANIFEST).is_file():
        return ""
    if doc.path and os.path.exists(doc.path) and os.path.samefile(where, doc.path):
        return ""
    name, others = fmark.contents(where)
    more = " Its folder also holds %s, and replacing the project deletes that too." % fmark.listed(others) if others else ""
    return "There is already a project, %s, at %s.%s" % (name, where, more)


@command(
    "project.new", "New Project",
    "Make a new project and open it: an icon set (kind icons, on a square grid) or a font (kind font, with .notdef and space). The open project must be saved first, or pass discard.",
    params=(
        Param("kind", "string", "icons or font.", True, 8),
        Param("name", "string", "The project's name, which is also the family name.", True, model.NAME_MAX),
        Param("units_per_em", "integer", "Units per em, 16 to 16384; 1000 when left out.", False),
        Param("grid", "integer", "For an icon set, the grid's cells across, 4 to 512; 24 when left out.", False),
        DISCARD,
    ),
    destructive=False, idempotent=False, session=True,
)
def new(doc, kind: str, name: str, units_per_em: int = 1000, grid: int = 24, discard: bool = False) -> dict:
    _guard(doc, discard)
    doc.replace(model.new_project(kind.strip().lower(), name, units_per_em, grid), None, False)
    return {"name": doc.data["name"], "kind": doc.data["kind"], "glyphs": len(doc.data["glyphOrder"])}


DEMOS = {
    "FormMark-Demo-Icons": ("Demo icon set", "20 icons on the 24 grid, built as the demo icon font."),
    "FormMark-Demo-Sans": ("Demo Sans", "A two-master Latin font on a weight axis, with three instances."),
    "FormMark-Demo-Duo": ("Demo Duo", "Two glyphs in Light and Bold, the smallest variable font."),
}


@command(
    "project.demos", "Demo Projects",
    "List the demo projects that come with FormMark: an icon set and two fonts, each with a name, a sentence and a picture made by FormMark.",
    read_only=True, destructive=False, idempotent=True,
)
def demos(doc) -> dict:
    from app.core import config

    found = []
    for stem, (title, about) in DEMOS.items():
        if (config.DEMOS_DIR / (stem + ".fmark")).is_dir():
            found.append({"id": stem, "title": title, "about": about, "picture": "/demos/%s.png" % stem})
    return {"demos": found}


@command(
    "project.open_demo", "Open Demo Project",
    "Open one of the demo projects as a new unsaved copy, so saving asks where to put it and the demo itself never changes.",
    params=(Param("id", "string", "The demo's id, as project.demos lists it, like FormMark-Demo-Sans.", True, 80), DISCARD),
    destructive=False, idempotent=False, session=True,
)
def open_demo(doc, id: str, discard: bool = False) -> dict:
    from app.core import config

    if id not in DEMOS:
        raise CommandError("There is no demo %s; project.demos lists them." % id)
    where = config.DEMOS_DIR / (id + ".fmark")
    if not where.is_dir():
        raise CommandError("The demo %s is not in this copy of FormMark." % id)
    _guard(doc, discard)
    data, _ = fmark.load(where, False)
    doc.replace(data, None, False)
    return {"name": data["name"], "kind": data["kind"], "glyphs": len(data["glyphOrder"]), "masters": len(data["masters"]), "saved": False}


@command(
    "project.open", "Open Project",
    "Open a .fmark project, or import a packed .fmark file, a UFO, designspace, .glyphs, .glyphspackage, VFJ, OTF, TTF, WOFF or WOFF2 as a new unsaved project. The file is read and checked in full before the open project is replaced.",
    params=(
        Param("path", "string", "The path of the .fmark folder or the file to import.", True, PATH_MAX),
        Param("cubic", "boolean", "For a TrueType font, true turns its quadratic outlines into exact cubic ones; they stay quadratic when left out.", False),
        DISCARD,
    ),
    destructive=False, idempotent=False, session=True,
)
def open_(doc, path: str, cubic: bool = False, discard: bool = False) -> dict:
    _guard(doc, discard)
    where = _where(path)
    data, kind = fmark.load(where, cubic)
    if kind == "fmark":
        doc.replace(data, str(where.resolve()), True)
    else:
        doc.replace(data, None, False)
    return {"name": data["name"], "kind": data["kind"], "from": kind, "glyphs": len(data["glyphOrder"]), "masters": len(data["masters"]), "saved": kind == "fmark"}


@command(
    "project.save", "Save Project",
    "Save the open project to its .fmark folder. A project that has never been saved needs project.save_as.",
    params=(PACKED,),
    destructive=False, idempotent=True, session=True,
)
def save(doc, revision: int | None = None) -> dict:
    data = doc.need()
    _still_open(doc, revision)
    if not doc.path:
        raise CommandError("%s has not been saved yet: use project.save_as with a folder path." % data["name"])
    where = fmark.save(data, Path(doc.path))
    doc.mark_saved(str(where), revision)
    return {"path": str(where), "unsaved": doc.dirty}


@command(
    "project.save_as", "Save Project As",
    "Save the open project as a .fmark folder at the given path (.fmark is added when missing). A different FormMark project at that path is kept and the command refuses, unless replace is true; any other folder is never replaced.",
    params=(
        Param("path", "string", "Where to save, for example ~/Projects/My Icons.fmark.", True, PATH_MAX),
        Param("replace", "boolean", "true deletes a different project at that path, with everything else in its folder, and saves this one there; ask the person first.", False),
        PACKED,
    ),
    destructive=False, idempotent=True, session=True,
)
def save_as(doc, path: str, replace: bool = False, revision: int | None = None) -> dict:
    data = doc.need()
    _still_open(doc, revision)
    where = fmark.place(_where(path).resolve())
    taken = other_project(doc, where)
    if taken and not replace:
        raise Exists(taken, "replace")
    where = fmark.save(data, where, bool(taken))
    doc.mark_saved(str(where), revision)
    return {"path": str(where), "unsaved": doc.dirty}


@command(
    "project.pack", "Save Packed Copy",
    "Write the open project as it is now, saved or not, into one .fmark file: easy to send, and to keep where a folder is awkward. FormMark opens it with project.open as a new unsaved project; other font tools need it unzipped first. The open project's own place does not change.",
    params=(Param("path", "string", "The file to write, for example ~/Desktop/My Icons.fmark; a packed file of that name is replaced, a project folder never.", True, PATH_MAX),),
    read_only=True, destructive=False, idempotent=True,
)
def pack(doc, path: str) -> dict:
    where = fmark.pack(doc.need(), _where(path).resolve())
    return {"path": str(where), "bytes": where.stat().st_size, "revision": doc.revision}


@command(
    "project.close", "Close Project",
    "Close the open project. One with unsaved changes is kept unless discard is true.",
    params=(DISCARD,),
    destructive=False, idempotent=True, session=True,
)
def close(doc, discard: bool = False) -> dict:
    if doc.data is None:
        return {"closed": False}
    _guard(doc, discard)
    doc.replace(None, None, True)
    return {"closed": True}


@command(
    "project.revert", "Revert to Saved",
    "Throw away the open project's unsaved changes and open its last save again.",
    destructive=True, idempotent=True, session=True,
)
def revert(doc) -> dict:
    data = doc.need()
    if not doc.path:
        raise CommandError("%s has never been saved, so there is nothing to revert to." % data["name"])
    saved, _ = fmark.load(Path(doc.path))
    doc.replace(saved, doc.path, True)
    return {"name": saved["name"], "glyphs": len(saved["glyphOrder"])}


@command(
    "project.info", "Project Summary",
    "Read the open project: kind, name, path, whether it has unsaved changes, units per em, masters, axes and every glyph's name, Unicode values, width and point count.",
    read_only=True, destructive=False, idempotent=True,
)
def info(doc) -> dict:
    return doc.snapshot()
