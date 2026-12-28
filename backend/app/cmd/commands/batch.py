import copy
import re

from app.cmd.registry import CommandError, Param, command
from app.export import batch

NAME = Param("name", "string", "The profile's name, like Web release.", True, batch.NAME_MAX)


def _guard(fn, *args):
    try:
        return fn(*args)
    except batch.ProfileError as exc:
        raise CommandError(str(exc)) from None


@command("export.profiles_list", "List Export Profiles",
         "List the saved batch export profiles, kept in FormMark's data folder for every project: each names its outputs, hinting, colour tables, file naming pattern, destination folder and instances.",
         read_only=True, destructive=False, idempotent=True)
def profiles_list(doc) -> dict:
    return {"profiles": batch.load_profiles(), "outputs": list(batch.OUTPUTS), "nameTokens": list(batch.NAME_TOKENS), "folderTokens": list(batch.FOLDER_TOKENS)}


@command("export.profiles_save", "Save Export Profile",
         "Save a batch export profile in FormMark's data folder: a named set of outputs (otf, ttf, woff, woff2, variable, cff2, ufo, glyphs, vfj, sfd, bdf, eot, iconfont), hinting (none, auto or project), colour tables, a file naming pattern with {family} {style} {version} {project} {date} {format} {profile} {size}, a destination folder that may use {family} {version} {project} {date} {profile}, and which instances to build. A profile of the same name is replaced unless replace is false.",
         params=(NAME, Param("outputs", "string", "Outputs separated by commas, like otf, ttf, woff2, ufo.", True, 400),
                 Param("hinting", "string", "none, auto (hint every static OTF and TTF) or project (follow font.set_hinting); none when left out.", False, 10),
                 Param("download", "boolean", "true lets FormMark download its checked ttfautohint when TTF hinting needs it.", False),
                 Param("colour", "string", "none, colr0 or colr1 colour tables; none when left out.", False, 10),
                 Param("svg", "boolean", "true adds an SVG table for colour layers.", False),
                 Param("naming", "string", "The file naming pattern without the extension, like {family}-{style}-{version}; {family}-{style} when left out.", False, 200),
                 Param("folder", "string", "The destination folder, like ~/Fonts/{family}/{version}; a new folder under FormMark's builds folder when left out.", False, 1000),
                 Param("instances", "string", "all (each static instance, or each master when there are none), masters, or instance names separated by commas; all when left out.", False, 4000),
                 Param("bdf_sizes", "string", "BDF pixel sizes, like 12, 16, 24; 16 when left out.", False, 200),
                 Param("glyphs_version", "integer", "The .glyphs format version, 3 or 2; 3 when left out.", False),
                 Param("prefix", "string", "The icon font's CSS class prefix; icon when left out.", False, 40),
                 Param("replace", "boolean", "false refuses to replace a profile of the same name.", False)),
         session=True, destructive=False, idempotent=True)
def profiles_save(doc, name: str, outputs: str, hinting: str = "none", download: bool = False, colour: str = "none", svg: bool = False,
                  naming: str = "", folder: str = "", instances: str = "all", bdf_sizes: str = "", glyphs_version: int = 3, prefix: str = "icon", replace: bool = True) -> dict:
    raw = {"name": name, "outputs": outputs, "hinting": hinting, "download": download, "colour": colour, "svg": svg, "naming": naming, "folder": folder,
           "instances": instances, "bdfSizes": bdf_sizes, "glyphsVersion": glyphs_version, "prefix": prefix}
    return _guard(batch.save_profile, raw, replace)


@command("export.profiles_delete", "Delete Export Profile", "Delete a saved batch export profile.",
         params=(NAME,), session=True, destructive=True, idempotent=True)
def profiles_delete(doc, name: str) -> dict:
    return _guard(batch.delete_profile, name)


@command("export.batch", "Batch Export",
         "Run one or several saved export profiles over the open project, a list of .fmark, UFO, designspace, .glyphs and other font source files, or both, as a background job. Answers at once with the job; export.batch_status reports progress and, per file and profile, every file written and whether it opens again; export.batch_cancel stops it.",
         params=(Param("profiles", "string", "Profile names separated by commas.", True, 4000),
                 Param("files", "string", "Font project or source files, one per line; the open project only when left out.", False, 200000),
                 Param("project", "boolean", "true includes the open project as well as files; true when files are left out.", False),
                 Param("folder", "string", "Write every profile's files here instead of their own destinations; it may use {family} {version} {project} {date} {profile}.", False, 1000),
                 Param("overwrite", "boolean", "true replaces files that are already in a destination; when left out, a file and profile that would replace any writes nothing and its row names them under kept. A file the batch reads is never replaced. Ask the person first.", False)),
         read_only=True, destructive=False, idempotent=False)
def run_batch(doc, profiles: str, files: str = "", project: bool | None = None, folder: str = "", overwrite: bool = False) -> dict:
    chosen = _guard(batch.find_profiles, [n.strip() for n in re.split(r"[,\n]+", profiles) if n.strip()])
    paths = [p.strip() for p in files.splitlines() if p.strip()]
    sources = []
    if project if project is not None else not paths:
        if doc.data is None:
            raise CommandError("No project is open; give files to export.")
        label = doc.data["name"] + (" (open project)" if paths else "")
        sources.append({"label": label, "data": copy.deepcopy(doc.data), "project": doc.data["name"], "path": doc.path or ""})
    for p in paths:
        sources.append({"label": p.replace("\\", "/").rstrip("/").split("/")[-1], "path": p})
    return _guard(batch.start, sources, chosen, folder.strip(), overwrite)


@command("export.batch_status", "Batch Export Progress",
         "Report the running or last batch export: how far it is, the current stage, and for each file and profile its status (waiting, running, done, partial, failed, cancelled), the files written with whether each opens again, notes and errors.",
         read_only=True, destructive=False, idempotent=True)
def batch_status(doc) -> dict:
    return batch.state()


@command("export.batch_cancel", "Cancel Batch Export",
         "Stop the running batch export after the step it is on; files already written stay, the output being built is dropped.",
         session=True, destructive=False, idempotent=True)
def batch_cancel(doc) -> dict:
    return batch.cancel()
