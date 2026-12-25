from app.cmd.commands.build import FOLDER, OVERWRITE, _folder, _job, _refuse_taken
from app.cmd.registry import CommandError, Param, command
from app.export import sourcefiles

REPORT = " Each written file is read back with FormMark's own importer and compared with the project; notCarried lists everything the format could not keep."


def _export(doc, kind: str, folder: str, overwrite: bool, version: int = 3) -> dict:
    data = doc.need()
    out = _folder(folder, "%s %s" % (sourcefiles.family(data), kind))
    _refuse_taken(folder, out, sourcefiles.file_names(data, kind), overwrite)

    def work(progress):
        progress("Writing %s" % {"ufo": "UFO", "glyphs": ".glyphs file", "vfj": "VFJ"}[kind])
        return sourcefiles.export(data, kind, out, version)

    result = _job("%s export" % kind.upper(), work)
    result["folder"] = str(out)
    result["notes"] = list(result["notCarried"])
    return result


@command("export.ufo", "Export UFO",
         "Export the project as UFO 3 sources: one .ufo per master with glyphs, outlines, components, anchors, guides, mark colours, Unicode values, kerning, groups, feature code and font info, and a .designspace 5 file with axes, masters, instances, sparse layers and rules when the project has axes." + REPORT,
         params=(FOLDER, OVERWRITE), read_only=True, destructive=False, idempotent=False)
def export_ufo(doc, folder: str = "", overwrite: bool = False) -> dict:
    return _export(doc, "ufo", folder, overwrite)


@command("export.glyphs", "Export .glyphs File",
         "Export the project as one .glyphs file (format version 3, or 2): masters, axes, instances, glyphs, outlines, components, anchors, guides, mark colours, notes, metrics keys, kerning with kerning groups, classes and feature code." + REPORT,
         params=(FOLDER, Param("version", "integer", "3 or 2; 3 when left out.", False), OVERWRITE), read_only=True, destructive=False, idempotent=False)
def export_glyphs(doc, folder: str = "", version: int = 3, overwrite: bool = False) -> dict:
    if version not in (2, 3):
        raise CommandError("version is 3 or 2.")
    return _export(doc, "glyphs", folder, overwrite, version)


@command("export.vfj", "Export VFJ",
         "Export the project as a VFJ (JSON font source): masters with metrics and kerning, axes, instances, kerning classes and other classes, feature code, and each glyph with one layer per master (outlines, components, anchors, guides), its Unicode values, mark colour and note." + REPORT,
         params=(FOLDER, OVERWRITE), read_only=True, destructive=False, idempotent=False)
def export_vfj(doc, folder: str = "", overwrite: bool = False) -> dict:
    return _export(doc, "vfj", folder, overwrite)
