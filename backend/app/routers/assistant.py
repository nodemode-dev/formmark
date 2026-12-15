import asyncio
import json
import re
import secrets
import threading

from fastapi import APIRouter, Body, HTTPException

from app.automation import forms
from app.cmd import registry, runner
from app.services import providers

router = APIRouter(tags=["assistant"])
KEPT = 8
STEPS = 16
RESULT_MAX = 20000
WINDOW_ID = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
LIST, RUN, WINDOW = "list_commands", "run_command", "run_window_command"
SYSTEM = ("You are the Assistant inside FormMark, the Form family's icon and font studio: icons and glyphs drawn on one grid, a searchable "
          "icon library, icon sets, icon fonts and OpenType fonts. You act only through your tools. list_commands names FormMark's engine "
          "commands with their parameters and the window's own commands; run_command runs one engine command on the project open in the "
          "window, where the person sees every change and can undo it; run_window_command runs one of the window's commands, the ones its "
          "menus and shortcuts run. Commands that write files, and commands that open, close or replace the project, are not offered: say "
          "the person can run those from the menus. Use a tool only when the person asks for that action. Answer in short, plain sentences "
          "and say which commands you ran.")
TOOLS = [
    {"name": LIST, "description": "List FormMark's engine commands (name, title, summary, parameters) and the window's commands (id, title, summary).",
     "schema": {"type": "object", "properties": {}}},
    {"name": RUN, "description": "Run one FormMark engine command on the open project. Returns its result as JSON.",
     "schema": {"type": "object", "properties": {"name": {"type": "string", "description": "The command's name, for example glyph.new."},
                                                 "params": {"type": "object", "description": "The command's parameters, as list_commands gives them."}},
                "required": ["name"]}},
    {"name": WINDOW, "description": "Run one of the FormMark window's own commands, by id, as its menus and shortcuts do.",
     "schema": {"type": "object", "properties": {"id": {"type": "string", "description": "The window command's id, for example view.home."}}, "required": ["id"]}},
]
_talks: dict[str, dict] = {}
_lock = threading.Lock()


def _view(data: dict, assistant: dict) -> dict:
    return {"providers": data, "assistant": assistant, "keys": providers.key_views(data), "kept": providers.where_kept(),
            "presets": [{"id": p.id, "name": p.name, "base_url": p.base_url, "local": p.local} for p in providers.PRESETS]}


@router.get("/providers")
async def read() -> dict:
    return await asyncio.to_thread(lambda: _view(*providers.stored()))


@router.put("/providers")
async def write(body: dict = Body(...)) -> dict:
    data, assistant = providers.stored()
    patch: dict = {}
    if "providers" in body:
        data = providers.normalised(body["providers"])
        try:
            providers.check(data)
        except providers.ProviderError as exc:
            raise HTTPException(400, str(exc)) from None
        patch["providers"] = data
    if isinstance(body.get("assistant"), dict):
        assistant = {"enabled": bool(body["assistant"].get("enabled"))}
        patch["assistant"] = assistant
    if patch:
        providers.set_sections(patch)
    return await asyncio.to_thread(_view, data, assistant)


@router.post("/providers/key")
async def set_key(body: dict = Body(...)) -> dict:
    data, assistant = providers.stored()
    if not providers.find(data, str(body.get("id") or "")):
        raise HTTPException(404, "There is no such provider.")
    try:
        if body.get("key"):
            await asyncio.to_thread(providers.key_set, str(body["id"]), str(body["key"]))
        else:
            await asyncio.to_thread(providers.key_clear, str(body["id"]))
    except providers.ProviderError as exc:
        raise HTTPException(400, str(exc)) from None
    return await asyncio.to_thread(_view, data, assistant)


@router.post("/providers/models")
async def list_models(body: dict = Body(...)) -> dict:
    data, _ = providers.stored()
    p = providers.find(data, str(body.get("id") or ""))
    if p is None:
        raise HTTPException(404, "There is no such provider.")
    try:
        return {"models": await asyncio.to_thread(providers.models, p)}
    except providers.ProviderError as exc:
        raise HTTPException(502, str(exc)) from None


@router.post("/providers/answers")
async def answers(body: dict = Body(...)) -> dict:
    data, _ = providers.stored()
    p = providers.find(data, str(body.get("id") or ""))
    if p is None:
        raise HTTPException(404, "There is no such provider.")
    return {"id": p["id"], "address": p["base_url"], "answers": await asyncio.to_thread(providers.answers, p)}


def offered(entry) -> bool:
    if forms.writes_disk(entry.name):
        return False
    return not (entry.session and (entry.destructive or entry.name.startswith("project.")) and not entry.read_only)


def _catalogue(window: list[dict]) -> str:
    engine = [{"name": c.name, "title": c.title, "summary": c.summary, "params": [p.entry() for p in c.params]} for c in registry.commands() if offered(c)]
    return json.dumps({"engine": engine, "window": window})


def _window(raw: object) -> list[dict]:
    out = []
    for w in raw if isinstance(raw, list) else []:
        if isinstance(w, dict) and WINDOW_ID.match(str(w.get("id") or "")):
            out.append({"id": w["id"], "title": str(w.get("title") or w["id"])[:120], "summary": str(w.get("summary") or "")[:400]})
    return out[:300]


def _run(call: dict, ran: list[str]) -> str:
    name = str(call["args"].get("name") or "")
    entry = registry.resolve(name)
    if entry is None:
        return f"There is no engine command called {name}."
    if not offered(entry):
        return f"{entry.title} ({name}) is not offered to the Assistant; the person can run it from FormMark's menus."
    params = call["args"].get("params")
    try:
        result = runner.run(name, params if isinstance(params, dict) else {})
    except (LookupError, registry.CommandError) as exc:
        ran.append(f"{entry.title} did not run: {exc}")
        return f"{name} did not run: {exc}"
    ran.append(f"Ran {entry.title}.")
    return json.dumps(result, default=str)[:RESULT_MAX]


def _advance(talk: dict) -> dict:
    convo: providers.Conversation = talk["convo"]
    ran: list[str] = []
    for _ in range(STEPS):
        text, calls = convo.step()
        here, there = [], []
        for c in calls:
            if c["name"] == LIST:
                here.append((c, _catalogue(talk["window"])))
            elif c["name"] == RUN:
                here.append((c, _run(c, ran)))
            elif c["name"] == WINDOW and str(c["args"].get("id") or "") in talk["ids"]:
                there.append(c)
            else:
                here.append((c, f"There is no window command {c['args'].get('id') or c['name']}."))
        if there:
            convo.pending = here
            return {"text": text, "calls": [{"id": c["id"], "command": str(c["args"]["id"])} for c in there], "ran": ran}
        if not here:
            return {"text": text, "calls": [], "ran": ran}
        convo.answer(here)
    return {"text": "", "calls": [], "ran": ran, "stopped": True}


def _keep(talk: dict) -> str:
    sid = secrets.token_urlsafe(12)
    with _lock:
        _talks[sid] = talk
        for old in list(_talks)[:-KEPT]:
            del _talks[old]
    return sid


@router.post("/assistant")
async def ask(body: dict = Body(...)) -> dict:
    """One turn of a conversation. The window sends a question with its own command list, or the results of the window commands
    the model asked for; the engine runs engine commands itself and answers with the model's text and the window commands to run."""
    data, assistant = providers.stored()
    if not assistant["enabled"]:
        raise HTTPException(409, "The Assistant is off. Turn it on in Preferences, Providers.")
    p = providers.find(data)
    if p is None:
        raise HTTPException(409, "Choose a provider in Preferences, Providers.")
    sid = str(body.get("session") or "")
    try:
        if sid:
            with _lock:
                talk = _talks.get(sid)
            if talk is None:
                raise HTTPException(410, "That conversation has ended; ask again.")
            convo: providers.Conversation = talk["convo"]
            results = [r for r in body.get("results") or [] if isinstance(r, dict)]
            convo.answer(convo.pending + [({"id": str(r.get("id") or "")}, str(r.get("text") or "")[:RESULT_MAX]) for r in results])
            convo.pending = []
        else:
            question = str(body.get("question") or "").strip()
            if not question:
                raise HTTPException(400, "Ask the Assistant something first.")
            window = _window(body.get("window"))
            talk = {"convo": providers.Conversation(p, SYSTEM, question[:RESULT_MAX], TOOLS), "window": window, "ids": {w["id"] for w in window}}
            sid = _keep(talk)
        step = await asyncio.to_thread(_advance, talk)
    except providers.ProviderError as exc:
        raise HTTPException(502, str(exc)) from None
    return {"session": sid, **step, "provider": p["name"], "model": p["model"]}
