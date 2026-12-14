import copy
import json
import os
import threading
from pathlib import Path

from app.core import config
from app.doc import events

FILE_NAME = "notes.json"
HISTORY_NAME = "history.json"
FORMAT = "formmark-notes"
HISTORY = 200


class Document:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = threading.RLock()
        self.notes: list[dict] = []
        self.revision = 0
        self.next_id = 1
        self.undo_stack: list[tuple[str, list[dict], list[dict]]] = []
        self.redo_stack: list[tuple[str, list[dict], list[dict]]] = []
        self.load()

    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            return
        notes = data.get("notes")
        if isinstance(notes, list):
            self.notes = [{"id": str(n["id"]), "text": str(n["text"])} for n in notes if isinstance(n, dict) and "id" in n and "text" in n]
        self.revision = int(data.get("revision") or 0)
        self.next_id = max(int(data.get("next") or 1), 1)
        try:
            steps = json.loads(self.history_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(steps, dict) and steps.get("revision") == self.revision:
            self.undo_stack = [tuple(s) for s in steps.get("undo", []) if isinstance(s, list) and len(s) == 3]
            self.redo_stack = [tuple(s) for s in steps.get("redo", []) if isinstance(s, list) and len(s) == 3]

    def history_path(self) -> Path:
        return self.path.with_name(HISTORY_NAME)

    def _write(self, path: Path, body: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + f".part-{os.getpid()}")
        part.write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(part, path)

    def save(self) -> None:
        self._write(self.path, {"format": FORMAT, "version": 1, "revision": self.revision, "next": self.next_id, "notes": self.notes})
        self._write(self.history_path(), {"revision": self.revision, "undo": self.undo_stack, "redo": self.redo_stack})

    def snapshot(self) -> dict:
        with self.lock:
            return {"notes": copy.deepcopy(self.notes), "revision": self.revision}

    def new_id(self) -> str:
        value = f"n{self.next_id}"
        self.next_id += 1
        return value

    def _changed(self) -> None:
        self.revision += 1
        self.save()
        events.publish({"type": "doc", "revision": self.revision})

    def change(self, label: str, work):
        with self.lock:
            before = copy.deepcopy(self.notes)
            try:
                result = work(self)
            except BaseException:
                self.notes = before
                raise
            if self.notes != before:
                self.undo_stack.append((label, before, copy.deepcopy(self.notes)))
                del self.undo_stack[:-HISTORY]
                self.redo_stack.clear()
                self._changed()
            return result

    def history(self) -> dict:
        with self.lock:
            return {"undo": [s[0] for s in reversed(self.undo_stack)], "redo": [s[0] for s in reversed(self.redo_stack)]}

    def _step(self, source: list, target: list, index: int, steps: int) -> dict:
        labels: list[str] = []
        with self.lock:
            for _ in range(max(1, steps)):
                if not source:
                    break
                step = source.pop()
                self.notes = copy.deepcopy(step[index])
                target.append(step)
                labels.append(step[0])
            if labels:
                self._changed()
            return {"revision": self.revision, "labels": labels, "label": labels[-1] if labels else ""}

    def undo(self, steps: int = 1) -> dict:
        return self._step(self.undo_stack, self.redo_stack, 1, steps)

    def redo(self, steps: int = 1) -> dict:
        return self._step(self.redo_stack, self.undo_stack, 2, steps)


_doc: dict = {"value": None}
_doc_lock = threading.Lock()


def document() -> Document:
    with _doc_lock:
        if _doc["value"] is None:
            _doc["value"] = Document(config.data_dir() / FILE_NAME)
        return _doc["value"]
