import copy
import itertools
import threading

from app.doc import model
from app.doc.model import ModelError
from app.doc.project import _MISSING, Project

_counter = itertools.count(1)


def value_at(data, path: tuple):
    node = data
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


class Sandbox(Project):
    def __init__(self, live: Project) -> None:
        with live.lock:
            live.need()
            self.origin = live.data
            self.base = copy.deepcopy(live.data)
            self.path = live.path
        self.folder = live.folder
        self.lock = threading.RLock()
        self.data = copy.deepcopy(self.base)
        self.revision = -next(_counter) * 1000000
        self.saved_revision = 0
        self.undo_stack = []
        self.redo_stack = []
        self._touched = {}
        self._timer = None
        self.recent = []
        self.last_path = None
        self.restored = False

    def touch(self, path: tuple):
        self._remember(tuple(path))
        self.revision -= 1
        return self.get(tuple(path))

    def set(self, path: tuple, value) -> None:
        super().set(path, value)
        self.revision -= 1

    def delete(self, path: tuple) -> None:
        super().delete(path)
        self.revision -= 1

    def change(self, label: str, work):
        return work(self)

    def replace(self, data, path, saved) -> None:
        raise ModelError("A script cannot open, close or replace the project; run it on the project that is open.")

    def mark_saved(self, path: str) -> None:
        raise ModelError("A script cannot save the project; save it in the window, or run the script with ./formmark script, which saves.")

    def flush(self) -> None:
        return None

    def paths(self) -> list:
        touched = set(self._touched)
        out = []
        for p in self._touched:
            if any(p[:k] in touched for k in range(1, len(p))):
                continue
            if self.get(p) == value_at(self.base, p):
                continue
            out.append(p)
        return out

    def check(self) -> None:
        model.check_project(copy.deepcopy(self.data))
        for p in self.paths():
            if len(p) == 4 and p[0] == "masters" and p[2] == "glyphs":
                g = self.get(p)
                if isinstance(g, dict):
                    try:
                        model.clean_contours(g.get("contours", []))
                    except ModelError as exc:
                        raise ModelError("Glyph %s: %s" % (p[3], exc)) from None
