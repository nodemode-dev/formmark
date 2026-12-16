import json
import re
import threading

from app import __version__
from app.automation import forms, prompts
from app.automation.resources import TEMPLATES
from app.automation import resources as extra
from app.cmd import registry, runner
from app.core import config
from app.doc.model import ModelError
from app.doc.project import project as document
from app.services import consent

MODERN = "2026-07-28"
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
SUPPORTED = (MODERN,) + LEGACY
META_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CAPS = "io.modelcontextprotocol/clientCapabilities"
META_INFO = "io.modelcontextprotocol/serverInfo"
MAX_TEXT = 60000
ICON_URI = "formmark://icon/%s.svg"
RESOURCE_MAX = 2000
SERVER_INFO = {"name": "formmark", "title": "FormMark", "version": __version__}
INSTRUCTIONS = (
    "FormMark keeps one open project, an icon set or a font, whose glyphs are drawn on one grid; a revision number rises with every change. "
    "Start with formmark_status, then read the project with formmark_get_doc and one glyph with cmd_glyph_get. With no project open, "
    "make one with project.new or open one with project.open. formmark_list_commands lists every command with its "
    "parameters; each also has its own cmd_* tool, and formmark_execute runs any of them by name. Every change is one undo step: "
    "formmark_undo and formmark_redo take them back and put them back. A change you make from outside the FormMark window waits "
    "until the person allows it there; if they decline, say what you wanted to do instead of trying again."
)

PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS, INTERNAL = -32700, -32600, -32601, -32602, -32603
UNSUPPORTED_VERSION = -32022
OUTSIDE, TAB, HEADLESS = "outside", "tab", "headless"


class RpcError(Exception):
    def __init__(self, code: int, message: str, data=None):
        super().__init__(message)
        self.code, self.message, self.data = code, message, data


def _obj(props: dict, required=()) -> dict:
    out = {"type": "object", "properties": props, "additionalProperties": False}
    if required:
        out["required"] = list(required)
    return out


def _text(data) -> str:
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT] + '..."truncated"'
    return text


def _result(data, error: bool = False) -> dict:
    out = {"content": [{"type": "text", "text": _text(data)}], "structuredContent": data if isinstance(data, dict) else {"value": data}}
    if error:
        out["isError"] = True
    return out


STEPS = {"steps": {"type": "integer", "minimum": 1, "maximum": 200, "description": "How many steps; 1 when omitted."}}


def t_status(server, a):
    doc = document()
    return _result({
        "app": config.APP_ID,
        "version": __version__,
        "revision": doc.revision,
        "project": doc.data["name"] if doc.data else None,
        "glyphs": len(doc.data["glyphOrder"]) if doc.data else 0,
        "unsaved": doc.dirty,
        "commands": len(registry.commands()),
        "data_folder": str(config.data_dir()),
        "engine": "headless" if server.who == HEADLESS else "running",
        "outside_agents": consent.state()["choice"],
    })


def t_list_commands(server, a):
    items = registry.catalogue()
    word = str(a.get("filter") or "").lower()
    if word:
        items = [i for i in items if word in i["name"].lower() or word in i["title"].lower() or word in i["summary"].lower()]
    by_name = {e.name: e for e in registry.commands()}
    return _result({"total": len(items), "commands": [i | {"tool": forms.tool_name(i["name"]), "writes_files": forms.writes_disk(i["name"]), "example": forms.example(by_name[i["name"]])} for i in items]})


def t_get_doc(server, a):
    return _result(document().snapshot())


def t_execute(server, a):
    return server.run_command(a["command"], a.get("params") or {}, "formmark_execute")


def t_undo(server, a):
    steps = int(a.get("steps", 1))
    server.gate("formmark_undo", "undo the last change" if steps == 1 else "undo the last %d changes" % steps)
    return _result(runner.undo(steps))


def t_redo(server, a):
    steps = int(a.get("steps", 1))
    server.gate("formmark_redo", "redo the last change that was undone" if steps == 1 else "redo the last %d changes that were undone" % steps)
    return _result(runner.redo(int(a.get("steps", 1))))


BATCH_MAX = 500


def t_batch(server, a):
    steps = a.get("steps") or []
    if not isinstance(steps, list) or not steps or len(steps) > BATCH_MAX:
        return _result({"ok": False, "error": "Give steps as a list of 1 to %d objects like {command: 'glyph.add', params: {name: 'a'}}." % BATCH_MAX}, True)
    groups: dict = {}
    for i, s in enumerate(steps):
        if not isinstance(s, dict) or not isinstance(s.get("command"), str):
            return _result({"ok": False, "error": "Step %d needs a command name." % (i + 1)}, True)
        if writes_disk(s["command"]):
            return _result({"ok": False, "error": "Step %d (%s) writes files; run it on its own so the person can see it." % (i + 1, s["command"])}, True)
        entry = registry.resolve(s["command"])
        if entry is None:
            return _result({"ok": False, "error": "Step %d: there is no command %s. formmark_list_commands lists them." % (i + 1, s["command"])}, True)
        if not entry.read_only:
            p = s.get("params") or {}
            target = p.get("name") or p.get("names") or p.get("left") or ""
            groups.setdefault(entry.name, []).append(str(target))
    if groups:
        if len(groups) > consent.LINES_MAX:
            return _result({"ok": False, "error": "A batch can mix at most %d kinds of change so the person can read them; split it." % consent.LINES_MAX}, True)
        lines = tuple(("%s, %d step%s: %s" % (c, len(t), "" if len(t) == 1 else "s", ", ".join(x for x in t if x)))[: consent.LINE_MAX] for c, t in groups.items())
        server.gate("formmark_batch", "run %d commands as one change (one undo step)" % len(steps), lines)
    r = runner.run_batch(steps, str(a.get("label") or "")[:80])
    for c in groups:
        follow(c, {"names": ",".join(n for n in groups[c] if n)})
    return _result(r)


FIXED = [
    ("formmark_status", "Read what this FormMark is: its version, the revision, the open project's name, glyph count and whether it has unsaved changes, how many commands there are, its data folder, whether the window's engine is running, and the person's standing choice for outside agents (ask, allowed or blocked). Call it first.", _obj({}),
     forms.hints(title="Read the app's status", read_only=True, destructive=False, idempotent=True, open_world=False), t_status),
    ("formmark_list_commands", "List the command catalogue: each command's name, title, one-sentence summary, typed parameters, whether it only reads, and the cmd_* tool that runs it. An optional filter keeps the commands whose name, title or summary contains the word.", _obj({"filter": {"type": "string", "maxLength": 80}}),
     forms.hints(title="List the commands", read_only=True, destructive=False, idempotent=True, open_world=False), t_list_commands),
    ("formmark_get_doc", "Read the open project: {open, kind, name, path, dirty, unitsPerEm, ascender, descender, masters, axes, glyphCount, glyphs: [{name, unicodes, width, contours, points, components}], revision, recent, recovery}. open is false when no project is open. The revision rises by one with every change, undo and redo included.", _obj({}),
     forms.hints(title="Read the project", read_only=True, destructive=False, idempotent=True, open_world=False), t_get_doc),
    ("formmark_execute",
     "Run any command by name with a JSON object of its parameters, for example {command: 'glyph.add', params: {name: 'A'}}. formmark_list_commands gives the names and parameters. Returns {ok, command, result, revision}. Prefer the command's own cmd_* tool, whose hints say what it changes.",
     _obj({"command": {"type": "string", "maxLength": 120}, "params": {"type": "object"}}, ["command"]),
     forms.hints(title="Run a command by name", read_only=False, destructive=True, idempotent=False, open_world=False), t_execute),
    ("formmark_batch",
     "Run many commands as one change: one undo step and one question to the person, who sees each kind of change and what it touches. Steps are {command, params} like formmark_execute takes, up to 500; reads may be mixed in. If any step fails, nothing in the batch is changed and the error names the step. Commands that write files cannot be batched. Returns {ok, steps, results, revision}.",
     _obj({"steps": {"type": "array", "maxItems": BATCH_MAX, "items": {"type": "object"}}, "label": {"type": "string", "maxLength": 80}}, ["steps"]),
     forms.hints(title="Run commands as one change", read_only=False, destructive=True, idempotent=False, open_world=False), t_batch),
    ("formmark_undo", "Undo the last changes, one step per command. Returns {revision, labels, label}: the new revision and the titles of the commands taken back, newest first. Nothing to undo answers an empty labels list.", _obj(STEPS),
     forms.hints(title="Undo the last changes", read_only=False, destructive=False, idempotent=False, open_world=False), t_undo),
    ("formmark_redo", "Redo changes that formmark_undo took back, one step each. A new change after an undo empties what can be redone. Returns {revision, labels, label}.", _obj(STEPS),
     forms.hints(title="Redo undone changes", read_only=False, destructive=False, idempotent=False, open_world=False), t_redo),
]

_tools_cache: list | None = None
_lock = threading.Lock()


def tool_list() -> list:
    global _tools_cache
    with _lock:
        if _tools_cache is None:
            fixed = [{"name": n, "title": a["title"], "description": d, "inputSchema": s, "annotations": a} for n, d, s, a, _ in FIXED]
            _tools_cache = sorted(fixed, key=lambda t: t["name"]) + forms.command_tools()
        return _tools_cache


def tool_names() -> list[str]:
    return [t["name"] for t in tool_list()]


def read_only_names() -> list[str]:
    return [t["name"] for t in tool_list() if t["annotations"]["readOnlyHint"]]


writes_disk = forms.writes_disk
HINTS = (
    (re.compile(r"no project is open|open a project", re.I), "Open or make a project first: cmd_project_open with an absolute path, or cmd_project_new."),
    (re.compile(r"there is no glyph", re.I), "Read the glyph names with cmd_agent_glyphs, or add the glyph with cmd_glyph_add."),
    (re.compile(r"there is no command", re.I), "Find the command with formmark_list_commands and a filter word."),
    (re.compile(r"master", re.I), "Read the master names with cmd_agent_metrics."),
    (re.compile(r"unsaved", re.I), "Save with cmd_project_save, or pass discard true if the person agreed to lose the changes."),
)


def fix_hint(name: str, tool: dict, error: str) -> str:
    for pattern, hint in HINTS:
        if pattern.search(error):
            return hint
    command = forms.command_of(name)
    entry = registry.resolve(command) if command else None
    if entry is not None:
        return "%s Example: %s" % (forms.takes(tool["inputSchema"]), json.dumps(forms.example(entry)["params"]))
    return forms.takes(tool["inputSchema"])


def follow(command: str, params: dict) -> None:
    from app.doc import events

    names = []
    for key in ("name", "names", "glyph"):
        v = (params or {}).get(key)
        if isinstance(v, str):
            names += [n for n in re.split(r"[\s,]+", v) if n]
    events.publish({"type": "agent", "command": command, "glyphs": names[:50]})


class Server:
    def __init__(self, who: str = OUTSIDE, client: str = ""):
        self.who = who
        self.client = client
        self.legacy = False
        self.handlers = {n: h for n, _, _, _, h in FIXED}

    def gate(self, tool: str, what: str = "", lines: tuple = (), disk: bool = False) -> None:
        if disk:
            if self.who == HEADLESS:
                raise consent.Refused("This writes files, and FormMark is not open, so nobody can allow it. Ask the person to start the app, or to run it from FormMark's command line themselves.")
            consent.ask(self.client or "an agent tab", tool, what, lines, every_time=True)
            return
        if self.who == TAB:
            if consent.allowed_without_asking(tool) is False:
                raise consent.Refused("The person has blocked agents in FormMark. Nothing was changed.")
            return
        if self.who == HEADLESS:
            standing = consent.allowed_without_asking(tool)
            if standing is True:
                return
            if standing is False:
                raise consent.Refused("The person has blocked outside agents in FormMark. Nothing was changed.")
            raise consent.Refused("FormMark is not open, so nobody can allow this change. Ask the person to start the app, then try again; reading works without it.")
        consent.ask(self.client, tool, what, lines)

    def run_command(self, name: str, params, tool: str) -> dict:
        entry = registry.resolve(name)
        if entry is None:
            return _result({"ok": False, "error": "There is no command %s. formmark_list_commands lists them." % name}, True)
        if entry.window_only:
            return _result({"ok": False, "error": entry.window_only_refusal(), "refused": True, "window_only": True}, True)
        disk = writes_disk(entry.name)
        if entry.name == "script.run":
            from app.scripting import engine as scripts

            asked, what, lines = scripts.review(entry.clean(params), self.client or "an agent tab")
            self.gate(tool, what, lines, True)
            scripts.set_client(self.client or "an agent tab")
            try:
                r = runner.run(name, asked)
            finally:
                scripts.set_client("")
            return _result(r, not r["ok"] or r["result"].get("state") == "error")
        if not entry.read_only or disk:
            clean = entry.clean(params)
            self.gate(tool, consent.plain_command(entry.title, entry.name), consent.plain_arguments(clean) if self.who == OUTSIDE or disk else (), disk)
        r = runner.run(name, params)
        if r["ok"] and not entry.read_only:
            follow(entry.name, params)
        return _result(r, not r["ok"])

    def capabilities(self) -> dict:
        return {"tools": {"listChanged": False}, "resources": {"listChanged": False}, "prompts": {"listChanged": False}}

    def resources(self) -> list:
        r = runner.run("project.info", {})
        doc = r.get("result") or {}
        if not r.get("ok") or doc.get("kind") != "icons":
            return []
        names = [g["name"] if isinstance(g, dict) else g for g in (doc.get("glyphs") or doc.get("glyphOrder") or [])]
        return [{"uri": ICON_URI % n, "name": n, "title": "Icon %s as SVG" % n, "mimeType": "image/svg+xml"} for n in names[:RESOURCE_MAX]]

    def read_resource(self, params: dict) -> dict:
        uri = params.get("uri") if isinstance(params, dict) else None
        try:
            more = extra.read(uri or "")
        except (LookupError, ValueError, ModelError) as err:
            raise RpcError(INVALID_PARAMS, str(err)) from None
        if more is not None:
            return {"contents": [more]}
        found = re.match(r"^formmark://icon/(.+)\.svg$", uri or "")
        library = re.match(r"^formmark://library/([^/]+)/(.+)\.svg$", uri or "")
        if library:
            try:
                r = runner.run("library.get_svg", {"icon": "%s:%s" % library.groups(), "format": "svg"})
            except registry.CommandError as err:
                raise RpcError(INVALID_PARAMS, str(err)) from None
            return {"contents": [{"uri": uri, "mimeType": "image/svg+xml", "text": r["result"]["text"]}]}
        if not found:
            raise RpcError(INVALID_PARAMS, "FormMark's resources are " + ", ".join(t["uriTemplate"] for t in TEMPLATES) + ".")
        r = runner.run("icon.svg", {"name": found.group(1)})
        if not r.get("ok"):
            raise RpcError(INVALID_PARAMS, r.get("error") or "The icon could not be read.")
        return {"contents": [{"uri": uri, "mimeType": "image/svg+xml", "text": r["result"]["svg"]}]}

    def meta_check(self, params: dict, era_hint: str) -> str:
        meta = params.get("_meta") if isinstance(params, dict) else None
        version = meta.get(META_VERSION) if isinstance(meta, dict) else None
        if version is None:
            if self.legacy or era_hint in LEGACY:
                return "legacy"
            raise RpcError(INVALID_PARAMS, "Missing _meta %s. Send server/discover first, or initialize for the earlier lifecycle." % META_VERSION)
        if version not in SUPPORTED:
            raise RpcError(UNSUPPORTED_VERSION, "Unsupported protocol version.", {"supported": list(SUPPORTED), "requested": version})
        if META_CAPS not in meta and version == MODERN:
            raise RpcError(INVALID_PARAMS, "Missing _meta %s." % META_CAPS)
        return "modern" if version == MODERN else "legacy"

    def initialize(self, params: dict) -> dict:
        wanted = (params or {}).get("protocolVersion")
        version = wanted if wanted in LEGACY else LEGACY[0]
        self.legacy = True
        info = (params or {}).get("clientInfo")
        if not self.client and isinstance(info, dict) and isinstance(info.get("name"), str):
            self.client = info["name"][: consent.NAME_MAX]
        return {"protocolVersion": version, "capabilities": self.capabilities(), "serverInfo": SERVER_INFO, "instructions": INSTRUCTIONS}

    def discover(self) -> dict:
        return {"resultType": "complete", "supportedVersions": list(SUPPORTED), "capabilities": self.capabilities(), "_meta": {META_INFO: SERVER_INFO}, "instructions": INSTRUCTIONS, "ttlMs": 60000, "cacheScope": "public"}

    def call_tool(self, params: dict) -> dict:
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            raise RpcError(INVALID_PARAMS, "tools/call needs a tool name.")
        name = params["name"]
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            raise RpcError(INVALID_PARAMS, "Tool arguments must be an object.")
        tool = next((t for t in tool_list() if t["name"] == name), None)
        if tool is None:
            raise RpcError(INVALID_PARAMS, "Unknown tool: %s. formmark_list_commands lists the commands; formmark_execute runs any of them by name." % name)
        bad = forms.validate(args, tool["inputSchema"])
        if bad:
            return _result({"ok": False, "error": "%s %s" % (bad, forms.takes(tool["inputSchema"]))}, True)
        try:
            handler = self.handlers.get(name)
            if handler is not None:
                return handler(self, args)
            return self.run_command(forms.command_of(name) or "", args, name)
        except consent.Refused as err:
            return _result({"ok": False, "error": str(err), "refused": True}, True)
        except (LookupError, registry.CommandError, ModelError) as err:
            return _result({"ok": False, "error": str(err), "fix": fix_hint(name, tool, str(err))}, True)
        except Exception as err:
            return _result({"ok": False, "error": "FormMark could not finish %s (%s: %s). Nothing was changed if it was a change; check the arguments against the example, then try again." % (name, type(err).__name__, err), "fix": fix_hint(name, tool, str(err))}, True)

    def dispatch(self, method: str, params: dict, era: str) -> dict:
        lists = {"tools/list": "tools", "resources/list": "resources", "resources/templates/list": "resourceTemplates", "prompts/list": "prompts"}
        if method in lists:
            found = {"tools/list": tool_list, "resources/list": self.resources, "resources/templates/list": lambda: TEMPLATES, "prompts/list": prompts.listing}[method]
            out = {lists[method]: found()}
            if era == "modern":
                out.update({"ttlMs": 60000, "cacheScope": "public"})
            return out
        if method == "tools/call":
            return self.call_tool(params)
        if method == "resources/read":
            return self.read_resource(params)
        if method == "prompts/get":
            try:
                return prompts.get(str((params or {}).get("name") or ""), (params or {}).get("arguments") or {})
            except (LookupError, ValueError) as err:
                raise RpcError(INVALID_PARAMS, str(err)) from None
        raise RpcError(METHOD_NOT_FOUND, "Method not found: %s." % method)

    def handle(self, msg, era_hint: str = "") -> dict | None:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return {"jsonrpc": "2.0", "id": None, "error": {"code": INVALID_REQUEST, "message": "Not a JSON-RPC 2.0 message."}}
        method = msg.get("method")
        has_id = "id" in msg and msg["id"] is not None
        if not isinstance(method, str):
            return None if "result" in msg or "error" in msg else {"jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": INVALID_REQUEST, "message": "A request needs a method."}}
        if not has_id:
            return None
        rid = msg["id"]
        params = msg.get("params") or {}
        try:
            if method == "initialize":
                result = self.initialize(params)
            elif method == "server/discover":
                meta = params.get("_meta") if isinstance(params, dict) else None
                if isinstance(meta, dict) and META_VERSION in meta and meta[META_VERSION] not in SUPPORTED:
                    raise RpcError(UNSUPPORTED_VERSION, "Unsupported protocol version.", {"supported": list(SUPPORTED), "requested": meta[META_VERSION]})
                result = self.discover()
            elif method == "ping":
                result = {}
            else:
                era = self.meta_check(params, era_hint)
                result = self.dispatch(method, params, era)
                if era == "modern":
                    result.setdefault("resultType", "complete")
                    result.setdefault("_meta", {})[META_INFO] = SERVER_INFO
            return {"jsonrpc": "2.0", "id": rid, "result": result}
        except RpcError as err:
            error = {"code": err.code, "message": err.message}
            if err.data is not None:
                error["data"] = err.data
            return {"jsonrpc": "2.0", "id": rid, "error": error}
        except Exception as err:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": INTERNAL, "message": "%s: %s" % (type(err).__name__, err)}}

    def handle_text(self, text: str, era_hint: str = "") -> str | None:
        try:
            msg = json.loads(text)
        except ValueError:
            return json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": PARSE_ERROR, "message": "Parse error."}})
        if isinstance(msg, list):
            out = [r for r in (self.handle(m, era_hint) for m in msg) if r is not None]
            return json.dumps(out) if out else None
        reply = self.handle(msg, era_hint)
        return json.dumps(reply, separators=(",", ":")) if reply is not None else None
