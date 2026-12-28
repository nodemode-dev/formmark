import atexit
import copy
import json
import os
import threading
from pathlib import Path

from app.core import config
from app.doc import booleans, events, metrickeys, model, skins
from app.doc.model import ModelError

HISTORY = 200
WORK_DELAY = 0.6
RECENT_MAX = 12
STATE_NAME = "project-state.json"
WORK_NAME = "open-project.json"
_MISSING = {"$missing": True}


def _read(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write(path: Path, body) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part-%d" % os.getpid())
    part.write_text(json.dumps(body, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(part, path)


def _key(path: tuple) -> str:
    return "/".join(str(p) for p in path)


class Project:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.lock = threading.RLock()
        self.data: dict | None = None
        self.path: str | None = None
        self.revision = 0
        self.saved_revision = 0
        self.opened = 0
        self.undo_stack: list[tuple[str, list]] = []
        self.redo_stack: list[tuple[str, list]] = []
        self._touched: dict | None = None
        self._timer: threading.Timer | None = None
        state = _read(folder / STATE_NAME) or {}
        self.recent: list[str] = [p for p in state.get("recent", []) if isinstance(p, str)][:RECENT_MAX]
        self.last_path: str | None = state.get("last") if isinstance(state.get("last"), str) else None
        self.restored = False
        self._load_work()
        atexit.register(self.flush)

    def _load_work(self) -> None:
        body = _read(self.folder / WORK_NAME)
        if not isinstance(body, dict):
            return
        self.revision = int(body.get("revision") or 0)
        if not isinstance(body.get("project"), dict):
            return
        try:
            self.data = model.check_project(body["project"])
        except ModelError:
            return
        self.path = body.get("path") if isinstance(body.get("path"), str) else None
        self.revision = int(body.get("revision") or 0)
        self.saved_revision = int(body.get("saved", -1))
        self.undo_stack = [(s[0], s[1]) for s in body.get("undo", []) if isinstance(s, list) and len(s) == 2]
        self.redo_stack = [(s[0], s[1]) for s in body.get("redo", []) if isinstance(s, list) and len(s) == 2]
        self.restored = self.dirty

    @property
    def dirty(self) -> bool:
        return self.data is not None and self.revision != self.saved_revision

    def need(self) -> dict:
        if self.data is None:
            raise ModelError("No project is open: make one with project.new or open one with project.open.")
        return self.data

    def get(self, path: tuple):
        node = self.need()
        for part in path:
            if isinstance(node, dict):
                if part not in node:
                    return _MISSING
                node = node[part]
            elif isinstance(node, list) and isinstance(part, int) and 0 <= part < len(node):
                node = node[part]
            else:
                return _MISSING
        return node

    def _remember(self, path: tuple) -> None:
        if self._touched is None:
            raise RuntimeError("a project change runs inside Project.change")
        key = tuple(path)
        if key not in self._touched:
            self._touched[key] = copy.deepcopy(self.get(key))

    def _place(self, path: tuple, value) -> None:
        node = self.data
        for part in path[:-1]:
            node = node[part]
        if value is _MISSING or value == _MISSING:
            if isinstance(node, dict):
                node.pop(path[-1], None)
            return
        node[path[-1]] = value

    def set(self, path: tuple, value) -> None:
        self._remember(path)
        self._place(tuple(path), value)

    def delete(self, path: tuple) -> None:
        self._remember(path)
        self._place(tuple(path), _MISSING)

    def change(self, label: str, work):
        with self.lock:
            self.need()
            self._touched = {}
            try:
                result = work(self)
                metrickeys.follow(self, list(self._touched))
                booleans.follow(self, dict(self._touched))
                skins.follow(self, list(self._touched))
            except BaseException:
                for path, before in reversed(list(self._touched.items())):
                    self._place(path, before)
                self._touched = None
                raise
            steps = []
            for path, before in self._touched.items():
                after = copy.deepcopy(self.get(path))
                if after != before:
                    steps.append((list(path), before, after))
            self._touched = None
            if steps:
                self.undo_stack.append((label, steps))
                del self.undo_stack[:-HISTORY]
                self.redo_stack.clear()
                self._changed([_key(s[0]) for s in steps])
            return result

    def pending(self) -> list[tuple]:
        if self._touched is None:
            return []
        return [path for path, before in self._touched.items() if self.get(path) != before]

    def trial(self, work):
        with self.lock:
            self.need()
            self._touched = {}
            try:
                result = work(self)
                metrickeys.follow(self, list(self._touched))
                return result, self.pending()
            finally:
                for path, before in reversed(list(self._touched.items())):
                    self._place(path, before)
                self._touched = None

    def _changed(self, paths: list[str]) -> None:
        self.revision += 1
        self._schedule_work()
        events.publish({"type": "doc", "revision": self.revision, "changed": paths, "dirty": self.dirty})

    def _step(self, source: list, target: list, undo: bool, count: int) -> dict:
        labels: list[str] = []
        paths: list[str] = []
        with self.lock:
            for _ in range(max(1, count)):
                if not source:
                    break
                label, steps = source.pop()
                for path, before, after in (reversed(steps) if undo else steps):
                    self._place(tuple(path), copy.deepcopy(before if undo else after))
                    paths.append(_key(path))
                target.append((label, steps))
                labels.append(label)
            if labels:
                self._changed(sorted(set(paths)))
            return {"revision": self.revision, "labels": labels, "label": labels[-1] if labels else ""}

    def undo(self, steps: int = 1) -> dict:
        return self._step(self.undo_stack, self.redo_stack, True, steps)

    def redo(self, steps: int = 1) -> dict:
        return self._step(self.redo_stack, self.undo_stack, False, steps)

    def history(self) -> dict:
        with self.lock:
            return {"undo": [s[0] for s in reversed(self.undo_stack)], "redo": [s[0] for s in reversed(self.redo_stack)]}

    def snapshot(self) -> dict:
        with self.lock:
            out = model.summary(self.data)
            out.update(revision=self.revision, path=self.path, dirty=self.dirty, recent=list(self.recent), restored=self.restored)
            return out

    def replace(self, data: dict | None, path: str | None, saved: bool) -> None:
        with self.lock:
            if data is not None:
                model.check_project(data)
            self.data = data
            self.path = path
            self.undo_stack.clear()
            self.redo_stack.clear()
            self.revision += 1
            self.opened = self.revision
            self.saved_revision = self.revision if saved else -1
            self.restored = False
            if path and saved:
                self.note_recent(path)
            self._schedule_work()
            events.publish({"type": "doc", "revision": self.revision, "changed": ["*"], "dirty": self.dirty})

    def mark_saved(self, path: str, revision: int | None = None) -> None:
        with self.lock:
            self.path = path
            self.saved_revision = self.revision if revision is None else revision
            self.restored = False
            self.note_recent(path)
            self._schedule_work()
            events.publish({"type": "doc", "revision": self.revision, "changed": ["path"], "dirty": self.dirty})

    def note_recent(self, path: str) -> None:
        self.recent = [path] + [p for p in self.recent if p != path]
        del self.recent[RECENT_MAX:]
        self.last_path = path
        _write(self.folder / STATE_NAME, {"recent": self.recent, "last": self.last_path})

    def _schedule_work(self) -> None:
        with self.lock:
            if self._timer is not None:
                self._timer.cancel()
            self._timer = threading.Timer(WORK_DELAY, self.flush)
            self._timer.daemon = True
            self._timer.start()

    def flush(self) -> None:
        with self.lock:
            if self._timer is None:
                return
            self._timer.cancel()
            self._timer = None
            target = self.folder / WORK_NAME
            if self.data is None:
                _write(target, {"revision": self.revision, "project": None})
                return
            _write(target, {"revision": self.revision, "saved": self.saved_revision, "path": self.path, "project": self.data,
                            "undo": self.undo_stack, "redo": self.redo_stack})


_project: dict = {"value": None}
_project_lock = threading.Lock()


def project() -> Project:
    with _project_lock:
        if _project["value"] is None:
            _project["value"] = Project(config.data_dir())
        return _project["value"]
