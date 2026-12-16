import re
import unicodedata

from fontTools import agl

from app.doc import charsets

LATIN = "abcdefghijklmnopqrstuvwxyz"
LANGUAGES = {
    "en": ("English", LATIN),
    "fr": ("French", LATIN + "àâæçéèêëîïôœùûüÿ"),
    "de": ("German", LATIN + "äöüß"),
    "es": ("Spanish", LATIN + "áéíñóúü¡¿"),
    "pt": ("Portuguese", LATIN + "áâãàçéêíóôõú"),
    "it": ("Italian", LATIN + "àèéìíîòóùú"),
    "nl": ("Dutch", LATIN + "áéíóúëïöü"),
    "ca": ("Catalan", LATIN + "àçèéíïòóúü·"),
    "da": ("Danish", LATIN + "æøå"),
    "nb": ("Norwegian", LATIN + "æøå"),
    "sv": ("Swedish", LATIN + "åäö"),
    "fi": ("Finnish", LATIN + "äöåšž"),
    "is": ("Icelandic", LATIN + "áðéíóúýþæö"),
    "pl": ("Polish", LATIN + "ąćęłńóśźż"),
    "cs": ("Czech", LATIN + "áčďéěíňóřšťúůýž"),
    "sk": ("Slovak", LATIN + "áäčďéíĺľňóôŕšťúýž"),
    "hu": ("Hungarian", LATIN + "áéíóöőúüű"),
    "ro": ("Romanian", LATIN + "ăâîșț"),
    "hr": ("Croatian", LATIN + "čćđšž"),
    "sl": ("Slovenian", LATIN + "čšž"),
    "tr": ("Turkish", LATIN + "çğıİöşü"),
    "lt": ("Lithuanian", LATIN + "ąčęėįšųūž"),
    "lv": ("Latvian", LATIN + "āčēģīķļņšūž"),
    "et": ("Estonian", LATIN + "äöõüšž"),
    "sq": ("Albanian", LATIN + "çë"),
    "cy": ("Welsh", LATIN + "âêîôûŵŷäëïöüÿáéíóúẃýàèìòùẁỳ"),
    "vi": ("Vietnamese", LATIN + "àáâãèéêìíòóôõùúýăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ"),
    "el": ("Greek", "αβγδεζηθικλμνξοπρσςτυφχψωάέήίόύώϊϋΐΰ"),
    "ru": ("Russian", "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"),
    "uk": ("Ukrainian", "абвгґдеєжзиіїйклмнопрстуфхцчшщьюяʼ"),
    "be": ("Belarusian", "абвгдеёжзійклмнопрстуўфхцчшыьэюя"),
    "bg": ("Bulgarian", "абвгдежзийклмнопрстуфхцчшщъьюя"),
    "sr": ("Serbian (Cyrillic)", "абвгдђежзијклљмнњопрстћуфхцчџш"),
    "mk": ("Macedonian", "абвгдѓежзѕијклљмнњопрстќуфхцчџш"),
    "he": ("Hebrew", "אבגדהוזחטיכךלמםנןסעפףצץקרשת"),
    "ar": ("Arabic", "ءآأؤإئابةتثجحخدذرزسشصضطظعغفقكلمنهوىي"),
}
CODE = re.compile(r"^(?:U\+|0x)([0-9A-Fa-f]{2,6})$")
ITEMS_MAX = 20000


def _letters(text: str) -> list[int]:
    out: list[int] = []
    for ch in text:
        for c in (ch, ch.upper()):
            if len(c) == 1 and ord(c) not in out:
                out.append(ord(c))
    return out


def listing() -> list:
    blocks = [{"id": "block:" + x["id"], "name": x["name"], "kind": "block", "count": x["count"]} for x in charsets.listing()]
    langs = [{"id": "lang:" + k, "name": name, "kind": "language", "count": len(_letters(text))} for k, (name, text) in LANGUAGES.items()]
    return blocks + langs


def codes_of(set_id: str) -> list[int] | None:
    kind, _, key = set_id.partition(":")
    if kind == "block" and key in charsets.CHARSETS:
        return charsets.codepoints(key)
    if kind == "lang" and key in LANGUAGES:
        return _letters(LANGUAGES[key][1])
    return None


def _code_for_name(name: str) -> int | None:
    m = re.match(r"^uni([0-9A-F]{4})$|^u([0-9A-F]{5,6})$", name)
    if m:
        return int(m.group(1) or m.group(2), 16)
    found = agl.AGL2UV.get(name)
    return found if isinstance(found, int) else None


def parse(text: str, mode: str = "auto") -> list[dict]:
    items: list[dict] = []
    seen = set()

    def add(item: dict) -> None:
        k = item["unicode"] or item["name"]
        if k not in seen and len(items) < ITEMS_MAX:
            seen.add(k)
            items.append(item)

    if mode == "text":
        for ch in text:
            if not ch.isspace():
                add(by_code(ord(ch)))
        return items
    for word in re.split(r"[\s,;]+", text or ""):
        if not word:
            continue
        m = CODE.match(word)
        if m:
            add(by_code(int(m.group(1), 16)))
        elif len(word) == 1:
            add(by_code(ord(word)))
        else:
            code = _code_for_name(word)
            add({"name": word, "unicode": "%04X" % code if code is not None else "", "character": _shown(code)})
    return items


def _shown(code: int | None) -> str:
    if code is None or not 0 <= code <= 0x10FFFF:
        return ""
    return chr(code) if unicodedata.category(chr(code))[0] in "LNPS" else ""


def by_code(code: int) -> dict:
    return {"name": charsets.nice_name(code), "unicode": "%04X" % code, "character": _shown(code)}


def check(project: dict, items: list[dict], master_index: int = 0, extra_limit: int = 5000) -> dict:
    glyphs = project["masters"][master_index]["glyphs"]
    order = [n for n in project["glyphOrder"] if n in glyphs]
    owner = {}
    for n in order:
        for u in glyphs[n].get("unicodes", []):
            owner.setdefault(u, n)
    used, present, missing = set(), [], []
    for it in items:
        code = int(it["unicode"], 16) if it["unicode"] else None
        hit = owner.get(code) if code is not None else None
        if hit is None and it["name"] in glyphs:
            hit = it["name"]
        if hit is None:
            missing.append(it)
        else:
            used.add(hit)
            present.append({**it, "glyph": hit})
    extra = [{"glyph": n, "unicode": " ".join("%04X" % u for u in glyphs[n].get("unicodes", []))} for n in order if n not in used and n != ".notdef"]
    return {"total": len(items), "present": len(present), "missing": missing, "extra": extra[:extra_limit], "extraCount": len(extra),
            "presentGlyphs": [p["glyph"] for p in present][:extra_limit]}
