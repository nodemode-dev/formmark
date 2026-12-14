import re

from app.cmd.commands.glyph import MASTER, NAME, _have
from app.cmd.registry import CommandError, Param, command
from app.doc import compile, features, model

TAG = Param("tag", "string", "A four-letter feature tag, like liga or ss01.", True, 4)
TEXT_MAX = 400000


def _fea(doc) -> dict:
    return dict(doc.data.get("fea") or model.default_fea())


@command("features.get", "Features",
         "Answer the person's feature code, the settings, and every feature FormMark can generate from the glyph set with its code, whether it is used, turned off, or written by the person instead.",
         params=(MASTER,), read_only=True, destructive=False, idempotent=True)
def features_get(doc, master: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    text = data.get("features") or ""
    gen = features.generate(data, i)
    mine = features.defined_tags(text)
    off = set((data.get("fea") or {}).get("off", []))
    rows = []
    for tag, (classes, body) in gen.items():
        state = "mine" if tag in mine else "off" if tag in off else "on"
        rows.append({"tag": tag, "title": features.TITLES.get(tag, tag), "state": state, "code": ("%s\n%s" % (classes, body)).strip()})
    return {"text": text, "settings": model.clean_fea(data.get("fea")), "generated": rows, "mine": sorted(mine),
            "languages": features.languages(data, i), "names": [n for n in data["glyphOrder"]][:20000],
            "classes": sorted(set(_classes(text)))}


def _classes(text: str) -> list:
    return re.findall(r"(@[A-Za-z0-9_.\-]+)\s*=", features.strip_comments(text))


@command("features.set", "Set Features",
         "Replace the person's feature code (OpenType feature file syntax). Features they write are never generated over. The answer says whether it compiles, with the line of the first error.",
         params=(Param("text", "string", "The feature code.", True, TEXT_MAX), MASTER), destructive=True, idempotent=True)
def features_set(doc, text: str, master: str = "") -> dict:
    doc.need()
    doc.set(("features",), text)
    return compile.check_features(doc.data, model.master_index(doc.data, master or None))


@command("features.check", "Check Features",
         "Compile the features with fontTools without changing anything: the person's code (or the given text) with the generated features. Answers ok, the first error with its line and column in the person's code, the generated features used, and every feature tag in the result.",
         params=(Param("text", "string", "Code to check instead of the saved features.", False, TEXT_MAX), MASTER), read_only=True, destructive=False, idempotent=True)
def features_check(doc, text: str | None = None, master: str = "") -> dict:
    data = doc.need()
    return compile.check_features(data, model.master_index(data, master or None), text)


@command("features.generate", "Generated Feature Code",
         "Answer the code FormMark would generate for one feature, or for every feature when no tag is given, from glyph names, anchors, kerning and groups.",
         params=(Param("tag", "string", "One feature tag; all when left out.", False, 4), MASTER), read_only=True, destructive=False, idempotent=True)
def features_generate(doc, tag: str = "", master: str = "") -> dict:
    data = doc.need()
    gen = features.generate(data, model.master_index(data, master or None))
    if tag:
        if tag not in gen:
            raise CommandError("FormMark generates no %s for this glyph set." % tag)
        return {"tag": tag, "code": features.lock_text(data, tag, model.master_index(data, master or None))}
    return {"features": {t: ("%s\n%s" % c).strip() for t, c in gen.items()}}


@command("features.lock", "Lock Generated Feature",
         "Copy a generated feature's current code into the person's features, so it stays as it is and can be edited by hand; it is no longer generated.",
         params=(TAG, MASTER), destructive=False, idempotent=False)
def features_lock(doc, tag: str, master: str = "") -> dict:
    data = doc.need()
    if tag in features.defined_tags(data.get("features") or ""):
        raise CommandError("%s is already in the feature code." % tag)
    code = features.lock_text(data, tag, model.master_index(data, master or None))
    if not code:
        raise CommandError("FormMark generates no %s for this glyph set." % tag)
    text = data.get("features") or ""
    doc.set(("features",), text + ("\n" if text and not text.endswith("\n") else "") + code)
    return {"tag": tag, "lines": len(code.splitlines())}


@command("features.set_generate", "Generate Feature",
         "Turn a generated feature on or off. A feature written in the person's code is never generated whatever this says.",
         params=(TAG, Param("on", "boolean", "false stops generating it.", True)), destructive=False, idempotent=True)
def features_set_generate(doc, tag: str, on: bool) -> dict:
    if not model.FEATURE_TAG.match(tag or ""):
        raise CommandError("A feature tag is four lowercase letters or digits.")
    fea = _fea(doc)
    off = set(fea.get("off", []))
    (off.discard if on else off.add)(tag)
    fea["off"] = sorted(off)
    doc.set(("fea",), model.clean_fea(fea))
    return {"off": fea["off"]}


@command("features.set_name", "Name Stylistic Set",
         "Give a stylistic set (ss01 to ss20) the name apps show in their menus; empty clears it.",
         params=(TAG, Param("name", "string", "The name, like Single-storey a.", False, 120)), destructive=False, idempotent=True)
def features_set_name(doc, tag: str, name: str = "") -> dict:
    if not (tag.startswith("ss") and tag[2:].isdigit() and 1 <= int(tag[2:]) <= 20):
        raise CommandError("Only stylistic sets ss01 to ss20 take names.")
    fea = _fea(doc)
    names = dict(fea.get("names", {}))
    if name.strip():
        names[tag] = name.strip()
    else:
        names.pop(tag, None)
    fea["names"] = names
    doc.set(("fea",), model.clean_fea(fea))
    return {"names": model.clean_fea(fea)["names"]}


@command("features.set_languages", "Feature Languages",
         "Set the language systems beyond each script's default, as script and language tags like latn TRK, arab URD. Scripts come from the glyph set.",
         params=(Param("languages", "string", "Pairs separated by commas, like latn TRK, latn ROM; empty for none.", False, 2000),), destructive=False, idempotent=True)
def features_set_languages(doc, languages: str = "") -> dict:
    items = [x.strip() for x in (languages or "").split(",") if x.strip()]
    bad = [x for x in items if not model.LANGUAGE.match(x)]
    if bad:
        raise CommandError("Write each as a four-letter script and a three-letter language, like latn TRK: %s" % ", ".join(bad))
    fea = _fea(doc)
    fea["languages"] = items
    doc.set(("fea",), model.clean_fea(fea))
    return {"languagesystems": features.languages(doc.data)}


@command("icon.set_ligature", "Icon Ligature",
         "Set the word that types an icon when the icon font is used with ligatures on; the icon's name when left empty. Letters, digits, hyphens and underscores.",
         params=(NAME, Param("text", "string", "The word, like home or arrow-left.", False, 60)), destructive=False, idempotent=True)
def icon_set_ligature(doc, name: str, text: str = "") -> dict:
    data = doc.need()
    if data.get("kind") != "icons":
        raise CommandError("Ligature words are for icon sets.")
    _have(doc, name)
    clean = "".join(ch for ch in (text or "").lower() if ch in features.ICON_CHARS)
    if text and clean != text.lower():
        raise CommandError("A ligature word uses only letters a to z, digits, hyphens and underscores.")
    for i, m in enumerate(data["masters"]):
        g = dict(m["glyphs"][name])
        icon = dict(g.get("icon") or {})
        if clean:
            icon["ligature"] = clean
        else:
            icon.pop("ligature", None)
        g["icon"] = icon
        doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "ligature": features.icon_ligature_text(name, data["masters"][0]["glyphs"][name])}
