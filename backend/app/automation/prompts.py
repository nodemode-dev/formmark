PROMPTS = {
    "make_icon_set": {
        "title": "Make an icon set",
        "description": "Draw a themed set of icons on one grid and build it as an icon font with a cheatsheet.",
        "arguments": [
            {"name": "theme", "description": "What the set is about, like weather or file actions", "required": True},
            {"name": "count", "description": "How many icons, 1 to 200 (default 12)", "required": False},
            {"name": "grid", "description": "The grid size in units, like 16, 20, 24 or 32 (default 24)", "required": False},
        ],
        "text": (
            "Make a %(count)s-icon %(theme)s set in FormMark on the %(grid)s grid, then build it as an icon font.\n"
            "1. formmark_status. If no icon project is open, run project.new with kind icons, a name and grid %(grid)s; icon.settings tells you the padding and stroke width.\n"
            "2. Plan the names first: short lowercase words joined by hyphens, one per icon. Check library.search for each so the names match what people expect.\n"
            "3. Draw every icon in one formmark_batch of icon.import_svg steps, each with a name and an SVG document whose viewBox is 0 0 %(grid)s %(grid)s, drawn inside the padding; FormMark fits it to the artboard and makes the glyph. Keep corners, caps and optical weight the same across the set.\n"
            "4. Run icon.check_set and fix what it reports, again as one batch.\n"
            "5. Read formmark://icon/NAME.svg for two or three icons and compare them before building.\n"
            "6. Run build.iconfont. The person is asked before files are written; say what will be written.\n"
            "7. Report the font, CSS and cheatsheet paths that the build returns."
        ),
        "defaults": {"count": "12", "grid": "24"},
    },
    "space_font": {
        "title": "Space a font",
        "description": "Set sidebearings with the spacing assistant, check them in words, then propose kerning for the worst pairs.",
        "arguments": [
            {"name": "master", "description": "Which master to space (default the current one)", "required": False},
            {"name": "words", "description": "Proof words to judge by (default the built-in list)", "required": False},
        ],
        "text": (
            "Space the font in FormMark%(master_text)s.\n"
            "1. formmark_status and font.glyphs with sides true to learn the glyph set and current sidebearings.\n"
            "2. Space the control glyphs first (H, O, n, o, zero, one): assist.space proposes, nothing changes. Compare to the current values, then apply with glyph.set_metrics.\n"
            "3. Propose the rest by group (uppercase, lowercase, figures, punctuation) and apply each group as one formmark_batch of glyph.set_metrics, so one undo step.\n"
            "4. Check pairs in real text with kern.words%(words_text)s.\n"
            "5. Propose kerning with assist.kern for the pairs that look worst; apply with kern.set only those that change by at least 10 units, as one batch.\n"
            "6. Say what changed in numbers: how many glyphs were respaced and how many pairs were added, with the largest changes named."
        ),
        "defaults": {"master": "", "words": ""},
    },
    "build_release": {
        "title": "Build a release",
        "description": "Validate the project, fix what blocks a build, then build fonts or icons with the chosen formats and verify them.",
        "arguments": [
            {"name": "formats", "description": "Formats to build, any of otf, ttf, variable, cff2, woff, woff2 (default otf, ttf, woff2)", "required": False},
            {"name": "hinting", "description": "yes to hint static fonts with otfautohint and ttfautohint (default no)", "required": False},
        ],
        "text": (
            "Build a release of the open FormMark project as %(formats)s, hinting: %(hinting)s.\n"
            "1. build.validate. Fix what it marks as blocking, each fix as its own command so the person can undo it, and list what it only warns about.\n"
            "2. If the project has more than one master, run interp.check and fix incompatible glyphs before a variable build.\n"
            "3. Run build.font with formats as a comma list and hint true if hinting is yes. The person is asked before files are written.\n"
            "4. Run build.verify on every file the build wrote and report any table that did not round trip.\n"
            "5. Say where the files are and what each is for. Do not install the fonts unless the person asks; build.install asks them first."
        ),
        "defaults": {"formats": "otf, ttf, woff2", "hinting": "no"},
    },
}


def listing() -> list:
    return [{"name": k, "title": p["title"], "description": p["description"], "arguments": p["arguments"]} for k, p in PROMPTS.items()]


def get(name: str, arguments: dict) -> dict:
    p = PROMPTS.get(name)
    if p is None:
        raise LookupError("There is no prompt %s. The prompts are %s." % (name, ", ".join(PROMPTS)))
    values = dict(p["defaults"])
    for a in p["arguments"]:
        v = (arguments or {}).get(a["name"])
        if isinstance(v, str) and v.strip():
            values[a["name"]] = v.strip()[:200]
        elif a["required"]:
            raise ValueError("The prompt %s needs %s: %s." % (name, a["name"], a["description"]))
    values["master_text"] = " on the %s master" % values["master"] if values.get("master") else ""
    values["words_text"] = " with the words %s" % values["words"] if values.get("words") else ""
    return {"description": p["description"], "messages": [{"role": "user", "content": {"type": "text", "text": p["text"] % values}}]}
