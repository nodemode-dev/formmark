#!/usr/bin/env python3
"""List the live FormMark MCP tools with their required and known arguments. Standard library only.

usage: list_tools.py [--root DIR | --command PROGRAM [ARG ...]] [--filter TEXT] [--json]
Starts the server (default: ROOT/formmark mcp), runs initialize and tools/list and prints one line per tool:
name, a read/write/destructive tag from the annotations, required arguments, argument names.
exit 0 listed, 1 the server answered badly, 2 it could not be started.
"""
import argparse
import json
import os
import subprocess
import sys
import threading

REPLY_TIMEOUT = 60.0


def exchange(proc, message):
    proc.stdin.write(json.dumps(message) + "\n")
    proc.stdin.flush()
    while True:
        box = []
        reader = threading.Thread(target=lambda: box.append(proc.stdout.readline()), daemon=True)
        reader.start()
        reader.join(REPLY_TIMEOUT)
        if not box or not box[0]:
            raise RuntimeError("no reply to %s" % message["method"])
        reply = json.loads(box[0])
        if reply.get("id") == message["id"]:
            return reply


def tag(annotations):
    if annotations.get("readOnlyHint"):
        return "read"
    return "destructive" if annotations.get("destructiveHint") else "write"


def main():
    parser = argparse.ArgumentParser(description="List the live FormMark MCP tools.")
    parser.add_argument("--root", default=os.getcwd(), help="the FormMark checkout")
    parser.add_argument("--command", nargs="+", help="a full server command instead of ROOT/formmark mcp")
    parser.add_argument("--filter", default="", help="keep tools whose name contains this text")
    parser.add_argument("--json", action="store_true", help="print the raw tool list as JSON")
    opts = parser.parse_args()
    if opts.command:
        command = list(opts.command)
    else:
        launcher = os.path.join(opts.root, "formmark.bat" if os.name == "nt" else "formmark")
        if not os.path.isfile(launcher):
            print("no formmark launcher at %s; pass --root or --command" % launcher)
            return 2
        command = [launcher, "mcp"]
    try:
        proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except OSError as err:
        print("cannot start %s: %s" % (command[0], err))
        return 2
    try:
        exchange(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "list_tools", "version": "1"}}})
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        tools = exchange(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})["result"]["tools"]
    except (RuntimeError, KeyError, ValueError, OSError) as err:
        print("the server answered badly: %s" % err)
        return 1
    finally:
        try:
            proc.stdin.close()
            proc.wait(10)
        except (OSError, subprocess.TimeoutExpired):
            proc.kill()
    tools = [t for t in tools if opts.filter in t["name"]]
    if opts.json:
        print(json.dumps(tools, indent=2))
        return 0
    for tool in tools:
        schema = tool.get("inputSchema", {})
        props = list(schema.get("properties", {}))
        print("%s [%s] required=%s args=%s" % (tool["name"], tag(tool.get("annotations", {})), ",".join(schema.get("required", [])) or "-", ",".join(props) or "-"))
    print("%d tools" % len(tools))
    return 0


if __name__ == "__main__":
    sys.exit(main())
