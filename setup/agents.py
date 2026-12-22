#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "skills")
MIRRORS = {".claude/skills": os.path.join(ROOT, ".claude", "skills"), ".agents/skills": os.path.join(ROOT, ".agents", "skills")}
SKIP_DIRS = {"__pycache__", "node_modules", ".git"}
SKIP_FILES = {".DS_Store"}
RESERVED = ("anthropic", "claude")
TAG = re.compile(r"</?[A-Za-z][^>]*>")
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
LAUNCHER = "formmark"
DISPLAY = "FormMark"
SERVER = "formmark"
APP = "formmark"
USE_SKILLS = ("formmark-driving", "formmark-type-design", "formmark-icon-design")
BACKEND = os.path.join(ROOT, "backend")
ENGINE = os.path.join(BACKEND, "formmark_engine.py")
MCP_STDIO = os.path.join(ROOT, "setup", "mcp")
MANIFEST = os.path.join(ROOT, "agents", "manifest.json")
MANIFEST_REL = "agents/manifest.json"
REFERENCE_REL = "skills/formmark-driving/references/command-catalogue.md"
REFERENCE = os.path.join(ROOT, *REFERENCE_REL.split("/"))
DOCK_DIR = os.path.join(ROOT, "frontend", "src", "dock")
DOCK_DIR_REL = "frontend/src/dock"
DOCK_MANIFEST = os.path.join(DOCK_DIR, "MANIFEST.json")
LOOKUP_REL = "backend/app/services/agent_lookup.py"
LOOKUP_HASHES = {"1.0.0": "252ea9bb9419d4990f174f91914f09800497bc69e98f849f5643bbf4217cc3f3", "1.0.1": "62667f9b68b7d101e1896ce617240424e33b7e498c560bc79d45f0ab26c77d51", "1.0.2": "9035a947a4b9c0e2ced96b27fec7f95f971467d27d344c41cef1543423f72194", "1.1.0": "313fcd40541199c920314516026a0b225aeb4915e9a5dc26bf51d1ba05f1da8e", "1.2.0": "83cce4f6826747d70ade7f0340e69602187ca27b8e386e0f913ac06b5bfd911b"}
DOCK = {"positions": ["bottom", "right"], "tabs": ["terminal", "chat", "claude-code", "codex", "opencode", "grok-build", "cursor", "antigravity", "ollama", "assistant", "outside-agents"]}
EXTENSIONS = None
VENV_PYTHON_NT = os.path.join(BACKEND, "venv", "Scripts", "python.exe")


def server_command():
    if os.name == "nt":
        return VENV_PYTHON_NT, [ENGINE, "mcp"]
    return os.path.join(ROOT, LAUNCHER), ["mcp"]


LAUNCH, ARGS = server_command()
CLAUDE_BIN = "FORMMARK_CLAUDE_BIN"


def files_under(base):
    found = {}
    if not os.path.isdir(base):
        return found
    for folder, dirs, names in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(names):
            if name in SKIP_FILES or name.endswith(".pyc"):
                continue
            full = os.path.join(folder, name)
            found[os.path.relpath(full, base).replace(os.sep, "/")] = full
    return found


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def is_bad_char(cp):
    return cp in (0x2013, 0x2014, 0xFE0F) or 0x1F000 <= cp <= 0x1FAFF or 0x2600 <= cp <= 0x27BF


def frontmatter(text):
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return None
    values = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return values
        found = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if found:
            value = found.group(2).strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            values[found.group(1)] = value
    return None


def mcp_tools():
    if not os.path.isfile(ENGINE):
        raise OSError("backend/formmark_engine.py is missing")
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "formmark-agents", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    ]
    feed = "".join(json.dumps(r) + "\n" for r in requests)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    done = subprocess.run([sys.executable, ENGINE, "mcp", "--headless"], cwd=BACKEND, input=feed, capture_output=True, text=True, encoding="utf-8", timeout=120, env=env)
    for line in done.stdout.splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if isinstance(message, dict) and message.get("id") == 2:
            if "error" in message:
                raise ValueError(f"tools/list failed: {message['error']}")
            return message.get("result", {}).get("tools", [])
    raise ValueError(f"the MCP server gave no tool list (exit {done.returncode}): {done.stderr.strip()[-400:]}")


def catalogue():
    if BACKEND not in sys.path:
        sys.path.insert(0, BACKEND)
    from app.cmd.registry import catalogue as listing

    return listing()


def skill_list():
    found = []
    if not os.path.isdir(SOURCE):
        return found
    for skill in sorted(d for d in os.listdir(SOURCE) if os.path.isfile(os.path.join(SOURCE, d, "SKILL.md"))):
        inner = os.path.join(SOURCE, skill, "sub-skills")
        subs = []
        if os.path.isdir(inner):
            subs = sorted(d for d in os.listdir(inner) if os.path.isfile(os.path.join(inner, d, "SUB-SKILL.md")))
        found.append({"name": skill, "sub_skills": subs})
    return found


def http_route():
    for _rel, full in files_under(os.path.join(BACKEND, "app")).items():
        if full.endswith(".py") and re.search(r"""["']/mcp["']""", read_bytes(full).decode("utf-8", "replace")):
            return True
    return False


def own_tool(command):
    if BACKEND not in sys.path:
        sys.path.insert(0, BACKEND)
    from app.automation.forms import tool_name

    return tool_name(command)


def dispatch_of(tools, commands):
    names = {t["name"] for t in tools}
    out = []
    for tool in tools:
        props = (tool.get("inputSchema") or {}).get("properties") or {}
        reaches = len([c for c in commands if own_tool(c["name"]) not in names])
        if "command" in props and reaches:
            out.append({"tool": tool["name"], "reaches": reaches})
    return out


def packaged_launch():
    folder = ((load_json("src-tauri/tauri.conf.json", []) or {}).get("bundle") or {}).get("resources") or {}
    named = re.search(r"--name (\S+)", read_text("setup/freeze_backend") or "")
    ready = re.search(r"^    engine_start\.prepare\(\)$", read_text(f"backend/{os.path.basename(ENGINE)}") or "", re.M)
    return {"binary": named.group(1), "args": ["run", "mcp"]} if "engine" in folder and named and ready else None


def build_manifest(tools, commands):
    names = [t["name"] for t in tools]
    read_only = [t["name"] for t in tools if (t.get("annotations") or {}).get("readOnlyHint") is True]
    transports = (["stdio"] if os.path.isfile(MCP_STDIO) else []) + (["http"] if http_route() else [])
    mcp = {"tools": names, "read_only": read_only, "approval_gated": [n for n in names if n not in read_only], "transports": transports}
    dispatch = dispatch_of(tools, commands)
    if dispatch:
        mcp["dispatch"] = dispatch
    launch = packaged_launch()
    if launch:
        mcp["launch"] = launch
    return {
        "format": "form-agent-manifest",
        "version": 1,
        "app": APP,
        "mcp": mcp,
        "skills": skill_list(),
        "dock": {"present": os.path.isfile(DOCK_MANIFEST), **DOCK},
        "extensions": EXTENSIONS,
    }


def cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ").replace("<", "&lt;")


def reference_text(tools, commands):
    lines = [
        f"# {DISPLAY} command catalogue",
        "",
        f"Written by `./{LAUNCHER} agents sync` from the engine's command catalogue; never edit it by hand. `./{LAUNCHER} agents check` fails when it differs from the catalogue.",
        "",
        "## Contents",
        "",
        f"- MCP tools: the {len(tools)} tools an agent sees, each with whether it only reads.",
        f"- Commands: the {len(commands)} catalogue commands with their titles, parameters and summaries, in name order.",
        "",
        "## MCP tools",
        "",
        "| Tool | Reads only | What it does |",
        "| --- | --- | --- |",
    ]
    for tool in tools:
        ro = "yes" if (tool.get("annotations") or {}).get("readOnlyHint") is True else "no"
        lines.append(f"| `{tool['name']}` | {ro} | {cell(tool.get('description', ''))} |")
    lines += ["", "## Commands", "", "| Command | Title | Reads only | Parameters | What it does |", "| --- | --- | --- | --- | --- |"]
    for c in commands:
        params = ", ".join(f"`{p['name']}` ({p['type']}{'' if p.get('required', True) else ', optional'})" for p in c.get("params", [])) or "none"
        ro = "yes" if c.get("readOnly") else "no"
        lines.append(f"| `{c['name']}` | {cell(c.get('title', ''))} | {ro} | {params} | {cell(c.get('summary', ''))} |")
    return "\n".join(lines) + "\n"


SURFACE_HEAD = "## Tool surface"


def agents_text(tools, commands):
    if BACKEND not in sys.path:
        sys.path.insert(0, BACKEND)
    from app.automation import forms, prompts, resources

    hand = (read_text("AGENTS.md") or "").split("\n" + SURFACE_HEAD + "\n", 1)[0].rstrip("\n")
    fixed = [t["name"] for t in tools if not t["name"].startswith(forms.PREFIX)]
    writes = sorted(own_tool(c["name"]) for c in commands if forms.writes_disk(c["name"]))
    lines = [
        hand, "", SURFACE_HEAD, "",
        f"Written by `./{LAUNCHER} agents sync` from the command catalogue; `./{LAUNCHER} agents check` fails when it differs.",
        "",
        f"- {len(tools)} MCP tools: {len(fixed)} fixed ({', '.join(f'`{n}`' for n in fixed)}) and one `cmd_` tool for each of the {len(commands)} commands, with example arguments in each description.",
        f"- Asked every time, with every argument shown, because they write files: {', '.join(f'`{n}`' for n in writes)}.",
        f"- Prompts: {', '.join(f'`{p['name']}` ({p['title'].lower()})' for p in prompts.listing())}.",
        f"- Resources: {', '.join(f'`{t['uriTemplate']}`' for t in resources.TEMPLATES)}.",
        f"- Skill packs: {', '.join(f'`{n}`' for n in USE_SKILLS)} for operating agents; `formmark-harness` for changing FormMark itself.",
    ]
    return "\n".join(lines) + "\n"


def generated():
    tools = mcp_tools()
    commands = catalogue()
    return {
        MANIFEST_REL: (MANIFEST, json.dumps(build_manifest(tools, commands), indent=2, ensure_ascii=False) + "\n"),
        REFERENCE_REL: (REFERENCE, reference_text(tools, commands)),
        "AGENTS.md": (os.path.join(ROOT, "AGENTS.md"), agents_text(tools, commands)),
    }


def write_generated():
    for rel, (path, text) in generated().items():
        if os.path.isfile(path) and read_bytes(path).decode("utf-8", "replace") == text:
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"[agents] wrote {rel}")


def check_generated(problems):
    try:
        made = generated()
    except (OSError, ValueError, ImportError, subprocess.SubprocessError) as exc:
        problems.append(f"{MANIFEST_REL} and {REFERENCE_REL} cannot be built: {exc}")
        return
    for rel, (path, text) in made.items():
        if not os.path.isfile(path):
            problems.append(f"{rel} is missing; run ./{LAUNCHER} agents sync")
        elif read_bytes(path).decode("utf-8", "replace") != text:
            problems.append(f"{rel} is not what the engine's catalogue says; run ./{LAUNCHER} agents sync")
    manifest = json.loads(made[MANIFEST_REL][1])
    mcp = manifest["mcp"]
    for key in ("tools", "read_only", "approval_gated"):
        for name in mcp[key]:
            if not NAME.match(name):
                problems.append(f"{MANIFEST_REL}: the tool name {name!r} is not a manifest name")
        if len(set(mcp[key])) != len(mcp[key]):
            problems.append(f"{MANIFEST_REL}: mcp.{key} repeats a name")
    if "launch" not in mcp:
        problems.append(f"{MANIFEST_REL}: no launch line, since the packed engine or its run mcp words were not found")
    if not mcp["tools"]:
        problems.append("the MCP server offers no tool")


def check_dock(problems):
    if not os.path.isdir(DOCK_DIR):
        return
    try:
        with open(DOCK_MANIFEST, encoding="utf-8") as f:
            kept = json.load(f).get("files", {})
    except (OSError, ValueError, AttributeError):
        problems.append(f"{DOCK_DIR_REL}/MANIFEST.json: missing or not JSON")
        return
    now = {rel: hashlib.sha256(read_bytes(full)).hexdigest() for rel, full in files_under(DOCK_DIR).items() if rel != "MANIFEST.json"}
    for name in sorted(set(kept) | set(now)):
        if kept.get(name) != now.get(name):
            problems.append(f"{DOCK_DIR_REL}/{name}: does not match MANIFEST.json (the shared dock module changes only as a whole new version)")


def check_lookup(problems):
    raw = read_bytes(os.path.join(ROOT, *LOOKUP_REL.split("/")))
    found = re.search(rb'^VERSION = "([0-9.]+)"', raw, re.M)
    version = found.group(1).decode() if found else "?"
    if LOOKUP_HASHES.get(version) != hashlib.sha256(raw).hexdigest():
        problems.append(f"{LOOKUP_REL}: does not match the hash recorded for version {version} (the shared finder changes only as a whole new version)")


def mirror_one(label, target, source):
    mirror = files_under(target)
    changed = 0
    for rel in sorted(mirror):
        if rel not in source:
            os.remove(mirror[rel])
            print(f"[agents] removed {label}/{rel}")
            changed += 1
    for rel in sorted(source):
        if rel in mirror and read_bytes(mirror[rel]) == read_bytes(source[rel]):
            continue
        path = os.path.join(target, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        shutil.copyfile(source[rel], path)
        shutil.copymode(source[rel], path)
        print(f"[agents] wrote {label}/{rel}")
        changed += 1
    for folder, _dirs, _names in os.walk(target, topdown=False):
        if folder != target and not os.listdir(folder):
            os.rmdir(folder)
    print(f"[agents] {label} mirrors skills ({len(source)} files, {changed} changed)")


def sync():
    if not os.path.isdir(SOURCE):
        print("[agents] skills is missing", file=sys.stderr)
        return 1
    try:
        write_generated()
    except (OSError, ValueError, ImportError, subprocess.SubprocessError) as exc:
        print(f"[agents] {MANIFEST_REL} and {REFERENCE_REL} cannot be written: {exc}", file=sys.stderr)
        return 1
    source = files_under(SOURCE)
    for label, target in MIRRORS.items():
        if os.path.islink(target):
            print(f"[agents] {label} is a symbolic link; remove it and run this again", file=sys.stderr)
            return 1
        mirror_one(label, target, source)
    problems = []
    check_dock(problems)
    for line in problems:
        print(f"[agents] {line}", file=sys.stderr)
    return 1 if problems else 0


def check_drift(problems):
    source = files_under(SOURCE)
    for label, target in MIRRORS.items():
        if os.path.islink(target):
            problems.append(f"{label} is a symbolic link; it must be a real copy, run ./{LAUNCHER} agents sync")
            continue
        mirror = files_under(target)
        for rel in sorted(set(source) | set(mirror)):
            if rel not in mirror:
                problems.append(f"{label}/{rel} is missing; run ./{LAUNCHER} agents sync")
            elif rel not in source:
                problems.append(f"{label}/{rel} is stale; run ./{LAUNCHER} agents sync")
            elif read_bytes(source[rel]) != read_bytes(mirror[rel]):
                problems.append(f"{label}/{rel} differs from skills; run ./{LAUNCHER} agents sync")


def check_skill_format(problems):
    if not os.path.isdir(SOURCE):
        problems.append("skills is missing")
        return
    skills = sorted(d for d in os.listdir(SOURCE) if os.path.isdir(os.path.join(SOURCE, d)))
    if not skills:
        problems.append("skills holds no skill folder")
    for skill in skills:
        path = os.path.join(SOURCE, skill, "SKILL.md")
        label = f"skills/{skill}/SKILL.md"
        if not os.path.isfile(path):
            problems.append(f"{label} is missing")
            continue
        text = read_bytes(path).decode("utf-8", errors="replace")
        if len(text.split("\n")) - (1 if text.endswith("\n") else 0) >= 500:
            problems.append(f"{label} has 500 lines or more")
        meta = frontmatter(text)
        if meta is None:
            problems.append(f"{label} has no front matter")
            continue
        name = meta.get("name", "")
        description = meta.get("description", "")
        if not name:
            problems.append(f"{label} has no name")
        else:
            if len(name) > 64:
                problems.append(f"{label} name is longer than 64 characters")
            if name != skill:
                problems.append(f"{label} name '{name}' does not match its folder '{skill}'")
            if any(word in name.lower() for word in RESERVED):
                problems.append(f"{label} name holds a reserved word")
            if TAG.search(name):
                problems.append(f"{label} name holds an XML tag")
        if not description:
            problems.append(f"{label} has no description")
        else:
            if len(description) > 1024:
                problems.append(f"{label} description is longer than 1024 characters")
            if TAG.search(description):
                problems.append(f"{label} description holds an XML tag")
        pack = files_under(os.path.join(SOURCE, skill))
        if len(pack) > 200:
            problems.append(f"skills/{skill} holds more than 200 files")
        if sum(os.path.getsize(p) for p in pack.values()) >= 30 * 1024 * 1024:
            problems.append(f"skills/{skill} is 30 MB or more")
        for rel in pack:
            if re.search(r"\.(zip|tar|tgz|gz|bz2|xz|7z|rar)$", rel, re.I):
                problems.append(f"skills/{skill}/{rel} is an archive")
    for rel, full in sorted(files_under(SOURCE).items()):
        try:
            text = read_bytes(full).decode("utf-8")
        except UnicodeDecodeError:
            continue
        for ch in text:
            if is_bad_char(ord(ch)):
                problems.append(f"skills/{rel} holds U+{ord(ch):04X}")
                break


def load_json(rel, problems):
    try:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        problems.append(f"{rel} is missing")
    except ValueError as exc:
        problems.append(f"{rel} is not valid JSON: {exc}")
    return None


def check_server(rel, server, problems):
    if not isinstance(server, dict):
        problems.append(f"{rel} has no {SERVER} server")
        return
    command = server.get("command")
    args = server.get("args") or []
    if not isinstance(command, str) or not isinstance(args, list):
        problems.append(f"{rel} server needs a command and an args list")
        return
    if command == "sh":
        joined = " ".join(str(a) for a in args)
        if LAUNCHER not in joined or not joined.rstrip().rstrip('"').endswith("mcp"):
            problems.append(f"{rel} must run the {LAUNCHER} launcher with mcp")
        return
    if os.path.basename(command) != LAUNCHER or args != ["mcp"]:
        problems.append(f"{rel} must name the {LAUNCHER} launcher with the argument mcp")


def read_text(rel):
    try:
        return read_bytes(os.path.join(ROOT, *rel.split("/"))).decode("utf-8", "replace")
    except OSError:
        return None


def check_instructions(problems):
    for rel, needs in (("CLAUDE.md", ()), ("AGENTS.md", ("CLAUDE.md", f"./{LAUNCHER} mcp", USE_SKILLS[0]))):
        text = read_text(rel)
        if text is None:
            problems.append(f"{rel} is missing")
            continue
        for word in needs:
            if word not in text:
                problems.append(f"{rel} does not mention {word}")
    rules = sorted(files_under(os.path.join(ROOT, ".cursor", "rules")))
    if not rules:
        problems.append(".cursor/rules holds no rule; Cursor gets no standing instructions")
    for rel in rules:
        text = read_text(f".cursor/rules/{rel}") or ""
        meta = frontmatter(text) or {}
        if not rel.endswith(".mdc") or meta.get("alwaysApply") != "true" or "AGENTS.md" not in text:
            problems.append(f".cursor/rules/{rel} must be an .mdc rule that always applies and sends Cursor to AGENTS.md")
    for mirror in MIRRORS:
        for name in USE_SKILLS:
            if not os.path.isfile(os.path.join(ROOT, *mirror.split("/"), name, "SKILL.md")):
                problems.append(f"{mirror}/{name}/SKILL.md is missing; run ./{LAUNCHER} agents sync")


def check_tab_files(problems):
    import tempfile

    if BACKEND not in sys.path:
        sys.path.insert(0, BACKEND)
    try:
        from app.services import agent_programs as tabs
    except ImportError as exc:
        problems.append(f"the dock's agent tabs cannot be checked: {exc}")
        return
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        path = tabs.antigravity_file(root)
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}}), encoding="utf-8")
        tabs.write_antigravity(root, 8440, "check-token")
        data = json.loads(path.read_text(encoding="utf-8"))
        entry = data["mcpServers"].get(tabs.SERVER) or {}
        if os.name != "nt" and (path.stat().st_mode & 0o777) != 0o600:
            problems.append("an Antigravity tab's .agents/mcp_config.json is not mode 0600")
        if entry.get("serverUrl") != tabs.mcp_url(8440) or (entry.get("headers") or {}).get(tabs.HEADER) != "check-token" or "other" not in data["mcpServers"]:
            problems.append("an Antigravity tab's entry does not carry the address and its token beside the entries already there")
        tabs.remove_antigravity(root, "check-token")
        data = json.loads(path.read_text(encoding="utf-8"))
        if tabs.SERVER in data["mcpServers"] or "other" not in data["mcpServers"]:
            problems.append("closing an Antigravity tab does not take out only its own entry")
        tabs.write_cursor(root)
        text = (root / ".cursor" / "mcp.json").read_text(encoding="utf-8")
        if "check-token" in text or tabs.TOKEN_VAR not in text:
            problems.append("a Cursor tab's .cursor/mcp.json must name the token's variable and hold no token")


def check_agent_files(problems):
    import tomllib

    for rel in (".mcp.json", ".cursor/mcp.json"):
        config = load_json(rel, problems)
        if config is not None:
            check_server(rel, (config.get("mcpServers") or {}).get(SERVER), problems)
    try:
        with open(os.path.join(ROOT, ".codex", "config.toml"), "rb") as f:
            toml = tomllib.load(f)
        check_server(".codex/config.toml", (toml.get("mcp_servers") or {}).get(SERVER), problems)
    except OSError:
        problems.append(".codex/config.toml is missing")
    except tomllib.TOMLDecodeError as exc:
        problems.append(f".codex/config.toml is not valid TOML: {exc}")
    config = load_json(".agents/mcp_config.json", problems)
    if config is not None:
        check_server(".agents/mcp_config.json", (config.get("mcpServers") or {}).get(SERVER), problems)
    check_instructions(problems)
    check_tab_files(problems)
    settings = load_json(".claude/settings.json", problems)
    if settings is not None:
        mark = settings.get("attribution") or {}
        if mark.get("commit") != "" or mark.get("pr") != "" or mark.get("sessionUrl") is not False:
            problems.append(".claude/settings.json must keep attribution off (commit and pr empty, sessionUrl false)")


WORD_CARRIERS = (f"{LAUNCHER}.bat", "setup/claude.bat", "setup/codex.bat", "setup/cursor.bat", "setup/antigravity.bat", "setup/grok.bat", "setup/cli.bat", "setup/mcp.bat", "setup/agents.bat")
REREAD = re.compile(r"^\s*@?\s*(?:call|set|for|if|shift|echo)\b.*%\*", re.IGNORECASE)


def check_batch_words(problems):
    for rel in WORD_CARRIERS:
        text = read_text(rel)
        if text is None:
            problems.append(f"{rel} is missing")
            continue
        if "DisableDelayedExpansion" not in text:
            problems.append(f"{rel} must turn delayed expansion off, or a ! in a person's words is read as a variable")
        for number, line in enumerate(text.splitlines(), 1):
            if REREAD.search(line):
                problems.append(f"{rel}:{number} hands a person's words to a command that reads them again; give %* once to Python on a plain line")


def check():
    problems = []
    check_drift(problems)
    check_skill_format(problems)
    check_agent_files(problems)
    check_generated(problems)
    check_dock(problems)
    check_lookup(problems)
    check_batch_words(problems)
    if problems:
        for line in problems:
            print(f"[agents] {line}", file=sys.stderr)
        print(f"[agents] {len(problems)} problem(s)", file=sys.stderr)
        return 1
    print(f"[agents] clean: both mirrors match skills, the packs pass the format gate, the MCP configs name the launcher, {MANIFEST_REL} and the command reference match the catalogue, the dock module matches its hashes")
    return 0


def backup(path, dry):
    if path.exists() and not dry:
        shutil.copy2(path, path.with_name(path.name + f".bak-{time.strftime('%Y%m%d-%H%M%S')}"))


def same_tree(a, b):
    left, right = files_under(str(a)), files_under(str(b))
    return left.keys() == right.keys() and all(read_bytes(left[k]) == read_bytes(right[k]) for k in left)


def copy_skills(root, dry, said):
    for name in USE_SKILLS:
        source = Path(SOURCE) / name
        to = root / name
        if not source.is_dir():
            said.append(f"  skill {name} is not in skills/; nothing copied")
            continue
        if to.exists() and same_tree(to, source):
            said.append(f"  skill already at {to}")
            continue
        said.append(f"  skill -> {to}")
        if not dry:
            shutil.rmtree(to, ignore_errors=True)
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(source, to)


def ours(entry):
    if not isinstance(entry, dict):
        return False
    if isinstance(entry.get("command"), list) and entry["command"]:
        entry = {"command": entry["command"][0], "args": entry["command"][1:]}
    program = re.split(r"[\\/]", str(entry.get("command", "")))[-1].lower()
    args = entry.get("args")
    if args == ["mcp"]:
        return program in (LAUNCHER, LAUNCHER + ".bat")
    return program == "python.exe" and isinstance(args, list) and len(args) == 2 and args[1] == "mcp" and re.split(r"[\\/]", str(args[0]))[-1] == os.path.basename(ENGINE)


def install_claude(home, dry, said):
    said.append("Claude Code:")
    lookup = finder()
    found = lookup.find("claude", override_vars=(CLAUDE_BIN,))
    claude = found.path
    env = lookup.child_env(claude) if claude else None
    line = subprocess.list2cmdline([LAUNCH, *ARGS])
    if claude:
        have = subprocess.run([claude, "mcp", "get", SERVER], capture_output=True, text=True, timeout=60, env=env)
        user = have.returncode == 0 and re.search(r"(?mi)^\s*Scope:\s*User", have.stdout) is not None
        if user and LAUNCH in have.stdout:
            said.append(f"  MCP server {SERVER} already set (user scope)")
        elif user:
            said.append(f"  a server named {SERVER} that {DISPLAY} did not write is set in Claude Code; left alone")
        else:
            said.append(f"  claude mcp add --scope user {SERVER} -- {line}")
            if not dry:
                subprocess.run([claude, "mcp", "add", "--scope", "user", SERVER, "--", LAUNCH, *ARGS], capture_output=True, text=True, timeout=60, env=env).check_returncode()
    else:
        said.append(f"  the claude program was not found (set {CLAUDE_BIN} to its path). Once it runs: claude mcp add --scope user {SERVER} -- {line}")
    copy_skills(home / ".claude" / "skills", dry, said)


def install_codex(home, dry, said):
    cfg = Path(os.environ.get("CODEX_HOME", home / ".codex")) / "config.toml"
    block = f'[mcp_servers.{SERVER}]\ncommand = {json.dumps(LAUNCH, ensure_ascii=False)}\nargs = {json.dumps(ARGS, ensure_ascii=False)}\nstartup_timeout_sec = 90\ntool_timeout_sec = 600\n'
    install_toml("Codex", cfg, block, home, dry, said)


def install_grok(home, dry, said):
    cfg = home / ".grok" / "config.toml"
    block = f'[mcp_servers.{SERVER}]\ncommand = {json.dumps(LAUNCH, ensure_ascii=False)}\nargs = {json.dumps(ARGS, ensure_ascii=False)}\n'
    install_toml("Grok Build", cfg, block, home, dry, said)


def install_toml(label, cfg, block, home, dry, said):
    said.append(f"{label}:")
    text = cfg.read_text(encoding="utf-8") if cfg.exists() else ""
    found = re.search(rf"(?ms)^\[mcp_servers\.{SERVER}\]\n.*?(?=^\[|\Z)", text)
    if found and found.group(0).strip() == block.strip():
        said.append(f"  MCP server {SERVER} already in {cfg}")
        return copy_skills(home / ".agents" / "skills", dry, said)
    if found:
        command = re.search(r'(?m)^command\s*=\s*"([^"]*)"', found.group(0))
        args = re.search(r'(?m)^args\s*=\s*(\[.*\])', found.group(0))
        try:
            entry = {"command": json.loads(f'"{command.group(1)}"') if command else "", "args": json.loads(args.group(1)) if args else None}
        except ValueError:
            entry = None
        if not ours(entry):
            said.append(f"  {cfg} has a server named {SERVER} that {DISPLAY} did not write; left alone")
            return copy_skills(home / ".agents" / "skills", dry, said)
    said.append(f"  MCP server {SERVER} -> {cfg}")
    if not dry:
        backup(cfg, dry)
        cfg.parent.mkdir(parents=True, exist_ok=True)
        new = text[:found.start()] + block + "\n" + text[found.end():] if found else (text.rstrip("\n") + "\n\n" if text.strip() else "") + block
        cfg.write_text(new, encoding="utf-8")
    copy_skills(home / ".agents" / "skills", dry, said)


def install_json(label, cfg, home, dry, said, skills=True):
    said.append(f"{label}:")
    try:
        data = json.loads(cfg.read_text(encoding="utf-8") or "{}") if cfg.exists() else {}
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        said.append(f"  {cfg} is not an MCP servers file {DISPLAY} can read; left alone")
        return
    entry = {"command": LAUNCH, "args": ARGS}
    have = data.get("mcpServers", {}).get(SERVER)
    if have == entry:
        said.append(f"  MCP server {SERVER} already in {cfg}")
    elif have is not None and not ours(have):
        said.append(f"  {cfg} has a server named {SERVER} that {DISPLAY} did not write; left alone")
    else:
        said.append(f"  MCP server {SERVER} -> {cfg}")
        if not dry:
            backup(cfg, dry)
            data.setdefault("mcpServers", {})[SERVER] = entry
            cfg.parent.mkdir(parents=True, exist_ok=True)
            part = cfg.with_name(cfg.name + f".part-{os.getpid()}")
            part.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            os.replace(part, cfg)
    if skills:
        copy_skills(home / ".agents" / "skills", dry, said)


def install_cursor(home, dry, said):
    install_json("Cursor", home / ".cursor" / "mcp.json", home, dry, said)


def install_antigravity(home, dry, said):
    install_json("Antigravity", home / ".gemini" / "config" / "mcp_config.json", home, dry, said, skills=False)
    copy_skills(user_skills("antigravity", home), dry, said)


def opencode_config(home):
    return Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "opencode" / "opencode.json"


def opencode_server(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8") or "{}")
    except (OSError, ValueError):
        return None
    servers = data.get("mcp") if isinstance(data, dict) else None
    return servers.get(SERVER) if isinstance(servers, dict) else None


def install_opencode(home, dry, said):
    said.append("OpenCode:")
    cfg = opencode_config(home)
    try:
        data = json.loads(cfg.read_text(encoding="utf-8") or "{}") if cfg.exists() else {}
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("mcp", {}), dict):
        said.append(f"  {cfg} is not an OpenCode config {DISPLAY} can read; left alone")
        return
    entry = {"type": "local", "command": [LAUNCH, *ARGS], "enabled": True}
    have = data.get("mcp", {}).get(SERVER)
    if have == entry:
        said.append(f"  MCP server {SERVER} already in {cfg}")
    elif have is not None and not ours(have):
        said.append(f"  {cfg} has a server named {SERVER} that {DISPLAY} did not write; left alone")
    else:
        said.append(f"  MCP server {SERVER} -> {cfg}")
        if not dry:
            backup(cfg, dry)
            data.setdefault("$schema", "https://opencode.ai/config.json")
            data.setdefault("mcp", {})[SERVER] = entry
            cfg.parent.mkdir(parents=True, exist_ok=True)
            part = cfg.with_name(cfg.name + f".part-{os.getpid()}")
            part.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            os.replace(part, cfg)
    copy_skills(home / ".agents" / "skills", dry, said)


INSTALLERS = ("claude", "codex", "cursor", "antigravity", "grok", "opencode")


def install(clients, dry):
    home = Path(os.environ.get("HOME", str(Path.home())))
    said = []
    for client in clients or INSTALLERS:
        {"claude": install_claude, "codex": install_codex, "cursor": install_cursor, "antigravity": install_antigravity, "grok": install_grok, "opencode": install_opencode}[client](home, dry, said)
    print(("Would do (dry run):\n" if dry else "") + "\n".join(said))
    if not dry:
        print(f"\nRestart the clients so they start {DISPLAY}'s MCP server.")
    return 0


def stamp():
    return time.strftime("%Y%m%d-%H%M%S")


def remove_skills(root, dry, said):
    for name in USE_SKILLS:
        at = root / name
        if not at.exists():
            continue
        keep = at.with_name(f"{name}.bak-{stamp()}")
        said.append(f"  skill {at} -> {keep}")
        if not dry:
            os.replace(at, keep)


def remove_toml(label, cfg, home, dry, said):
    said.append(f"{label}:")
    text = cfg.read_text(encoding="utf-8") if cfg.exists() else ""
    found = re.search(rf"(?ms)^\[mcp_servers\.{SERVER}\]\n.*?(?=^\[|\Z)", text)
    if not found:
        said.append(f"  no {SERVER} server in {cfg}")
    else:
        command = re.search(r'(?m)^command\s*=\s*"([^"]*)"', found.group(0))
        args = re.search(r'(?m)^args\s*=\s*(\[.*\])', found.group(0))
        try:
            entry = {"command": json.loads(f'"{command.group(1)}"') if command else "", "args": json.loads(args.group(1)) if args else None}
        except ValueError:
            entry = None
        if not ours(entry):
            said.append(f"  {cfg} has a server named {SERVER} that {DISPLAY} did not write; left alone")
        else:
            said.append(f"  MCP server {SERVER} removed from {cfg} (backup beside it)")
            if not dry:
                backup(cfg, dry)
                cfg.write_text((text[:found.start()] + text[found.end():]).rstrip("\n") + "\n", encoding="utf-8")
    remove_skills(home / ".agents" / "skills", dry, said)


def remove_json(label, cfg, home, dry, said, skills=True):
    said.append(f"{label}:")
    try:
        data = json.loads(cfg.read_text(encoding="utf-8") or "{}") if cfg.exists() else {}
    except ValueError:
        data = None
    have = data.get("mcpServers", {}).get(SERVER) if isinstance(data, dict) and isinstance(data.get("mcpServers", {}), dict) else None
    if have is None:
        said.append(f"  no {SERVER} server in {cfg}")
    elif not ours(have):
        said.append(f"  {cfg} has a server named {SERVER} that {DISPLAY} did not write; left alone")
    else:
        said.append(f"  MCP server {SERVER} removed from {cfg} (backup beside it)")
        if not dry:
            backup(cfg, dry)
            del data["mcpServers"][SERVER]
            part = cfg.with_name(cfg.name + f".part-{os.getpid()}")
            part.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            os.replace(part, cfg)
    if skills:
        remove_skills(home / ".agents" / "skills", dry, said)


def remove_claude(home, dry, said):
    said.append("Claude Code:")
    lookup = finder()
    claude = lookup.find("claude", override_vars=(CLAUDE_BIN,)).path
    if claude:
        env = lookup.child_env(claude)
        have = subprocess.run([claude, "mcp", "get", SERVER], capture_output=True, text=True, timeout=60, env=env)
        user = have.returncode == 0 and re.search(r"(?mi)^\s*Scope:\s*User", have.stdout) is not None
        if user and LAUNCH in have.stdout:
            said.append(f"  claude mcp remove --scope user {SERVER}")
            if not dry:
                subprocess.run([claude, "mcp", "remove", "--scope", "user", SERVER], capture_output=True, text=True, timeout=60, env=env).check_returncode()
        elif user:
            said.append(f"  a server named {SERVER} that {DISPLAY} did not write is set in Claude Code; left alone")
        else:
            said.append(f"  no user-scope {SERVER} server in Claude Code")
    else:
        said.append(f"  the claude program was not found; if it has the server, run: claude mcp remove --scope user {SERVER}")
    remove_skills(home / ".claude" / "skills", dry, said)


def remove_opencode(home, dry, said):
    said.append("OpenCode:")
    cfg = opencode_config(home)
    try:
        data = json.loads(cfg.read_text(encoding="utf-8") or "{}") if cfg.exists() else {}
    except ValueError:
        data = None
    have = opencode_server(cfg)
    if have is None:
        said.append(f"  no {SERVER} server in {cfg}")
    elif not ours(have):
        said.append(f"  {cfg} has a server named {SERVER} that {DISPLAY} did not write; left alone")
    elif isinstance(data, dict):
        said.append(f"  MCP server {SERVER} removed from {cfg} (backup beside it)")
        if not dry:
            backup(cfg, dry)
            del data["mcp"][SERVER]
            part = cfg.with_name(cfg.name + f".part-{os.getpid()}")
            part.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            os.replace(part, cfg)
    remove_skills(home / ".agents" / "skills", dry, said)


def remove(clients, dry):
    home = Path(os.environ.get("HOME", str(Path.home())))
    said = []
    actions = {
        "claude": remove_claude,
        "codex": lambda h, d, s: remove_toml("Codex", Path(os.environ.get("CODEX_HOME", h / ".codex")) / "config.toml", h, d, s),
        "grok": lambda h, d, s: remove_toml("Grok Build", h / ".grok" / "config.toml", h, d, s),
        "cursor": lambda h, d, s: remove_json("Cursor", h / ".cursor" / "mcp.json", h, d, s),
        "antigravity": lambda h, d, s: (remove_json("Antigravity", h / ".gemini" / "config" / "mcp_config.json", h, d, s, skills=False), remove_skills(user_skills("antigravity", h), d, s)),
        "opencode": remove_opencode,
    }
    for client in clients or list(actions):
        actions[client](home, dry, said)
    print(("Would do (dry run):\n" if dry else "") + "\n".join(said))
    if not dry:
        print(f"\nEvery file changed has a .bak copy beside it; restart the clients so they stop {DISPLAY}'s MCP server.")
    return 0


PROGRAM_TITLES = {"claude": "Claude Code", "codex": "Codex", "opencode": "OpenCode", "grok": "Grok Build", "cursor": "Cursor", "antigravity": "Antigravity", "ollama": "Ollama"}
LAUNCHED = ("claude", "codex", "cursor", "antigravity", "grok")


def _load(name, rel):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, os.path.join(BACKEND, *rel.split("/")))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def finder():
    module = _load("formmark_agent_lookup", "app/services/agent_lookup.py")
    _load("formmark_agent_extra", "app/services/agent_extra.py").register(module)
    return module


def json_server(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8") or "{}")
    except (OSError, ValueError):
        return None
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    return servers.get(SERVER) if isinstance(servers, dict) else None


def toml_server(path):
    import tomllib

    try:
        with open(path, "rb") as f:
            return (tomllib.load(f).get("mcp_servers") or {}).get(SERVER)
    except (OSError, tomllib.TOMLDecodeError):
        return None


def where_registered(kind, home):
    codex_home = Path(os.environ.get("CODEX_HOME", home / ".codex"))
    user = {"claude": (json_server, home / ".claude.json"), "codex": (toml_server, codex_home / "config.toml"),
            "cursor": (json_server, home / ".cursor" / "mcp.json"), "antigravity": (json_server, home / ".gemini" / "config" / "mcp_config.json"),
            "grok": (toml_server, home / ".grok" / "config.toml"), "opencode": (opencode_server, opencode_config(home))}.get(kind)
    repo = {"claude": (json_server, ".mcp.json"), "codex": (toml_server, ".codex/config.toml"), "cursor": (json_server, ".cursor/mcp.json"),
            "antigravity": (json_server, ".agents/mcp_config.json"), "grok": (json_server, ".mcp.json")}.get(kind)
    out = []
    if repo and repo[0](Path(ROOT, *repo[1].split("/"))) is not None:
        out.append({"scope": "repository", "file": repo[1]})
    entry = user[0](user[1]) if user else None
    if entry is not None:
        out.append({"scope": "user", "file": str(user[1]), "ours": ours(entry)})
    return out


def where_skills(kind, home):
    folder = ".claude/skills" if kind == "claude" else ".agents/skills"
    out = []
    for scope, base in (("repository", Path(ROOT) / folder), ("user", user_skills(kind, home))):
        for name in USE_SKILLS:
            if (base / name / "SKILL.md").is_file():
                out.append({"scope": scope, "path": str(base / name) if scope == "user" else f"{folder}/{name}"})
    return out


def user_skills(kind, home):
    return {"claude": home / ".claude" / "skills", "antigravity": home / ".gemini" / "config" / "skills"}.get(kind, home / ".agents" / "skills")


def instructions_of(kind):
    files = {"claude": ["CLAUDE.md"], "codex": ["AGENTS.md"], "cursor": [".cursor/rules/formmark.mdc", "AGENTS.md"], "antigravity": ["AGENTS.md"], "grok": ["AGENTS.md"], "opencode": ["AGENTS.md"]}.get(kind, [])
    return [f for f in files if os.path.isfile(os.path.join(ROOT, *f.split("/")))]


def program_status(kind, lookup, home):
    found = lookup.check(lookup.find(kind, override_vars=(f"FORMMARK_{kind.upper()}_BIN",)))
    return {"program": kind, "title": PROGRAM_TITLES[kind], "found": found.state, "path": found.path, "how": found.how, "version": found.version,
            "error": found.error, "install": lookup.install(kind), "server": where_registered(kind, home), "skills": where_skills(kind, home),
            "instructions": instructions_of(kind), "outside": f"./{LAUNCHER} {kind}" if kind in LAUNCHED else ""}


def status(as_json):
    home = Path(os.environ.get("HOME", str(Path.home())))
    lookup = finder()
    report = [program_status(kind, lookup, home) for kind in PROGRAM_TITLES]
    if as_json:
        print(json.dumps({"programs": report}, indent=2))
        return 0
    for r in report:
        if r["found"] == "runs":
            head = f"found at {lookup.short(r['path'])}, version {r['version'] or 'unknown'}"
        elif r["found"] == "broken":
            head = f"found at {lookup.short(r['path'])} but it does not start: {r['error']}"
        else:
            head = f"not found; install it with: {r['install']}"
        servers = "; ".join(f"{s['scope']} ({s['file']})" + ("" if s.get("ours", True) else f", an entry {DISPLAY} did not write") for s in r["server"])
        skills = "; ".join(f"{s['scope']} ({s['path']})" for s in r["skills"])
        user_server = any(s["scope"] == "user" for s in r["server"])
        print(f"{r['title']}: {head}")
        if r["program"] == "ollama":
            print("  in the dock: an Ollama tab runs the model chosen in Preferences, Providers (or the first one Ollama lists); the Assistant can use an Ollama server by its address")
            continue
        installable = r["program"] in INSTALLERS
        print(f"  {SERVER} server: {servers or 'not registered'}" + ("" if user_server or not installable else f"; for this user everywhere: ./{LAUNCHER} agents install {r['program']}"))
        print(f"  skills: {skills or 'not installed'}")
        print(f"  instructions: {', '.join(r['instructions']) or 'none'}")
        print(f"  in the dock: each {r['title']} tab gets the window's address and a token of its own" + (f"; outside it: {r['outside']}" if r["outside"] else ""))
    return 0


def main():
    parser = argparse.ArgumentParser(prog=f"{LAUNCHER} agents", description="the agents kit")
    sub = parser.add_subparsers(dest="action", required=True)
    sync_parser = sub.add_parser("sync", help="write agents/manifest.json and the command reference, and mirror skills into .claude/skills and .agents/skills")
    sync_parser.add_argument("--check", action="store_true", help="only check, as agents check does")
    sub.add_parser("check", help="check the mirrors, the packs, the MCP configs, the manifest, the command reference and the dock module")
    inst = sub.add_parser("install", help=f"register {DISPLAY}'s MCP server with Claude Code, Codex, Cursor, Antigravity, Grok Build and OpenCode for this user")
    inst.add_argument("clients", nargs="*", choices=list(INSTALLERS), help="which clients (default all six)")
    inst.add_argument("--dry-run", action="store_true", help="say what would change and change nothing")
    rem = sub.add_parser("remove", help=f"take {DISPLAY}'s MCP server and skills out of the clients install wrote them to, keeping a backup of every file changed")
    rem.add_argument("clients", nargs="*", choices=list(INSTALLERS), help="which clients (default all six)")
    rem.add_argument("--dry-run", action="store_true", help="say what would change and change nothing")
    stat = sub.add_parser("status", help=f"for each agent program: found or not, its version, and where {DISPLAY}'s server, skills and instructions are for it")
    stat.add_argument("--json", action="store_true", help="print one JSON object")
    words = sys.argv[1:]
    args = parser.parse_args(words[1:] if words[:1] == ["agents"] else words)
    if args.action == "status":
        return status(args.json)
    if args.action == "install":
        return install(args.clients, args.dry_run)
    if args.action == "remove":
        return remove(args.clients, args.dry_run)
    if args.action == "sync" and not args.check:
        return sync()
    return check()


if __name__ == "__main__":
    sys.exit(main())
