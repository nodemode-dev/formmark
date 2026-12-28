import tempfile
from pathlib import Path

from app.build import fonts, validate
from app.cmd.commands.build import FOLDER, OVERWRITE, _folder, _hand_over, _job, _refuse_taken
from app.cmd.registry import CommandError, Param, command
from app.doc import booleans
from app.export import bdf, eot, sfd


def _checked(doc) -> dict:
    data = doc.need()
    if data.get("kind") != "font":
        raise CommandError("This export is for fonts; an icon set is built with build.iconfont.")
    report = validate.check(data)
    if report["errors"]:
        raise CommandError("Fix these first: %s" % "; ".join(e["text"] for e in report["errors"][:6]))
    return data


@command("export.sfd", "Export SFD Source",
         "Export the font as SFD text sources: one .sfd per master with font info, glyph outlines as spline sets, components as references, anchors in mark lookups, kerning as pair lookup subtables, and sparse layers as extra layers of the default master.",
         params=(FOLDER, OVERWRITE), read_only=True, destructive=False, idempotent=False)
def export_sfd(doc, folder: str = "", overwrite: bool = False) -> dict:
    data = doc.need()
    if data.get("kind") != "font":
        raise CommandError("This export is for fonts; an icon set is built with build.iconfont.")
    out = _folder(folder, fonts.family(data) + " sfd")
    _refuse_taken(folder, out, sfd.file_names(data), overwrite)
    result = _job("SFD export", lambda progress: sfd.export(booleans.flat_project(data), out, progress))
    result["folder"] = str(out)
    return result


@command("export.bdf", "Export BDF Bitmaps",
         "Export BDF 2.1 bitmap fonts: each static style of the font is built as TTF and every glyph rasterized, without anti-aliasing, at each pixel size asked for, one .bdf per style and size.",
         params=(Param("sizes", "string", "Pixel sizes separated by commas, like 12, 16, 24; 16 when left out.", False, 200), FOLDER, OVERWRITE),
         read_only=True, destructive=False, idempotent=False)
def export_bdf(doc, sizes: str = "16", folder: str = "", overwrite: bool = False) -> dict:
    data = _checked(doc)
    try:
        px = bdf.parse_sizes(sizes) or [16]
    except ValueError as exc:
        raise CommandError(str(exc)) from None
    out = _folder(folder, fonts.family(data) + " bdf")
    _refuse_taken(folder, out, ["%s-%dpx.bdf" % (stem, size) for stem in fonts.stems(data) for size in px], overwrite)

    def work(progress):
        with tempfile.TemporaryDirectory() as tmp:
            built = fonts.build_static(data, Path(tmp), "ttf", False, False, False, False, progress)
            ttfs = [f for f in built["files"] if f.endswith(".ttf")]
            r = bdf.export(ttfs, px, out, progress)
        r["notes"] = built["notes"] + ["Rasterized from unhinted outlines, one pixel on where its centre is inside the outline."]
        return r

    result = _job("BDF export", work)
    result["folder"] = str(out)
    return result


@command("export.eot", "Export EOT",
         "Export Embedded OpenType: each static style is built as TTF, optionally hinted, and wrapped uncompressed in an EOT version 2.1 header; the TTF is written beside it unless ttf is false.",
         params=(FOLDER, Param("hint", "boolean", "true hints the TTF with ttfautohint first; the project's autohint setting when left out.", False),
                 Param("download", "boolean", "true lets FormMark download its checked ttfautohint when hinting needs it.", False),
                 Param("ttf", "boolean", "false writes the EOT alone, for a folder that has its own TTF already.", False), OVERWRITE),
         read_only=True, destructive=False, idempotent=False)
def export_eot(doc, folder: str = "", hint: bool | None = None, download: bool = False, ttf: bool = True, overwrite: bool = False) -> dict:
    data = _checked(doc)
    if hint is None:
        from app.cmd.commands.autohint import project_hinting

        hint = project_hinting(data)["ttf"]
    out = _folder(folder, fonts.family(data) + " eot")
    _refuse_taken(folder, out, ["%s.%s" % (stem, ending) for stem in fonts.stems(data) for ending in (("ttf", "eot") if ttf else ("eot",))], overwrite)

    def work(progress):
        with tempfile.TemporaryDirectory() as tmp:
            built = fonts.build_static(data, Path(tmp), "ttf", hint, False, False, download, progress)
            ttfs = [f for f in built["files"] if f.endswith(".ttf")]
            made = (ttfs if ttf else []) + eot.export(ttfs, progress)["files"]
            _hand_over(made, Path(tmp), folder, out, overwrite)
        return {"files": [str(out / Path(f).name) for f in made], "notes": built["notes"]}

    result = _job("EOT export", work)
    result["folder"] = str(out)
    return result
