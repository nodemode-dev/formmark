from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import threading
import time
from pathlib import Path

from app.core import config, guard
from app.services import agent_extra, agent_lookup, providers, terminal

agent_extra.register(agent_lookup)
CONTRACT = "2.3.1"
KINDS = agent_extra.KINDS
OVERRIDES = {kind: (f"FORMMARK_{kind.upper()}_BIN",) for kind in KINDS}
OPENCODE_VAR = "OPENCODE_CONFIG"
OLLAMA_WAIT = 15.0
SHELL_WAIT = 10.0
CHECK_WAIT = 15.0
CACHE_SECONDS = 60.0
SERVER = "formmark_tab"
TOKEN_VAR = "FORMMARK_TAB_TOKEN"
MCP_URL_VAR = "FORMMARK_MCP_URL"
HEADER = "X-FormMark-Token"
SCOPE = ("/mcp",)
OWN_FOLDER = ("cursor", "antigravity", "grok", "opencode")
SKILL = "formmark-driving"
SKIP_FILES = {".DS_Store"}
TITLES = agent_extra.TITLES
GROK_PLAN = "Grok Build needs a SuperGrok or X Premium+ plan to sign in; FormMark works the same without it."
NOTE = ("You are running in a tab of the agent dock inside FormMark, the app open on this computer. "
        "The formmark_tab MCP server is that window's engine: its formmark_* tools act on the project open there, and the person sees every change. "
        "Use the formmark-driving skill when it is available.")
_cache: dict = {"at": 0.0, "value": None}
_open_lock = threading.Lock()


def mcp_url(port: int) -> str:
    return f"http://127.0.0.1:{port}/mcp"


def child_env(path: str | None = None) -> dict:
    return agent_lookup.child_env(path, shell_timeout=SHELL_WAIT)


def located(kind: str, fresh: bool = False) -> agent_lookup.Found:
    found = agent_lookup.find(kind, setting=None, override_vars=OVERRIDES.get(kind, ()), shell_timeout=SHELL_WAIT, fresh=fresh)
    return agent_lookup.check(found, child_env(found.path), CHECK_WAIT, fresh)


def usable(kind: str) -> agent_lookup.Found:
    found = located(kind)
    return found if found.state == "runs" else located(kind, fresh=True)


def said(found: agent_lookup.Found) -> str:
    return agent_lookup.sentence(found, agent_lookup.install(found.program), "")


def signed_in(path: str) -> bool | None:
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        return True
    try:
        out = agent_lookup.run([path, "auth", "status"], child_env(path), CHECK_WAIT)
        data = json.loads(out.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return bool(data.get("loggedIn")) if isinstance(data, dict) and "loggedIn" in data else None


def brief(found: agent_lookup.Found) -> str:
    if found.state == "broken":
        return f"{found.title} is at {agent_lookup.short(found.path or '')} but does not start: {found.error}."
    var = OVERRIDES.get(found.program, ("",))[0]
    return (f"{found.title} was not found on this computer. FormMark looked on its own PATH, in the usual install folders and on your shell's PATH; "
            f"for a copy kept elsewhere, start FormMark with {var} set to its path.")


def codex_signed_in(path: str) -> bool | None:
    try:
        out = agent_lookup.run([path, "login", "status"], child_env(path), CHECK_WAIT)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (out.stdout + "\n" + out.stderr).lower()
    if out.returncode == 0 and "logged in" in text and "not logged in" not in text:
        return True
    return False if "not logged in" in text else None


def report(fresh: bool = False) -> dict:
    if not fresh and _cache["value"] is not None and time.time() - _cache["at"] < CACHE_SECONDS:
        return _cache["value"]
    out = {}
    for kind in KINDS if not config.on_android() else ():
        found = located(kind, fresh)
        install = agent_lookup.install(kind)
        ask = {"claude": signed_in, "codex": codex_signed_in}.get(kind)
        signed = ask(found.path) if ask and found.state == "runs" and found.path else None
        out[kind] = agent_lookup.answer(found, install, "") | {"signedIn": signed, "install": install, "title": found.title, "label": TITLES[kind]}
        if found.state != "runs":
            out[kind]["note"] = brief(found) + (" " + GROK_PLAN if kind == "grok" else "")
    for kind in KINDS if config.on_android() else ():
        out[kind] = {"installed": False, "version": None, "install": "", "signedIn": None, "title": TITLES[kind], "label": TITLES[kind],
                     "note": config.not_on_android(f"The {TITLES[kind]} program", "Agents that run in Termux are in the dock's Termux tab.")}
    address = ollama_entry().get("base_url") or ""
    if address and providers.answers({"id": "ollama", "name": "Ollama", "kind": "preset", "base_url": address}):
        out["ollama"]["server"] = address
        if not out["ollama"]["installed"]:
            out["ollama"]["note"] = f"An Ollama server answers at {address}. Choose Ollama in Preferences, Providers to use its models in the Assistant tab."
    _cache.update(at=time.time(), value=out)
    return out


def ollama_entry() -> dict:
    return providers.find(providers.normalised(providers.section("providers")), "ollama") or {}


def ollama_model(path: str, env: dict) -> str | None:
    chosen = ollama_entry().get("model")
    if chosen:
        return chosen
    try:
        out = agent_lookup.run([path, "list"], env, OLLAMA_WAIT)
    except (OSError, subprocess.SubprocessError, agent_lookup.CommandLineRefused):
        return None
    rows = [line.split()[0] for line in (out.stdout or "").splitlines()[1:] if line.strip()]
    return rows[0] if rows else None


def opencode_file(folder: Path) -> Path:
    entry = {"type": "remote", "url": "{env:" + MCP_URL_VAR + "}", "headers": {HEADER: "{env:" + TOKEN_VAR + "}"}, "enabled": True}
    path = folder / "opencode.json"
    _write_private(path, {"$schema": "https://opencode.ai/config.json", "mcp": {SERVER: entry}})
    return path


def tab_folder(kind: str) -> Path:
    folder = config.data_dir() / "agent-tabs" / kind
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    return folder


def _write_private(path: Path, data: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    part = path.with_name(path.name + f".part-{os.getpid()}")
    with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, indent=2) + "\n")
    os.replace(part, path)


def _servers(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8") or "{}") if path.exists() else {}
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        raise OSError(f"{path} is not an MCP servers file FormMark can read, so it was left alone")
    return data


def antigravity_file(folder: Path) -> Path:
    return folder / ".agents" / "mcp_config.json"


def write_antigravity(folder: Path, port: int, token: str) -> None:
    path = antigravity_file(folder)
    data = _servers(path)
    data.setdefault("mcpServers", {})[SERVER] = {"serverUrl": mcp_url(port), "headers": {HEADER: token}}
    _write_private(path, data)


def remove_antigravity(folder: Path, token: str) -> None:
    path = antigravity_file(folder)
    try:
        data = _servers(path)
        entry = data.get("mcpServers", {}).get(SERVER)
        if not isinstance(entry, dict) or (entry.get("headers") or {}).get(HEADER) != token:
            return
        del data["mcpServers"][SERVER]
        _write_private(path, data)
    except (OSError, ValueError):
        return


def grok_folder() -> Path:
    folder = tab_folder("grok") / secrets.token_hex(6)
    folder.mkdir(mode=0o700)
    return folder


def write_grok(folder: Path, port: int, token: str) -> None:
    path = folder / ".mcp.json"
    data = _servers(path)
    data.setdefault("mcpServers", {})[SERVER] = {"type": "http", "url": mcp_url(port), "headers": {HEADER: token}}
    _write_private(path, data)


def remove_grok(folder: Path) -> None:
    shutil.rmtree(folder, ignore_errors=True)


def write_cursor(folder: Path) -> None:
    path = folder / ".cursor" / "mcp.json"
    entry = {"url": "${env:" + MCP_URL_VAR + "}", "headers": {HEADER: "${env:" + TOKEN_VAR + "}"}}
    data = _servers(path)
    if data.get("mcpServers", {}).get(SERVER) == entry and (path.stat().st_mode & 0o077) == 0:
        return
    data.setdefault("mcpServers", {})[SERVER] = entry
    _write_private(path, data)


def _write_text(path: Path, text: str) -> None:
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + f".part-{os.getpid()}")
    part.write_text(text, encoding="utf-8")
    os.replace(part, path)


def _copy_tree(source: Path, target: Path) -> None:
    wanted = {p.relative_to(source): p for p in source.rglob("*") if p.is_file() and p.name not in SKIP_FILES}
    if target.is_dir():
        for p in sorted(target.rglob("*"), reverse=True):
            if p.is_file() and p.relative_to(target) not in wanted:
                p.unlink()
    for rel, p in wanted.items():
        _write_text(target / rel, p.read_text(encoding="utf-8"))


def guide_text(kind: str) -> str:
    skill = ".agents/skills/" + SKILL + "/SKILL.md"
    lines = [f"# {TITLES.get(kind, kind)} in FormMark's agent dock", "", NOTE, "",
             f"Read `{skill}` before the first change when it is here; it routes to the right sub-skill for each task."]
    return "\n".join(lines) + "\n"


def write_guide(kind: str, folder: Path) -> None:
    source = config.PACKS_DIR / SKILL
    if source.is_dir():
        _copy_tree(source, folder / ".agents" / "skills" / SKILL)
    _write_text(folder / "AGENTS.md", guide_text(kind))
    if kind == "cursor":
        _write_text(folder / ".cursor" / "rules" / "formmark.mdc", "---\ndescription: FormMark's agent dock tab\nalwaysApply: true\n---\n\n" + guide_text(kind))


def claude_files(port: int, note: str = NOTE) -> tuple[Path, Path]:
    folder = tab_folder("claude")
    stem = secrets.token_hex(6)
    config_file, note_file = folder / f"mcp-{stem}.json", folder / f"note-{stem}.md"
    _write_private(config_file, {"mcpServers": {SERVER: {"type": "http", "url": mcp_url(port), "headers": {HEADER: "${" + TOKEN_VAR + "}"}}}})
    with os.fdopen(os.open(note_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:
        fh.write(note + "\n")
    return config_file, note_file


def remove_files(*paths: Path) -> None:
    for path in paths:
        try:
            path.unlink()
        except OSError:
            pass


def claude_args(files: tuple[Path, Path], prompt: str | None, resume: str | None) -> list[str]:
    args = ["--mcp-config", str(files[0]), "--allowedTools", f"mcp__{SERVER}", "--append-system-prompt-file", str(files[1])]
    if resume:
        args += ["--resume", resume]
    if prompt:
        args += ["--", prompt]
    return args


def toml_text(value: str) -> str:
    return f"'{value}'" if "'" not in value and "\n" not in value else json.dumps(value)


def codex_args(port: int, with_note: bool = True) -> list[str]:
    args = ["-c", f'mcp_servers.{SERVER}.url="{mcp_url(port)}"',
            "-c", f'mcp_servers.{SERVER}.env_http_headers={{"{HEADER}"="{TOKEN_VAR}"}}']
    return [*args, "-c", f"developer_instructions={toml_text(NOTE)}"] if with_note else args


def start_words(words: list[str]) -> list[str]:
    try:
        return agent_lookup.start_argv(words)
    except agent_lookup.CommandLineRefused as err:
        raise LookupError(str(err)) from None


def open_terminal(kind: str, port: int, cols: int, rows: int, prompt: str | None = None, resume: str | None = None) -> dict:
    if kind not in KINDS:
        raise ValueError(f"No agent program called {kind}")
    with _open_lock:
        if kind == "claude" and prompt and not resume:
            running = terminal.live("claude")
            if running is not None:
                terminal.write(running.id, prompt.replace("\r\n", "\n").replace("\r", "\n") + "\r")
                return running.describe()
        found = usable(kind)
        if found.state != "runs" or not found.path:
            raise LookupError(said(found))
        files = claude_files(port) if kind == "claude" else None
        typed = None if kind == "claude" else prompt
        try:
            if kind == "ollama":
                model = ollama_model(found.path, child_env(found.path))
                extra = ["run", model] if model else ["list"]
            else:
                extra = claude_args(files, prompt, resume) if files else codex_args(port) if kind == "codex" else []
            argv = start_words([found.path, *extra])
        except LookupError:
            if kind == "codex":
                argv = start_words([found.path, *codex_args(port, False)])
            elif not (files and prompt):
                if files:
                    remove_files(*files)
                raise
            else:
                typed = prompt
                try:
                    argv = start_words([found.path, *claude_args(files, None, resume)])
                except LookupError:
                    remove_files(*files)
                    raise
        own = (grok_folder() if kind == "grok" else tab_folder(kind)) if kind in OWN_FOLDER else None
        folder = own or Path(terminal.workdir())
        token = guard.issue_run_token(SCOPE, kind)
        env = agent_lookup.child_env(found.path, base=terminal.base_env(), extra={TOKEN_VAR: token, MCP_URL_VAR: mcp_url(port)}, shell_timeout=SHELL_WAIT)
        filed = kind == "antigravity"
        try:
            if own:
                write_guide(kind, own)
            if kind == "opencode":
                env[OPENCODE_VAR] = str(opencode_file(own))
            if kind == "cursor":
                write_cursor(own)
            if filed:
                write_antigravity(own, port, token)
            if kind == "grok":
                write_grok(own, port, token)
            session = terminal.open_session(str(folder), cols, rows, found.title, argv, env, kind)
        except BaseException:
            guard.revoke_run_token(token)
            if filed:
                remove_antigravity(own, token)
            if kind == "grok":
                remove_grok(own)
            if files:
                remove_files(*files)
            raise
        if files and prompt and typed is None:
            session.argv = start_words([found.path, *claude_args(files, None, resume)])
        if typed:
            terminal.type_when_ready(session, typed)
        if files:
            session.on_close.append(lambda: remove_files(*files))
        held = {"token": token}

        def renew() -> None:
            fresh = guard.issue_run_token(SCOPE, kind)
            session.env = dict(session.env or {}) | {TOKEN_VAR: fresh}
            if filed:
                write_antigravity(own, port, fresh)
            if kind == "grok":
                write_grok(own, port, fresh)
            guard.revoke_run_token(held["token"])
            held["token"] = fresh

        session.renew = renew
        session.on_close.append(lambda: guard.revoke_run_token(held["token"]))
        if filed:
            session.on_close.append(lambda: remove_antigravity(own, held["token"]))
        if kind == "grok":
            session.on_close.append(lambda: remove_grok(own))
        return session.describe()


def _forget_when_done(session: terminal.Session) -> None:
    def wait() -> None:
        while session.alive:
            time.sleep(1.0)
        agent_lookup.forget()
        _cache["value"] = None
    threading.Thread(target=wait, name=f"install-{session.id}", daemon=True).start()


def install_tab(kind: str, cols: int = 100, rows: int = 30) -> dict:
    if kind not in KINDS:
        raise ValueError(f"There is no agent program called {kind}.")
    env = terminal.base_env()
    argv, line = agent_lookup.install_argv(kind, env), agent_lookup.install(kind)
    if not argv:
        raise LookupError(f"FormMark has no install command for {TITLES[kind]} on this computer.")
    title = f"Install {TITLES[kind]}"
    running = next((s for s in terminal.SESSIONS.values() if s.kind == "shell" and s.alive and s.title == title), None)
    if running is not None:
        return running.describe() | {"install": line}
    session = terminal.open_session(str(Path.home()), cols, rows, title, argv, env, "shell")
    terminal.announce(session, f"\x1b[1m> {line}\x1b[0m\r\n")
    _forget_when_done(session)
    return session.describe() | {"install": line}
