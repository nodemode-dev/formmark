import json
import os
import re
import secrets
import tempfile
import threading
from pathlib import Path

from app.core import guard

FILE_NAME = "window-store.json"
MAX_BYTES = 8 << 20
RUN = secrets.token_hex(8)
SECRET_NAME = re.compile(r"token|secret|password|api[-_]?key|credential", re.I)
_lock = threading.Lock()

SCRIPT = """(function () {
  var origin = %(origin)s, kept = %(kept)s, mark = 'formmark.storeSeen', timer = 0, last = '';
  if (location.origin !== origin || window.top !== window) return;
  var store, session;
  try { store = window.localStorage; session = window.sessionStorage; } catch (e) { return; }
  try {
    if (session.getItem(mark) !== %(run)s) {
      for (var name in kept) if (Object.prototype.hasOwnProperty.call(kept, name)) store.setItem(name, kept[name]);
      session.setItem(mark, %(run)s);
    }
  } catch (e) {}
  function all() {
    var out = {}, i, name;
    try { for (i = 0; i < store.length; i++) { name = store.key(i); if (name !== null) out[name] = store.getItem(name); } } catch (e) { return null; }
    return out;
  }
  function save(leaving) {
    timer = 0;
    var now = all(), text = now && JSON.stringify({ entries: now });
    if (!text || text === last) return;
    last = text;
    fetch('/api/window/store', { method: 'PUT', headers: { 'Content-Type': 'application/json', 'X-FormMark-Token': %(key)s }, body: text, keepalive: leaving && text.length < 60000 })
      .then(function (r) { if (!r.ok) last = ''; }, function () { last = ''; });
  }
  last = JSON.stringify({ entries: all() });
  function soon() { if (!timer) timer = window.setTimeout(save, 250); }
  ['setItem', 'removeItem', 'clear'].forEach(function (name) {
    var was = Storage.prototype[name];
    Storage.prototype[name] = function () { var out = was.apply(this, arguments); if (this === store) soon(); return out; };
  });
  document.addEventListener('visibilitychange', function () { if (document.visibilityState === 'hidden') { window.clearTimeout(timer); save(true); } });
  window.addEventListener('pagehide', function () { window.clearTimeout(timer); save(true); });
})();"""


def _clean(entries) -> dict[str, str]:
    out = {}
    for name, value in (entries.items() if isinstance(entries, dict) else ()):
        if not isinstance(name, str) or not isinstance(value, str) or SECRET_NAME.search(name):
            continue
        if guard.WINDOW_KEY in value or guard.AGENT_KEY in value:
            continue
        out[name] = value
    return out


def read(data: Path) -> dict[str, str]:
    try:
        return _clean(json.loads((data / FILE_NAME).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def write(data: Path, entries) -> int:
    kept = _clean(entries)
    text = json.dumps(kept, ensure_ascii=False)
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError("The window keeps more than this store takes.")
    with _lock:
        fd, temp = tempfile.mkstemp(dir=data, prefix=".store-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
            os.replace(temp, data / FILE_NAME)
        except BaseException:
            os.unlink(temp)
            raise
    return len(kept)


def script(data: Path, origin: str) -> str:
    def js(value) -> str:
        return json.dumps(value).replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")

    return SCRIPT % {"origin": js(origin), "kept": js(read(data)), "key": js(guard.WINDOW_KEY), "run": js(RUN)}
