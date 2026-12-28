import importlib
import pkgutil
import threading
from dataclasses import dataclass, field
from typing import Callable

TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool}
_lock = threading.Lock()
_loaded = {"done": False}


class CommandError(ValueError):
    pass


class Unknown(LookupError):
    pass


class Exists(CommandError):
    def __init__(self, fact: str, param: str) -> None:
        super().__init__("%s Nothing was written; pass %s: true to replace what is there." % (fact, param))
        self.fact = fact
        self.param = param


@dataclass(frozen=True)
class Param:
    name: str
    type: str
    summary: str
    required: bool = True
    max_length: int = 0

    def entry(self) -> dict:
        out = {"name": self.name, "type": self.type, "summary": self.summary, "required": self.required}
        if self.max_length:
            out["maxLength"] = self.max_length
        return out

    def schema(self) -> dict:
        out = {"type": self.type, "description": self.summary}
        if self.type == "string" and self.max_length:
            out["maxLength"] = self.max_length
        return out


@dataclass
class Command:
    name: str
    title: str
    summary: str
    run: Callable
    params: tuple[Param, ...] = ()
    read_only: bool = False
    extra: dict = field(default_factory=dict)
    window_only: bool = False
    destructive: bool | None = None
    idempotent: bool | None = None
    session: bool = False
    unlocked: bool = False

    def entry(self) -> dict:
        out = {"name": self.name, "title": self.title, "summary": self.summary, "params": [p.entry() for p in self.params], "readOnly": self.read_only}
        if self.window_only:
            out["windowOnly"] = True
        return out

    def window_only_refusal(self) -> str:
        return "%s (%s) runs only from the FormMark window, so nothing was asked and nothing changed: ask the person to run it there, from the menu or the command palette." % (self.title, self.name)

    def schema(self) -> dict:
        return {
            "type": "object",
            "properties": {p.name: p.schema() for p in self.params},
            "required": [p.name for p in self.params if p.required],
            "additionalProperties": False,
        }

    def clean(self, given) -> dict:
        if given is None:
            given = {}
        if not isinstance(given, dict):
            raise CommandError("The parameters of %s are an object." % self.name)
        known = {p.name: p for p in self.params}
        extra = sorted(set(given) - set(known))
        if extra:
            raise CommandError("%s takes no parameter %s." % (self.name, ", ".join(extra)))
        out = {}
        for p in self.params:
            if p.name not in given:
                if p.required:
                    raise CommandError("%s needs %s (%s)." % (self.name, p.name, p.type))
                continue
            value = given[p.name]
            if isinstance(value, bool) and p.type != "boolean" or not isinstance(value, TYPES[p.type]):
                raise CommandError("%s of %s is a %s." % (p.name, self.name, p.type))
            if p.type == "string" and p.max_length and len(value) > p.max_length:
                raise CommandError("%s of %s is at most %d characters." % (p.name, self.name, p.max_length))
            out[p.name] = value
        return out


COMMANDS: dict[str, Command] = {}


def command(name: str, title: str, summary: str, params=(), read_only: bool = False, window_only: bool = False,
            destructive: bool | None = None, idempotent: bool | None = None, session: bool = False, unlocked: bool = False):
    def wrap(fn):
        COMMANDS[name] = Command(name, title, summary, fn, tuple(params), read_only, window_only=window_only,
                                 destructive=destructive, idempotent=idempotent, session=session, unlocked=unlocked)
        return fn

    return wrap


def load_modules() -> None:
    with _lock:
        if _loaded["done"]:
            return
        from app.cmd import commands

        for info in pkgutil.iter_modules(commands.__path__):
            importlib.import_module("app.cmd.commands." + info.name)
        _loaded["done"] = True


def resolve(name: str) -> Command | None:
    load_modules()
    return COMMANDS.get(str(name).strip())


def catalogue() -> list[dict]:
    load_modules()
    return [c.entry() for c in sorted(COMMANDS.values(), key=lambda c: c.name)]


def commands() -> list[Command]:
    load_modules()
    return sorted(COMMANDS.values(), key=lambda c: c.name)
