import copy
import json
import re

from app.cmd.registry import CommandError, Param, command
from app.doc import booleans, interp, model, outline
from app.doc.model import ModelError

NAME = Param("name", "string", "The glyph's name.", True, 63)
MASTER = Param("master", "string", "The master's name, when all_masters is false; the first master when left out.", False, 63)
ALL = Param("all_masters", "boolean", "false changes one master only; every master when left out, so the masters stay compatible.", False)
NAMES = Param("names", "string", "Glyph names separated by commas or spaces; every glyph with live booleans when left out.", False, 40000)


def _need(doc, name: str) -> dict:
    data = doc.need()
    if name not in data["masters"][0]["glyphs"]:
        raise CommandError("There is no glyph %s." % name)
    return data


def _targets(data: dict, all_masters: bool, master: str) -> list[int]:
    return list(range(len(data["masters"]))) if all_masters else [model.master_index(data, master or None)]


def _names(data: dict, names: str) -> list[str]:
    given = [n for n in re.split(r"[\s,]+", names or "") if n]
    for n in given:
        if n not in data["masters"][0]["glyphs"]:
            raise CommandError("There is no glyph %s." % n)
    if given:
        return given
    return [n for n in data["glyphOrder"] if any(m["glyphs"].get(n, {}).get("booleans") for m in data["masters"])]


def _check_refs(stack: list, g: dict, where: str) -> None:
    nc, nk = len(g.get("contours", [])), len(g.get("components", []))
    for n, item in enumerate(stack):
        for r in item["operands"]:
            idx = int(r[1:])
            if r[0] == "c" and idx >= nc:
                raise CommandError("%s has %d contours, numbered from 0, so there is no c%d (operation %d)." % (where, nc, idx, n + 1))
            if r[0] == "k" and idx >= nk:
                raise CommandError("%s has %d components, numbered from 0, so there is no k%d (operation %d)." % (where, nk, idx, n + 1))


def _put(doc, data: dict, name: str, targets: list[int], make) -> list[dict]:
    out = []
    for i in targets:
        g = data["masters"][i]["glyphs"][name]
        where = "%s in %s" % (name, data["masters"][i]["name"])
        try:
            stack = booleans.clean_stack(make(copy.deepcopy(g.get("booleans") or []), i))
        except ModelError as exc:
            raise CommandError(str(exc)) from None
        _check_refs(stack, g, where)
        if stack:
            doc.set(("masters", i, "glyphs", name, "booleans"), stack)
        elif "booleans" in g:
            doc.delete(("masters", i, "glyphs", name, "booleans"))
        out.append({"master": data["masters"][i]["name"], "operations": len(stack)})
    return out


def describe(data: dict, name: str, i: int) -> dict:
    glyphs = data["masters"][i]["glyphs"]
    g = glyphs[name]
    stack = g.get("booleans") or []
    try:
        r = booleans.evaluate(g, glyphs) if stack else {"contours": g.get("contours", []), "components": g.get("components", []), "notes": [], "operands": {"contours": [], "components": []}}
        failed = ""
    except ModelError as exc:
        r = {"contours": g.get("contours", []), "components": g.get("components", []), "notes": [], "operands": {"contours": [], "components": []}}
        failed = str(exc)
    result = {"contours": r["contours"], "components": r["components"]}
    check = booleans.check_glyph(data, name) if stack and len(data["masters"]) > 1 else None
    notes = list(r["notes"]) + ([failed] if failed else []) + [("%s: %s" % (x["master"], x["text"])) for x in (check or {}).get("issues", [])]
    return {"name": name, "master": data["masters"][i]["name"], "stack": copy.deepcopy(stack), "operands": r["operands"],
            "resultPath": outline.svg_path(result, glyphs) if stack else "", "resultContours": len(r["contours"]),
            "resultPoints": sum(len(c) for c in r["contours"]), "compatible": not check or check["compatible"], "notes": notes}


@command("boolean.get", "Read Live Booleans",
         "Read a glyph's live boolean stack in one master: each operation with its operands (c<n> a contour, k<n> a component, r<n> an earlier operation's result), the result as SVG path data in font units (y up) with its contour and point counts, and whether the result stays compatible across masters.",
         params=(NAME, Param("master", "string", "The master's name; the first master when left out.", False, 63)), read_only=True, destructive=False, idempotent=True)
def get(doc, name: str, master: str = "") -> dict:
    data = _need(doc, name)
    return describe(data, name, model.master_index(data, master or None))


@command("boolean.add", "Add Live Boolean",
         "Add a live (non-destructive) boolean operation to a glyph: union, subtract, intersect or exclude between its contours and components, which stay editable while the build and exports use the result. Operands are in order, the first is what the others act on: c<n> a contour, k<n> a component, r<n> the result of an earlier operation, like c0 c2 or r0 k1.",
         params=(NAME, Param("op", "string", "union, subtract, intersect or exclude.", True, 10),
                 Param("operands", "string", "Two or more operands in order, like c0 c1 or r0 k0, numbered from 0 as glyph.get lists them.", True, 400), ALL, MASTER),
         destructive=False, idempotent=False)
def add(doc, name: str, op: str, operands: str, all_masters: bool = True, master: str = "") -> dict:
    data = _need(doc, name)
    op = op.strip().lower()
    if op not in booleans.OPS:
        raise CommandError("op is union, subtract, intersect or exclude.")
    try:
        refs = booleans.parse_refs(operands)
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    if len(refs) < 2:
        raise CommandError("A boolean operation needs two or more operands, like c0 c1.")
    done = _put(doc, data, name, _targets(data, all_masters, master), lambda s, i: s + [{"op": op, "operands": refs}])
    first = describe(doc.data, name, _targets(data, all_masters, master)[0])
    return {"name": name, "masters": done, "operation": len(first["stack"]) - 1, "resultContours": first["resultContours"],
            "compatible": first["compatible"], "notes": first["notes"]}


@command("boolean.set", "Set Live Boolean Stack",
         "Replace a glyph's whole live boolean stack: a JSON list of {op, operands} in order, op union, subtract, intersect or exclude and operands like [\"c0\", \"c1\"] or \"r0 k0\". An empty list releases it. Use it to change an operation, its operands or their order.",
         params=(NAME, Param("stack", "string", "The stack as JSON, like [{\"op\": \"subtract\", \"operands\": [\"c0\", \"c1\"]}].", True, 20000), ALL, MASTER),
         destructive=False, idempotent=True)
def set_stack(doc, name: str, stack: str, all_masters: bool = True, master: str = "") -> dict:
    data = _need(doc, name)
    try:
        given = json.loads(stack)
    except ValueError:
        raise CommandError("stack is not valid JSON.") from None
    done = _put(doc, data, name, _targets(data, all_masters, master), lambda s, i: given)
    first = describe(doc.data, name, _targets(data, all_masters, master)[0])
    return {"name": name, "masters": done, "compatible": first["compatible"], "notes": first["notes"]}


@command("boolean.remove", "Remove Live Boolean",
         "Remove one operation from a glyph's live boolean stack by its number (from 0); its operands become plain contours and components again, and later operations that used its result lose that operand.",
         params=(NAME, Param("index", "integer", "The operation's number, from 0.", True), ALL, MASTER), destructive=False, idempotent=False)
def remove(doc, name: str, index: int, all_masters: bool = True, master: str = "") -> dict:
    data = _need(doc, name)
    targets = _targets(data, all_masters, master)
    for i in targets:
        if not 0 <= index < len(data["masters"][i]["glyphs"][name].get("booleans") or []):
            raise CommandError("%s has no live boolean operation %d in %s." % (name, index, data["masters"][i]["name"]))
    return {"name": name, "masters": _put(doc, data, name, targets, lambda s, i: booleans.drop_operation(s, index))}


def _flatten(doc, names: str, all_masters: bool, master: str, keep: bool) -> dict:
    data = doc.need()
    targets = _targets(data, all_masters, master)
    picked = _names(data, names)
    if not picked:
        raise CommandError("No glyph has live booleans.")
    done = []
    for name in picked:
        live = [i for i in targets if data["masters"][i]["glyphs"][name].get("booleans")]
        if not live:
            continue
        if keep:
            for i in live:
                doc.delete(("masters", i, "glyphs", name, "booleans"))
            done.append({"name": name, "masters": len(live)})
            continue
        made = []
        for i in live:
            glyphs = data["masters"][i]["glyphs"]
            try:
                made.append(booleans.flat(glyphs[name], glyphs))
            except ModelError as exc:
                raise CommandError("%s in %s: %s" % (name, data["masters"][i]["name"], exc)) from None
        lined = booleans._aligned(data, name, made)
        for i, g in zip(live, lined):
            fresh = copy.deepcopy(data["masters"][i]["glyphs"][name])
            fresh.pop("booleans", None)
            fresh["contours"] = model.clean_contours(g["contours"]) if g["contours"] else []
            fresh["components"] = copy.deepcopy(g["components"])
            doc.set(("masters", i, "glyphs", name), fresh)
        done.append({"name": name, "masters": len(live), "contours": len(lined[0]["contours"])})
    if not done:
        raise CommandError("None of those glyphs has live booleans in %s." % ("any master" if all_masters else data["masters"][targets[0]]["name"]))
    report = interp.check(doc.data, [d["name"] for d in done]) if not keep and len(data["masters"]) > 1 else {"incompatible": 0, "report": []}
    return {"glyphs": done, "incompatible": [r["glyph"] for r in report["report"] if not r["compatible"]]}


@command("boolean.apply", "Apply Live Booleans",
         "Make live booleans permanent: each glyph's contours become the computed result (aligned across masters so they stay compatible where they can) and the stack is dropped, in every glyph and master at once.",
         params=(NAMES, ALL, MASTER), destructive=True, idempotent=False)
def apply(doc, names: str = "", all_masters: bool = True, master: str = "") -> dict:
    return _flatten(doc, names, all_masters, master, False)


@command("boolean.release", "Release Live Booleans",
         "Drop live booleans and keep the operands as they are drawn, as plain contours and components.",
         params=(NAMES, ALL, MASTER), destructive=False, idempotent=False)
def release(doc, names: str = "", all_masters: bool = True, master: str = "") -> dict:
    return _flatten(doc, names, all_masters, master, True)


@command("boolean.check", "Check Live Booleans",
         "Check glyphs with live booleans: whether every master has the same stack and whether the results stay point-compatible across masters, with each master's result contour and point counts and any operand the stack names that the glyph lacks.",
         params=(NAMES,), read_only=True, destructive=False, idempotent=True)
def check(doc, names: str = "") -> dict:
    data = doc.need()
    out = []
    for name in _names(data, names):
        r = booleans.check_glyph(data, name)
        if r is None:
            continue
        notes = []
        for i, m in enumerate(data["masters"]):
            if m["glyphs"][name].get("booleans"):
                try:
                    notes += ["%s: %s" % (m["name"], t) for t in booleans.evaluate(m["glyphs"][name], m["glyphs"])["notes"]]
                except ModelError as exc:
                    notes.append("%s: %s" % (m["name"], exc))
        out.append({**r, "notes": notes})
    return {"glyphs": out, "incompatible": [r["glyph"] for r in out if not r["compatible"]]}
