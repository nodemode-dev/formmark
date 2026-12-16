from app.build import hinting
from app.cmd.registry import Param, command


def project_hinting(data: dict) -> dict:
    h = data.get("hinting") if isinstance(data.get("hinting"), dict) else {}
    return {"otf": h.get("otf") is True, "ttf": h.get("ttf") is True}


@command("font.set_hinting", "Autohint Setting",
         "Choose whether this font is hinted automatically whenever it is built: otfautohint for OTF (CFF) and ttfautohint for TTF. FormMark hints at build time, never in the drawing, so Build Font, EOT export and batch export profiles that follow the project use this choice; it is saved with the project.",
         params=(Param("otf", "boolean", "true hints OTF builds; kept as it is when left out.", False), Param("ttf", "boolean", "true hints TTF builds; kept as it is when left out.", False)),
         destructive=False, idempotent=True)
def set_hinting(doc, otf: bool | None = None, ttf: bool | None = None) -> dict:
    data = doc.need()
    now = project_hinting(data)
    if otf is not None:
        now["otf"] = otf
    if ttf is not None:
        now["ttf"] = ttf
    doc.set(("hinting",), now)
    return {**now, "tools": {k: v["available"] for k, v in hinting.status().items() if isinstance(v, dict)}}


@command("font.hinting", "Read Autohint Setting", "Answer whether this font's OTF and TTF builds are hinted automatically, as font.set_hinting chose.",
         read_only=True, destructive=False, idempotent=True)
def get_hinting(doc) -> dict:
    return project_hinting(doc.need())
