import json
import re

from app.cmd import registry

PREFIX = "cmd_"
TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "object": dict, "array": list}


def tool_name(command: str) -> str:
    return PREFIX + command.replace(".", "_").replace("-", "_")


def command_of(tool: str) -> str | None:
    if not tool.startswith(PREFIX):
        return None
    for entry in registry.commands():
        if tool_name(entry.name) == tool:
            return entry.name
    return None


def hints(*, title: str, read_only: bool, destructive: bool, idempotent: bool, open_world: bool) -> dict:
    given = {"readOnlyHint": read_only, "destructiveHint": destructive, "idempotentHint": idempotent, "openWorldHint": open_world}
    for name, value in given.items():
        if not isinstance(value, bool):
            raise TypeError("The tool %r declares %s as %r; every hint is true or false." % (title, name, value))
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Every tool needs a human title.")
    if read_only and destructive:
        raise ValueError("The tool %r is declared read-only and destructive; it cannot be both." % title)
    return {"title": title, **given}


def command_hints(entry) -> dict:
    destructive = (not entry.read_only) if entry.destructive is None else entry.destructive
    idempotent = entry.read_only if entry.idempotent is None else entry.idempotent
    return hints(title=entry.title, read_only=entry.read_only, destructive=destructive, idempotent=idempotent, open_world=False)


DISK = ("build.", "export.icons", "export.sfd", "export.bdf", "export.eot", "export.ufo", "export.glyphs", "export.vfj", "project.save", "project.save_as", "project.pack", "library.export", "library.backup", "library.restore",
        "script.run", "script.save", "script.delete", "export.batch", "export.profiles_save", "export.profiles_delete", "actions.export")
READS_ONLY = ("build.validate", "build.hinters", "build.verify")
SAMPLES = {
    "name": "A", "names": "A B C", "glyph": "A", "left": "T", "right": "o", "pairs": "T o, A V", "kind": "font",
    "svg_path": "M100 0 L300 700 L500 0 Z", "points": "100,0 300,700 500,0", "svg": "<svg viewBox=\"0 0 24 24\"><path d=\"M4 4h16v16H4z\"/></svg>",
    "path": "/Users/me/Fonts/Sample.fmark", "icon": "lucide:arrow-left", "query": "arrow", "text": "Hamburgefonstiv",
    "group": "public.kern1.O", "axis": "wght", "tag": "wght", "code": "languagesystem DFLT dflt;", "value": "1", "unicodes": "0041",
    "anchors": "[]", "guidelines": "[]", "components": "[{\"base\": \"A\"}]", "colours": "[\"#111111\", \"#e0a800\"]", "colour": "#e0a800",
    "base": "A", "new_name": "A.alt", "old": "#111111", "new": "#e0a800", "field": "familyName", "font": "Helvetica",
    "source": "Regular", "target": "Bold", "set": "lucide", "sets": "lucide, tabler", "id": "my-set", "folder": "/Users/me/Exports",
    "paths": "/Users/me/Fonts/Build", "corner": "corner.round", "layer": "A.brace.wght_500", "side": "left",
    "steps": "[{\"command\": \"path.remove_overlap\", \"params\": {}}, {\"command\": \"path.correct_direction\", \"params\": {}}]",
    "profiles": "Web release", "outputs": "otf, ttf, woff2",
}
LIKE = re.compile(r"\blike ([^.;]+?)(?: or [^.;]+)?(?:[.;]|$)")
FIRST = re.compile(r"^(\w+)(?:,| or) ")


def _sample(p) -> str:
    if p.name in SAMPLES:
        return SAMPLES[p.name]
    found = LIKE.search(p.summary or "")
    if found:
        return found.group(1).strip()
    first = FIRST.match(p.summary or "")
    return first.group(1) if first else "value"


def writes_disk(name: str) -> bool:
    return any(name == d or (d.endswith(".") and name.startswith(d)) for d in DISK) and name not in READS_ONLY


def example(entry) -> dict:
    params = {}
    for p in entry.params:
        if not p.required:
            continue
        if p.type == "boolean":
            params[p.name] = True
        elif p.type in ("integer", "number"):
            params[p.name] = 24 if "grid" in p.name else 100
        else:
            params[p.name] = _sample(p)
    return {"command": entry.name, "params": params}


def command_tools() -> list[dict]:
    out = []
    for entry in registry.commands():
        if entry.name == "script.run":
            note = " Runs Python code with the person's rights, so the person is asked every time, even from a FormMark tab, with the script open in the window's Scripting panel; one undo step."
        elif writes_disk(entry.name):
            note = " Writes files on disk, so the person is asked first with every argument shown, even from a FormMark tab."
        elif entry.read_only:
            note = " Only reads."
        elif entry.session:
            note = " Replaces or saves the open project as a whole and is not an undo step. An outside agent waits for the person to allow it in the window."
        else:
            note = " Changes the project; one undo step. An outside agent waits for the person to allow it in the window."
        out.append({
            "name": tool_name(entry.name),
            "title": entry.title,
            "description": entry.summary + note + " Example arguments: %s" % json.dumps(example(entry)["params"]),
            "inputSchema": entry.schema(),
            "annotations": command_hints(entry),
        })
    return out


def takes(schema: dict) -> str:
    props = sorted(schema.get("properties", {}))
    required = schema.get("required", [])
    if not props:
        return "This tool takes no arguments."
    words = "This tool takes %s." % ", ".join(props)
    return words + (" Required: %s." % ", ".join(required) if required else "")


def validate(args: dict, schema: dict) -> str:
    props = schema.get("properties", {})
    for name in schema.get("required", []):
        if name not in args:
            return "Missing required argument %s." % name
    if schema.get("additionalProperties") is False:
        extra = sorted(set(args) - set(props))
        if extra:
            return "Unknown argument %s." % ", ".join(extra)
    for name, value in args.items():
        kind = (props.get(name) or {}).get("type")
        if kind is None:
            continue
        if kind != "boolean" and isinstance(value, bool) or not isinstance(value, TYPES.get(kind, object)):
            return "Argument %s must be a %s." % (name, kind)
        limit = props[name].get("maxLength")
        if limit and isinstance(value, str) and len(value) > limit:
            return "Argument %s is at most %d characters." % (name, limit)
        low = props[name].get("minimum")
        if low is not None and isinstance(value, (int, float)) and value < low:
            return "Argument %s is at least %s." % (name, low)
        high = props[name].get("maximum")
        if high is not None and isinstance(value, (int, float)) and value > high:
            return "Argument %s is at most %s." % (name, high)
    return ""
