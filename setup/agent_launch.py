#!/usr/bin/env python3
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import agents

LOOKUP = os.path.join(ROOT, "backend", "app", "services", "agent_lookup.py")
KINDS = ("claude", "codex", "cursor", "antigravity", "grok")
OVERRIDES = {"claude": "FORMMARK_CLAUDE_BIN", "codex": "FORMMARK_CODEX_BIN", "cursor": "FORMMARK_CURSOR_BIN", "antigravity": "FORMMARK_ANTIGRAVITY_BIN", "grok": "FORMMARK_GROK_BIN"}
FILES = {"cursor": (".cursor", "mcp.json"), "antigravity": (".agents", "mcp_config.json"), "grok": (".mcp.json",)}
SKILL = agents.USE_SKILLS[0]
MESSAGE_VAR = "FORMMARK_MESSAGE"
MESSAGE_FILE_VAR = "FORMMARK_MESSAGE_FILE"


class Refused(Exception):
    pass


def message_from_file(source: str) -> str:
    try:
        with open(os.open(source, os.O_RDONLY), "rb") as held:
            facts = os.fstat(held.fileno())
            if os.name == "posix" and (facts.st_uid != os.getuid() or facts.st_mode & 0o022 or not stat.S_ISREG(facts.st_mode)):
                raise Refused(f"the first message file {source} must belong to you and not be writable by your group or others")
            body = held.read().decode("utf-8-sig")
    except (UnicodeDecodeError, OSError) as problem:
        raise Refused(f"the first message file {source} cannot be read ({getattr(problem, 'strerror', None) or problem})")
    return body[:-1].rstrip("\r") if body.endswith("\n") else body


def first_message(rest: list[str]) -> tuple[list[str], str | None]:
    from_env = os.environ.pop(MESSAGE_VAR, None)
    source = os.environ.pop(MESSAGE_FILE_VAR, None)
    cut = rest.index("--") if "--" in rest else None
    if sum(x is not None for x in (from_env, source, cut)) > 1:
        raise Refused(f"give the first message once: after --, in {MESSAGE_VAR}, or in a file named by {MESSAGE_FILE_VAR}")
    if cut is not None:
        words = rest[cut + 1:]
        return rest[:cut], " ".join(words) if words else None
    found = message_from_file(source) if source is not None else from_env
    return rest, found or None


def with_message(kind: str, message: str | None) -> list[str]:
    if message is None:
        return []
    if kind == "grok":
        say("Grok Build is started without the first message; type it once Grok Build is ready.")
        return []
    if kind == "antigravity":
        return [f"--prompt-interactive={message}"]
    if kind == "cursor":
        return ["agent", "--", message]
    return ["--", message]


def say(text: str) -> None:
    print(f"[formmark] {text}", file=sys.stderr)


def lookup():
    spec = importlib.util.spec_from_file_location("formmark_agent_lookup", LOOKUP)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    extra = importlib.util.spec_from_file_location("formmark_agent_extra", os.path.join(os.path.dirname(LOOKUP), "agent_extra.py"))
    found = importlib.util.module_from_spec(extra)
    extra.loader.exec_module(found)
    found.register(module)
    return module


def entry() -> dict:
    return {"command": agents.LAUNCH, "args": list(agents.ARGS)}


def note() -> str:
    skill = Path(agents.SOURCE) / SKILL / "SKILL.md"
    return (f"FormMark, the app on this computer, is attached as the MCP server {agents.SERVER}: its formmark_* and cmd_* tools "
            f"act on the icon set or font open in its window, and the person answers in that window before a change is made. "
            f"Read {skill} before the first change; it routes to the right sub-skill for each task.")


def private_file(suffix: str, text: str, made: list[str]) -> str:
    fd, path = tempfile.mkstemp(prefix="formmark-", suffix=suffix)
    made.append(path)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(path, 0o600)
    return path


def claude_args(made: list[str], note_file: bool = False) -> list[str]:
    config = private_file(".json", json.dumps({"mcpServers": {agents.SERVER: {"type": "stdio", **entry()}}}, indent=2) + "\n", made)
    how = ["--append-system-prompt-file", private_file(".txt", note(), made)] if note_file else ["--append-system-prompt", note()]
    return ["--mcp-config", config, "--allowedTools", f"mcp__{agents.SERVER}", *how]


def toml_text(value: str) -> str:
    return f"'{value}'" if "'" not in value and "\n" not in value else json.dumps(value)


def codex_args(with_note: bool = True) -> list[str]:
    key = f"mcp_servers.{agents.SERVER}"
    args = ["-c", f"{key}.command={toml_text(agents.LAUNCH)}", "-c", f"{key}.args=[{', '.join(toml_text(a) for a in agents.ARGS)}]",
            "-c", f"{key}.startup_timeout_sec=90", "-c", f"{key}.tool_timeout_sec=600"]
    return [*args, "-c", f"developer_instructions={toml_text(note())}"] if with_note else args


def command_for(finder, kind: str, path: str, rest: list[str], message: str | None, env: dict, made: list[str]) -> list[str]:
    for second in (False, True):
        extra = claude_args(made, second) if kind == "claude" else codex_args(not second) if kind == "codex" else []
        try:
            return finder.start_argv([path, *extra, *rest, *with_message(kind, message)], env)
        except finder.CommandLineRefused:
            if kind not in ("claude", "codex"):
                break
    if message is None:
        raise finder.CommandLineRefused(finder.REFUSAL)
    say("The first message holds text the Windows command interpreter would change, so it is not passed; type it once the program is ready.")
    return command_for(finder, kind, path, rest, None, env, made)


def server_file(kind: str, folder: Path) -> Path:
    return folder.joinpath(*FILES[kind])


def ensure_file(kind: str, folder: Path, dry: bool) -> str:
    path = server_file(kind, folder)
    try:
        data = json.loads(path.read_text(encoding="utf-8") or "{}") if path.exists() else {}
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        raise SystemExit(f"[formmark] {path} is not an MCP servers file FormMark can read, so it was left alone and nothing was started.")
    have = data.get("mcpServers", {}).get(agents.SERVER)
    if have is not None:
        problems = []
        agents.check_server(str(path), have, problems)
        mine = agents.ours(have) or not problems
        return f"{path} already names {agents.SERVER}" + ("" if mine else ", in an entry FormMark did not write; it was left alone")
    if dry:
        return f"would add {agents.SERVER} to {path}"
    data.setdefault("mcpServers", {})[agents.SERVER] = entry()
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + f".part-{os.getpid()}")
    part.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(part, path)
    return f"added {agents.SERVER} to {path}; the other servers there were kept"


def skill_hint(kind: str, folder: Path) -> str | None:
    home = Path(os.environ.get("HOME", str(Path.home())))
    places = [folder / (".claude" if kind == "claude" else ".agents") / "skills", agents.user_skills(kind, home)]
    if any((p / SKILL / "SKILL.md").is_file() for p in places):
        return None
    if kind == "grok":
        return f"the {SKILL} skill is not in this folder's .agents/skills; Grok Build's tab in the window's agent dock has it"
    return f"the {SKILL} skill is not installed where this program looks for skills; ./formmark agents install {kind} copies it for this user"


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in KINDS:
        say(f"usage: ./formmark claude|codex|cursor|antigravity|grok [--print-config] [arguments for the program] [-- first message]; the first message may instead come in {MESSAGE_VAR} or in a file named by {MESSAGE_FILE_VAR}")
        return 2
    kind, rest = argv[0], argv[1:]
    dry = bool(rest) and rest[0] == "--print-config"
    if dry:
        rest = rest[1:]
    folder = Path(os.environ.get("FORMMARK_CALLER_DIR") or os.getcwd()).resolve()
    try:
        rest, message = first_message(rest)
    except Refused as err:
        say(str(err))
        return 2
    finder = lookup()
    found = finder.check(finder.find(kind, override_vars=(OVERRIDES[kind],)))
    made: list[str] = []
    try:
        return run(kind, found, finder, folder, rest, message, dry, made)
    finally:
        for path in made:
            try:
                os.unlink(path)
            except OSError:
                pass


def run(kind: str, found, finder, folder: Path, rest: list[str], message: str | None, dry: bool, made: list[str]) -> int:
    if dry:
        extra = claude_args(made) if kind == "claude" else codex_args() if kind == "codex" else []
        print(json.dumps({"program": kind, "found": found.path, "state": found.state, "version": found.version, "folder": str(folder),
                          "arguments": extra, "message": with_message(kind, message), "file": ensure_file(kind, folder, True) if kind in FILES else None, "skill": skill_hint(kind, folder)}, indent=2))
        return 0
    if found.state != "runs" or not found.path:
        say(finder.sentence(found, finder.install(kind)))
        return 1
    env = finder.child_env(found.path)
    for name in ("FORMMARK_TOKEN", "FORMMARK_TAB_TOKEN", "FORMMARK_MCP_URL", MESSAGE_VAR, MESSAGE_FILE_VAR):
        env.pop(name, None)
    try:
        command = command_for(finder, kind, found.path, rest, message, env, made)
    except finder.CommandLineRefused as exc:
        say(f"{exc} Nothing was started.")
        return 1
    told = ensure_file(kind, folder, False) if kind in FILES else None
    if told:
        say(told)
    hint = skill_hint(kind, folder)
    if hint:
        say(hint)
    return subprocess.call(command, cwd=str(folder), env=env)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
