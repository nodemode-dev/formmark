import json
import re
import shutil
import sqlite3
import threading
import time
from pathlib import Path

from app.core import config
from app.doc.model import ModelError
from app.library import markup

CORPUS = Path(__file__).resolve().parent / "corpus"
DB_NAME = "library.sqlite"
BACKUPS = "library-backups"
BACKUP_KEEP = 10
BACKUP_EVERY = 24 * 3600
MARKUP = "1"
PAGE_MAX = 500
RECENT_MAX = 20
FIELDS = {"set", "tag", "style", "category", "licence", "license", "name", "starred", "group", "format"}
CREDITS = {"solar": "Solar icons by 480 Design (CC BY 4.0)"}
LICENCE_URLS = {
    "lucide": "https://lucide.dev/license", "tabler": "https://github.com/tabler/tabler-icons/blob/main/LICENSE",
    "ph": "https://github.com/phosphor-icons/core/blob/main/LICENSE", "bi": "https://github.com/twbs/icons/blob/main/LICENSE",
    "heroicons": "https://github.com/tailwindlabs/heroicons/blob/master/LICENSE", "iconoir": "https://github.com/iconoir-icons/iconoir/blob/main/LICENSE",
    "ri": "https://github.com/Remix-Design/RemixIcon/blob/master/License", "solar": "https://creativecommons.org/licenses/by/4.0/",
    "bx": "https://github.com/atisawd/boxicons/blob/master/LICENSE", "mynaui": "https://github.com/praveenjuge/mynaui-icons/blob/main/LICENSE",
}

SCHEMA = """
create table if not exists meta(key text primary key, value text);
create table if not exists groups(name text primary key, position integer);
create table if not exists sets(id text primary key, name text, kind text, licence text, licence_url text, notes text, credit text,
  grp text, accent text, count integer default 0, loaded integer default 0, created real, family text);
create table if not exists icons(id integer primary key, set_id text, name text, body text, w real, h real, style text, category text,
  tags text default '', description text default '', starred integer default 0, used real default 0, geo text, sig text, codepoint text,
  format text default 'svg', unique(set_id, name));
create index if not exists icons_set on icons(set_id);
create virtual table if not exists icons_fts using fts5(name, tags, description, category, content='icons', content_rowid='id', tokenize='unicode61 tokenchars ''-''');
create trigger if not exists icons_ai after insert on icons begin
  insert into icons_fts(rowid, name, tags, description, category) values (new.id, replace(new.name, '-', ' ') || ' ' || new.name, new.tags, new.description, new.category); end;
create trigger if not exists icons_ad after delete on icons begin
  insert into icons_fts(icons_fts, rowid, name, tags, description, category) values ('delete', old.id, replace(old.name, '-', ' ') || ' ' || old.name, old.tags, old.description, old.category); end;
create trigger if not exists icons_au after update of name, tags, description, category on icons begin
  insert into icons_fts(icons_fts, rowid, name, tags, description, category) values ('delete', old.id, replace(old.name, '-', ' ') || ' ' || old.name, old.tags, old.description, old.category);
  insert into icons_fts(rowid, name, tags, description, category) values (new.id, replace(new.name, '-', ' ') || ' ' || new.name, new.tags, new.description, new.category); end;
create table if not exists smart(id text primary key, name text, query text, created real);
create table if not exists searches(query text primary key, at real);
"""

_lock = threading.RLock()
_conn: dict = {}


def _regexp(pattern, value):
    try:
        return 1 if value is not None and re.search(pattern, value, re.I) else 0
    except re.error:
        return 0


def db() -> sqlite3.Connection:
    path = config.data_dir() / DB_NAME
    c = _conn.get(str(path))
    if c is None:
        c = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("pragma journal_mode=wal")
        c.execute("pragma synchronous=normal")
        c.executescript(SCHEMA)
        c.create_function("regexp", 2, _regexp, deterministic=True)
        _clean_imports(c)
        _conn.clear()
        _conn[str(path)] = c
        _register_corpus(c)
        _backup_if_due(c)
    return c


def _clean_imports(c) -> None:
    done = c.execute("select value from meta where key = 'markup'").fetchone()
    if done and done["value"] == MARKUP:
        return
    rows = c.execute("select id, body from icons where format = 'svg' and set_id in (select id from sets where kind = 'import')").fetchall()
    fresh = [(markup.clean_body(r["body"]), r["id"]) for r in rows]
    if rows:
        _copy_out(c)
    c.execute("begin immediate")
    try:
        c.executemany("update icons set body = ? where id = ?", fresh)
        c.execute("update icons set geo = null, sig = null where sig is not null")
        c.execute("insert into meta(key, value) values ('markup', ?) on conflict(key) do update set value = excluded.value", (MARKUP,))
        c.execute("commit")
    except Exception:
        c.execute("rollback")
        raise


def _register_corpus(c) -> None:
    manifest = json.loads((CORPUS / "manifest.json").read_text("utf-8"))
    for s in manifest["sets"]:
        c.execute("insert or ignore into sets(id, name, kind, licence, licence_url, notes, credit, grp, accent, count, loaded, created, family)"
                  " values (?, ?, 'corpus', ?, ?, '', ?, 'Open icon sets', ?, ?, 0, ?, ?)",
                  (s["prefix"], s["name"], s["license"], LICENCE_URLS.get(s["prefix"], ""), CREDITS.get(s["prefix"], ""), s.get("accent", ""), s["count"], time.time(), s.get("family", "")))
    c.execute("insert or ignore into groups(name, position) values ('Open icon sets', 0)")
    c.execute("insert or ignore into groups(name, position) values ('My icons', 1)")


def ensure_corpus() -> int:
    with _lock:
        c = db()
        todo = [r["id"] for r in c.execute("select id from sets where kind = 'corpus' and loaded = 0")]
        added = 0
        for prefix in todo:
            data = json.loads((CORPUS / ("set-%s.json" % prefix)).read_text("utf-8"))
            rows = [(prefix, i[0], i[1], i[2], i[3], i[4], i[5], " ".join(i[6] if len(i) > 6 and i[6] else [])) for i in data["icons"]]
            c.execute("begin")
            c.executemany("insert or ignore into icons(set_id, name, body, w, h, style, category, tags) values (?, ?, ?, ?, ?, ?, ?, ?)", rows)
            c.execute("update sets set loaded = 1, count = (select count(*) from icons where set_id = ?) where id = ?", (prefix, prefix))
            c.execute("commit")
            added += len(rows)
        return added


def svg_of(row) -> str:
    w, h = row["w"] or 24, row["h"] or 24
    if row["format"] == "svg-doc":
        return row["body"]
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %s %s" width="%s" height="%s">%s</svg>' % (_n(w), _n(h), _n(w), _n(h), row["body"])


def _n(v) -> str:
    return str(int(v)) if float(v).is_integer() else str(round(float(v), 3))


def parse_query(text: str):
    terms, filters, excluded = [], [], []
    for m in re.finditer(r'(-?)(?:(\w+):)?(?:"([^"]*)"|/([^/]+)/|(\S+))', text or ""):
        neg, field, phrase, regex, word = m.groups()
        value = phrase if phrase is not None else word
        if field and field.lower() in FIELDS:
            filters.append((field.lower(), regex if regex is not None else value, regex is not None, bool(neg)))
            continue
        if field and not phrase and not regex:
            value = "%s:%s" % (field, value)
        if regex is not None:
            filters.append(("name", regex, True, bool(neg)))
            continue
        if value is None or not value.strip():
            continue
        (excluded if neg else terms).append((value, phrase is not None))
    return terms, filters, excluded


def _fts_token(value: str, phrase: bool) -> str:
    clean = value.replace('"', " ").strip()
    if phrase:
        return '"%s"' % clean
    parts = [p for p in re.split(r"[\s_.]+", clean) if p]
    return " ".join('"%s"*' % p for p in parts)


def build(query: str, sets=None, style="", category="", licence="", starred=None):
    terms, filters, excluded = parse_query(query)
    where, args = [], []
    match = " ".join(_fts_token(v, p) for v, p in terms if v.strip())
    if match:
        if excluded:
            match = "(%s) NOT (%s)" % (match, " OR ".join(_fts_token(v, p) for v, p in excluded))
    elif excluded:
        where.append("icons.id not in (select rowid from icons_fts where icons_fts match ?)")
        args.append(" OR ".join(_fts_token(v, p) for v, p in excluded))
    for field, value, is_regex, neg in filters:
        op = "not " if neg else ""
        if field == "starred":
            where.append("icons.starred = %d" % (0 if neg == (str(value).lower() in ("yes", "true", "1")) else 1))
            continue
        column = {"set": "(sets.id || ' ' || sets.name)", "tag": "(' ' || icons.tags || ' ')", "style": "icons.style", "category": "icons.category",
                  "licence": "sets.licence", "license": "sets.licence", "name": "icons.name", "group": "sets.grp", "format": "icons.format"}[field]
        if is_regex:
            where.append("%s(%s regexp ?)" % (op, column))
            args.append(value)
        elif field == "tag":
            where.append("%s(%s like ?)" % (op, column))
            args.append("%% %s %%" % value.lower().replace("_", " "))
        elif field == "set":
            where.append("%s(lower(sets.id) = ? or lower(sets.name) = ?)" % op)
            args += [value.lower(), value.lower()]
        else:
            where.append("%s(lower(%s) like ?)" % (op, column))
            args.append("%%%s%%" % value.lower())
    if sets:
        where.append("icons.set_id in (%s)" % ",".join("?" * len(sets)))
        args += list(sets)
    for column, value in (("icons.style", style), ("icons.category", category), ("sets.licence", licence)):
        if value:
            where.append("lower(%s) = ?" % column)
            args.append(value.lower())
    if starred is not None:
        where.append("icons.starred = ?")
        args.append(1 if starred else 0)
    return (" where " + " and ".join(where)) if where else "", args, match


def search(query: str = "", sets=None, style="", category="", licence="", starred=None, limit=100, offset=0, remember=True):
    ensure_corpus()
    with _lock:
        c = db()
        try:
            clause, args, match = build(query, sets, style, category, licence, starred)
            source = "icons join sets on sets.id = icons.set_id"
            head = []
            slug = re.sub(r"[^a-z0-9]+", "-", " ".join(v for v, _ in parse_query(query)[0]).lower()).strip("-")
            if match:
                source += " join (select rowid, bm25(icons_fts, 10.0, 3.0, 1.0, 0.5) as score from icons_fts where icons_fts match ?) f on f.rowid = icons.id"
                head = [match]
                order = " order by icons.starred desc, icons.name = ? desc, icons.name like ? desc, f.score, length(icons.name), icons.name"
                tail = [slug, slug + "%"]
            else:
                order = " order by icons.starred desc, icons.used desc, length(icons.name), icons.name"
                tail = []
            started = time.perf_counter()
            total = c.execute("select count(*) from " + source + clause, head + args).fetchone()[0]
            rows = c.execute("select icons.*, sets.name as set_name, sets.licence as licence, sets.credit as credit from " + source
                             + clause + order + " limit ? offset ?", head + args + tail + [max(1, min(PAGE_MAX, int(limit))), max(0, int(offset))]).fetchall()
            took = (time.perf_counter() - started) * 1000
        except sqlite3.OperationalError as exc:
            raise ModelError("The search could not be read: %s." % exc) from None
        if remember and query.strip():
            c.execute("insert into searches(query, at) values (?, ?) on conflict(query) do update set at = excluded.at", (query.strip()[:200], time.time()))
            c.execute("delete from searches where query not in (select query from searches order by at desc limit ?)", (RECENT_MAX,))
        return {"total": total, "ms": round(took, 1), "icons": [summary(r) for r in rows]}


def summary(r) -> dict:
    return {"id": r["id"], "set": r["set_id"], "setName": r["set_name"], "name": r["name"], "style": r["style"], "category": r["category"],
            "tags": [t for t in (r["tags"] or "").split(" ") if t], "starred": bool(r["starred"]), "licence": r["licence"], "credit": r["credit"] or "",
            "svg": svg_of(r), "codepoint": r["codepoint"] or ""}


def icon(icon_id: int) -> dict:
    with _lock:
        r = db().execute("select icons.*, sets.name as set_name, sets.licence as licence, sets.credit as credit from icons join sets on sets.id = icons.set_id where icons.id = ?", (int(icon_id),)).fetchone()
    if r is None:
        raise ModelError("There is no library icon %s." % icon_id)
    out = summary(r)
    out["description"] = r["description"] or ""
    return out


def find(ref: str) -> int:
    text = str(ref).strip()
    if text.isdigit():
        return int(text)
    if ":" in text:
        set_id, name = text.split(":", 1)
        ensure_corpus()
        with _lock:
            r = db().execute("select id from icons where (set_id = ? or set_id in (select id from sets where lower(name) = lower(?))) and name = ?", (set_id, set_id, name)).fetchone()
        if r:
            return r["id"]
    raise ModelError("No library icon %s; give its number or set:name, like lucide:arrow-left." % text)


def used(icon_id: int) -> None:
    with _lock:
        db().execute("update icons set used = ? where id = ?", (time.time(), int(icon_id)))


def recent_searches() -> list:
    with _lock:
        return [r["query"] for r in db().execute("select query from searches order by at desc limit ?", (RECENT_MAX,))]


def sets() -> dict:
    ensure_corpus()
    with _lock:
        c = db()
        groups = [r["name"] for r in c.execute("select name from groups order by position, name")]
        rows = [dict(r) for r in c.execute("select id, name, kind, licence, licence_url as licenceUrl, notes, credit, grp as 'group', accent, count, family from sets order by kind = 'corpus' desc, name")]
        smart = [dict(r) for r in c.execute("select id, name, query from smart order by name")]
        starred = c.execute("select count(*) from icons where starred = 1").fetchone()[0]
        recent = c.execute("select count(*) from icons where used > 0").fetchone()[0]
        styles = [r[0] for r in c.execute("select distinct style from icons where style is not null and style != '' order by style")]
        categories = [r[0] for r in c.execute("select distinct category from icons where category is not null and category != '' order by category")]
    return {"groups": groups, "sets": rows, "smart": smart, "starred": starred, "recent": recent, "styles": styles, "categories": categories, "searches": recent_searches()}


def recent(limit=100) -> list:
    with _lock:
        rows = db().execute("select icons.*, sets.name as set_name, sets.licence as licence, sets.credit as credit from icons join sets on sets.id = icons.set_id"
                            " where icons.used > 0 order by icons.used desc limit ?", (max(1, min(PAGE_MAX, int(limit))),)).fetchall()
    return [summary(r) for r in rows]


def set_tags(icon_id: int, add=(), remove=(), description=None) -> dict:
    with _lock:
        c = db()
        r = c.execute("select tags from icons where id = ?", (int(icon_id),)).fetchone()
        if r is None:
            raise ModelError("There is no library icon %s." % icon_id)
        tags = [t for t in (r["tags"] or "").split(" ") if t]
        for t in add:
            t = re.sub(r"\s+", "-", t.strip().lower())[:40]
            if t and t not in tags:
                tags.append(t)
        drop = {t.strip().lower() for t in remove}
        tags = [t for t in tags if t not in drop][:60]
        if description is None:
            c.execute("update icons set tags = ? where id = ?", (" ".join(tags), int(icon_id)))
        else:
            c.execute("update icons set tags = ?, description = ? where id = ?", (" ".join(tags), str(description)[:500], int(icon_id)))
    return icon(icon_id)


def star(icon_id: int, on: bool) -> dict:
    with _lock:
        db().execute("update icons set starred = ? where id = ?", (1 if on else 0, int(icon_id)))
    return icon(icon_id)


def save_smart(name: str, query: str, smart_id: str = "") -> dict:
    name = str(name or "").strip()[:63]
    if not name or not query.strip():
        raise ModelError("A smart set needs a name and rules.")
    build(query)
    sid = smart_id or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "smart"
    with _lock:
        db().execute("insert into smart(id, name, query, created) values (?, ?, ?, ?) on conflict(id) do update set name = excluded.name, query = excluded.query",
                     (sid, name, query.strip()[:500], time.time()))
    return {"id": sid, "name": name, "query": query.strip()}


def delete_smart(smart_id: str) -> None:
    with _lock:
        db().execute("delete from smart where id = ?", (smart_id,))


def smart_query(smart_id: str) -> str:
    with _lock:
        r = db().execute("select query from smart where id = ?", (smart_id,)).fetchone()
    if r is None:
        raise ModelError("There is no smart set %s." % smart_id)
    return r["query"]


def update_set(set_id: str, **fields) -> dict:
    allowed = {"name": "name", "licence": "licence", "licence_url": "licence_url", "notes": "notes", "group": "grp", "credit": "credit"}
    with _lock:
        c = db()
        if c.execute("select 1 from sets where id = ?", (set_id,)).fetchone() is None:
            raise ModelError("There is no library set %s." % set_id)
        for k, v in fields.items():
            if v is None or k not in allowed:
                continue
            c.execute("update sets set %s = ? where id = ?" % allowed[k], (str(v)[:500], set_id))
            if k == "group" and v:
                c.execute("insert or ignore into groups(name, position) values (?, (select coalesce(max(position), 0) + 1 from groups))", (str(v)[:63],))
    return next(s for s in sets()["sets"] if s["id"] == set_id)


def add_set(set_id: str, name: str, kind: str, licence: str = "", group: str = "My icons") -> str:
    base = re.sub(r"[^a-z0-9_-]+", "-", set_id.lower()).strip("-") or "set"
    with _lock:
        c = db()
        sid, n = base, 2
        while c.execute("select 1 from sets where id = ?", (sid,)).fetchone():
            sid, n = "%s-%d" % (base, n), n + 1
        c.execute("insert into sets(id, name, kind, licence, licence_url, notes, credit, grp, accent, count, loaded, created, family) values (?, ?, ?, ?, '', '', '', ?, '', 0, 1, ?, '')",
                  (sid, name[:63], kind, licence, group, time.time()))
        c.execute("insert or ignore into groups(name, position) values (?, (select coalesce(max(position), 0) + 1 from groups))", (group,))
    return sid


def add_icons(set_id: str, rows: list) -> int:
    with _lock:
        c = db()
        c.execute("begin")
        seen = set()
        try:
            for r in rows:
                name, n = r["name"], 2
                while name in seen:
                    name, n = "%s-%d" % (r["name"], n), n + 1
                seen.add(name)
                c.execute("insert or replace into icons(set_id, name, body, w, h, style, category, tags, description, codepoint, format) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                          (set_id, name, r["body"], r.get("w", 24), r.get("h", 24), r.get("style", "default"), r.get("category", ""), " ".join(r.get("tags", [])),
                           r.get("description", ""), r.get("codepoint", ""), r.get("format", "svg")))
            c.execute("update sets set count = (select count(*) from icons where set_id = ?) where id = ?", (set_id, set_id))
            c.execute("commit")
        except Exception:
            c.execute("rollback")
            raise
    return len(rows)


def remove_set(set_id: str) -> None:
    with _lock:
        c = db()
        kind = c.execute("select kind from sets where id = ?", (set_id,)).fetchone()
        if kind is None:
            raise ModelError("There is no library set %s." % set_id)
        if kind["kind"] == "corpus":
            raise ModelError("The bundled sets stay; hide them with a filter instead.")
        c.execute("delete from icons where set_id = ?", (set_id,))
        c.execute("delete from sets where id = ?", (set_id,))


def _mark_backup(c) -> None:
    c.execute("insert into meta(key, value) values ('backup', ?) on conflict(key) do update set value = excluded.value", (str(time.time()),))


def _copy_out(c) -> Path:
    folder = config.data_dir() / BACKUPS
    folder.mkdir(parents=True, exist_ok=True)
    at = time.time()
    while (target := folder / ("library-%s.sqlite" % time.strftime("%Y%m%d-%H%M%S", time.localtime(at)))).exists():
        at += 1
    dest = sqlite3.connect(str(target))
    try:
        c.backup(dest)
    finally:
        dest.close()
    return target


def backup(reason: str = "manual", keep: Path | None = None) -> dict:
    with _lock:
        c = db()
        target = _copy_out(c)
        _mark_backup(c)
        kept = sorted(target.parent.glob("library-*.sqlite"))
        for old in kept[:-BACKUP_KEEP]:
            if keep is None or not old.samefile(keep):
                old.unlink(missing_ok=True)
    return {"path": str(target), "reason": reason, "kept": min(len(kept), BACKUP_KEEP)}


def _backup_if_due(c) -> None:
    r = c.execute("select value from meta where key = 'backup'").fetchone()
    if r and time.time() - float(r["value"]) < BACKUP_EVERY:
        return
    if c.execute("select count(*) from sets where kind != 'corpus'").fetchone()[0] == 0 and not c.execute("select 1 from icons where starred = 1 or used > 0 limit 1").fetchone():
        return
    threading.Thread(target=backup, args=("daily",), daemon=True).start()


def status() -> dict:
    with _lock:
        c = db()
        corpus = c.execute("select count(*), sum(loaded) from sets where kind = 'corpus'").fetchone()
        icons = c.execute("select count(*) from icons").fetchone()[0]
        own = c.execute("select count(*) from sets where kind != 'corpus'").fetchone()[0]
        last = c.execute("select value from meta where key = 'backup'").fetchone()
        shaped = c.execute("select count(*) from icons where sig is not null").fetchone()[0]
    path = config.data_dir() / DB_NAME
    return {"icons": icons, "corpusSets": corpus[0], "corpusLoaded": corpus[1] or 0, "ownSets": own, "shapesKnown": shaped,
            "bytes": path.stat().st_size if path.exists() else 0, "lastBackup": float(last["value"]) if last else None, "backups": len(backups())}


def backups() -> list:
    folder = config.data_dir() / BACKUPS
    return [{"path": str(p), "bytes": p.stat().st_size} for p in sorted(folder.glob("library-*.sqlite"), reverse=True)] if folder.is_dir() else []


def restore(path: str) -> dict:
    src = Path(path).expanduser()
    folder = (config.data_dir() / BACKUPS).resolve()
    if not src.is_file() or src.resolve().parent != folder:
        raise ModelError("Restore one of the library's own backups, as library.backups lists them.")
    with _lock:
        backup("before restore", keep=src)
        target = config.data_dir() / DB_NAME
        for c in _conn.values():
            c.close()
        _conn.clear()
        shutil.copyfile(src, target)
        for extra in ("-wal", "-shm"):
            Path(str(target) + extra).unlink(missing_ok=True)
        fresh = sqlite3.connect(str(target), isolation_level=None)
        try:
            _mark_backup(fresh)
        finally:
            fresh.close()
    return {"restored": str(src)}
