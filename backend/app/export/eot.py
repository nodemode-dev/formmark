import io
import struct
from pathlib import Path

from fontTools.ttLib import TTFont

VERSION = 0x00020001
MAGIC = 0x504C
DEFAULT_CHARSET = 1


def _name(font, nid: int) -> bytes:
    rec = font["name"].getName(nid, 3, 1, 0x409) if "name" in font else None
    text = rec.toUnicode() if rec else ((font["name"].getDebugName(nid) or "") if "name" in font else "")
    return text.encode("utf-16-le")


def wrap(data: bytes) -> bytes:
    font = TTFont(io.BytesIO(data), lazy=True)
    os2 = font["OS/2"]
    panose = os2.panose
    panose_bytes = bytes([panose.bFamilyType, panose.bSerifStyle, panose.bWeight, panose.bProportion, panose.bContrast,
                          panose.bStrokeVariation, panose.bArmStyle, panose.bLetterForm, panose.bMidline, panose.bXHeight])
    fixed = struct.pack("<LLLL", 0, len(data), VERSION, 0) + panose_bytes + struct.pack(
        "<BBLHH4L2LL4L", DEFAULT_CHARSET, 1 if os2.fsSelection & 1 else 0, os2.usWeightClass, os2.fsType, MAGIC,
        os2.ulUnicodeRange1, os2.ulUnicodeRange2, os2.ulUnicodeRange3, os2.ulUnicodeRange4,
        getattr(os2, "ulCodePageRange1", 0), getattr(os2, "ulCodePageRange2", 0), font["head"].checkSumAdjustment, 0, 0, 0, 0)
    names = b"".join(struct.pack("<HH", 0, len(s)) + s for s in (_name(font, 1), _name(font, 2), _name(font, 5), _name(font, 4)))
    tail = struct.pack("<HH", 0, 0)
    body = fixed + names + tail + data
    return struct.pack("<L", len(body)) + body[4:]


def export(ttfs: list, progress=None) -> dict:
    files = []
    for ttf in ttfs:
        src = Path(ttf)
        out = src.with_suffix(".eot")
        if progress:
            progress("Wrapping %s" % out.name)
        out.write_bytes(wrap(src.read_bytes()))
        files.append(str(out))
    return {"files": files}
