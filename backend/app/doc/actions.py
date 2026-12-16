import json
import os
import re
import threading
from pathlib import Path

from app.cmd import registry
from app.cmd.registry import CommandError
from app.core import config
from app.doc import events
from app.doc.model import ModelError

FILE = "action-sets.json"
FORMAT = "formmark-actions"
VERSION = 1
SETS_MAX = 200
STEPS_MAX = 100
NAME_MAX = 60
NOTE_MAX = 400
ERRORS_MAX = 100
TARGETS = ("selected", "current", "all", "selection")
MASTERS = ("current", "all")
DENY_PREFIX = ("project.", "selection.", "library.", "export.", "build.", "actions.", "agent.", "master.", "axis.", "instance.")
DENY = {"glyph.add", "glyph.delete", "glyph.duplicate", "glyph.build", "glyph.rename", "glyph.set_outline", "glyph.paste_svg", "glyph.set_unicodes",
        "glyph.match_moves", "path.ink_trap", "path.knife", "icon.set_source", "icon.import_svg", "icon.trace", "icon.text", "icon.add_layer",
        "colour.set_bitmap", "colour.set_svg", "layer.set_intermediate", "font.add_glyphs", "font.generate_glyphs"}
RECORD_DROP = ("contours", "points")
_lock = threading.Lock()
_recorder = {"on": False, "steps": []}


def _path() -> Path:
    return Path(config.data_dir()) / FILE


def slot(entry) -> str:
    named = {p.name: p for p in entry.params}
    if "name" in named and named["name"].summary.startswith("The glyph's name"):
        return "glyph"
    if "names" in named and "glyph" in named["names"].summary.lower():
        return "glyphs"
    return "font"


def placed(entry) -> set:
    kind = slot(entry)
    out = {p.name for p in entry.params if p.name in ("master", "all_masters", "dry_run")}
    if kind == "glyph":
        out.add("name")
    elif kind == "glyphs":
        out.add("names")
    return out


def eligible(entry) -> bool:
    from app.automation.forms import writes_disk

    if entry is None or entry.read_only or entry.session or entry.window_only or writes_disk(entry.name):
        return False
    return not entry.name.startswith(DENY_PREFIX) and entry.name not in DENY


def step_commands() -> list:
    out = []
    for entry in registry.commands():
        if not eligible(entry):
            continue
        own = placed(entry)
        out.append({"name": entry.name, "title": entry.title, "summary": entry.summary, "slot": slot(entry),
                    "masters": bool(own & {"master", "all_masters"}), "params": [p.entry() for p in entry.params if p.name not in own]})
    return out


def clean_step(raw) -> dict:
    if not isinstance(raw, dict) or not isinstance(raw.get("command"), str):
        raise CommandError("A step is {command, params}, like {\"command\": \"path.remove_overlap\", \"params\": {}}.")
    entry = registry.resolve(raw["command"])
    if entry is None:
        raise CommandError("There is no command %s." % raw["command"])
    if not eligible(entry):
        raise CommandError("%s (%s) cannot be a step: it reads only, writes files, works on the project as a whole or needs a drawing of its own." % (entry.title, entry.name))
    given = raw.get("params") or {}
    if not isinstance(given, dict):
        raise CommandError("The params of a %s step are an object." % entry.name)
    own = placed(entry)
    params = {k: v for k, v in given.items() if k not in own}
    stand_in = {"name": "a", "names": "a"}
    entry.clean({**params, **{k: stand_in[k] for k in own if k in stand_in}})
    return {"command": entry.name, "params": params, **({"off": True} if raw.get("off") else {})}


def clean_set(raw) -> dict:
    if not isinstance(raw, dict):
        raise CommandError("An action set is {name, steps}.")
    name = str(raw.get("name") or "").strip()
    if not name or len(name) > NAME_MAX or any(ord(c) < 32 for c in name):
        raise CommandError("An action set's name is 1 to %d characters on one line." % NAME_MAX)
    steps = raw.get("steps")
    if not isinstance(steps, list) or not steps:
        raise CommandError("An action set needs at least one step.")
    if len(steps) > STEPS_MAX:
        raise CommandError("An action set holds at most %d steps." % STEPS_MAX)
    out = []
    for i, s in enumerate(steps):
        try:
            out.append(clean_step(s))
        except CommandError as exc:
            raise CommandError("Step %d: %s" % (i + 1, exc)) from None
    return {"name": name, "note": str(raw.get("note") or "")[:NOTE_MAX], "steps": out}


def load() -> list:
    try:
        body = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for raw in body.get("sets", []) if isinstance(body, dict) else []:
        try:
            out.append(clean_set(raw))
        except CommandError:
            continue
    return out[:SETS_MAX]


def _store(sets: list) -> None:
    target = _path()
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part-%d" % os.getpid())
    part.write_text(json.dumps({"format": FORMAT, "version": VERSION, "sets": sets}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(part, target)


def _at(sets: list, name: str) -> int:
    for i, s in enumerate(sets):
        if s["name"] == name.strip():
            return i
    return -1


def find(name: str) -> dict:
    sets = load()
    i = _at(sets, name)
    if i < 0:
        raise CommandError("There is no action set %s; actions.list lists them." % name)
    return sets[i]


def save(raw: dict, replace: bool = True) -> dict:
    s = clean_set(raw)
    with _lock:
        sets = load()
        i = _at(sets, s["name"])
        if i >= 0 and not replace:
            raise CommandError("There is already an action set %s." % s["name"])
        if i >= 0:
            sets[i] = s
        elif len(sets) >= SETS_MAX:
            raise CommandError("FormMark keeps at most %d action sets; delete one first." % SETS_MAX)
        else:
            sets.append(s)
        _store(sets)
    return {"set": s, "replaced": i >= 0}


def delete(name: str) -> dict:
    with _lock:
        sets = load()
        i = _at(sets, name)
        if i < 0:
            raise CommandError("There is no action set %s." % name)
        sets.pop(i)
        _store(sets)
    return {"deleted": name.strip()}


def rename(name: str, new_name: str) -> dict:
    with _lock:
        sets = load()
        i = _at(sets, name)
        if i < 0:
            raise CommandError("There is no action set %s." % name)
        moved = clean_set({**sets[i], "name": new_name})
        if moved["name"] != sets[i]["name"] and _at(sets, moved["name"]) >= 0:
            raise CommandError("There is already an action set %s." % moved["name"])
        sets[i] = moved
        _store(sets)
    return {"name": moved["name"]}


def export(names: list, path: str) -> dict:
    sets = load()
    picked = [s for s in sets if not names or s["name"] in names]
    missing = [n for n in names if _at(sets, n) < 0]
    if missing:
        raise CommandError("There is no action set %s." % ", ".join(missing[:8]))
    if not picked:
        raise CommandError("There are no action sets to export yet.")
    target = Path(path).expanduser()
    if target.is_dir():
        target = target / "FormMark actions.json"
    elif target.suffix.lower() != ".json":
        target = target.with_name(target.name + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"format": FORMAT, "version": VERSION, "sets": picked}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"path": str(target), "sets": [s["name"] for s in picked]}


def import_file(path: str, replace: bool = False) -> dict:
    source = Path(path).expanduser()
    try:
        body = json.loads(source.read_text(encoding="utf-8"))
    except OSError:
        raise CommandError("%s could not be read." % source) from None
    except ValueError:
        raise CommandError("%s is not JSON." % source.name) from None
    if isinstance(body, dict) and isinstance(body.get("sets"), list):
        raws = body["sets"]
    elif isinstance(body, list):
        raws = body
    elif isinstance(body, dict) and "steps" in body:
        raws = [body]
    else:
        raise CommandError("%s holds no action sets: FormMark writes them as {format: %s, sets: [...]}." % (source.name, FORMAT))
    added, problems = [], []
    with _lock:
        sets = load()
        for k, raw in enumerate(raws[:SETS_MAX]):
            try:
                s = clean_set(raw)
            except CommandError as exc:
                problems.append("Set %d (%s): %s" % (k + 1, str((raw or {}).get("name", "") if isinstance(raw, dict) else "")[:60], exc))
                continue
            i = _at(sets, s["name"])
            if i >= 0 and not replace:
                base, n = s["name"][:NAME_MAX - 4], 2
                while _at(sets, "%s %d" % (base, n)) >= 0:
                    n += 1
                s["name"] = "%s %d" % (base, n)
                i = -1
            if i >= 0:
                sets[i] = s
            elif len(sets) >= SETS_MAX:
                problems.append("%s: FormMark keeps at most %d action sets." % (s["name"], SETS_MAX))
                continue
            else:
                sets.append(s)
            added.append(s["name"])
        _store(sets)
    return {"imported": added, "problems": problems}


def targets(doc, target: str, glyphs: str, selection: str) -> list:
    data = doc.need()
    have = data["masters"][0]["glyphs"]
    if target not in TARGETS:
        raise CommandError("target is selected, current, all or selection.")
    if target == "all":
        return [n for n in data["glyphOrder"] if n in have]
    if target == "selection":
        from app.cmd.commands import selection as saved

        for s in saved.clean(data.get("selections")):
            if s["name"] == selection.strip() and not s.get("glyph"):
                return [g for g in s["glyphs"] if g in have]
        raise CommandError("There is no saved selection of glyphs called %s." % selection)
    picked = list(dict.fromkeys(n for n in re.split(r"[\s,]+", glyphs or "") if n))
    if not picked:
        raise CommandError("No glyph is open." if target == "current" else "Select glyphs first, or choose all glyphs.")
    missing = [n for n in picked if n not in have]
    if missing:
        raise CommandError("There is no glyph %s." % ", ".join(missing[:8]))
    return picked[:1] if target == "current" else picked


def steps_of(set_name: str, steps: str) -> tuple:
    if bool(set_name) == bool(steps):
        raise CommandError("Give a saved action set by name, or steps as JSON, one of the two.")
    if set_name:
        s = find(set_name)
        return s["name"], s["steps"]
    try:
        raw = json.loads(steps)
    except ValueError:
        raise CommandError("steps is not valid JSON.") from None
    return "", clean_set({"name": "Unsaved", "steps": raw})["steps"]


def run_steps(doc, steps: list, names: list, masters: str, master: str) -> dict:
    data = doc.need()
    if masters not in MASTERS:
        raise CommandError("masters is current or all.")
    all_names = [m["name"] for m in data["masters"]]
    current = master or all_names[0]
    if current not in all_names:
        raise CommandError("There is no master %s; the project has %s." % (current, ", ".join(all_names)))
    every = masters == "all"
    work = [s for s in steps if not s.get("off")]
    if not work:
        raise CommandError("Every step is switched off.")
    targets = list(names)
    if not targets and any(slot(registry.resolve(s["command"])) != "font" for s in work):
        raise CommandError("There are no glyphs to act on.")
    report, errors = [], []
    for k, step in enumerate(steps):
        if step.get("off"):
            continue
        entry = registry.resolve(step["command"])
        if not eligible(entry):
            raise CommandError("Step %d: %s cannot be a step." % (k + 1, step["command"]))
        kind = slot(entry)
        own = {p.name for p in entry.params}
        if "all_masters" in own:
            variants = [{"all_masters": every, **({"master": current} if "master" in own else {})}]
        elif "master" in own:
            variants = [{"master": m} for m in (all_names if every else [current])]
        else:
            variants = [{}]
        base = dict(step.get("params") or {})
        if kind == "glyph":
            calls = [{**base, **v, "name": g} for g in targets for v in variants]
        elif kind == "glyphs":
            calls = [{**base, **v, "names": " ".join(targets)} for v in variants] if targets else []
        else:
            calls = [{**base, **v} for v in variants]
        ran = failed = 0
        for params in calls:
            try:
                result = entry.run(doc, **entry.clean(params))
            except (CommandError, ModelError) as exc:
                failed += 1
                if len(errors) < ERRORS_MAX:
                    errors.append({"step": k + 1, "command": entry.name, "glyph": params.get("name", ""), "master": params.get("master", ""), "error": str(exc)})
                continue
            ran += 1
            renamed = result.get("renamed") if isinstance(result, dict) else None
            if isinstance(renamed, dict) and renamed:
                targets = [renamed.get(n, n) for n in targets]
        report.append({"step": k + 1, "command": entry.name, "title": entry.title, "runs": ran, "failed": failed})
    return {"steps": report, "errors": errors, "glyphs": targets}


def changes(doc, paths: list) -> dict:
    have = doc.data["masters"][0]["glyphs"] if doc.data else {}
    glyphs, masters, other = set(), set(), set()
    for p in paths:
        if len(p) >= 4 and p[0] == "masters" and p[2] == "glyphs":
            if p[3] in have:
                glyphs.add(p[3])
            masters.add(p[1])
        elif len(p) >= 2 and p[0] == "masters":
            masters.add(p[1])
            other.add(str(p[2]) if len(p) > 2 else "masters")
        else:
            other.add(str(p[0]))
    names = [m["name"] for m in doc.data["masters"]] if doc.data else []
    return {"changed": len(glyphs), "changedGlyphs": sorted(glyphs)[:400], "masters": [names[i] for i in sorted(masters) if isinstance(i, int) and i < len(names)],
            "other": sorted(other)}


def recorder() -> dict:
    with _lock:
        return {"on": _recorder["on"], "steps": list(_recorder["steps"])}


def record(on: bool, clear: bool = False) -> dict:
    with _lock:
        if clear or (on and not _recorder["on"]):
            _recorder["steps"] = []
        _recorder["on"] = on
        state = {"on": on, "steps": list(_recorder["steps"])}
    events.publish({"type": "actions", "recording": state["on"], "count": len(state["steps"])})
    return state


def note(name: str, params) -> None:
    if not _recorder["on"]:
        return
    entry = registry.resolve(name)
    if not eligible(entry):
        return
    own = placed(entry)
    kept = {k: v for k, v in (params or {}).items() if k not in own and k not in RECORD_DROP}
    try:
        step = clean_step({"command": entry.name, "params": kept})
    except CommandError:
        return
    with _lock:
        if not _recorder["on"]:
            return
        steps = _recorder["steps"]
        if steps and steps[-1] == step:
            return
        if len(steps) >= STEPS_MAX:
            return
        steps.append(step)
        count = len(steps)
    events.publish({"type": "actions", "recording": True, "count": count, "last": entry.title})
