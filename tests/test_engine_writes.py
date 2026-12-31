"""One contract for writing, for every engine: after each of many seeded changes all of them answer every question alike,
and an index that was changed step by step answers as one made fresh from the same files. SQLite's engine is the reference;
CuttleSearch's takes part where its program is."""
import math
import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from memcrumbs.cuttle import files, host, program, rows
from memcrumbs.doc import Doc
from memcrumbs.engine import EngineFailed, Locked
from memcrumbs.store import Store

STEPS = int(os.environ.get("MEMCRUMBS_TEST_STEPS", "60"))
WORDS = ("queue deploy restart booking worker cache rollback Zürich naïve config_loader retries host-01 émigré 東京 "
         "invoice, back\\slash a;b [x] 100% under_score O'Hara tab\there").split(" ")
KINDS = ("wiki", "runbook", "decision", "code", "journal", "doc")
MATCHES = ('"queue"', '"deploy" OR "restart"', '"book"*', '"restart booking"', '"zurich"', '"config_loader"', '"東京"',
           '("worker" OR "cache") OR "rollback"', '"nowhere"', '"far away"', '"retry"', '"host" OR "invoice"')
FILTERS = (({}, None), ({"status": ["rejected"]}, None), ({"path": ["dir1"]}, None), ({}, ["wiki", "code"]),
           ({"status": ["current", "rejected"], "path": ["r2", "."]}, ["decision", "wiki"]), ({"path": ["_1"]}, None))


def text(rnd, n):
    return "".join(rnd.choice(WORDS) + rnd.choice((" ", " ", " ", "\n", ", ", ". ")) for _ in range(n))


def a_file(rnd, path):
    docs = [Doc(rnd.choice(KINDS), path, 1 + i * 7, text(rnd, 3).strip(), text(rnd, 2) if i else "",
                text(rnd, rnd.randrange(60)), rnd.choice(("", "ops", "deploy cache")), rnd.choice(("", "2026-05-01")),
                rnd.choice(("", "current", "Rejected", "superseded")), rnd.choice(("", "unreviewed", "stale unreviewed")))
            for i in range(rnd.randrange(5))]
    if docs and rnd.random() < 0.3:
        docs[0].body += "\nsee config.toml and `dir1/tool.py`"
    if docs and rnd.random() < 0.05:                            # longer than a line of CuttleDB, a word at its far end
        docs[-1].body = "queue " + "lorem, " * 12_000 + "far away"
    names = ("load", "Load", "load_config", "LOAD_100", "reload", "x%y", "back\\slash")
    syms = [dict(name=rnd.choice(names), qual="Q.%d" % i,
                 kind=rnd.choice(("def", "class", "const")), line=rnd.randrange(1, 9),
                 end=9, sig="(a, b)", doc="Loads; it.")
            for i in range(rnd.randrange(4))]
    return docs, syms


def answers(st, paths, ids_too=True):
    """Every question, asked. An index made fresh has other row numbers, and lists what is equal in another order: for that
    comparison the numbers are left out, every match is asked for, and matches and citations are compared as sets."""
    out = {}

    def in_order(rows):
        return rows if ids_too else sorted(rows, key=lambda r: [str(v) for v in r if not isinstance(v, float)])

    def shape(hits):
        return [[v for k, v in h.items() if ids_too or k != "rowid"] for h in hits]
    for i, (filters, kinds) in enumerate(FILTERS):
        for m in MATCHES:
            out["matching", m, i] = in_order(shape(st.matching(m, 7 if i % 2 and ids_too else 300, kinds, filters)))
            scores = st.scores(m, 300, kinds, filters)
            out["scores", m, i] = scores if ids_too else sorted(scores.values())
        for heads in (True, False):
            out["listed", i, heads] = shape(st.listed(kinds, filters, 9 if i % 2 else 999, 30, heads))
    listed = st.listed(None, {}, 9999, 5, False)
    ids = [h["rowid"] for h in listed]
    for m in MATCHES:
        n = out["count", m] = st.count(m)
        found = st.among(m, ids[::2], n)
        out["among", m] = [(h["path"], h["loc"]) for h in listed if h["rowid"] in found]
    for q in ("queue restart", "how do I deploy the worker", "status:rejected", "booking kind:wiki", "東京 cache"):
        out["search", q] = st.search(q)
    out["bodies"] = [st.body(i) for i in ids] + [st.body(1)]
    for name in ("load", "LOAD", "load_", "config", "x%y", "_", "back\\slash", "none"):
        for limit, like in ((10, None), (2, None), (10, "dir1"), (10, "R_")):
            out["symbols", name, limit, like] = [tuple(r) for r in st.symbols(name, limit, like)]
    for target in ("config.toml", "tool.py", "none.py"):
        out["cites", target] = in_order([tuple(r) for r in st.cites(target)])
    out["sizes"], out["changed"] = st.sizes(paths), st.changed(paths)
    out["heads"] = [tuple(st.head(p) or ()) for p in paths + ["none"]]
    out["rest"] = (st.pages(), st.paths(), st.counts(), st.count_docs(), st.total(), st.flagged("unreviewed"),
                   st.by_source(),
                   st.known("a"), [st.file_stamp(p) for p in paths], st.get_meta("refreshed"), st.get_meta("none", 5))
    return out


class Replies(unittest.TestCase):
    """How a line of the program is read."""

    def test_cells(self):
        for reply, want in (("", [""]), ("a,,b", ["a", "", "b"]), ("a\\,b,c", ["a,b", "c"]), ("a\\\\,b", ["a\\", "b"]),
                            ("a\\\\\\,b", ["a\\,b"]),
                            ("1\\n2\\r3\\s4", ["1\n2\r3\x1f4"]), ("x;y\\;z", ["x;y;z"]), ("a\\", ["a\\"])):
            self.assertEqual(host.cells(reply), want, reply)
        self.assertEqual(host.cells("n,t;1,a\\;b;2,c\\\\;3,", ",;"), [["n", "t"], ["1", "a;b"], ["2", "c\\"], ["3", ""]])
        self.assertEqual(host.plain("a, b\\\\, c\\n[d]; e"), "a, b\\, c\n[d]; e")

    def test_what_is_written_is_read(self):
        rnd = random.Random(11)
        for _ in range(3000):
            row = ["".join(rnd.choice("\\\\\\,,;nrs ab\n\r\u00e9\u6771") for _ in range(rnd.randrange(12)))
                   for _ in range(rnd.randrange(1, 5))]
            self.assertEqual(host.cells(",".join(map(host.cell, row))), row)
            text = row[0]
            self.assertEqual(host.plain(text.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r")), text)


class Boom(Exception):
    pass


def a_step(rnd, here, paths, n):
    """What one step does, to be given to each engine: a list of transactions, each a list of calls. `here` is the truth."""
    done = []
    for _ in range(rnd.choice((1, 1, 1, 2, 3))):
        calls, after = [], dict(here)
        for _ in range(rnd.choice((1, 1, 2, 5))):
            path = rnd.choice(paths)
            if rnd.random() < 0.25:
                calls.append(("drop", path))
                after.pop(path, None)
            else:
                docs, syms = a_file(rnd, path)
                calls.append(("replace", path, rnd.choice("ab"), "s%d" % n, docs, syms))
                after[path] = calls[-1][2:]
        fails = rnd.random() < 0.12
        if rnd.random() < 0.02:
            calls, after = [("reset",)] + calls, {}
            for c in calls[1:]:
                after.pop(c[1], None)
                if c[0] == "replace":
                    after[c[1]] = c[2:]
        done.append((calls, fails))
        if not fails:
            here.clear()
            here.update(after)
    fresh = None
    if rnd.random() < 0.3:
        fresh = [(p, 1.7e9 + rnd.randrange(99) / 8, "x.py") for p in sorted(here) if rnd.random() < 0.2]
    return done, fresh


def apply(st, done, fresh, n):
    begin = n % (len(done) + 2)                         # after so many of them the engine may start; or not at all
    with st.session():
        for i, (calls, fails) in enumerate(done):
            if i == begin:
                st.begin()
            try:
                with st.writer():
                    for name, *args in calls:
                        getattr(st, name)(*args)
                    if fails:
                        raise Boom
            except Boom:
                pass
        if begin == len(done):
            st.begin()
        with st.writer():
            st.set_meta("refreshed", 1000.5 + n)
            if fresh is not None:
                st.set_fresh(fresh)
            st.set_meta("ndocs", st.count_docs())


def alike(a, b):
    """The same, with scores equal to a part in a million: CuttleSearch counts in fixed point, SQLite in floats. A word in
    most docs scores a millionth itself, and there the two are 1e-11 apart."""
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-9)
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(alike(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(map(alike, a, b))
    return a == b and type(a) is type(b)


def differences(a, b):
    return [k for k in a if not alike(a[k], b[k])]


def walk(engine, steps, seed=7, every=1, reopen=0.3):
    """The seeded changes on SQLite's engine and on `engine(folder)`; the first difference as (step, questions), or None.
    How many matches were asked of the program is the second value."""
    rnd, here = random.Random(seed), {}
    paths = ["c:/r%d/dir%d/f_%d.%s" % (i % 3, i % 4, i, ("md", "MD", "py")[i % 3]) for i in range(14)]
    with tempfile.TemporaryDirectory() as d:
        want, got, asked = Store(Path(d) / "index.db"), engine(Path(d) / "c"), 0
        try:
            for n in range(steps):
                done, fresh = a_step(rnd, here, paths, n)
                for st in (want, got):
                    apply(st, done, fresh, n)
                if rnd.random() < reopen:                       # the next process reads what this one wrote
                    asked += got._h.asked if got._h else 0
                    got.close()
                    got = engine(Path(d) / "c")
                if n % every == 0 or n == steps - 1:
                    bad = differences(answers(want, paths), answers(got, paths))
                    if bad:
                        return (n, bad), asked
            anew = engine(Path(d) / "fresh")
            try:
                with anew.writer():
                    for path in sorted(here):
                        anew.replace(path, *here[path])
                    anew.set_meta("refreshed", got.get_meta("refreshed"))
                    anew.set_fresh([(p, *got.state["fresh"][p]) for p in got.state["fresh"]])
                    anew.set_meta("ndocs", anew.count_docs())
                bad = differences(answers(got, paths, False), answers(anew, paths, False))
                return (("fresh", bad) if bad else None), asked + got._h.asked
            finally:
                anew.close()
        finally:
            want.close()
            got.close()


@unittest.skipUnless(program.path(), "no program of CuttleSearch here")
class Writes(unittest.TestCase):
    @staticmethod
    def engine(folder):
        from memcrumbs.cuttle.store import CuttleStore
        return CuttleStore(folder)

    def test_every_step_is_answered_as_sqlite_answers_it(self):
        bad, asked = walk(self.engine, STEPS)
        self.assertIsNone(bad)
        self.assertGreater(asked, STEPS * 100)

    def test_a_store_that_keeps_old_sections_is_seen(self):
        real = rows.sql_line

        def keeps(hid, statement, values=()):
            return real(hid, statement.replace("DELETE FROM docs WHERE rid = ?",
                                               "DELETE FROM docs WHERE rid = ? AND loc = 1"),
                        values)
        with mock.patch.object(rows, "sql_line", keeps):
            try:
                bad = walk(self.engine, 25)[0]
            except Exception as e:                              # the count of its own sections gives it away first
                bad = str(e)
        self.assertTrue(bad)

    def test_two_writers_wait_for_each_other(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = self.engine(Path(d)), self.engine(Path(d))
            lock = files.Lock(Path(d))
            self.assertTrue(lock.take(1))
            with self.assertRaises(Locked), a.writer(0.05):
                a.replace("c:/a.md", "s", "1", [Doc("wiki", "c:/a.md", 1, "A", "", "queue")], [])
            self.assertEqual((a.paths(), a.count('"queue"')), ([], 0))
            lock.free()
            for st, name in ((a, "c:/a.md"), (b, "c:/b.md"), (a, "c:/c.md")):        # b opened before a wrote
                with st.writer(1):
                    st.replace(name, "s", "1", [Doc("wiki", name, 1, "A", "", "queue")], [])
            self.assertEqual((a.count('"queue"'), a.paths()), (3, ["c:/a.md", "c:/b.md", "c:/c.md"]))
            a.close()
            b.close()

    def test_work_begun_and_not_kept(self):
        """The program was given a change that the files never got: the next answer does not know of it."""
        def put(st, name):
            with st.writer():
                st.replace(name, "s", "1", [Doc("wiki", name, 1, "A", "", "queue")], [])
            st.begin()
        with tempfile.TemporaryDirectory() as d:
            a, b = self.engine(Path(d)), self.engine(Path(d))
            with a.session():
                put(a, "c:/a.md")
            self.assertEqual(a.count('"queue"'), 1)
            with self.assertRaises(Boom), a.session():                               # it was called off
                put(a, "c:/off.md")
                raise Boom
            self.assertEqual((a.count('"queue"'), a.paths()), (1, ["c:/a.md"]))
            lock = files.Lock(Path(d))
            self.assertTrue(lock.take(1))
            with self.assertRaises(Locked), a.session(0.05):                         # another process is writing
                put(a, "c:/late.md")
            lock.free()
            self.assertEqual((a.count('"queue"'), a.paths()), (1, ["c:/a.md"]))
            with a.session(1):                                                       # another process has written
                put(a, "c:/c.md")
                with b.writer(1):
                    b.replace("c:/b.md", "s", "1", [Doc("wiki", "c:/b.md", 1, "A", "", "queue")], [])
            self.assertEqual((a.count('"queue"'), a.paths()), (3, ["c:/a.md", "c:/b.md", "c:/c.md"]))
            made, real = [], rows.make_index

            def fails_once(h, state):
                made.append(1)
                if len(made) == 1:
                    raise EngineFailed("no")
                real(h, state)
            with mock.patch.object(rows, "make_index", fails_once), a.session():     # it failed: done again at the end
                put(a, "c:/d.md")
                a._begun[0].join()
            self.assertEqual((len(made), a.unsaved), (2, ""))
            a.close()
            b.close()
            again = self.engine(Path(d))
            self.assertEqual(again.paths(), ["c:/a.md", "c:/b.md", "c:/c.md", "c:/d.md"])
            again.close()


if __name__ == "__main__":
    unittest.main()
