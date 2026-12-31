"""SQLite FTS5 index: documents (wiki sections, docs, code symbols, legacy notes) + a symbol table.

The index is a disposable cache: it carries a schema version and is rebuilt on a mismatch; a broken file
raises IndexBroken so the caller can rebuild it or answer from the files. Writers take short, explicit
transactions; readers never wait for them (WAL)."""
import contextlib
import sqlite3
import time
from pathlib import Path

from memcrumbs import cites
from memcrumbs.engine import FIELDS, WEIGHTS, Engine, IndexBroken, Locked
from memcrumbs.rank import BadMatch
from memcrumbs.synonyms import TABLE

SCHEMA_VERSION = 8
_TABLES = (
    "CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY, path TEXT UNIQUE, source TEXT, stamp TEXT)",
    "CREATE VIRTUAL TABLE IF NOT EXISTS docs USING fts5(kind UNINDEXED, path UNINDEXED, loc UNINDEXED, "
    "verified UNINDEXED, status UNINDEXED, flags UNINDEXED, title, section, body, tags, "
    "tokenize = \"porter unicode61 tokenchars '_'\")",
    "CREATE TABLE IF NOT EXISTS symbols(path TEXT, name TEXT, qual TEXT, kind TEXT, line INT, end INT, sig TEXT, doc TEXT)",
    "CREATE INDEX IF NOT EXISTS sym_name ON symbols(name COLLATE NOCASE)",
    "CREATE INDEX IF NOT EXISTS sym_path ON symbols(path)",
    "CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)",
    "CREATE TABLE IF NOT EXISTS cites(target TEXT, token TEXT, path TEXT, loc INT, kind TEXT, status TEXT, title TEXT, "
    "section TEXT)",
    "CREATE INDEX IF NOT EXISTS cite_target ON cites(target)",
    "CREATE INDEX IF NOT EXISTS cite_path ON cites(path)",
    "CREATE TABLE IF NOT EXISTS pagefresh(path TEXT PRIMARY KEY, changed REAL, names TEXT)",
)
_BM25 = "bm25(docs, 0, 0, 0, 0, 0, 0, %s, %s, %s, %s)" % tuple(WEIGHTS[c] for c in ("title", "section", "body", "tags"))
SCAN_DF = 50_000                 # `among`: fetch a term's whole doclist up to this many docs
ROWID_BITS = 20                  # a file owns 2**20 doc rows: up to ~1M docs per file


def peek(path, flag="unreviewed"):
    """For the session header: (docs, symbols, files flagged `flag`), read without migrating, writing or waiting
    more than 100 ms. 'version' when the index is of another schema (it rebuilds on the next lookup), None when it
    is missing, busy or broken. The header must never block a session on the index."""
    p = Path(path)
    if not p.exists():
        return None
    try:
        db = sqlite3.connect(str(p), timeout=0.1, isolation_level=None)
    except sqlite3.Error:
        return None
    try:
        db.execute("PRAGMA busy_timeout = 100")
        if db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
            return "version"
        docs = db.execute("SELECT count(*) FROM docs").fetchone()[0]
        syms = db.execute("SELECT count(*) FROM symbols").fetchone()[0]
        flagged = db.execute("SELECT count(DISTINCT path) FROM docs WHERE loc = 1 AND (' ' || flags || ' ') LIKE ?",
                             ("% " + flag + " %",)).fetchone()[0]
        return docs, syms, flagged
    except sqlite3.Error:
        return None
    finally:
        db.close()


class Store(Engine):
    version = SCHEMA_VERSION

    def __init__(self, path, synonyms=TABLE):
        self.path = Path(path)
        self.synonyms = synonyms
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.db = sqlite3.connect(str(path), timeout=30, isolation_level=None)   # explicit transactions
            self.db.execute("PRAGMA busy_timeout = 30000")
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            if version != SCHEMA_VERSION:
                self._migrate()
        except sqlite3.DatabaseError as e:
            with contextlib.suppress(Exception):
                self.db.close()                         # Windows cannot delete a file a connection holds
            if isinstance(e, sqlite3.OperationalError) and "locked" in str(e):
                raise Locked(str(e)) from None
            raise IndexBroken("%s: %s" % (type(e).__name__, e)) from None

    def _migrate(self):
        """Create the schema, or drop and recreate it when the version differs (the index is a cache)."""
        with contextlib.suppress(sqlite3.OperationalError):
            self.db.execute("PRAGMA journal_mode=WAL")
        with self.writer(wait=30):
            if self.db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION:
                return                                          # another process migrated it meanwhile
            for (name,) in self.db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
                                           "'docs_%' AND name NOT LIKE 'sqlite_%'").fetchall():
                self.db.execute('DROP TABLE IF EXISTS "%s"' % name)
            for sql in _TABLES:
                self.db.execute(sql)
            self.db.execute("PRAGMA user_version = %d" % SCHEMA_VERSION)

    def close(self):
        self.db.close()

    def warm(self):
        """Nothing to start: SQLite runs in this process."""

    ready = warm

    # ---- writes
    def session(self, wait=0.25):
        """The writers of one refresh. Here each is a transaction of its own, so others can write between them."""
        return contextlib.nullcontext(self)

    @contextlib.contextmanager
    def writer(self, wait=0.25):
        """One write transaction. Waits at most `wait` seconds for the lock, then raises Locked."""
        self.db.execute("PRAGMA busy_timeout = %d" % int(wait * 1000))
        try:
            self.db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as e:
            raise Locked(str(e)) from None
        finally:
            self.db.execute("PRAGMA busy_timeout = 30000")
        try:
            yield self
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    def known(self, source):
        return dict(self.db.execute("SELECT path, stamp FROM files WHERE source=?", (source,)))

    def by_source(self):
        return dict(self.db.execute("SELECT source, count(*) FROM files GROUP BY source"))

    def replace(self, path, source, stamp, docs, syms):
        """Each file owns the doc rowids [id << ROWID_BITS, (id + 1) << ROWID_BITS): a file's docs are deleted by
        rowid range (an FTS5 `WHERE path=` would scan the whole table, making a full index quadratic)."""
        self.drop(path)
        fid = self.db.execute("INSERT INTO files(path, source, stamp) VALUES(?,?,?)", (path, source, str(stamp))).lastrowid
        base = fid << ROWID_BITS
        self.db.executemany("INSERT INTO docs(rowid, kind, path, loc, verified, status, flags, title, section, body, tags) "
                            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                            [(base + i, d.kind, d.path, d.loc, d.verified, d.status, d.flags, d.title, d.section, d.body,
                              d.tags) for i, d in enumerate(docs[:(1 << ROWID_BITS) - 1])])
        self.db.executemany("INSERT INTO symbols VALUES(?,?,?,?,?,?,?,?)",
                            [(path, s["name"], s["qual"], s["kind"], s["line"], s["end"], s["sig"], s["doc"]) for s in syms])
        self.db.executemany("INSERT INTO cites VALUES(?,?,?,?,?,?,?,?)", cites.rows(path, docs))

    def reset(self):
        """Empty every indexed table by dropping and recreating it (inside the caller's write transaction), for
        `index --full`. Deleting row by row costs an FTS5 table as much again as indexing: each deleted row is
        tokenized once more, which made a warm full rebuild on a Windows CI runner slower than the first build
        (40 s against 25 s)."""
        for name in ("docs", "symbols", "cites", "files", "pagefresh"):
            self.db.execute('DROP TABLE IF EXISTS "%s"' % name)
        for sql in _TABLES:
            self.db.execute(sql)

    def drop(self, path):
        r = self.db.execute("SELECT id FROM files WHERE path=?", (path,)).fetchone()
        if r:
            self.db.execute("DELETE FROM docs WHERE rowid >= ? AND rowid < ?", (r[0] << ROWID_BITS, (r[0] + 1) << ROWID_BITS))
        self.db.execute("DELETE FROM symbols WHERE path=?", (path,))
        self.db.execute("DELETE FROM cites WHERE path=?", (path,))
        self.db.execute("DELETE FROM files WHERE path=?", (path,))

    def set_fresh(self, rows):
        """Replace the stored source-change flags: [(page key, last source change, names)]."""
        self.db.execute("DELETE FROM pagefresh")
        self.db.executemany("INSERT OR REPLACE INTO pagefresh VALUES(?,?,?)", rows)

    def set_meta(self, k, v):
        self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, str(v)))

    def get_meta(self, k, default=None):
        r = self.db.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r[0] if r else default

    # ---- what an engine answers
    @staticmethod
    def _where(kinds, filters):
        sql, args, filters = "", [], filters or {}
        if kinds:
            sql += " AND kind IN (%s)" % ",".join("?" * len(kinds))
            args += list(kinds)
        if filters.get("status"):
            sql += " AND lower(status) IN (%s)" % ",".join("?" * len(filters["status"]))
            args += filters["status"]
        for part in filters.get("path", []):
            sql += " AND lower(path) LIKE ?"
            args.append("%" + part.replace("\\", "/") + "%")
        return sql, args

    def _ask(self, sql, args):
        try:
            return self.db.execute(sql, args).fetchall()
        except sqlite3.OperationalError as e:
            raise BadMatch(str(e)) from None

    def _best(self, cols, expr, limit, kinds, filters):
        where, args = self._where(kinds, filters)
        return self._ask("SELECT %s FROM docs WHERE docs MATCH ?%s ORDER BY %s LIMIT ?" % (cols, where, _BM25),
                         [expr] + args + [limit])

    def matching(self, expr, limit, kinds=None, filters=None):
        return [dict(zip(FIELDS, r)) for r in self._best(
            "rowid, kind, path, loc, title, section, snippet(docs, 8, '[', ']', '…', 14), verified, status, flags, " + _BM25,
            expr, limit, kinds, filters)]

    def scores(self, expr, limit, kinds=None, filters=None):
        return dict(self._best("rowid, " + _BM25, expr, limit, kinds, filters))

    def count(self, expr):
        return self._ask("SELECT count(*) FROM docs WHERE docs MATCH ?", (expr,))[0][0]

    def among(self, expr, rowids, count):
        if count <= SCAN_DF:         # one pass over the term's matches, intersected here, is far cheaper
            return set(rowids).intersection(r for (r,) in self._ask("SELECT rowid FROM docs WHERE docs MATCH ?", (expr,)))
        inlist = ",".join(str(int(i)) for i in rowids)       # FTS5 checks it one rowid at a time: huge doclists only
        return {r for (r,) in self._ask("SELECT rowid FROM docs WHERE docs MATCH ? AND rowid IN (%s)" % inlist, (expr,))}

    def listed(self, kinds, filters, limit, chars, heads):
        where, args = self._where(kinds, filters)
        cols = "rowid, kind, path, loc, title, section, substr(body, 1, %d), verified, status, flags, 0" % chars
        sql = ("SELECT %s FROM docs WHERE rowid IN (SELECT min(rowid) FROM docs WHERE 1 = 1%s GROUP BY path) "
               "ORDER BY path LIMIT ?" if heads else "SELECT %s FROM docs WHERE 1 = 1%s ORDER BY path, loc LIMIT ?")
        return [dict(zip(FIELDS, r)) for r in self.db.execute(sql % (cols, where), args + [limit])]

    def _each(self, sql, names):
        """A two-column answer for a list of names, asked 500 at a time (old builds take 999 variables)."""
        out = {}
        for i in range(0, len(names), 500):
            chunk = names[i:i + 500]
            out.update(self.db.execute(sql % ",".join("?" * len(chunk)), chunk))
        return out

    def sizes(self, paths):
        return self._each("SELECT path, count(*) FROM docs WHERE path IN (%s) GROUP BY path", paths)

    def changed(self, paths):
        return self._each("SELECT path, changed FROM pagefresh WHERE path IN (%s)", paths)

    def body(self, rowid):
        r = self.db.execute("SELECT body FROM docs WHERE rowid=?", (rowid,)).fetchone()
        return r[0] if r else ""

    def head(self, path):
        """Found through the file's rowid range: `WHERE path=` would scan the whole table."""
        r = self.db.execute("SELECT id FROM files WHERE path=?", (path,)).fetchone()
        return self.db.execute("SELECT loc, title FROM docs WHERE rowid >= ? AND rowid < ? ORDER BY rowid LIMIT 1",
                               (r[0] << ROWID_BITS, (r[0] + 1) << ROWID_BITS)).fetchone() if r else None

    def pages(self):
        return [p for (p,) in self.db.execute("SELECT path FROM files WHERE path LIKE '%.md' ORDER BY length(path), path")]

    def cites(self, target):
        return self.db.execute("SELECT token, path, loc, kind, status, title, section FROM cites WHERE target = ? "
                               "ORDER BY rowid", (target,)).fetchall()

    def total(self):
        return int(self.get_meta("ndocs", 0) or 0)

    # ---- the rest of the index
    def sound(self):
        """Whether SQLite's own check of the file finds nothing."""
        return self.db.execute("PRAGMA quick_check").fetchone()[0] == "ok"

    def count_docs(self):
        """Counted now; `total` reads the number kept by the last refresh."""
        return self.db.execute("SELECT count(*) FROM docs").fetchone()[0]

    def symbols(self, name, limit=10, path_like=None):
        res = []
        for pat, op in ((name, "="), (name + "%", "LIKE"), ("%" + name + "%", "LIKE")):
            sql = "SELECT path, name, qual, kind, line, end, sig, doc FROM symbols WHERE name %s ? COLLATE NOCASE" % op
            args = [pat]
            if path_like:
                sql += " AND path LIKE ?"
                args.append("%" + path_like + "%")
            for r in self.db.execute(sql + " ORDER BY kind='const', length(path), path, line, rowid LIMIT ?", args + [limit]):
                if r not in res:
                    res.append(r)
            if len(res) >= limit:
                break
        return res[:limit]

    def file_stamp(self, path):
        r = self.db.execute("SELECT stamp FROM files WHERE path=?", (path,)).fetchone()
        return r[0] if r else None

    def paths(self):
        return [p for (p,) in self.db.execute("SELECT path FROM files ORDER BY path")]

    def counts(self):
        kinds = dict(self.db.execute("SELECT kind, count(*) FROM docs GROUP BY kind ORDER BY kind"))
        nsym = self.db.execute("SELECT count(*) FROM symbols").fetchone()[0]
        nfiles = self.db.execute("SELECT count(*) FROM files").fetchone()[0]
        return kinds, nsym, nfiles

    def flagged(self, flag):
        """How many files carry a flag (e.g. 'unreviewed') on their page doc."""
        return self.db.execute("SELECT count(DISTINCT path) FROM docs WHERE loc = 1 AND (' ' || flags || ' ') LIKE ?",
                               ("% " + flag + " %",)).fetchone()[0]

    def age(self):
        t = float(self.get_meta("refreshed", 0) or 0)
        return time.time() - t if t else None
