import copy
import re

from app.doc import outline
from app.doc.model import ModelError

SIDES = ("left", "right", "width")
NAME = re.compile(r"[A-Za-z0-9_.\-]+")
NUMBER = re.compile(r"\d+(?:\.\d+)?|\.\d+")
MAX_LENGTH = 120


def _opposite(side: str) -> str:
    return {"left": "right", "right": "left"}.get(side, side)


class Expr:
    def __init__(self, text: str, names):
        self.text = text
        self.names = names
        self.refs: list = []
        self.pos = 0
        body = text.strip()
        if not body.startswith("="):
            raise ModelError("A metrics expression starts with =, like =n, =o+10, =|H or =n*0.9.")
        self.src = body[1:]
        if len(self.src) > MAX_LENGTH:
            raise ModelError("A metrics expression is at most %d characters." % MAX_LENGTH)
        self.tree = self._sum()
        self._space()
        if self.pos != len(self.src):
            raise ModelError("%s: cannot read %r; write it like =n, =o+10, =|H or =n*0.9." % (text.strip(), self.src[self.pos:]))

    def _space(self):
        while self.pos < len(self.src) and self.src[self.pos] == " ":
            self.pos += 1

    def _peek(self) -> str:
        self._space()
        return self.src[self.pos] if self.pos < len(self.src) else ""

    def _sum(self):
        node = self._product()
        while self._peek() in ("+", "-"):
            op = self.src[self.pos]
            self.pos += 1
            node = (op, node, self._product())
        return node

    def _product(self):
        node = self._unary()
        while self._peek() in ("*", "/"):
            op = self.src[self.pos]
            self.pos += 1
            node = (op, node, self._unary())
        return node

    def _unary(self):
        c = self._peek()
        if c == "-":
            self.pos += 1
            return ("neg", self._unary())
        if c == "(":
            self.pos += 1
            node = self._sum()
            if self._peek() != ")":
                raise ModelError("%s: a bracket is not closed." % self.text.strip())
            self.pos += 1
            return node
        flip = False
        if c == "|":
            flip = True
            self.pos += 1
            self._space()
        number = NUMBER.match(self.src, self.pos)
        word = NAME.match(self.src, self.pos)
        if number and not flip and (not word or word.end() == number.end()) and not (word and word.group(0) in self.names):
            self.pos = number.end()
            return ("num", float(number.group(0)))
        if not word:
            raise ModelError("%s: expected a glyph name or a number at %r." % (self.text.strip(), self.src[self.pos:] or "the end"))
        text = word.group(0)
        name = text if text in self.names else None
        if name is None:
            cut = text.rfind("-")
            while cut > 0 and name is None:
                if text[:cut] in self.names:
                    name = text[:cut]
                else:
                    cut = text.rfind("-", 0, cut)
        if name is None:
            raise ModelError("%s names %s, which the font does not have." % (self.text.strip(), text))
        self.pos += len(name)
        self.refs.append((name, flip))
        return ("ref", name, flip)

    def value(self, side: str, read) -> float:
        def ev(node):
            kind = node[0]
            if kind == "num":
                return node[1]
            if kind == "ref":
                return read(node[1], side if side == "width" else (_opposite(side) if node[2] else side))
            if kind == "neg":
                return -ev(node[1])
            a, b = ev(node[1]), ev(node[2])
            if kind == "/":
                if b == 0:
                    raise ModelError("%s divides by 0." % self.text.strip())
                return a / b
            return a + b if kind == "+" else a - b if kind == "-" else a * b

        return ev(self.tree)


def parse(text: str, names) -> Expr:
    return Expr(text, names)


def keys_of(glyph: dict) -> dict:
    keys = glyph.get("metricsKeys") or {}
    return {s: keys[s] for s in SIDES if isinstance(keys.get(s), str) and keys[s].strip()}


def _reads(glyph_keys: dict, side: str) -> list:
    out = []
    if side == "left":
        out = ["left"]
    elif side == "right":
        out = ["width", "left"] if "width" in glyph_keys else ["right"]
    else:
        out = ["width"] if "width" in glyph_keys else ["right", "left"] if "right" in glyph_keys else []
    return [s for s in out if s in glyph_keys]


def graph(glyphs: dict) -> dict:
    names = set(glyphs)
    edges: dict = {}
    for name, g in glyphs.items():
        keys = keys_of(g)
        for side, text in keys.items():
            if side == "right" and "width" in keys:
                continue
            try:
                expr = parse(text, names)
            except ModelError:
                edges[(name, side)] = []
                continue
            deps = []
            for ref, flip in expr.refs:
                read = side if side == "width" else (_opposite(side) if flip else side)
                deps += [(ref, read)] + [(ref, s) for s in _reads(keys_of(glyphs[ref]), read) if s != read]
            edges[(name, side)] = deps
    return edges


def cycle_from(edges: dict, start) -> list:
    path, seen = [], set()

    def walk(node):
        if node in path:
            return path[path.index(node):] + [node]
        if node in seen:
            return []
        seen.add(node)
        path.append(node)
        for nxt in edges.get(node, []):
            found = walk(nxt)
            if found:
                return found
        path.pop()
        return []

    return walk(start)


def describe(loop: list) -> str:
    return " follows ".join("%s %s" % (n, s) for n, s in loop)


def order(edges: dict, wanted: set) -> tuple:
    done, out, stuck = set(), [], set()
    state: dict = {}

    def visit(node) -> bool:
        if state.get(node) == 1:
            return False
        if state.get(node) == 2:
            return node not in stuck
        state[node] = 1
        ok = True
        for nxt in edges.get(node, []):
            if nxt in edges and not visit(nxt):
                ok = False
        state[node] = 2
        if not ok:
            stuck.add(node)
            return False
        if node not in done:
            done.add(node)
            out.append(node)
        return True

    for node in sorted(wanted):
        visit(node)
    return [n for n in out if n in wanted], sorted(stuck & wanted)


def sides_now(glyph: dict, glyphs: dict) -> tuple:
    box = outline.bounds(glyph, glyphs)
    if not box:
        return None, None
    return box[0], glyph.get("width", 0) - box[2]


def shifted(g: dict, dx: float) -> dict:
    g = copy.deepcopy(g)
    g["contours"] = [[{**p, "x": outline._num(round(p["x"] + dx, 3))} for p in c] for c in g.get("contours", [])]
    g["components"] = [{**c, "transform": c["transform"][:4] + [outline._num(round(c["transform"][4] + dx, 3)), c["transform"][5]]} for c in g.get("components", [])]
    g["anchors"] = [{**a, "x": outline._num(round(a["x"] + dx, 3))} for a in g.get("anchors", [])]
    return g


def place(doc, i: int, name: str, side: str, value: float) -> None:
    glyphs = doc.data["masters"][i]["glyphs"]
    g = glyphs[name]
    lsb, rsb = sides_now(g, glyphs)
    new = g
    if side == "width":
        new = {**copy.deepcopy(g), "width": outline._num(round(value))}
    elif lsb is None:
        return
    elif side == "left":
        new = shifted(g, round(value) - lsb)
        if "width" not in keys_of(g):
            new["width"] = outline._num(round(g.get("width", 0) + round(value) - lsb))
    else:
        new = {**copy.deepcopy(g), "width": outline._num(round(g.get("width", 0) - rsb + value))}
    if new.get("width", 0) < 0:
        raise ModelError("The width of %s would be below 0." % name)
    if new != g:
        doc.set(("masters", i, "glyphs", name), new)


def reader(doc, i: int):
    def read(ref, side):
        g = doc.data["masters"][i]["glyphs"][ref]
        if side == "width":
            return g.get("width", 0)
        lsb, rsb = sides_now(g, doc.data["masters"][i]["glyphs"])
        if lsb is None:
            raise ModelError("%s is empty, so it has no sidebearings to follow." % ref)
        return lsb if side == "left" else rsb

    return read


def check(doc, i: int, name: str) -> None:
    glyphs = doc.data["masters"][i]["glyphs"]
    for side, text in keys_of(glyphs[name]).items():
        parse(text, set(glyphs)).value(side, reader(doc, i))


def evaluate(doc, i: int, nodes: list) -> list:
    glyphs = doc.data["masters"][i]["glyphs"]
    names = set(glyphs)
    changed = []
    read = reader(doc, i)

    for name, side in nodes:
        text = keys_of(doc.data["masters"][i]["glyphs"][name]).get(side)
        if not text:
            continue
        try:
            value = parse(text, names).value(side, read)
        except ModelError:
            continue
        before = doc.data["masters"][i]["glyphs"][name]
        place(doc, i, name, side, value)
        if doc.data["masters"][i]["glyphs"][name] is not before and name not in changed:
            changed.append(name)
    return changed


def dependents(edges: dict, names: set) -> set:
    back: dict = {}
    for node, deps in edges.items():
        for d in deps:
            back.setdefault(d[0], set()).add(node)
    out, todo = set(), list(names)
    while todo:
        n = todo.pop()
        for node in back.get(n, ()):
            if node not in out:
                out.add(node)
                todo.append(node[0])
    return out


def apply(doc, i: int, names=None, own: bool = True) -> tuple:
    glyphs = doc.data["masters"][i]["glyphs"]
    edges = graph(glyphs)
    if not edges:
        return [], []
    start = set(glyphs) if names is None else set(names) & set(glyphs)
    wanted = {n for n in edges if n[0] in start} if own else set()
    wanted |= dependents(edges, start)
    nodes, stuck = order(edges, wanted)
    return evaluate(doc, i, nodes), stuck


def follow(doc, touched) -> None:
    data = doc.data
    if not data:
        return
    by_master: dict = {}
    for path in touched:
        if len(path) >= 3 and path[0] == "masters" and path[2] == "glyphs" and isinstance(path[1], int):
            if len(path) == 3:
                by_master.setdefault(path[1], set()).update(data["masters"][path[1]]["glyphs"] if path[1] < len(data["masters"]) else ())
            else:
                by_master.setdefault(path[1], set()).add(path[3])
    for i, names in by_master.items():
        if i < len(data["masters"]) and any(keys_of(g) for g in data["masters"][i]["glyphs"].values()):
            apply(doc, i, names, own=False)
