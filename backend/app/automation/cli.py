import json
import os
import sys
import tempfile

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
HELP = """usage: formmark-engine <command> [options]

  commands [FILTER]                  print the command catalogue as JSON
  run NAME [PARAMS]                  run a command; PARAMS is a JSON object, or key=value words
  doc                                print the open project's summary and the revision
  undo [N]                           undo the last N changes (1 when omitted)
  redo [N]                           redo N changes undo took back
  batch FILE|-                       run a JSON list of {command, params} steps as one undo step
  prompt [NAME] [PARAMS]             list the agent prompts, or print one filled in
  resource list|URI                  list the formmark:// resources, or read one (PNG as base64)
  script FILE.py [ARGS] [--project PATH] [--output PATH] [--replace] [--dry-run] [--json]
                                     run a Python script with no window: open the project, run
                                     the script, save the project (in place, or to --output);
                                     --replace lets --output replace a different project there;
                                     ARGS are key=value words or a JSON object for formmark.args
  mcp [--connect HOST:PORT|auto] [--headless]
                                     MCP server on standard input and output: a bridge to the
                                     running engine when one answers, else headless

shared: --settings-dir DIR (empty means a throwaway folder), --compact, --version, --help
Each command prints one JSON object. When the engine is running the command goes through it,
so the window shows the change; otherwise it runs here on the same data folder.
exit codes: 0 success, 1 a command failed, 2 usage error
"""


class Usage(Exception):
    pass


class Failed(Exception):
    pass


def err(text: str) -> None:
    sys.stderr.write(text + "\n")
    sys.stderr.flush()


def out(obj, compact: bool = False) -> None:
    text = json.dumps(obj, separators=(",", ":") if compact else None, indent=None if compact else 2, ensure_ascii=False)
    try:
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
    except BrokenPipeError:
        pass


def split(argv: list, valued: tuple = ("--settings-dir", "--connect"), flags: tuple = ("--compact", "--headless")) -> tuple[list, dict]:
    pos, opts = [], {}
    i = 0
    while i < len(argv):
        token = argv[i]
        name, eq, inline = token.partition("=")
        if token == "--":
            pos.extend(argv[i + 1:])
            break
        if name in valued:
            if eq:
                opts[name] = inline
            else:
                i += 1
                if i >= len(argv):
                    raise Usage("The option %s needs a value." % name)
                opts[name] = argv[i]
        elif token in flags:
            opts[token] = True
        elif token.startswith("--"):
            raise Usage("Unknown option %s." % name)
        else:
            pos.append(token)
        i += 1
    return pos, opts


def settings_dir(opts: dict) -> None:
    given = opts.get("--settings-dir")
    if given is None:
        return
    if given == "":
        given = tempfile.mkdtemp(prefix="formmark-cli-")
    os.environ["FORMMARK_DATA_DIR"] = given


def params_of(words: list) -> dict:
    if not words:
        return {}
    if len(words) == 1 and words[0].lstrip().startswith("{"):
        try:
            value = json.loads(words[0])
        except ValueError as exc:
            raise Usage("PARAMS is not JSON: %s." % exc)
        if not isinstance(value, dict):
            raise Usage("PARAMS is a JSON object.")
        return value
    found = {}
    for word in words:
        key, eq, raw = word.partition("=")
        if not eq or not key:
            raise Usage("Write each parameter as key=value, or give one JSON object.")
        try:
            found[key] = json.loads(raw)
        except ValueError:
            found[key] = raw
    return found


CLI_AGENT = "the formmark command line"


def call(url: str, tool: str, args: dict) -> dict:
    from app.automation import mcp, stdio

    text = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}})
    body, ok = stdio.forward(url, stdio.agent_key(), text, mcp.LEGACY[0], CLI_AGENT)
    if not ok:
        raise Failed("The engine stopped answering or refused the call: %s." % body)
    try:
        reply = json.loads(body or "")
    except ValueError:
        raise Failed("The engine's /mcp answered something that is not JSON.")
    if not isinstance(reply, dict) or "error" in reply:
        message = (reply.get("error") or {}).get("message") if isinstance(reply, dict) else None
        raise Failed(str(message or "The engine refused the call."))
    result = reply.get("result") or {}
    data = result.get("structuredContent")
    if result.get("isError"):
        raise Failed(str((data or {}).get("error") or "The engine refused the call."))
    return data if isinstance(data, dict) else {}


def engine() -> str | None:
    from app.automation import stdio

    url = stdio.running_engine()
    if not url:
        return None
    try:
        found = stdio.same_folder(url)
    except stdio.OtherFolder as exc:
        raise Failed(str(exc))
    if found and found.get("restart"):
        err(stdio.RESTART)
    return url


def cmd_commands(pos: list, opts: dict) -> dict:
    if len(pos) > 1:
        raise Usage("commands takes at most one filter.")
    from app.cmd import registry

    items = registry.catalogue()
    word = pos[0].lower() if pos else ""
    if word:
        items = [i for i in items if word in i["name"].lower() or word in i["title"].lower() or word in i["summary"].lower()]
    return {"commands": items}


def cmd_run(pos: list, opts: dict) -> dict:
    if not pos:
        raise Usage("run needs a command name.")
    name, params = pos[0], params_of(pos[1:])
    from app.cmd import registry, runner

    entry = registry.resolve(name)
    if entry is not None and entry.window_only:
        raise Failed(entry.window_only_refusal())
    url = engine()
    if url:
        return call(url, "formmark_execute", {"command": name, "params": params})

    try:
        return runner.run(name, params)
    except (LookupError, registry.CommandError) as exc:
        raise Failed(str(exc))


def cmd_doc(pos: list, opts: dict) -> dict:
    if pos:
        raise Usage("doc takes no arguments.")
    url = engine()
    if url:
        return call(url, "formmark_get_doc", {})
    from app.doc.project import project as document

    return document().snapshot()


def steps_of(pos: list) -> int:
    if len(pos) > 1:
        raise Usage("Give at most one step count.")
    try:
        steps = int(pos[0]) if pos else 1
    except ValueError:
        raise Usage("The step count is a whole number.")
    if not 1 <= steps <= 200:
        raise Usage("The step count is between 1 and 200.")
    return steps


def history(kind: str):
    def handler(pos: list, opts: dict) -> dict:
        steps = steps_of(pos)
        url = engine()
        if url:
            return call(url, "formmark_" + kind, {"steps": steps})
        from app.cmd import runner

        return getattr(runner, kind)(steps)

    return handler


def cmd_mcp(pos: list, opts: dict) -> int:
    if pos:
        raise Usage("mcp takes no positional arguments.")
    from app.automation import stdio

    connect = opts.get("--connect")
    if connect is not None and opts.get("--headless"):
        raise Usage("--connect and --headless cannot be used together.")
    if connect is not None:
        if not connect:
            raise Usage("--connect needs HOST:PORT or auto; it never falls back to headless.")
        try:
            stdio.engine_url(connect)
        except RuntimeError as exc:
            raise Usage(str(exc))
        return stdio.serve_bridge(connect)
    if not opts.get("--headless") and engine():
        return stdio.serve_bridge()
    return stdio.serve_headless()


def cmd_batch(pos: list, opts: dict) -> dict:
    if len(pos) != 1:
        raise Usage("batch needs one JSON file of steps, or - to read them from standard input.")
    try:
        text = sys.stdin.read() if pos[0] == "-" else open(pos[0], encoding="utf-8").read()
        steps = json.loads(text)
    except OSError as exc:
        raise Usage("The steps file could not be read: %s." % exc.strerror)
    except ValueError as exc:
        raise Usage("The steps are not JSON: %s." % exc)
    if isinstance(steps, dict):
        steps = steps.get("steps")
    if not isinstance(steps, list):
        raise Usage("The steps are a JSON list like [{\"command\": \"glyph.add\", \"params\": {\"name\": \"a\"}}].")
    url = engine()
    if url:
        return call(url, "formmark_batch", {"steps": steps})
    from app.cmd import registry, runner

    try:
        return runner.run_batch(steps)
    except (LookupError, registry.CommandError) as exc:
        raise Failed(str(exc))


def cmd_prompt(pos: list, opts: dict) -> dict:
    from app.automation import prompts

    if not pos:
        return {"prompts": prompts.listing()}
    try:
        got = prompts.get(pos[0], params_of(pos[1:]))
    except (LookupError, ValueError) as exc:
        raise Failed(str(exc))
    return {"prompt": pos[0], "text": got["messages"][0]["content"]["text"]}


def cmd_resource(pos: list, opts: dict) -> dict:
    if len(pos) != 1:
        raise Usage("resource needs one formmark:// address; run resource list to see the templates.")
    from app.automation import resources

    if pos[0] == "list":
        return {"templates": resources.TEMPLATES}
    try:
        found = resources.read(pos[0])
    except (LookupError, ValueError) as exc:
        raise Failed(str(exc))
    if found is None:
        raise Failed("FormMark has no resource %s; run resource list to see the templates." % pos[0])
    return found


AGENT_SHELL = ("FORMMARK_TAB_TOKEN", "CLAUDECODE", "CODEX_SANDBOX", "CODEX_SANDBOX_NETWORK_DISABLED", "CURSOR_AGENT", "GEMINI_CLI", "OPENCODE")


def _confirm_from_agent_shell(source, lines: int) -> None:
    found = [v for v in AGENT_SHELL if os.environ.get(v)]
    if not found:
        return
    if not sys.stdin.isatty():
        raise Failed("This command line runs inside an agent program (%s), and a script runs with the person's rights, so it was not run. "
                     "An agent runs scripts with script.run through FormMark's MCP server, which asks the person in the window; "
                     "or the person runs this command in their own terminal." % ", ".join(found))
    err("%s (%d lines) was started from inside an agent program. Read it first; run it? Type yes to run." % (source, lines))
    if sys.stdin.readline().strip().lower() != "yes":
        raise Failed("Not run: the person did not type yes.")


def cmd_script(pos: list, opts: dict) -> dict | None:
    from pathlib import Path

    if not pos:
        raise Usage("script needs a .py file.")
    source = _here(pos[0])
    if source.suffix.lower() != ".py" or not source.is_file():
        raise Usage("%s is not a .py file." % source)
    try:
        code = source.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise Usage("%s could not be read: %s." % (source, exc))
    words = pos[1:]
    args_text = words[0] if len(words) == 1 and words[0].lstrip().startswith("{") else " ".join(_quote(w) for w in words)
    _confirm_from_agent_shell(source, code.count("\n") + 1)
    if opts.get("--settings-dir") is None:
        os.environ["FORMMARK_DATA_DIR"] = tempfile.mkdtemp(prefix="formmark-script-")
    from app.cmd import registry, runner
    from app.doc import events
    from app.scripting import engine as scripts

    project, output, dry, as_json = opts.get("--project"), opts.get("--output"), bool(opts.get("--dry-run")), bool(opts.get("--json"))
    replace = bool(opts.get("--replace"))
    try:
        if project:
            runner.run("project.open", {"path": str(_here(project))})
        if output and not dry and not replace:
            from app.cmd.commands.project import other_project
            from app.doc import fmark
            from app.doc.project import project as document

            taken = other_project(document(), fmark.place(_here(output)))
            if taken:
                raise Failed("%s The script was not run; add --replace to replace that project, or give --output another path." % taken)
        found, rest = scripts.parse_args(args_text)
        out, mistakes = sys.__stdout__, sys.__stderr__

        def show(m: dict) -> None:
            if m.get("type") != "script" or as_json:
                return
            if m.get("out"):
                out.write(m["out"])
                out.flush()
            p = m.get("progress")
            if p and p.get("text") and mistakes.isatty():
                mistakes.write("\r%3d%% %s\033[K" % (round(p["fraction"] * 100), p["text"][:60]))
                mistakes.flush()

        events.subscribe(show)
        item = scripts.start(code, source.name, found, rest, "command line", not dry)
        try:
            while not item.done.wait(0.2):
                pass
        except KeyboardInterrupt:
            item.stop()
            item.done.wait(10)
        events.unsubscribe(show)
        summary = item.view(0 if not as_json else scripts.OUTPUT_MAX)
        if item.state == "done" and item.paths and not dry:
            if output:
                r = runner.run("project.save_as", {"path": str(_here(output)), "replace": replace})
            elif project:
                r = runner.run("project.save", {})
            else:
                r = None
            if r is not None:
                summary["saved"] = r["result"].get("path") if isinstance(r.get("result"), dict) else None
    except (LookupError, registry.CommandError) as exc:
        raise Failed(str(exc))
    if as_json:
        return summary
    if summary["traceback"]:
        err(summary["traceback"].rstrip())
    changed = len(summary["changedGlyphs"])
    tail = "" if not summary.get("saved") else ", saved %s" % summary["saved"]
    err("%s: %s in %.2f s, %d glyph%s changed%s%s" % (source.name, summary["state"], summary["seconds"], changed, "" if changed == 1 else "s",
                                                   " (dry run, nothing kept)" if dry and summary["state"] != "error" else "", tail))
    if summary["state"] != "done" and not (dry and summary["state"] == "checked"):
        raise Failed(summary["error"] or "The script did not finish.")
    return None


def _here(text: str):
    from pathlib import Path

    p = Path(text).expanduser()
    return (p if p.is_absolute() else Path(os.environ.get("FORMMARK_CALLER_DIR") or os.getcwd()) / p).resolve()


def _quote(word: str) -> str:
    import shlex

    return shlex.quote(word)


COMMANDS = {"commands": cmd_commands, "run": cmd_run, "doc": cmd_doc, "undo": history("undo"), "redo": history("redo"),
            "batch": cmd_batch, "prompt": cmd_prompt, "resource": cmd_resource, "script": cmd_script}
SPLITS = {"script": (("--settings-dir", "--project", "--output"), ("--compact", "--dry-run", "--json", "--replace"))}


def main(argv: list) -> int:
    if argv and argv[0] == "cli":
        argv = argv[1:] or ["help"]
    if not argv or argv[0] in ("--help", "-h", "help"):
        sys.stdout.write(HELP)
        return EXIT_OK if argv else EXIT_USAGE
    if argv[0] == "--version":
        from app import __version__

        out({"app": "formmark", "version": __version__}, True)
        return EXIT_OK
    name = argv[0]
    if name != "mcp" and name not in COMMANDS:
        err("Unknown command %s. Run formmark-engine --help." % name)
        return EXIT_USAGE
    try:
        pos, opts = split(argv[1:], *SPLITS.get(name, ()))
        settings_dir(opts)
        if name == "mcp":
            return cmd_mcp(pos, opts)
        answer = COMMANDS[name](pos, opts)
        if answer is not None:
            out(answer, bool(opts.get("--compact")))
        return EXIT_OK
    except Usage as exc:
        err("formmark-engine %s: %s" % (name, exc))
        return EXIT_USAGE
    except (Failed, RuntimeError) as exc:
        if name == "mcp":
            err(str(exc))
        else:
            out({"ok": False, "error": str(exc)}, True)
        return EXIT_FAILED
    except KeyboardInterrupt:
        return 130
