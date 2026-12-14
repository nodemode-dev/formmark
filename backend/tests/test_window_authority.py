"""Window authority and MCP contract checks (kit fix window-authority).

Run from backend/: python -m pytest -q tests
"""
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

APP = "formmark"
ENV = APP.upper()
HEADER = "x-%s-token" % APP
BASE = "http://127.0.0.1:8430"

DATA = Path(tempfile.mkdtemp(prefix="wa-%s-" % APP))
os.environ["%s_DATA_DIR" % ENV] = str(DATA)
os.environ.pop("%s_WINDOW_KEY_STDOUT" % ENV, None)
os.environ.pop("%s_TOKEN" % ENV, None)
CLAIM = "launcher-secret-" + "a" * 32
os.environ["%s_WINDOW_CLAIM" % ENV] = CLAIM
DIST = Path(tempfile.mkdtemp(prefix="wa-dist-"))
(DIST / "index.html").write_text("<html><head><title>t</title></head><body></body></html>", encoding="utf-8")
os.environ["%s_DIST" % ENV] = str(DIST)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

guard = importlib.import_module("app.core.guard")
main = importlib.import_module("app.main")
mcp = importlib.import_module("app.automation.mcp")
forms = importlib.import_module("app.automation.forms")
consent = importlib.import_module("app.services.consent")


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app, base_url=BASE) as c:
        yield c


def window_key() -> str:
    return getattr(guard, "WINDOW_KEY", None) or guard.TOKEN


def agent_key() -> str:
    for name in ("agent.token", "session.token"):
        path = DATA / name
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    raise AssertionError("the engine wrote no key file for outside agents")


def rpc(client, key: str, method: str, params: dict | None = None):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return client.post("/mcp", headers={HEADER: key, "mcp-protocol-version": "2025-11-25"}, content=json.dumps(body))


def test_window_key_never_on_disk(client):
    key = window_key()
    for path in DATA.rglob("*"):
        if path.is_file():
            assert key not in path.read_text(encoding="utf-8", errors="ignore"), path.name


def test_agent_key_differs_from_window_key(client):
    assert agent_key() != window_key()


@pytest.mark.parametrize("path,body", [
    ("/api/agents/choice", {"value": "allowed"}),
    ("/api/agents/blocked", {"blocked": False}),
    ("/api/mcp/bridge/result", {"id": "x" * 16, "result": {"allowed": True, "once": False}}),
])
def test_agent_key_cannot_use_window_routes(client, path, body):
    res = client.post(path, headers={HEADER: agent_key()}, json=body)
    assert res.status_code == 403, res.text
    assert consent.state()["choice"] != "allowed"


def test_agent_key_cannot_read_window_routes(client):
    assert client.get("/api/mcp/bridge/questions", headers={HEADER: agent_key()}).status_code == 403
    assert client.get("/api/agents", headers={HEADER: agent_key()}).status_code == 403


def test_agent_key_reaches_mcp(client):
    res = rpc(client, agent_key(), "tools/list")
    assert res.status_code == 200
    assert res.json()["result"]["tools"]


def test_window_key_still_answers_window_routes(client):
    res = client.post("/api/agents/choice", headers={HEADER: window_key()}, json={"value": "ask"})
    assert res.status_code == 200


@pytest.mark.parametrize("headers", [{}, {"x-%s-claim" % APP: "wrong-" + "x" * 20}])
def test_window_key_is_never_given_without_the_launcher_secret(client, headers):
    if hasattr(guard, "PAGE"):
        guard.PAGE["given"] = False
    res = client.post("/api/window/key", headers=headers)
    assert res.status_code in (401, 403, 404), res.text
    assert window_key() not in res.text


def test_agent_key_cannot_claim_the_window_key(client):
    if hasattr(guard, "PAGE"):
        guard.PAGE["given"] = False
    res = client.post("/api/window/key", headers={HEADER: agent_key(), "x-%s-claim" % APP: CLAIM})
    assert res.status_code in (401, 403, 404), res.text
    assert window_key() not in res.text


def test_built_page_never_carries_the_key(client):
    if hasattr(guard, "PAGE"):
        guard.PAGE["given"] = False
    res = client.get("/")
    assert window_key() not in res.text


def test_window_key_is_claimed_once_with_the_launcher_secret(client):
    guard.PAGE["given"] = False
    first = client.post("/api/window/key", headers={"x-%s-claim" % APP: CLAIM})
    assert first.status_code == 200 and first.json()["key"] == window_key()
    assert client.post("/api/window/key", headers={"x-%s-claim" % APP: CLAIM}).status_code == 409


def test_consent_wait_is_90_seconds():
    assert consent.WAIT == 90.0


def _answer_always(tool: str) -> None:
    question = consent.Question("Some Agent", tool)
    with consent._lock:
        consent._waiting[question.id] = question
    assert consent.answer(question.id, True, True)


def test_always_is_per_tool_never_per_name(client):
    consent.set_choice("ask")
    _answer_always(APP + "_undo")
    state = consent.state()
    assert state["allowedAgents"] == []
    assert state["choice"] == "ask"
    assert consent.allowed_without_asking(APP + "_undo") is True
    assert consent.allowed_without_asking(APP + "_redo") is None
    consent.set_choice("ask")
    assert consent.allowed_without_asking(APP + "_undo") is None


def test_always_is_never_offered_for_execute(client):
    consent.set_choice("ask")
    assert consent.Question("Some Agent", APP + "_execute").always is False
    _answer_always(APP + "_execute")
    assert consent.allowed_without_asking(APP + "_execute") is None
    assert consent.state()["choice"] == "ask"


def test_arguments_that_cannot_be_shown_in_full_are_refused():
    with pytest.raises(consent.Refused):
        consent.plain_arguments({"text": "x" * 5000})
    assert any("y" * 300 in line for line in consent.plain_arguments({"text": "y" * 300}))


def test_every_tool_declares_title_and_four_boolean_hints():
    for tool in mcp.tool_list():
        ann = tool["annotations"]
        assert ann.get("title") and ann["title"] == tool["title"], tool["name"]
        for hint in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"):
            assert isinstance(ann.get(hint), bool), (tool["name"], hint)
        assert not (ann["readOnlyHint"] and ann["destructiveHint"]), tool["name"]
        assert tool["inputSchema"].get("additionalProperties") is False, tool["name"]


def test_undo_and_redo_are_not_destructive():
    tools = {t["name"]: t for t in mcp.tool_list()}
    for name in (APP + "_undo", APP + "_redo"):
        assert tools[name]["annotations"]["destructiveHint"] is False


def test_hint_helper_refuses_bad_declarations():
    with pytest.raises((TypeError, ValueError)):
        forms.hints(title="x", read_only=True, destructive=True, idempotent=True, open_world=False)
    with pytest.raises((TypeError, ValueError)):
        forms.hints(title="x", read_only=None, destructive=False, idempotent=True, open_world=False)
    with pytest.raises(TypeError):
        forms.hints(title="x", read_only=True)


def test_unknown_argument_is_a_tool_error_naming_what_it_takes(client):
    res = rpc(client, agent_key(), "tools/call", {"name": APP + "_get_doc", "arguments": {"nope": 1}})
    body = res.json()
    assert "result" in body, body
    assert body["result"]["isError"] is True
    assert "takes" in body["result"]["content"][0]["text"]


def test_engine_log_hides_query_tokens(tmp_path):
    import logging

    runtime = importlib.import_module("app.core.runtime")
    path = runtime.start_logging(tmp_path)
    try:
        logging.getLogger("uvicorn.error").info('%s - "WebSocket %s" [accepted]', "127.0.0.1:1", "/api/live?token=SECRETKEY123")
    finally:
        runtime.stop_logging()
    text = path.read_text(encoding="utf-8")
    assert "SECRETKEY123" not in text


def test_window_answer_routes_do_not_wait_for_a_worker_thread():
    import inspect

    agents = importlib.import_module("app.routers.agents")
    for name in ("choice", "blocked", "result"):
        assert inspect.iscoroutinefunction(getattr(agents, name)), name


def test_hidden_and_blank_characters_are_shown_as_escapes():
    shown = consent.plain_arguments({"path": "report‮fdp.exe​ㅤ"})[0]
    for code in ("\\u202e", "\\u200b", "\\u3164"):
        assert code in shown
    assert "‮" not in shown and "ㅤ" not in shown
