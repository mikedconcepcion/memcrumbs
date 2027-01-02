"""memcrumbs' index held by CuttleSearch with CuttleDB: the questions and the write side of `memcrumbs.store.Store`.

Which files are indexed, their stamps and counts are in state.json (`files`), so asking for them starts no program. The
rows are asked of the program (`host`), which is started once a command and ends with it."""
import contextlib
import re
import threading
import time
from pathlib import Path

from memcrumbs.cuttle import files, program as programs, rows
from memcrumbs.cuttle.host import KQ, Host
from memcrumbs.cuttle.rows import DOCS, T_CITES, T_DOCS, T_MORE
from memcrumbs.doc import Doc
from memcrumbs.engine import FIELDS, EngineFailed, Engine, IndexBroken, Locked
from memcrumbs.synonyms import TABLE

TRIES = 5                        # a reader whose files were replaced before it opened them reads the state again


def _tests(kinds, filters):
    """memcrumbs' filters as SQL's conditions, and their values."""
    sql, args, filters = [], [], filters or {}
    if kinds:
        sql.append("kind IN (%s)" % ", ".join("?" * len(kinds)))
        args += kinds
    if filters.get("status"):
        sql.append("LOWER(status) IN (%s)" % ", ".join("?" * len(filters["status"])))
        args += filters["status"]
    for part in filters.get("path", []):
        sql.append("path LIKE ?")
        args.append("%" + part.replace("\\", "/") + "%")
    return sql, args


def _like(pattern):
    """LIKE's pattern: any case for A to Z, _ one character, % any number."""
    return re.compile("".join(".*" if c == "%" else "." if c == "_" else "[%s%s]" % (c.lower(), c.upper())
                              if c.isascii() and c.isalpha() else re.escape(c) for c in pattern) + r"\Z", re.S)


class CuttleStore(Engine):
    version = files.VERSION

    def __init__(self, folder, synonyms=TABLE, program=None):
        self.path, self.synonyms = Path(folder), synonyms
        self.program = program or programs.path()
        self.path.mkdir(parents=True, exist_ok=True)
        self._h = self._sid = self._ops = self._left = self._starting = self._begun = None
        self.unsaved = ""                               # why the last change is in memory alone
        self._read_state()

    def _read_state(self):
        try:
            self.state = files.read(self.path)
        except files.Broken as e:
            raise IndexBroken(str(e)) from None

    # ---- the program
    def _start(self):
        gen = self.state["rows"]
        self._h = Host(self.program, self.path, gen and gen + ".csidx", rows.opening(gen and gen + ".snap"))

    def warm_beside(self):
        """`warm` on a thread: Windows takes 6 ms to make a process, and Python can load the command meanwhile."""
        why = []

        def start():
            try:
                self._start()
            except Exception as e:                       # raised again where the program is first asked
                why.append(e)
        t = threading.Thread(target=start)
        t.start()
        self._starting = t, why

    def warm(self):
        """Start the program on the index's files, and do not wait for it."""
        if self._starting:
            (t, why), self._starting = self._starting, None
            t.join()
            if why:
                raise why[0]
        if self._h is None:
            self._start()

    def done(self):
        if self._h and self._ops is None and not self._starting and not self.unsaved:
            if self._left:
                self._left.close()
            self._left, self._h, self._sid = self._h, None, None
            self._left.leave()

    def ready(self):
        """Wait until the program holds the index. IndexBroken: it runs, and the files are not an index."""
        for i in range(TRIES):
            try:
                self.warm()
                self._h.ready()
                return self._h
            except EngineFailed as e:
                self.close()
                gen = self.state["gen"]
                self._read_state()
                if self.state["gen"] == gen:            # else a writer replaced them meanwhile: again, on the new ones
                    self._without_files(e)
                time.sleep(0.02 * i)
        raise EngineFailed("its files are replaced faster than they are read")

    def _without_files(self, why):
        """Whose fault it is that the start failed: the files' when the program runs without them."""
        if self.state["rows"]:
            h = Host(self.program, self.path)
            try:
                h.ready()
            finally:
                h.close()
            raise IndexBroken(str(why)) from None
        raise why

    def close(self):
        if self._begun and threading.current_thread() is not self._begun[0]:
            self._begun[0].join()
            self._begun = None
        with contextlib.suppress(Exception):
            if self._starting:
                self.warm()
        for h in (self._h, self._left):
            if h:
                h.close()
        self._h = self._sid = self._left = None

    def _symbols(self):
        """The database of the symbols, read when it is asked for."""
        for _ in range(TRIES):
            h, name = self.ready(), self.state["sym"]
            if self._sid is not None:
                return h, self._sid
            try:
                self._sid = rows.open_symbols(h, name and name + ".sym.snap")
            except EngineFailed as e:
                h.db("COUNT 0 0")                       # raises when it is the program that ended
                if not name:
                    raise
                gen = self.state["gen"]
                self.close()
                self._read_state()
                if self.state["gen"] == gen:            # else a writer replaced the file meanwhile
                    raise IndexBroken(str(e)) from None
        raise EngineFailed("its files are replaced faster than they are read")

    def trial(self):
        """Whether the program does all of its work here: it reads the files, takes a page more, makes an index and finds
        the page in it. Nothing is written, and the program is closed. Raises what a command would."""
        after = files.copy(self.state)
        work = rows.Work(after, [("put", "trial", "", "", [Doc("wiki", "trial", 1, "trial", "", "trial")], [])])
        try:
            work.send(self.ready(), None)
            rows.make_index(self._h, after)
            if not self._h.match('"trial"')[1]:
                raise EngineFailed("it does not find what it was given")
        finally:
            self.close()

    # ---- writes
    @contextlib.contextmanager
    def session(self, wait=0.25):
        """The writers inside make one change of the index: its files are written once, at the end. Waits at most `wait`
        seconds for another writer then, and raises Locked."""
        self._ops, keep = [], self.state
        self._base, self.state = keep, files.copy(keep)   # what is asked meanwhile sees the change
        try:
            yield self
            ops = self._ops
        except BaseException:
            if self._begun:
                self.close()
            raise
        finally:
            self._ops, self.state = None, keep
        if ops:
            self._commit(ops, wait)

    def begin(self):
        """The program takes the changes so far and makes its index while Python goes on; 95 ms for 9,600 sections. That
        is in its own memory: the files are written at the session's end and under the lock, as ever, and when another
        process wrote them meanwhile this is thrown away."""
        ops = list(self._ops)
        if not ops or self._begun or self.unsaved:
            return
        after, failed = files.copy(self._base), []
        work = rows.Work(after, ops)

        def run():
            try:
                self._give(after, work)
            except BaseException as e:                  # the commit does it again, and meets it there
                failed.append(e)
        if work.rows or work.syms:
            t = threading.Thread(target=run)
            self._begun = t, failed, len(ops), after, work
            t.start()

    @contextlib.contextmanager
    def writer(self, wait=0.25):
        """One write transaction: all of it, or nothing."""
        if self._ops is None:
            with self.session(wait), self.writer(wait):
                yield self
            return
        done, keep = len(self._ops), files.copy(self.state)
        try:
            yield self
        except BaseException:
            del self._ops[done:]
            self.state = keep
            raise

    def _do(self, *op):
        if self._ops is None:
            raise RuntimeError("a change outside `writer`")
        self._ops.append(op)
        rows.change(self.state, op)

    def replace(self, path, source, stamp, docs, syms):
        self._do("put", path, source, str(stamp), docs, syms)

    def drop(self, path):
        self._do("drop", path)

    def reset(self):
        self._do("reset")

    def set_fresh(self, fresh):
        self._do("fresh", [(p, t, names) for p, t, names in fresh])

    def set_meta(self, k, v):
        self._do("meta", k, str(v))

    def _commit(self, ops, wait):
        lock = files.Lock(self.path)
        if not lock.take(wait):
            if self._begun:
                self.close()                            # it holds what the files will not
            raise Locked("another process is writing the index")
        try:
            gen, begun = self.state["gen"], self._begun
            if begun:
                begun[0].join()
                self._begun = None
            self._read_state()
            if self.state["gen"] != gen or self.unsaved or begun and begun[1]:
                self.close()                            # it holds other rows than the files: the changes go onto those
                self.unsaved, begun = "", None
            _, _, n, after, first = begun or (None, None, 0, files.copy(self.state), None)
            work = rows.Work(after, ops[n:])
            if not (first or work.rows or work.syms):
                files.write(self.path, after)
                self.state = after
                return
            try:
                self._write(after, work, first)
            except BaseException:
                self.close()                            # what the program holds is neither the old index nor the new
                raise
        finally:
            lock.free()

    def _give(self, after, work, make=True):
        """The changes into the program's memory, and its index made again."""
        if work.anew:
            self.close()
            self._h = Host(self.program, self.path, None, rows.opening(None))
            self._sid = rows.open_symbols(self._h, None)
        h, sid = self._symbols() if work.syms else (self.ready(), None)
        work.send(h, sid)
        if make:
            rows.make_index(h, after)

    def _write(self, after, work, first):
        """`first`: the changes given before (`begin`)."""
        self._give(after, work, not first or bool(work.steps))
        h, sid = self._h, self._sid
        before, self.state = self.state, after
        try:
            files.sweep(self.path, before)
            gen = str(before["gen"] + 1)
            if work.rows or first and first.rows:
                rows.save(h, gen)
                after["rows"] = gen
            if work.syms or first and first.syms:
                h.db("SAVE %d %s.sym.snap" % (sid, gen))
                after["sym"] = gen
            files.write(self.path, dict(after, gen=before["gen"] + 1))
            after["gen"] = before["gen"] + 1
        except (OSError, EngineFailed) as e:            # a full disk: this command answers from memory
            h.db("COUNT 0 0")                           # unless it is the program that ended
            self.unsaved = str(e)
            after.update(gen=before["gen"], rows=before["rows"], sym=before["sym"])

    # ---- asked of state.json
    def known(self, source):
        return {p: f[2] for p, f in self.state["files"].items() if f[1] == source}

    def by_source(self):
        out = {}
        for f in self.state["files"].values():
            out[f[1]] = out.get(f[1], 0) + 1
        return out

    def get_meta(self, k, default=None):
        return self.state["meta"].get(k, default)

    def count_docs(self):
        return sum(sum(f[3].values()) for f in self.state["files"].values())

    def file_stamp(self, path):
        f = self.state["files"].get(path)
        return f[2] if f else None

    def paths(self):
        return sorted(self.state["files"])

    def counts(self):
        return files.counts(self.state)

    def flagged(self, flag):
        return files.flagged(self.state, flag)

    def pages(self):
        return sorted((p for p in self.state["files"] if p[-3:].lower() == ".md"), key=lambda p: (len(p), p))

    def changed(self, paths):
        return {p: self.state["fresh"][p][0] for p in paths if p in self.state["fresh"]}

    def total(self):
        return int(self.get_meta("ndocs", 0) or 0)

    def age(self):
        t = float(self.get_meta("refreshed", 0) or 0)
        return time.time() - t if t else None

    def sound(self):
        """Whether the files pass their checksums and hold what state.json says."""
        try:
            h = self.ready()
            n = int(h.db("COUNT 0 %d" % T_DOCS)[0])
            return n == self.count_docs() and int(h.db("COUNT %d 0" % self._symbols()[1])[0]) == self.counts()[1]
        except (EngineFailed, IndexBroken):
            return False

    # ---- asked of the program
    def _docs(self, rowids):
        """The rows as dicts of DOCS, `row` its place in the table."""
        got = self.ready().rows(0, rowids)
        if None in got:
            raise EngineFailed("the text index names a row that is not there")
        return [dict(zip(DOCS, c), rowid=int(c[1]), loc=int(c[4]), row=r) for r, c in got]

    def _best(self, expr, limit, kinds, filters):
        """[(rowid, score)]. A filter is tested on the rows found, so the engine is asked by pages: its best KQ, then
        its best KQ of the rest, until `limit` pass or none is left."""
        h = self.ready()
        if not (kinds or filters):
            return h.match(expr, min(limit, KQ))[0]
        out, seen = [], []
        paths = [_like("%" + p.replace("\\", "/") + "%") for p in (filters or {}).get("path", [])]
        status = (filters or {}).get("status")
        try:
            while True:
                if seen:
                    h.mark("-", seen)
                pairs, left = h.match(expr)
                for (rowid, score), d in zip(pairs, self._docs([r for r, _ in pairs])):
                    if ((not kinds or d["kind"] in kinds) and (not status or d["status"].lower() in status)
                            and all(rx.match(d["path"]) for rx in paths)):
                        out.append((rowid, score))
                if len(out) >= limit or left <= len(pairs):
                    return out[:limit]
                seen += [r for r, _ in pairs]
        finally:
            if seen:
                h.mark("0")

    def matching(self, expr, limit, kinds=None, filters=None):
        best = self._best(expr, limit, kinds, filters)
        if not best:
            return []
        docs, h = self._docs([r for r, _ in best]), self._h
        h.phrases(expr)                                 # what the snippets mark
        shown = h.snippets(0, T_DOCS, DOCS.index("body"), [d["row"] for d in docs])
        if self.state["files"] and any(f[6] for f in self.state["files"].values()):
            shown = [s if "[" in s else self._further(d["rowid"]) or s for d, s in zip(docs, shown)]
        return [dict({f: d.get(f) for f in FIELDS}, score=score, snippet=s) for (_, score), d, s in zip(best, docs, shown)]

    def _further(self, rowid):
        """The first snippet with a marked word among the further pieces of a long body; None when there are none."""
        h = self._h
        at = h.db("FIND 0 %d 0 %d" % (T_MORE, rowid))[0].strip("[]")
        found = h.snippets(0, T_MORE, 2, sorted(int(x) for x in at.split(";") if x))
        return next((s for s in found if "[" in s), None)

    def scores(self, expr, limit, kinds=None, filters=None):
        return dict(self._best(expr, limit, kinds, filters))

    def count(self, expr):
        return self.ready().match(expr, 1)[1]

    def among(self, expr, rowids, count):
        h, ids, out = self.ready(), sorted(rowids), set()
        try:
            for i in range(0, max(1, len(ids)), KQ):    # it returns KQ rows at most: asked about KQ at a time
                h.mark("+", ids[i:i + KQ])
                out.update(r for r, _ in h.match(expr)[0])
        finally:
            h.mark("0")
        return out.intersection(ids)

    def listed(self, kinds, filters, limit, chars, heads):
        sql, args = _tests(kinds, filters)
        where = " WHERE " + " AND ".join(sql) if sql else ""
        ask = ("SELECT MIN(ridn) FROM docs%s GROUP BY path ORDER BY path LIMIT %d" if heads else
               "SELECT ridn FROM docs%s ORDER BY path, loc, ridn LIMIT %d") % (where, limit)
        ids = [int(r[0]) for r in self.ready().sql(0, ask, args)]
        return [dict({f: d.get(f) for f in FIELDS}, score=0, snippet=d["body"][:chars]) for d in self._docs(ids)]

    def sizes(self, paths):
        out = {}
        for i in range(0, len(paths), 200):
            part = paths[i:i + 200]
            for p, n in self.ready().sql(0, "SELECT path, COUNT(*) FROM docs WHERE path IN (%s) GROUP BY path"
                                         % ", ".join("?" * len(part)), part):
                out[p] = int(n)
        return out

    def body(self, rowid):
        if self.ready().rows(0, [rowid]) == [None]:
            return ""
        got = self._docs([rowid])
        more = sorted((int(part), text) for _, part, text in self._h.having(0, T_MORE, str(rowid)))
        return got[0]["body"] + "".join(text for _, text in more)

    def head(self, path):
        f = self.state["files"].get(path)
        got = self._docs([f[0] << files.ROWID_BITS]) if f and f[3] else []
        return (got[0]["loc"], got[0]["title"]) if got else None

    def cites(self, target):
        got = sorted(self.ready().having(0, T_CITES, target), key=lambda c: int(c[8]))      # the oldest first
        return [(c[1], c[2], int(c[3]), *c[4:8]) for c in got]

    def symbols(self, name, limit=10, path_like=None):
        out, exact = [], re.sub(r"([\\%_])", r"\\\1", name)
        for how, pat in ((" ESCAPE '\\'", exact), ("", name + "%"), ("", "%" + name + "%")):
            sql, args = "name LIKE ?" + how, [pat]
            if path_like:
                sql += " AND path LIKE ?"
                args.append("%" + path_like + "%")
            h, sid = self._symbols()
            for r in h.sql(sid, "SELECT path, name, qual, kind, line, last, sig, doc FROM symbols WHERE " + sql +
                           " ORDER BY kind = 'const', LENGTH(path), path, line, n LIMIT %d" % limit, args):
                r = (*r[:4], int(r[4]), int(r[5]), *r[6:])
                if r not in out:
                    out.append(r)
            if len(out) >= limit:
                break
        return out[:limit]
