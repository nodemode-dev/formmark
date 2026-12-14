#!/usr/bin/env python3
"""Smoke-run the FormMark MCP server over stdio. Standard library only.

usage: mcp_smoke.py [--root DIR] [--timeout SECONDS]
Starts "./formmark mcp --headless" with a throwaway data folder in which the person has allowed this one client (as the
window's "always allow" would), runs initialize, tools/list, formmark_status,
the project.new tool, formmark_get_doc, the glyph.add tool, formmark_get_doc, formmark_undo and formmark_get_doc,
then closes stdin.
exit 0 every step passed, 1 a step failed, 2 the server could not be started.
"""
import argparse
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading

DEFAULT_TIMEOUT = 60.0
FIXED_TOOLS = ("formmark_status", "formmark_list_commands", "formmark_execute", "formmark_undo", "formmark_redo", "formmark_get_doc")
GLYPH_NAME = "smoke"
ALLOWED_TOOLS = ("cmd_project_new", "cmd_glyph_add", "formmark_undo")
CLIENT = "mcp_smoke"


class Session:
    def __init__(self, command, env, timeout):
        self.timeout = timeout
        self.next_id = 0
        self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)

    def send(self, message):
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def rpc(self, method, params=None):
        self.next_id += 1
        self.send({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params or {}})
        while True:
            box = []
            reader = threading.Thread(target=lambda: box.append(self.proc.stdout.readline()), daemon=True)
            reader.start()
            reader.join(self.timeout)
            if not box or not box[0]:
                raise RuntimeError("no reply to %s within %.0f s" % (method, self.timeout))
            reply = json.loads(box[0])
            if reply.get("id") == self.next_id:
                return reply

    def call(self, name, arguments=None):
        reply = self.rpc("tools/call", {"name": name, "arguments": arguments or {}})
        if "error" in reply:
            raise RuntimeError("%s: %s" % (name, reply["error"].get("message")))
        result = reply["result"]
        data = result.get("structuredContent")
        if data is None:
            texts = [c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"]
            try:
                data = json.loads(texts[0]) if texts else {}
            except ValueError:
                data = {"text": texts[0]}
        if result.get("isError"):
            raise RuntimeError("%s refused: %s" % (name, json.dumps(data)[:300]))
        return data

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(10)
        except (OSError, subprocess.TimeoutExpired):
            self.proc.kill()


def allow_in(folder, client):
    key = secrets.token_urlsafe(32)
    body = {"choice": "ask", "clients": [client], "tools": sorted(ALLOWED_TOOLS)}
    text = json.dumps(body, sort_keys=True, separators=(",", ":"))
    body["seal"] = hmac.new(key.encode("utf-8"), text.encode("utf-8"), hashlib.sha256).hexdigest()
    with open(os.path.join(folder, "agents.key"), "w", encoding="utf-8") as f:
        f.write(key)
    with open(os.path.join(folder, "agents.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(body, indent=2) + "\n")


def glyph_count(doc):
    for holder in (doc, doc.get("doc") if isinstance(doc, dict) else None):
        if isinstance(holder, dict) and isinstance(holder.get("glyphCount"), int):
            return holder["glyphCount"]
    raise RuntimeError("the project summary has no glyph count: %s" % json.dumps(doc)[:300])


def main():
    parser = argparse.ArgumentParser(description="Smoke-run the FormMark MCP server over stdio.")
    parser.add_argument("--root", default=os.getcwd(), help="the FormMark checkout (holds the formmark launcher)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    opts = parser.parse_args()
    launcher = os.path.join(opts.root, "formmark.bat" if os.name == "nt" else "formmark")
    if not os.path.isfile(launcher):
        print("FAIL no formmark launcher at %s; pass --root with the checkout folder" % launcher)
        return 2
    folder = tempfile.mkdtemp(prefix="formmark-smoke-")
    allow_in(folder, CLIENT)
    env = dict(os.environ, FORMMARK_DATA_DIR=folder)
    try:
        session = Session([launcher, "mcp", "--headless"], env, opts.timeout)
    except OSError as err:
        print("FAIL cannot start %s: %s" % (launcher, err))
        return 2
    steps = []
    try:
        info = session.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": CLIENT, "version": "1"}})["result"]
        session.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        steps.append(("initialize", True, "server %s %s" % (info["serverInfo"].get("name"), info["serverInfo"].get("version"))))
        names = [t["name"] for t in session.rpc("tools/list")["result"]["tools"]]
        missing = [n for n in FIXED_TOOLS if n not in names]
        steps.append(("tools/list", not missing, "%d tools%s" % (len(names), "; missing " + ", ".join(missing) if missing else "")))
        make = next((n for n in names if n.endswith("project_new")), None)
        add = next((n for n in names if n.endswith("glyph_add")), None)
        if make is None or add is None:
            raise RuntimeError("no tool for project.new or glyph.add in %s" % ", ".join(names))
        session.call("formmark_status")
        steps.append(("formmark_status", True, "answered"))
        session.call(make, {"kind": "icons", "name": "Smoke"})
        before = glyph_count(session.call("formmark_get_doc"))
        steps.append((make, before == 0, "an icon set with %d glyphs" % before))
        session.call(add, {"name": GLYPH_NAME})
        after = glyph_count(session.call("formmark_get_doc"))
        steps.append((add, after == before + 1, "%d glyphs, then %d" % (before, after)))
        session.call("formmark_undo")
        back = glyph_count(session.call("formmark_get_doc"))
        steps.append(("formmark_undo", back == before, "back to %d" % back))
    except (RuntimeError, KeyError, ValueError, OSError, StopIteration) as err:
        steps.append(("step failed", False, str(err)))
        tail = session.proc.stderr.read(2000) if session.proc.poll() is not None else ""
        if tail:
            print(tail)
    finally:
        session.close()
    bad = 0
    for name, ok, note in steps:
        print("%s %s: %s" % ("PASS" if ok else "FAIL", name, note))
        bad += 0 if ok else 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
