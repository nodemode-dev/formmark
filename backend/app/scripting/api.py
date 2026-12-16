"""FormMark's scripting API: the open project as Font, Glyph, Contour, Point, Component, Anchor and Guideline objects.

Every change a script makes lands in the project as one undo step when the script ends without an error.
The reference is .docs/wiki/Scripting.md and skills/formmark-driving/sub-skills/scripting/SUB-SKILL.md.
"""
import math
import re

from fontTools.pens.areaPen import AreaPen
from fontTools.pens.pointPen import PointToSegmentPen, SegmentToPointPen

from app.cmd import registry
from app.cmd.registry import CommandError
from app.doc import model, outline
from app.doc.model import ModelError

__all__ = ["AllFonts", "CurrentFont", "CurrentGlyph", "FormMarkError", "SetCurrentGlyph", "args", "argv", "progress", "run"]

_state = {"run": None}
args: dict = {}
argv: list = []
POINT_TYPES = {"line", "curve", "qcurve", "move", "offcurve"}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class FormMarkError(Exception):
    """A change FormMark refused; nothing from the script is applied."""


FormMarkError.__module__ = "formmark"


def _run():
    r = _state["run"]
    if r is None:
        raise FormMarkError("The formmark module works inside a script that FormMark runs: the Scripting panel, script.run or ./formmark script.")
    if r.cancel.is_set():
        r.raise_cancel()
    return r


def _doc():
    sb = _run().sandbox
    if sb is None:
        raise FormMarkError("No project is open. Open or make one first.")
    return sb


def _num(v, what: str = "a value"):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
        raise FormMarkError("%s is a number, not %r." % (what.capitalize(), v))
    return outline._num(v)


def _pair(v, what: str = "a position") -> tuple:
    try:
        x, y = v
    except (TypeError, ValueError):
        raise FormMarkError("%s is a pair of numbers like (100, 200)." % what.capitalize()) from None
    return _num(x, "x"), _num(y, "y")


def run(command: str, **params):
    """Run any command of FormMark's catalogue on the script's project and return its answer."""
    sb = _doc()
    entry = registry.resolve(command)
    if entry is None:
        raise FormMarkError("There is no command %s; formmark.commands() lists them." % command)
    if entry.session or entry.window_only or entry.unlocked:
        raise FormMarkError("%s (%s) cannot run inside a script." % (entry.title, entry.name))
    try:
        return entry.run(sb, **entry.clean(params))
    except (CommandError, ModelError) as exc:
        raise FormMarkError(str(exc)) from None


def commands() -> list:
    """The names of the commands formmark.run can run."""
    return [c.name for c in registry.commands() if not (c.session or c.window_only or c.unlocked)]


def progress(done, total=None, text: str = "") -> None:
    """Show how far the script is: progress(3, 10, "Kerning"), or progress(0.3)."""
    r = _run()
    r.progress(float(done), None if total is None else float(total), str(text or "")[:200])


def CurrentFont():
    """The open project as a Font, or None when no project is open."""
    r = _run()
    if r.sandbox is None:
        return None
    if r.font is None:
        r.font = Font(r.sandbox)
    return r.font


def AllFonts() -> list:
    f = CurrentFont()
    return [f] if f is not None else []


def CurrentGlyph():
    """The glyph open in the window's editor, in the master shown there, or None."""
    f = CurrentFont()
    name = _run().window.get("glyph")
    if f is None or not name or name not in f:
        return None
    return f[name]


def SetCurrentGlyph(name: str) -> None:
    """Open this glyph in the window's editor when the script ends."""
    f = CurrentFont()
    if f is None or name not in f:
        raise FormMarkError("There is no glyph %s." % name)
    _run().open = name


class Font:
    """The open project. font["A"] is a glyph in the default master: the one shown in the window, else the first."""

    def __init__(self, sb) -> None:
        self._sb = sb

    def __repr__(self) -> str:
        return "<Font %s, %d glyphs, %d masters>" % (self.name, len(self), len(self._data()["masters"]))

    def _data(self) -> dict:
        _run()
        return self._sb.data

    def _master_index(self) -> int:
        data = self._data()
        wanted = _run().window.get("master")
        for i, m in enumerate(data["masters"]):
            if m["name"] == wanted:
                return i
        return 0

    @property
    def name(self) -> str:
        return self._data()["name"]

    @name.setter
    def name(self, value: str) -> None:
        try:
            text = model.check_name(value)
        except ModelError as exc:
            raise FormMarkError(str(exc)) from None
        self._sb.set(("name",), text)

    @property
    def kind(self) -> str:
        return self._data()["kind"]

    @property
    def path(self):
        return self._sb.path

    @property
    def info(self):
        return self.defaultMaster.info

    @property
    def masters(self) -> list:
        return [Master(self, i) for i in range(len(self._data()["masters"]))]

    @property
    def defaultMaster(self):
        return Master(self, self._master_index())

    def master(self, which):
        try:
            return Master(self, model.master_index(self._data(), which))
        except ModelError as exc:
            raise FormMarkError(str(exc)) from None

    @property
    def axes(self) -> list:
        return [Axis(self, i) for i in range(len(self._data()["axes"]))]

    def addAxis(self, tag: str, minimum, default, maximum, name: str = ""):
        run("axis.add", tag=tag, name=name or tag, minimum=float(minimum), default=float(default), maximum=float(maximum))
        return self.axes[-1]

    def removeAxis(self, name: str) -> None:
        run("axis.remove", name=name)

    @property
    def instances(self) -> list:
        return [Instance(self, i) for i in range(len(self._data().get("instances") or []))]

    def addInstance(self, name: str, location: dict, static: bool = True, variable: bool = True):
        loc = ", ".join("%s=%s" % (k, v) for k, v in dict(location).items())
        run("instance.add", name=name, location=loc, static=static, variable=variable)
        return self.instances[-1]

    @property
    def glyphOrder(self) -> list:
        return list(self._data()["glyphOrder"])

    @glyphOrder.setter
    def glyphOrder(self, names) -> None:
        names = list(names)
        if sorted(names) != sorted(self._data()["glyphOrder"]):
            raise FormMarkError("The glyph order lists every glyph once; add or delete glyphs with newGlyph and removeGlyph.")
        self._sb.set(("glyphOrder",), names)

    def keys(self) -> list:
        return list(self._data()["glyphOrder"])

    def __len__(self) -> int:
        return len(self._data()["glyphOrder"])

    def __contains__(self, name) -> bool:
        return isinstance(name, str) and name in self._data()["masters"][0]["glyphs"]

    def __iter__(self):
        for name in self.keys():
            yield self[name]

    def __getitem__(self, name: str):
        if name not in self:
            raise KeyError(name)
        return Glyph(self, name, self._master_index())

    def __delitem__(self, name: str) -> None:
        self.removeGlyph(name)

    def glyph(self, name: str, master=None):
        if name not in self:
            raise FormMarkError("There is no glyph %s." % name)
        return Glyph(self, name, self._master_index() if master is None else self.master(master)._i)

    def newGlyph(self, name: str, unicodes=None, width=None, clear: bool = True):
        if name in self:
            if clear:
                for layer in self[name].layers:
                    layer.clear()
            return self[name]
        params = {"name": name}
        if unicodes:
            params["unicodes"] = " ".join("%04X" % int(u) for u in (unicodes if isinstance(unicodes, (list, tuple)) else [unicodes]))
        if width is not None:
            params["width"] = int(round(_num(width, "width")))
        made = run("glyph.add", **params)
        return self[made["name"]]

    def removeGlyph(self, name: str) -> None:
        run("glyph.delete", name=name)

    @property
    def kerning(self):
        return self.defaultMaster.kerning

    @property
    def groups(self):
        return Groups(self)

    @property
    def features(self):
        return Features(self)

    @property
    def selectedGlyphNames(self) -> list:
        r = _run()
        if r.select is not None:
            return [n for n in r.select if n in self]
        return [n for n in r.window.get("selection") or [] if n in self]

    @selectedGlyphNames.setter
    def selectedGlyphNames(self, names) -> None:
        names = [str(n) for n in names]
        missing = [n for n in names if n not in self]
        if missing:
            raise FormMarkError("There is no glyph %s." % ", ".join(missing[:8]))
        _run().select = names

    @property
    def selectedGlyphs(self) -> list:
        return [self[n] for n in self.selectedGlyphNames]

    @selectedGlyphs.setter
    def selectedGlyphs(self, glyphs) -> None:
        self.selectedGlyphNames = [g.name if isinstance(g, Glyph) else str(g) for g in glyphs]

    def build(self, formats="otf,ttf,woff2", folder: str = "", **more) -> dict:
        """Build the font (build.font), or an icon set's icon font (build.iconfont), from the project as the script has changed it."""
        if self.kind == "icons":
            return run("build.iconfont", folder=folder, **more)
        if isinstance(formats, (list, tuple)):
            formats = ",".join(formats)
        return run("build.font", formats=formats, folder=folder, **more)


class Master:
    """One master: its name, location, font info, kerning, and its layer of every glyph."""

    def __init__(self, font: Font, i: int) -> None:
        self.font = font
        self._i = i

    def __repr__(self) -> str:
        return "<Master %s>" % self.name

    def __eq__(self, other) -> bool:
        return isinstance(other, Master) and other._i == self._i

    def __hash__(self) -> int:
        return hash(("master", self._i))

    def _m(self) -> dict:
        masters = self.font._data()["masters"]
        if self._i >= len(masters):
            raise FormMarkError("That master was removed.")
        return masters[self._i]

    @property
    def index(self) -> int:
        return self._i

    @property
    def name(self) -> str:
        return self._m()["name"]

    @name.setter
    def name(self, value: str) -> None:
        run("master.set", name=self.name, new_name=str(value))

    @property
    def location(self) -> dict:
        return dict(self._m()["location"])

    @property
    def info(self):
        return Info(self.font, self._i)

    @property
    def kerning(self):
        return Kerning(self.font, self._i)

    def __getitem__(self, name: str):
        if name not in self.font:
            raise KeyError(name)
        return Glyph(self.font, name, self._i)

    def __contains__(self, name) -> bool:
        return name in self.font

    def keys(self) -> list:
        return self.font.keys()

    def __iter__(self):
        for name in self.font.keys():
            yield Glyph(self.font, name, self._i)


class Info:
    """Font info as UFO field names: font.info.familyName, font.info.ascender. Names, licence, version and units per em are shared by every master."""

    def __init__(self, font: Font, i: int) -> None:
        object.__setattr__(self, "_font", font)
        object.__setattr__(self, "_i", i)

    def __repr__(self) -> str:
        return "<Info %s>" % self._font._data()["masters"][self._i]["name"]

    def __getattr__(self, field: str):
        if field.startswith("_"):
            raise AttributeError(field)
        if field not in model.INFO_FIELDS:
            raise AttributeError("%s is not a font info field FormMark keeps; the fields are %s." % (field, ", ".join(model.INFO_FIELDS)))
        value = self._font._data()["masters"][self._i]["info"].get(field)
        return list(value) if isinstance(value, list) else value

    def __setattr__(self, field: str, value) -> None:
        kind = model.INFO_FIELDS.get(field)
        if kind is None:
            raise FormMarkError("%s is not a font info field FormMark keeps; the fields are %s." % (field, ", ".join(model.INFO_FIELDS)))
        if value is not None:
            if kind is str:
                value = str(value)
            elif kind is list:
                value = [int(round(_num(v, field))) for v in value][:12]
            elif kind is float:
                value = float(_num(value, field))
            else:
                value = int(round(_num(value, field)))
        if field == "unitsPerEm" and not (value and 16 <= value <= 16384):
            raise FormMarkError("Units per em is between 16 and 16384.")
        if field == "familyName" and not value:
            raise FormMarkError("A font needs a family name.")
        data = self._font._data()
        targets = range(len(data["masters"])) if field in model.SHARED_INFO else [self._i]
        for i in targets:
            info = self._font._sb.touch(("masters", i, "info"))
            if value is None or value == "":
                info.pop(field, None)
            else:
                info[field] = value

    def keys(self) -> list:
        return [k for k in model.INFO_FIELDS if k in self._font._data()["masters"][self._i]["info"]]


class Axis:
    """One axis: name, tag, minimum, default, maximum and its map."""

    def __init__(self, font: Font, i: int) -> None:
        self.font = font
        self._i = i

    def __repr__(self) -> str:
        return "<Axis %s %s..%s..%s>" % (self.tag, self.minimum, self.default, self.maximum)

    def _a(self) -> dict:
        return self.font._data()["axes"][self._i]

    def _set(self, key: str, value) -> None:
        axes = self.font._sb.touch(("axes",))
        a = dict(axes[self._i])
        a[key] = value
        try:
            axes[self._i] = model.clean_axis(a)
        except (ModelError, ValueError, TypeError, KeyError) as exc:
            raise FormMarkError("That axis value is refused: %s" % exc) from None

    name = property(lambda self: self._a()["name"])
    tag = property(lambda self: self._a()["tag"])
    minimum = property(lambda self: self._a()["minimum"], lambda self, v: self._set("minimum", _num(v, "minimum")))
    default = property(lambda self: self._a()["default"], lambda self, v: self._set("default", _num(v, "default")))
    maximum = property(lambda self: self._a()["maximum"], lambda self, v: self._set("maximum", _num(v, "maximum")))
    hidden = property(lambda self: bool(self._a().get("hidden")), lambda self, v: self._set("hidden", bool(v)))

    @property
    def map(self) -> list:
        return [tuple(p) for p in self._a().get("map") or []]

    @map.setter
    def map(self, pairs) -> None:
        self._set("map", [[_num(u, "a map value"), _num(d, "a map value")] for u, d in pairs])


class Instance:
    """One named instance: name, location, and whether it is built as a static font and in the variable font."""

    def __init__(self, font: Font, i: int) -> None:
        self.font = font
        self._i = i

    def __repr__(self) -> str:
        return "<Instance %s %s>" % (self.name, self.location)

    def _x(self) -> dict:
        return self.font._data()["instances"][self._i]

    def _set(self, key: str, value) -> None:
        rows = self.font._sb.touch(("instances",))
        x = dict(rows[self._i])
        x[key] = value
        clean = model.clean_instance(x, {a["name"] for a in self.font._data()["axes"]})
        if clean is None:
            raise FormMarkError("An instance needs a name.")
        rows[self._i] = clean

    name = property(lambda self: self._x()["name"], lambda self, v: self._set("name", str(v)))
    location = property(lambda self: dict(self._x()["location"]), lambda self, v: self._set("location", dict(v)))
    static = property(lambda self: self._x()["static"], lambda self, v: self._set("static", bool(v)))
    variable = property(lambda self: self._x()["variable"], lambda self, v: self._set("variable", bool(v)))

    def remove(self) -> None:
        rows = self.font._sb.touch(("instances",))
        rows.pop(self._i)


def _pair_key(pair) -> tuple:
    try:
        left, right = pair
    except (TypeError, ValueError):
        raise FormMarkError("A kerning pair is (left, right), like (\"T\", \"o\") or (\"public.kern1.T\", \"o\").") from None
    return str(left), str(right)


class Kerning:
    """One master's kerning: font.kerning[("T", "o")] = -40. A side is a glyph name or a kerning group (public.kern1.*, public.kern2.*)."""

    def __init__(self, font: Font, i: int) -> None:
        self.font = font
        self._i = i

    def __repr__(self) -> str:
        return "<Kerning %d pairs>" % len(self)

    def _table(self) -> dict:
        return self.font._data()["masters"][self._i].get("kerning", {})

    def _side(self, name: str, first: bool) -> None:
        if name in self.font:
            return
        groups = self.font._data().get("groups", {})
        if name in groups and name.startswith("public.kern1." if first else "public.kern2."):
            return
        raise FormMarkError("%s is neither a glyph nor a %s kerning group." % (name, "left (public.kern1.)" if first else "right (public.kern2.)"))

    def __getitem__(self, pair):
        left, right = _pair_key(pair)
        row = self._table().get(left, {})
        if right not in row:
            raise KeyError(pair)
        return row[right]

    def get(self, pair, default=None):
        try:
            return self[pair]
        except KeyError:
            return default

    def __setitem__(self, pair, value) -> None:
        left, right = _pair_key(pair)
        self._side(left, True)
        self._side(right, False)
        v = outline._num(round(float(_num(value, "a kerning value")), 3))
        table = self.font._sb.touch(("masters", self._i, "kerning"))
        table.setdefault(left, {})[right] = v

    def __delitem__(self, pair) -> None:
        left, right = _pair_key(pair)
        if right not in self._table().get(left, {}):
            raise KeyError(pair)
        table = self.font._sb.touch(("masters", self._i, "kerning"))
        del table[left][right]
        if not table[left]:
            del table[left]

    def __contains__(self, pair) -> bool:
        return self.get(pair) is not None

    def __len__(self) -> int:
        return sum(len(r) for r in self._table().values())

    def __iter__(self):
        return iter(self.keys())

    def keys(self) -> list:
        return [(l, r) for l, row in self._table().items() for r in row]

    def items(self) -> list:
        return [((l, r), v) for l, row in self._table().items() for r, v in row.items()]

    def values(self) -> list:
        return [v for _, v in self.items()]

    def update(self, pairs) -> None:
        for pair, value in (pairs.items() if isinstance(pairs, dict) else pairs):
            self[pair] = value

    def clear(self) -> None:
        if self._table():
            self.font._sb.set(("masters", self._i, "kerning"), {})

    def asDict(self) -> dict:
        return dict(self.items())


class Groups:
    """The project's glyph groups: font.groups["public.kern1.O"] = ["O", "Q"]. A glyph is in at most one left and one right kerning group."""

    def __init__(self, font: Font) -> None:
        self.font = font

    def __repr__(self) -> str:
        return "<Groups %d>" % len(self)

    def _all(self) -> dict:
        return self.font._data().get("groups", {})

    def __getitem__(self, name: str) -> tuple:
        return tuple(self._all()[name])

    def get(self, name: str, default=None):
        return tuple(self._all()[name]) if name in self._all() else default

    def __setitem__(self, name: str, members) -> None:
        name = str(name)
        if not name or len(name) > 200:
            raise FormMarkError("A group name is 1 to 200 characters.")
        members = list(dict.fromkeys(str(m) for m in members))
        missing = [m for m in members if m not in self.font]
        if missing:
            raise FormMarkError("There is no glyph %s." % ", ".join(missing[:8]))
        for prefix in ("public.kern1.", "public.kern2."):
            if name.startswith(prefix):
                clash = sorted({m for g, ms in self._all().items() if g != name and g.startswith(prefix) for m in ms} & set(members))
                if clash:
                    raise FormMarkError("%s already belong to another %s group; a glyph is in one group per side." % (", ".join(clash[:8]), prefix[:-1]))
        if "groups" not in self.font._data():
            self.font._sb.set(("groups",), {})
        self.font._sb.touch(("groups",))[name] = members

    def __delitem__(self, name: str) -> None:
        if name not in self._all():
            raise KeyError(name)
        del self.font._sb.touch(("groups",))[name]

    def __contains__(self, name) -> bool:
        return name in self._all()

    def __len__(self) -> int:
        return len(self._all())

    def __iter__(self):
        return iter(list(self._all()))

    def keys(self) -> list:
        return list(self._all())

    def items(self) -> list:
        return [(k, tuple(v)) for k, v in self._all().items()]

    def findGlyph(self, name: str) -> list:
        return [g for g, ms in self._all().items() if name in ms]


class Features:
    """The person's OpenType feature code: font.features.text."""

    def __init__(self, font: Font) -> None:
        self.font = font

    @property
    def text(self) -> str:
        return self.font._data().get("features") or ""

    @text.setter
    def text(self, value: str) -> None:
        self.font._sb.set(("features",), str(value or ""))

    def check(self) -> dict:
        return run("features.check")


class _GlyphPointPen:
    def __init__(self, glyph) -> None:
        self.glyph = glyph
        self.points = None

    def beginPath(self, identifier=None, **kw) -> None:
        self.points = []

    def addPoint(self, pt, segmentType=None, smooth=False, name=None, identifier=None, **kw) -> None:
        self.points.append({"x": pt[0], "y": pt[1], "type": segmentType, "smooth": smooth})

    def endPath(self) -> None:
        if self.points:
            self.glyph.appendContour(self.points)
        self.points = None

    def addComponent(self, baseGlyphName, transformation, identifier=None, **kw) -> None:
        self.glyph.appendComponent(baseGlyphName, transformation=transformation)


class Glyph:
    """A glyph in one master (a layer). glyph.layers lists it in every master; names, Unicode values and metrics keys are shared."""

    def __init__(self, font: Font, name: str, i: int) -> None:
        self.font = font
        self._name = name
        self._i = i

    def __repr__(self) -> str:
        return "<Glyph %s in %s>" % (self._name, self.font._data()["masters"][self._i]["name"])

    def __eq__(self, other) -> bool:
        return isinstance(other, Glyph) and other._name == self._name and other._i == self._i

    def __hash__(self) -> int:
        return hash((self._name, self._i))

    def _path(self) -> tuple:
        return ("masters", self._i, "glyphs", self._name)

    def _g(self) -> dict:
        g = self.font._data()["masters"][self._i]["glyphs"].get(self._name)
        if g is None:
            raise FormMarkError("There is no glyph %s any more; it was renamed or deleted." % self._name)
        return g

    def _w(self) -> dict:
        self._g()
        return self.font._sb.touch(self._path())

    def _glyphs(self) -> dict:
        return self.font._data()["masters"][self._i]["glyphs"]

    def _master_name(self) -> str:
        return self.font._data()["masters"][self._i]["name"]

    @property
    def master(self) -> Master:
        return Master(self.font, self._i)

    @property
    def layers(self) -> list:
        return [Glyph(self.font, self._name, i) for i in range(len(self.font._data()["masters"]))]

    def getLayer(self, master):
        return Glyph(self.font, self._name, self.font.master(master)._i)

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        if value == self._name:
            return
        made = run("glyph.rename", name=self._name, new_name=str(value))
        self._name = made["name"]

    @property
    def unicodes(self) -> list:
        return list(self._g().get("unicodes", []))

    @unicodes.setter
    def unicodes(self, values) -> None:
        codes = [int(v, 16) if isinstance(v, str) else int(v) for v in (values or [])]
        run("glyph.set_unicodes", name=self._name, unicodes=" ".join("%04X" % c for c in codes))

    @property
    def unicode(self):
        u = self.unicodes
        return u[0] if u else None

    @unicode.setter
    def unicode(self, value) -> None:
        self.unicodes = [] if value is None else [value] + [u for u in self.unicodes[1:] if u != value]

    @property
    def width(self):
        return self._g().get("width", 0)

    @width.setter
    def width(self, value) -> None:
        w = _num(value, "width")
        if w < 0:
            raise FormMarkError("A width is 0 or more.")
        self._w()["width"] = outline._num(round(float(w), 3))

    @property
    def bounds(self):
        try:
            box = outline.bounds(self._g(), self._glyphs())
        except ModelError as exc:
            raise FormMarkError(str(exc)) from None
        return tuple(outline._num(round(v, 3)) for v in box) if box else None

    @property
    def leftMargin(self):
        box = self.bounds
        return None if box is None else outline._num(round(box[0], 3))

    @leftMargin.setter
    def leftMargin(self, value) -> None:
        run("glyph.set_metrics", names=self._name, left=float(_num(value, "left margin")), master=self._master_name())

    @property
    def rightMargin(self):
        box = self.bounds
        return None if box is None else outline._num(round(self.width - box[2], 3))

    @rightMargin.setter
    def rightMargin(self, value) -> None:
        run("glyph.set_metrics", names=self._name, right=float(_num(value, "right margin")), master=self._master_name())

    def _key(self, side: str):
        return (self._g().get("metricsKeys") or {}).get(side)

    def _set_key(self, side: str, value) -> None:
        run("glyph.set_metrics_keys", name=self._name, **{side: str(value or "")})

    leftMetricsKey = property(lambda self: self._key("left"), lambda self, v: self._set_key("left", v))
    rightMetricsKey = property(lambda self: self._key("right"), lambda self, v: self._set_key("right", v))
    widthMetricsKey = property(lambda self: self._key("width"), lambda self, v: self._set_key("width", v))

    @property
    def note(self) -> str:
        return self._g().get("note", "")

    @note.setter
    def note(self, value) -> None:
        self._w()["note"] = str(value or "")

    @property
    def markColor(self):
        return self._g().get("mark") or None

    @markColor.setter
    def markColor(self, value) -> None:
        run("glyph.set_info", name=self._name, mark=str(value or ""))

    @property
    def export(self) -> bool:
        return self._g().get("export") is not False

    @export.setter
    def export(self, value) -> None:
        run("glyph.set_info", name=self._name, export=bool(value))

    @property
    def selected(self) -> bool:
        return self._name in self.font.selectedGlyphNames

    @selected.setter
    def selected(self, value) -> None:
        names = [n for n in self.font.selectedGlyphNames if n != self._name]
        self.font.selectedGlyphNames = names + ([self._name] if value else [])

    @property
    def contours(self) -> list:
        return [Contour(self, k) for k in range(len(self._g().get("contours", [])))]

    @property
    def components(self) -> list:
        return [Component(self, k) for k in range(len(self._g().get("components", [])))]

    @property
    def anchors(self) -> list:
        return [Anchor(self, k) for k in range(len(self._g().get("anchors", [])))]

    @property
    def guidelines(self) -> list:
        return [Guideline(self, k) for k in range(len(self._g().get("guidelines", [])))]

    guides = guidelines

    def __len__(self) -> int:
        return len(self._g().get("contours", []))

    def __iter__(self):
        return iter(self.contours)

    def __getitem__(self, k: int):
        return self.contours[k]

    def appendContour(self, points):
        if isinstance(points, Contour):
            points = points._c()
        made = [_point_dict(p) for p in points]
        try:
            made = model.clean_contours([made])[0]
        except ModelError as exc:
            raise FormMarkError(str(exc)) from None
        g = self._w()
        g.setdefault("contours", []).append(made)
        return Contour(self, len(g["contours"]) - 1)

    def appendComponent(self, baseGlyph: str, offset=(0, 0), scale=(1, 1), transformation=None):
        if baseGlyph not in self.font:
            raise FormMarkError("There is no glyph %s to use as a component." % baseGlyph)
        if baseGlyph == self._name:
            raise FormMarkError("A glyph cannot be a component of itself.")
        if transformation is None:
            sx, sy = _pair(scale if isinstance(scale, (list, tuple)) else (scale, scale), "scale")
            dx, dy = _pair(offset, "offset")
            transformation = (sx, 0, 0, sy, dx, dy)
        t = [_num(v, "a transformation value") for v in transformation]
        if len(t) != 6:
            raise FormMarkError("A transformation is six numbers: xx, xy, yx, yy, dx, dy.")
        g = self._w()
        g.setdefault("components", []).append({"base": baseGlyph, "transform": t})
        try:
            outline.bounds(g, self._glyphs())
        except ModelError as exc:
            g["components"].pop()
            raise FormMarkError(str(exc)) from None
        return Component(self, len(g["components"]) - 1)

    def appendAnchor(self, name: str, position):
        x, y = _pair(position)
        g = self._w()
        g.setdefault("anchors", []).append({"name": str(name or ""), "x": x, "y": y})
        return Anchor(self, len(g["anchors"]) - 1)

    def appendGuideline(self, position, angle=0, name: str = ""):
        x, y = _pair(position)
        g = self._w()
        g.setdefault("guidelines", []).append({"name": str(name or ""), "x": x, "y": y, "angle": _num(angle, "angle")})
        return Guideline(self, len(g["guidelines"]) - 1)

    appendGuide = appendGuideline

    def _remove(self, key: str, item, kind) -> None:
        k = item._k if isinstance(item, kind) else int(item)
        items = self._g().get(key, [])
        if not 0 <= k < len(items):
            raise FormMarkError("There is no %s %d in %s." % (key[:-1], k, self._name))
        self._w()[key].pop(k)

    def removeContour(self, contour) -> None:
        self._remove("contours", contour, Contour)

    def removeComponent(self, component) -> None:
        self._remove("components", component, Component)

    def removeAnchor(self, anchor) -> None:
        self._remove("anchors", anchor, Anchor)

    def removeGuideline(self, guideline) -> None:
        self._remove("guidelines", guideline, Guideline)

    def _clear(self, key: str) -> None:
        if self._g().get(key):
            self._w()[key] = []

    def clearContours(self) -> None:
        self._clear("contours")

    def clearComponents(self) -> None:
        self._clear("components")

    def clearAnchors(self) -> None:
        self._clear("anchors")

    def clearGuidelines(self) -> None:
        self._clear("guidelines")

    def clear(self) -> None:
        for key in ("contours", "components", "anchors", "guidelines"):
            self._clear(key)

    def moveBy(self, delta) -> None:
        dx, dy = _pair(delta, "the move")
        g = self._w()
        for c in g.get("contours", []):
            for p in c:
                p["x"], p["y"] = outline._num(round(p["x"] + dx, 3)), outline._num(round(p["y"] + dy, 3))
        for c in g.get("components", []):
            t = list(c.get("transform") or outline.IDENTITY)
            c["transform"] = t[:4] + [outline._num(round(t[4] + dx, 3)), outline._num(round(t[5] + dy, 3))]
        for a in g.get("anchors", []):
            a["x"], a["y"] = outline._num(round(a["x"] + dx, 3)), outline._num(round(a["y"] + dy, 3))

    def scaleBy(self, factor, origin=(0, 0)) -> None:
        sx, sy = _pair(factor if isinstance(factor, (list, tuple)) else (factor, factor), "scale")
        ox, oy = _pair(origin, "origin")
        g = self._w()

        def at(x, y):
            return outline._num(round(ox + (x - ox) * sx, 3)), outline._num(round(oy + (y - oy) * sy, 3))

        for c in g.get("contours", []):
            for p in c:
                p["x"], p["y"] = at(p["x"], p["y"])
        for c in g.get("components", []):
            t = list(c.get("transform") or outline.IDENTITY)
            nx, ny = at(t[4], t[5])
            c["transform"] = [outline._num(round(t[0] * sx, 6)), t[1], t[2], outline._num(round(t[3] * sy, 6)), nx, ny]
        for a in g.get("anchors", []):
            a["x"], a["y"] = at(a["x"], a["y"])

    def draw(self, pen) -> None:
        outline.draw(self._g(), {}, pen)
        for c in self._g().get("components", []):
            pen.addComponent(c["base"], tuple(c.get("transform") or outline.IDENTITY))

    def drawPoints(self, pen) -> None:
        outline.draw_points(self._g(), pen)

    def getPointPen(self):
        return _GlyphPointPen(self)

    def getPen(self):
        return SegmentToPointPen(_GlyphPointPen(self))

    def removeOverlap(self) -> None:
        run("path.remove_overlap", name=self._name, master=self._master_name())

    def correctDirection(self) -> None:
        run("path.correct_direction", name=self._name, master=self._master_name())

    def decompose(self) -> None:
        run("glyph.decompose", name=self._name, master=self._master_name())

    def changed(self) -> None:
        return None


def _point_dict(p) -> dict:
    if isinstance(p, Point):
        return dict(p._p())
    if isinstance(p, dict):
        kind = p.get("type")
        return {"x": p.get("x"), "y": p.get("y"), "type": None if kind in (None, "offcurve") else kind, "smooth": bool(p.get("smooth"))}
    if isinstance(p, (list, tuple)) and len(p) >= 2:
        if isinstance(p[0], (list, tuple)):
            kind = p[1] if len(p) > 1 else "line"
            return {"x": p[0][0], "y": p[0][1], "type": None if kind in (None, "offcurve") else kind, "smooth": bool(p[2]) if len(p) > 2 else False}
        kind = p[2] if len(p) > 2 else "line"
        return {"x": p[0], "y": p[1], "type": None if kind in (None, "offcurve") else kind, "smooth": bool(p[3]) if len(p) > 3 else False}
    raise FormMarkError("A point is (x, y), (x, y, type), ((x, y), type) or {x, y, type, smooth}; type is line, curve, qcurve, move or offcurve.")


class Contour:
    """One contour of a glyph's layer: its points, direction and box."""

    def __init__(self, glyph: Glyph, k: int) -> None:
        self.glyph = glyph
        self._k = k

    def __repr__(self) -> str:
        return "<Contour %d of %s, %d points>" % (self._k, self.glyph.name, len(self))

    def _c(self) -> list:
        contours = self.glyph._g().get("contours", [])
        if not 0 <= self._k < len(contours):
            raise FormMarkError("Contour %d of %s is gone." % (self._k, self.glyph.name))
        return contours[self._k]

    def _cw(self) -> list:
        self._c()
        return self.glyph._w()["contours"][self._k]

    @property
    def index(self) -> int:
        return self._k

    @index.setter
    def index(self, value: int) -> None:
        g = self.glyph._w()
        c = g["contours"].pop(self._k)
        k = max(0, min(int(value), len(g["contours"])))
        g["contours"].insert(k, c)
        self._k = k

    @property
    def points(self) -> list:
        return [Point(self, j) for j in range(len(self._c()))]

    def __len__(self) -> int:
        return len(self._c())

    def __iter__(self):
        return iter(self.points)

    def __getitem__(self, j: int):
        return self.points[j]

    @property
    def open(self) -> bool:
        pts = self._c()
        return bool(pts) and pts[0].get("type") == "move"

    @property
    def bounds(self):
        xs = [p["x"] for p in self._c()]
        ys = [p["y"] for p in self._c()]
        return (min(xs), min(ys), max(xs), max(ys)) if xs else None

    @property
    def clockwise(self) -> bool:
        pen = AreaPen()
        point_pen = PointToSegmentPen(pen)
        outline.draw_points({"contours": [self._c()]}, point_pen)
        return pen.value < 0

    @clockwise.setter
    def clockwise(self, value) -> None:
        if bool(value) != self.clockwise:
            self.reverse()

    def reverse(self) -> None:
        c = outline.reversed_direction(self._c())
        self.glyph._w()["contours"][self._k] = c

    def appendPoint(self, position, type: str = "line", smooth: bool = False):
        return self.insertPoint(len(self), position, type, smooth)

    def insertPoint(self, index: int, position, type: str = "line", smooth: bool = False):
        if type not in POINT_TYPES:
            raise FormMarkError("A point's type is line, curve, qcurve, move or offcurve.")
        x, y = _pair(position)
        p = model.clean_point({"x": x, "y": y, "type": None if type == "offcurve" else type, "smooth": smooth})
        c = self._cw()
        j = max(0, min(int(index), len(c)))
        c.insert(j, p)
        return Point(self, j)

    def removePoint(self, point) -> None:
        j = point._j if isinstance(point, Point) else int(point)
        c = self._c()
        if not 0 <= j < len(c) or len(c) <= 1:
            raise FormMarkError("Point %d cannot be removed from contour %d." % (j, self._k))
        self._cw().pop(j)

    def moveBy(self, delta) -> None:
        dx, dy = _pair(delta, "the move")
        for p in self._cw():
            p["x"], p["y"] = outline._num(round(p["x"] + dx, 3)), outline._num(round(p["y"] + dy, 3))

    def remove(self) -> None:
        self.glyph.removeContour(self)


class Point:
    """One point: x, y, type (line, curve, qcurve, move or offcurve) and smooth."""

    def __init__(self, contour: Contour, j: int) -> None:
        self.contour = contour
        self._j = j

    def __repr__(self) -> str:
        return "<Point %s %s %s>" % (self.type, self.x, self.y)

    def _p(self) -> dict:
        c = self.contour._c()
        if not 0 <= self._j < len(c):
            raise FormMarkError("That point is gone.")
        return c[self._j]

    def _pw(self) -> dict:
        self._p()
        return self.contour._cw()[self._j]

    @property
    def index(self) -> int:
        return self._j

    @property
    def x(self):
        return self._p()["x"]

    @x.setter
    def x(self, value) -> None:
        self._pw()["x"] = outline._num(round(float(_num(value, "x")), 3))

    @property
    def y(self):
        return self._p()["y"]

    @y.setter
    def y(self, value) -> None:
        self._pw()["y"] = outline._num(round(float(_num(value, "y")), 3))

    @property
    def position(self) -> tuple:
        return (self.x, self.y)

    @position.setter
    def position(self, value) -> None:
        x, y = _pair(value)
        p = self._pw()
        p["x"], p["y"] = outline._num(round(float(x), 3)), outline._num(round(float(y), 3))

    @property
    def type(self) -> str:
        return self._p().get("type") or "offcurve"

    @type.setter
    def type(self, value: str) -> None:
        if value not in POINT_TYPES:
            raise FormMarkError("A point's type is line, curve, qcurve, move or offcurve.")
        p = self._pw()
        if value == "offcurve":
            p.pop("type", None)
            p.pop("smooth", None)
        else:
            p["type"] = value

    @property
    def smooth(self) -> bool:
        return bool(self._p().get("smooth"))

    @smooth.setter
    def smooth(self, value) -> None:
        p = self._pw()
        if value and p.get("type"):
            p["smooth"] = True
        else:
            p.pop("smooth", None)

    def moveBy(self, delta) -> None:
        dx, dy = _pair(delta, "the move")
        self.position = (self.x + dx, self.y + dy)


class Component:
    """A component: baseGlyph, offset, scale and its full transformation (xx, xy, yx, yy, dx, dy)."""

    def __init__(self, glyph: Glyph, k: int) -> None:
        self.glyph = glyph
        self._k = k

    def __repr__(self) -> str:
        return "<Component %s %s>" % (self.baseGlyph, self.transformation)

    def _c(self) -> dict:
        items = self.glyph._g().get("components", [])
        if not 0 <= self._k < len(items):
            raise FormMarkError("Component %d of %s is gone." % (self._k, self.glyph.name))
        return items[self._k]

    def _cw(self) -> dict:
        self._c()
        return self.glyph._w()["components"][self._k]

    @property
    def index(self) -> int:
        return self._k

    @property
    def baseGlyph(self) -> str:
        return self._c()["base"]

    @baseGlyph.setter
    def baseGlyph(self, value: str) -> None:
        if value not in self.glyph.font or value == self.glyph.name:
            raise FormMarkError("%s cannot be the base of a component in %s." % (value, self.glyph.name))
        self._cw()["base"] = value

    @property
    def transformation(self) -> tuple:
        return tuple(self._c().get("transform") or outline.IDENTITY)

    @transformation.setter
    def transformation(self, value) -> None:
        t = [_num(v, "a transformation value") for v in value]
        if len(t) != 6:
            raise FormMarkError("A transformation is six numbers: xx, xy, yx, yy, dx, dy.")
        self._cw()["transform"] = t

    @property
    def offset(self) -> tuple:
        t = self.transformation
        return (t[4], t[5])

    @offset.setter
    def offset(self, value) -> None:
        dx, dy = _pair(value, "offset")
        t = list(self.transformation)
        self.transformation = t[:4] + [dx, dy]

    @property
    def scale(self) -> tuple:
        t = self.transformation
        return (t[0], t[3])

    @scale.setter
    def scale(self, value) -> None:
        sx, sy = _pair(value if isinstance(value, (list, tuple)) else (value, value), "scale")
        t = list(self.transformation)
        self.transformation = [sx, t[1], t[2], sy, t[4], t[5]]

    def moveBy(self, delta) -> None:
        dx, dy = _pair(delta, "the move")
        ox, oy = self.offset
        self.offset = (ox + dx, oy + dy)

    def remove(self) -> None:
        self.glyph.removeComponent(self)


class Anchor:
    """An anchor: name, x and y."""

    def __init__(self, glyph: Glyph, k: int) -> None:
        self.glyph = glyph
        self._k = k

    def __repr__(self) -> str:
        return "<Anchor %s %s %s>" % (self.name, self.x, self.y)

    def _a(self) -> dict:
        items = self.glyph._g().get("anchors", [])
        if not 0 <= self._k < len(items):
            raise FormMarkError("Anchor %d of %s is gone." % (self._k, self.glyph.name))
        return items[self._k]

    def _aw(self) -> dict:
        self._a()
        return self.glyph._w()["anchors"][self._k]

    name = property(lambda self: self._a().get("name", ""), lambda self, v: self._aw().__setitem__("name", str(v or "")))
    x = property(lambda self: self._a()["x"], lambda self, v: self._aw().__setitem__("x", _num(v, "x")))
    y = property(lambda self: self._a()["y"], lambda self, v: self._aw().__setitem__("y", _num(v, "y")))

    @property
    def position(self) -> tuple:
        return (self.x, self.y)

    @position.setter
    def position(self, value) -> None:
        x, y = _pair(value)
        a = self._aw()
        a["x"], a["y"] = x, y

    def moveBy(self, delta) -> None:
        dx, dy = _pair(delta, "the move")
        self.position = (self.x + dx, self.y + dy)

    def remove(self) -> None:
        self.glyph.removeAnchor(self)


class Guideline:
    """A glyph guide: name, x, y and angle."""

    def __init__(self, glyph: Glyph, k: int) -> None:
        self.glyph = glyph
        self._k = k

    def __repr__(self) -> str:
        return "<Guideline %s %s %s %s>" % (self.name, self.x, self.y, self.angle)

    def _a(self) -> dict:
        items = self.glyph._g().get("guidelines", [])
        if not 0 <= self._k < len(items):
            raise FormMarkError("Guide %d of %s is gone." % (self._k, self.glyph.name))
        return items[self._k]

    def _aw(self) -> dict:
        self._a()
        return self.glyph._w()["guidelines"][self._k]

    name = property(lambda self: self._a().get("name", ""), lambda self, v: self._aw().__setitem__("name", str(v or "")))
    x = property(lambda self: self._a().get("x", 0), lambda self, v: self._aw().__setitem__("x", _num(v, "x")))
    y = property(lambda self: self._a().get("y", 0), lambda self, v: self._aw().__setitem__("y", _num(v, "y")))
    angle = property(lambda self: self._a().get("angle", 0), lambda self, v: self._aw().__setitem__("angle", _num(v, "angle")))

    @property
    def position(self) -> tuple:
        return (self.x, self.y)

    @position.setter
    def position(self, value) -> None:
        x, y = _pair(value)
        a = self._aw()
        a["x"], a["y"] = x, y

    def remove(self) -> None:
        self.glyph.removeGuideline(self)
