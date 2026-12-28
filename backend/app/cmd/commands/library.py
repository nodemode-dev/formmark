import re
from xml.etree.ElementTree import ParseError

from app.cmd.registry import CommandError, Param, command
from app.library import imports, index

ICON = Param("icon", "string", "The library icon: its number, or set:name like lucide:arrow-left.", True, 200)
LICENCE = Param("licence", "string", "The licence of what is imported, like MIT or Your own; kept with the set.", False, 120)
GROUP = Param("group", "string", "The sidebar group to put the set in; My icons when left out.", False, 63)
FORMATS = ("svg", "jsx", "data_uri", "name")


def _id(ref: str) -> int:
    return index.find(ref)


@command("library.search", "Search Library",
         "Search every icon in the library (the bundled open sets, imports and added projects) by name, tag, description and category. Words match prefixes; \"exact phrases\" in quotes; -word excludes; set:lucide, tag:arrow, style:fill, category:..., licence:MIT, starred:yes and name:/regex/ filter. Returns icons with their SVG.",
         params=(Param("query", "string", "What to look for.", False, 400), Param("set", "string", "Only these sets, by id, separated by commas.", False, 400),
                 Param("style", "string", "Only this style, like fill or line.", False, 40), Param("category", "string", "Only this category.", False, 80),
                 Param("licence", "string", "Only sets under this licence.", False, 40), Param("starred", "boolean", "true for starred icons only.", False),
                 Param("limit", "integer", "How many to return, 1 to 500; 60 when left out.", False), Param("offset", "integer", "How many to skip, for the next page.", False)),
         read_only=True, destructive=False, idempotent=True)
def search(doc, query: str = "", set: str = "", style: str = "", category: str = "", licence: str = "", starred: bool | None = None, limit: int = 60, offset: int = 0) -> dict:
    sets = [s.strip() for s in set.split(",") if s.strip()] or None
    return index.search(query, sets, style, category, licence, True if starred else None, limit, offset)


@command("library.status", "Library Status", "How many icons the library holds, whether the bundled sets are loaded, how many sets are your own, how many shape signatures are known, its size on disk and its last backup.",
         params=(), read_only=True, destructive=False, idempotent=True)
def status(doc) -> dict:
    return index.status()


@command("library.sets", "Library Sets", "List the library's groups, sets with their licences and counts, smart sets, the styles and categories to filter by, and recent searches.",
         params=(), read_only=True, destructive=False, idempotent=True)
def sets(doc) -> dict:
    return index.sets()


@command("library.get", "Read Library Icon", "Read one library icon: set, licence and credit, tags, description and SVG.",
         params=(ICON,), read_only=True, destructive=False, idempotent=True)
def get(doc, icon: str) -> dict:
    return index.icon(_id(icon))


@command("library.get_svg", "Copy Library Icon As", "Answer a library icon as an SVG document, a React component (jsx), a data URI or its name, at a size in pixels.",
         params=(ICON, Param("format", "string", "svg, jsx, data_uri or name; svg when left out.", False, 10), Param("size", "integer", "Width and height in pixels; 24 when left out.", False)),
         read_only=True, destructive=False, idempotent=True)
def get_svg(doc, icon: str, format: str = "svg", size: int = 24) -> dict:
    if format not in FORMATS:
        raise CommandError("format is svg, jsx, data_uri or name.")
    item = index.icon(_id(icon))
    size = max(8, min(2048, int(size)))
    head, _, rest = item["svg"].partition(">")
    svg = re.sub(r'\s(width|height)="[^"]*"', "", head) + ' width="%d" height="%d">' % (size, size) + rest
    text = {"svg": svg, "jsx": imports.jsx(svg, item["name"]), "data_uri": imports.data_uri(svg), "name": "%s:%s" % (item["set"], item["name"])}[format]
    return {"icon": item["id"], "format": format, "text": text, "licence": item["licence"], "credit": item["credit"]}


@command("library.recent", "Recently Used Icons", "List the icons most recently placed or copied from the library.",
         params=(Param("limit", "integer", "How many, 1 to 500; 60 when left out.", False),), read_only=True, destructive=False, idempotent=True)
def recent(doc, limit: int = 60) -> dict:
    return {"icons": index.recent(limit)}


@command("library.tag", "Tag Library Icon", "Add or remove tags on a library icon, and set its description; tags are words, separated by commas.",
         params=(ICON, Param("add", "string", "Tags to add.", False, 400), Param("remove", "string", "Tags to remove.", False, 400),
                 Param("description", "string", "A description to search by; unchanged when left out.", False, 500)),
         session=True, destructive=False, idempotent=True)
def tag(doc, icon: str, add: str = "", remove: str = "", description: str | None = None) -> dict:
    return index.set_tags(_id(icon), [t for t in add.split(",") if t.strip()], [t for t in remove.split(",") if t.strip()], description)


@command("library.star", "Star Library Icon", "Star or unstar a library icon; starred icons come first in searches.",
         params=(ICON, Param("on", "boolean", "false to unstar; true when left out.", False)), session=True, destructive=False, idempotent=True)
def star(doc, icon: str, on: bool = True) -> dict:
    return index.star(_id(icon), on)


@command("library.smart_set", "Save Smart Set", "Save a smart set: a named search that fills itself, like tag:arrow set:lucide. Saving with an existing id changes it.",
         params=(Param("name", "string", "The smart set's name.", True, 63), Param("query", "string", "Its rules, in the search language.", True, 500),
                 Param("id", "string", "The smart set to change; a new one when left out.", False, 63)),
         session=True, destructive=False, idempotent=True)
def smart_set(doc, name: str, query: str, id: str = "") -> dict:
    return index.save_smart(name, query, id)


@command("library.delete_smart_set", "Delete Smart Set", "Delete a smart set; no icon changes.",
         params=(Param("id", "string", "The smart set.", True, 63),), session=True, destructive=True, idempotent=True)
def delete_smart_set(doc, id: str) -> dict:
    index.delete_smart(id)
    return {"deleted": id}


@command("library.smart_icons", "Smart Set Icons", "List the icons a smart set holds now.",
         params=(Param("id", "string", "The smart set.", True, 63), Param("limit", "integer", "How many, 1 to 500.", False), Param("offset", "integer", "How many to skip.", False)),
         read_only=True, destructive=False, idempotent=True)
def smart_icons(doc, id: str, limit: int = 60, offset: int = 0) -> dict:
    return index.search(index.smart_query(id), limit=limit, offset=offset, remember=False)


@command("library.set_info", "Set Library Set Info", "Change a library set's name, licence, licence link, notes, credit line or sidebar group.",
         params=(Param("set", "string", "The set's id.", True, 80), Param("name", "string", "New name.", False, 63), LICENCE,
                 Param("licence_url", "string", "A link to the licence.", False, 400), Param("notes", "string", "Notes about the set.", False, 500),
                 Param("credit", "string", "Credit to show wherever the icons appear.", False, 200), GROUP),
         session=True, destructive=False, idempotent=True)
def set_info(doc, set: str, name: str | None = None, licence: str | None = None, licence_url: str | None = None, notes: str | None = None, credit: str | None = None, group: str | None = None) -> dict:
    return index.update_set(set, name=name, licence=licence, licence_url=licence_url, notes=notes, credit=credit, group=group)


@command("library.import_folder", "Import Icon Folder", "Add a folder of SVG and PNG icons to the library as a set; subfolder names and Finder tags become tags.",
         params=(Param("path", "string", "The folder.", True, 1000), Param("name", "string", "The set's name; the folder's when left out.", False, 63), LICENCE, GROUP),
         session=True, destructive=False, idempotent=False)
def import_folder(doc, path: str, name: str = "", licence: str = "", group: str = "My icons") -> dict:
    return imports.import_folder(path, name, licence, group or "My icons")


@command("library.import_font", "Import Icon Font", "Split an icon font (OTF, TTF, WOFF or WOFF2) into library icons, one per character, with names and codepoints.",
         params=(Param("path", "string", "The font file.", True, 1000), Param("name", "string", "The set's name; the font's family when left out.", False, 63), LICENCE, GROUP),
         session=True, destructive=False, idempotent=False)
def import_font(doc, path: str, name: str = "", licence: str = "", group: str = "My icons") -> dict:
    return imports.import_font(path, name, licence, group or "My icons")


@command("library.import_sprite", "Import Sprite", "Split an SVG sprite of symbols, or a PNG sprite sheet of equal cells, into library icons.",
         params=(Param("path", "string", "The sprite file.", False, 1000), Param("svg", "string", "Or the SVG sprite's text.", False, 4_000_000),
                 Param("cell", "integer", "For a PNG sheet, one icon's size in pixels.", False), Param("name", "string", "The set's name.", False, 63), LICENCE, GROUP),
         session=True, destructive=False, idempotent=False)
def import_sprite(doc, path: str = "", svg: str = "", cell: int = 0, name: str = "", licence: str = "", group: str = "My icons") -> dict:
    try:
        return imports.import_sprite(path, svg, cell, name, licence, group or "My icons")
    except ParseError as exc:
        raise CommandError("%s is not a well-formed SVG: %s." % (path or "The sprite", exc)) from None


@command("library.add_project", "Add Project to Library", "Add every drawn icon or glyph of the open project to the library as a set, so it can be searched beside the others.",
         params=(LICENCE, GROUP), session=True, destructive=False, idempotent=False)
def add_project(doc, licence: str = "", group: str = "My icons") -> dict:
    return imports.import_project(doc.need(), licence, group or "My icons")


@command("library.remove_set", "Remove Library Set", "Remove an imported or added set and its icons from the library; the bundled sets stay. Files on disk are not touched.",
         params=(Param("set", "string", "The set's id.", True, 80),), session=True, destructive=True, idempotent=True)
def remove_set(doc, set: str) -> dict:
    index.remove_set(set)
    return {"removed": set}


@command("library.duplicates", "Find Duplicate Icons", "Find icons with the same geometry in the given sets, whatever their names.",
         params=(Param("sets", "string", "Set ids separated by commas.", True, 400),), read_only=True, destructive=False, idempotent=True)
def duplicates(doc, sets: str) -> dict:
    groups = imports.duplicates([s.strip() for s in sets.split(",") if s.strip()])
    return {"groups": groups, "count": len(groups)}


@command("library.similar", "Find Similar Icons", "Find icons shaped like the given one, in its category and set.",
         params=(ICON, Param("limit", "integer", "How many, up to 100; 24 when left out.", False)), read_only=True, destructive=False, idempotent=True)
def similar(doc, icon: str, limit: int = 24) -> dict:
    return {"icons": imports.similar(_id(icon), limit)}


@command("library.add_to_set", "Place Library Icon", "Copy a library icon into the open icon set as an editable icon, fitted to the artboard; strokes of one width come in as a live stroke.",
         params=(ICON, Param("name", "string", "The new icon's name; the library icon's when left out.", False, 63)), destructive=False, idempotent=False)
def add_to_set(doc, icon: str, name: str = "") -> dict:
    from app.cmd.commands.icon import import_svg

    item = index.icon(_id(icon))
    if doc.need()["kind"] != "icons":
        raise CommandError("Open an icon set to place library icons in it.")
    out = import_svg(doc, svg=item["svg"], name=name or item["name"], fit=True)
    index.used(item["id"])
    placed = out["added"][0]
    return {"name": placed["name"], "live": placed["live"], "dropped": placed["dropped"], "from": "%s:%s" % (item["set"], item["name"]), "licence": item["licence"], "credit": item["credit"]}


@command("library.export", "Export Library Icons", "Write library icons to a folder as SVG files, one per icon: a whole set, or every icon a search finds (up to 5,000). Files that exist are left alone unless overwrite is true.",
         params=(Param("folder", "string", "The folder to write to; made if missing.", True, 1000), Param("set", "string", "A set's id.", False, 80),
                 Param("query", "string", "Or a search, in the search language.", False, 400), Param("size", "integer", "Width and height written into each SVG; the icon's own when left out.", False),
                 Param("overwrite", "boolean", "true replaces files that exist.", False)),
         session=True, destructive=False, idempotent=True)
def export(doc, folder: str, set: str = "", query: str = "", size: int = 0, overwrite: bool = False) -> dict:
    from pathlib import Path

    if not set and not query.strip():
        raise CommandError("Give a set or a query to export.")
    found = index.search(query, [set] if set else None, limit=500, remember=False)
    total = min(found["total"], 5000)
    items = list(found["icons"])
    while len(items) < total:
        items += index.search(query, [set] if set else None, limit=500, offset=len(items), remember=False)["icons"]
    target = Path(folder).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    written, kept = 0, 0
    for it in items[:total]:
        svg = it["svg"]
        if size:
            head, _, rest = svg.partition(">")
            svg = re.sub(r'\s(width|height)="[^"]*"', "", head) + ' width="%d" height="%d">' % (size, size) + rest
        path = target / ("%s.svg" % re.sub(r"[^A-Za-z0-9_.-]+", "-", "%s-%s" % (it["set"], it["name"]) if not set else it["name"]))
        if path.exists() and not overwrite:
            kept += 1
            continue
        path.write_text(svg + "\n", encoding="utf-8")
        written += 1
    return {"folder": str(target), "written": written, "kept": kept, "total": total}


@command("library.backup", "Back Up Library", "Back up the library's index (sets, tags, stars, smart sets and imported icons); the last ten backups are kept. It also backs itself up once a day.",
         params=(), session=True, destructive=False, idempotent=False)
def backup(doc) -> dict:
    return index.backup("manual")


@command("library.backups", "Library Backups", "List the library's backups, newest first.", params=(), read_only=True, destructive=False, idempotent=True)
def backups(doc) -> dict:
    return {"backups": index.backups()}


@command("library.restore", "Restore Library", "Put a library backup back in place; the current library is backed up first.",
         params=(Param("path", "string", "The backup, as library.backups lists it.", True, 1000),), session=True, destructive=True, idempotent=False)
def restore(doc, path: str) -> dict:
    return index.restore(path)
