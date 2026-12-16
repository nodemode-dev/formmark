import re

from app.cmd.commands.glyph import rename_many
from app.cmd.registry import CommandError, Param, command
from app.doc import model

KEEP = (".notdef",)
NAMES = Param("names", "string", "Only these glyphs, separated by spaces or commas; every glyph when left out.", False, 400000)


def _targets(doc, names: str) -> list:
    data = doc.need()
    have = data["masters"][0]["glyphs"]
    picked = [n for n in re.split(r"[\s,]+", names or "") if n]
    missing = [n for n in picked if n not in have]
    if missing:
        raise CommandError("There is no glyph %s." % ", ".join(missing[:8]))
    return list(dict.fromkeys(picked)) if picked else [n for n in data["glyphOrder"] if n in have]


def _answer(mapping: dict, dry_run: bool) -> dict:
    pairs = [[a, b] for a, b in mapping.items()]
    return {"count": len(pairs), "pairs": pairs[:500], "renamed": {} if dry_run else mapping, "dry_run": dry_run}


def _check(mapping: dict) -> None:
    for old, new in mapping.items():
        if old in KEEP:
            raise CommandError("%s keeps its name; fonts need it." % old)
        try:
            model.check_glyph_name(new)
        except model.ModelError:
            raise CommandError("%s would be renamed %r, which is not a glyph name: 1 to 63 letters, digits, periods, hyphens or underscores." % (old, new)) from None


@command("glyph.rename_pattern", "Rename Glyphs by Pattern",
         "Rename many glyphs at once by finding text in their names and replacing it, plainly or as a regular expression (\\1 and \\g<name> bring back groups), with an optional prefix and suffix. Every rename follows the glyph into components, kerning, groups, metrics keys and saved selections, all in one undo step; a rename that would clash with another glyph stops the whole command. dry_run answers the new names without changing anything.",
         params=(Param("find", "string", "The text to find in each name, like .alt; leave empty to only add a prefix or suffix.", False, 200),
                 Param("replace", "string", "What replaces it, like .ss01; empty removes it.", False, 200),
                 Param("regex", "boolean", "true reads find as a regular expression, like ^uni(....)$ with replace u\\1.", False),
                 Param("prefix", "string", "Text added before each new name.", False, 60), Param("suffix", "string", "Text added after each new name, like .sc.", False, 60),
                 NAMES, Param("dry_run", "boolean", "true answers the renames without making them.", False)),
         destructive=False, idempotent=False)
def rename_pattern(doc, find: str = "", replace: str = "", regex: bool = False, prefix: str = "", suffix: str = "", names: str = "", dry_run: bool = False) -> dict:
    if not find and not prefix and not suffix:
        raise CommandError("Give text to find, a prefix or a suffix.")
    try:
        pattern = re.compile(find if regex else re.escape(find)) if find else None
    except re.error as exc:
        raise CommandError("find is not a regular expression: %s." % exc) from None
    mapping = {}
    for n in _targets(doc, names):
        if pattern is not None and not pattern.search(n):
            continue
        try:
            new = pattern.sub(replace, n) if pattern is not None else n
        except (re.error, IndexError) as exc:
            raise CommandError("replace cannot be used: %s." % exc) from None
        new = prefix + new + suffix
        if new != n and n not in KEEP:
            mapping[n] = new
    _check(mapping)
    if not dry_run:
        rename_many(doc, mapping)
    elif mapping:
        have = set(doc.need()["masters"][0]["glyphs"])
        after = [mapping.get(n, n) for n in have]
        if len(set(after)) != len(after):
            clash = sorted({n for n in after if after.count(n) > 1})
            raise CommandError("Renaming would give two glyphs the name %s; nothing was renamed." % ", ".join(clash[:8]))
    return _answer(mapping, dry_run)


@command("glyph.rename_many", "Rename Glyphs",
         "Rename many glyphs in one undo step from a list of old=new pairs. Names may swap (a=b, b=a). Every rename follows the glyph into components, kerning, groups, metrics keys and saved selections.",
         params=(Param("pairs", "string", "old=new pairs separated by commas or new lines, like a.alt=a.ss01, g.alt=g.ss01.", True, 400000),),
         destructive=False, idempotent=False)
def rename_list(doc, pairs: str) -> dict:
    mapping = {}
    for part in re.split(r"[,\n]+", pairs):
        if not part.strip():
            continue
        if part.count("=") != 1:
            raise CommandError("Write each rename as old=new: %s" % part.strip()[:80])
        old, new = (s.strip() for s in part.split("="))
        if old in mapping:
            raise CommandError("%s is renamed twice." % old)
        mapping[old] = new
    if not mapping:
        raise CommandError("Give old=new pairs.")
    _check(mapping)
    return _answer(rename_many(doc, mapping), False)
