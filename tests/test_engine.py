"""What an index engine must answer (`memcrumbs.engine.Engine`): one set of tests, run on every engine. Each expected row
and score was worked out by hand from the seven docs below.

SQLite's engine and the plain one of these tests always run, CuttleSearch's where its program is. Another one runs too
when MEMCRUMBS_TEST_ENGINE names a Python file with `engine(store, folder)`: it gets a filled SQLite index and returns an
Engine that holds the same rows."""
import importlib.util
import os
import re
import tempfile
import unittest
from pathlib import Path

import plain_engine
from memcrumbs.cuttle import program
from memcrumbs.doc import Doc
from memcrumbs.rank import BadMatch
from memcrumbs.store import Store

RESTART, QUEUE = "c:/p/wiki/runbooks/restart.md", "c:/p/wiki/decisions/queue.md"
HOSTS, CODE = "c:/p/wiki/hosts.md", "c:/p/repo/my_queue.py"
FILES = [
    (RESTART, [Doc("runbook", RESTART, 1, "Restart the scheduler", "", "How to restart the scheduler without losing a "
                   "firing. See config.toml first.", "ops", "2026-01-10"),                            # 17 words
               Doc("runbook", RESTART, 10, "Restart the scheduler", "Steps", "Stop the service, wait, start the service "
                   "again.", "ops", "2026-01-10")]),                                                  # 13
    (QUEUE, [Doc("decision", QUEUE, 1, "Use a message queue", "", "Bookings stay in one table. [[restart]] explains the "
                 "queue of firings.", "", "2026-02-01", "rejected", "unreviewed"),                    # 15
             Doc("decision", QUEUE, 7, "Use a message queue", "Verdict", "Rejected: too much to run.", "", "2026-02-01",
                 "rejected", "unreviewed")]),                                                         # 10
    (HOSTS, [Doc("wiki", HOSTS, 1, "Hosts", "", "web-01 serves the booking page.", "", "2026-03-01"),      # 7
             Doc("wiki", HOSTS, 5, "Hosts", "Ideas", "| idea | verdict |\n|---|---|\n| second queue | rejected |", "",
                 "2026-03-01", "rejected")]),                                                         # 7
    (CODE, [Doc("code", CODE, 3, "my_queue.py", "push", "def push(item) add an item to the queue")]),      # 12
]                                                                                       # 81 words in 7 docs
CHANGED = {HOSTS: 1700000000.0}
LOOKUPS = ("message queue", "how do I restart the scheduler", "booking page", "queue", "where is push defined", "firings",
           "status:rejected", "kind:wiki", "queue kind:decision", "queue path:repo", "restarting the bookings queue service "
           "without losing firings", "nothing here at all", "\"message queue\"", "\"web-01\"", "verdict status:rejected")


def fill(store):
    with store.writer():
        for name, docs in FILES:
            store.replace(name, "test", "1", docs, [])
        store.set_fresh([(p, t, "") for p, t in CHANGED.items()])
        store.set_meta("ndocs", store.count_docs())
    return store


class Contract:
    """The questions, one test each. `make` turns the filled SQLite index into the engine under test."""

    @staticmethod
    def make(store, folder):
        raise NotImplementedError

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = fill(Store(Path(tmp.name) / "index.db"))
        self.addCleanup(self.store.close)
        self.e = self.make(self.store, Path(tmp.name))
        if self.e is not self.store and hasattr(self.e, "close"):
            self.addCleanup(self.e.close)
        self.where = {(h["path"], h["loc"]): h["rowid"] for h in self.e.listed(None, {}, 100, 10, heads=False)}

    def at(self, hits):
        return [(h["path"], h["loc"]) for h in hits]

    def test_count(self):
        for expr, n in (('"queue"', 4), ('"message queue"', 2), ('"fir"*', 2), ('"restarting"', 3), ('"nothing"', 0),
                        ('"booking" OR "scheduler"', 4), ('"my_queue"', 1), ('("service" OR "table")', 2)):
            self.assertEqual(self.e.count(expr), n, expr)

    def test_a_string_that_is_no_match(self):
        for ask in (self.e.count, lambda x: self.e.matching(x, 5), lambda x: self.e.scores(x, 5),
                    lambda x: self.e.among(x, list(self.where.values()), 3)):
            self.assertRaises(BadMatch, ask, '"never closed')

    def test_bm25(self):
        # booking: in 2 of 7 docs, so ln(5.5 / 2.5) = 0.788457; once in a body of a doc of 7 words, once of 15; the mean is
        # 81 / 7 words: 0.788457 * 2.2 / (1 + 1.2 * (0.25 + 0.75 * 7 / 11.571429)), and the same with 15
        got = self.e.matching('"booking"', 5)
        self.assertEqual(self.at(got), [(HOSTS, 1), (QUEUE, 1)])
        self.assertAlmostEqual(got[0]["score"], -0.940450, places=5)
        self.assertAlmostEqual(got[1]["score"], -0.703219, places=5)
        # scheduler, two docs of 7 again: title 6 in a doc of 13 words, so 0.788457 * 6 * 2.2 / (6 + 1.311111), before
        # title 6 + body 1 in one of 17, so 0.788457 * 7 * 2.2 / (7 + 1.622222): the longer doc counts for less
        got = self.e.matching('"scheduler"', 5)
        self.assertEqual(self.at(got), [(RESTART, 10), (RESTART, 1)])
        self.assertAlmostEqual(got[0]["score"], -1.423537, places=5)
        self.assertAlmostEqual(got[1]["score"], -1.408250, places=5)

    def test_a_word_in_most_docs_still_ranks(self):
        """In 4 of 7 docs: its weight would be below zero and is held just above it, so the order stays BM25's."""
        self.assertEqual(self.at(self.e.matching('"queue"', 9)), [(QUEUE, 7), (QUEUE, 1), (HOSTS, 5), (CODE, 3)])
        self.assertEqual(self.at(self.e.matching('"queue"', 2)), [(QUEUE, 7), (QUEUE, 1)])

    def test_the_fields_of_a_hit(self):
        h = self.e.matching('"bookings"', 1)[0]
        self.assertEqual({k: h[k] for k in ("kind", "path", "loc", "title", "section", "verified", "status", "flags")},
                         dict(kind="wiki", path=HOSTS, loc=1, title="Hosts", section="", verified="2026-03-01", status="",
                              flags=""))
        self.assertIn("[booking]", h["snippet"])
        self.assertEqual(self.e.matching('"message"', 1)[0]["flags"], "unreviewed")

    def test_filters(self):
        def at(kinds=None, **filters):
            hits = self.e.matching('"queue"', 9, kinds, filters)
            self.assertEqual(sorted(self.e.scores('"queue"', 9, kinds, filters)), sorted(h["rowid"] for h in hits))
            return self.at(hits)
        self.assertEqual(at(["code"]), [(CODE, 3)])
        self.assertEqual(at(["code", "wiki"]), [(HOSTS, 5), (CODE, 3)])
        self.assertEqual(at(status=["rejected"]), [(QUEUE, 7), (QUEUE, 1), (HOSTS, 5)])
        self.assertEqual(at(path=["my_queue"]), [(CODE, 3)])
        self.assertEqual(at(path=["wiki", "hosts"]), [(HOSTS, 5)])
        self.assertEqual(at(["decision"], path=["repo"]), [])

    def test_among(self):
        ids = [self.where[k] for k in ((QUEUE, 1), (HOSTS, 1), (HOSTS, 5), (RESTART, 1))]
        self.assertEqual(self.e.among('"queue"', ids, 4), {ids[0], ids[2]})
        self.assertEqual(self.e.among('"nothing"', ids, 0), set())

    def test_listed(self):
        heads = self.e.listed(None, {"path": ["wiki"]}, 9, 7, heads=True)
        self.assertEqual(self.at(heads), [(QUEUE, 1), (HOSTS, 1), (RESTART, 1)])
        self.assertEqual([h["snippet"] for h in heads], ["Booking", "web-01 ", "How to "])
        self.assertEqual(self.at(self.e.listed(["runbook"], {}, 9, 7, heads=True)), [(RESTART, 1)])
        rejected = {"status": ["rejected"]}
        self.assertEqual(self.at(self.e.listed(None, rejected, 9, 7, heads=False)), [(QUEUE, 1), (QUEUE, 7), (HOSTS, 5)])
        self.assertEqual(self.at(self.e.listed(None, rejected, 2, 7, heads=False)), [(QUEUE, 1), (QUEUE, 7)])

    def test_what_a_file_holds(self):
        self.assertEqual(self.e.sizes([QUEUE, CODE, "c:/p/none.md"]), {QUEUE: 2, CODE: 1})
        self.assertEqual(self.e.body(self.where[QUEUE, 7]), "Rejected: too much to run.")
        self.assertEqual(tuple(self.e.head(QUEUE)), (1, "Use a message queue"))
        self.assertIsNone(self.e.head("c:/p/none.md"))
        self.assertEqual(self.e.pages(), [HOSTS, QUEUE, RESTART])
        self.assertEqual(self.e.changed([HOSTS, QUEUE]), CHANGED)
        self.assertEqual([tuple(r) for r in self.e.cites("config.toml")],
                         [("config.toml", RESTART, 1, "runbook", "", "Restart the scheduler", "")])
        self.assertEqual(self.e.cites("none.toml"), [])
        self.assertEqual(self.e.total(), 7)

    def test_whole_lookups_as_sqlite_answers_them(self):
        found = 0
        for q in LOOKUPS:
            want, got = self.store.search(q), self.e.search(q)
            self.assertEqual(self.at(got), self.at(want), q)
            for a, b in zip(want, got):
                self.assertAlmostEqual(a["score"], b["score"], places=5, msg=q)
                self.assertEqual(a.get("see"), b.get("see"), q)
                self.assertEqual(a.get("src_changed"), b.get("src_changed"), q)
            found += bool(want)
        self.assertGreater(found, 11)


class Sqlite(Contract, unittest.TestCase):
    @staticmethod
    def make(store, folder):
        return store


class Plain(Contract, unittest.TestCase):
    @staticmethod
    def make(store, folder):
        return plain_engine.Plain(FILES, CHANGED)


@unittest.skipUnless(program.path(), "no program of CuttleSearch here")
class Cuttle(Contract, unittest.TestCase):
    @staticmethod
    def make(store, folder):
        from memcrumbs.cuttle.store import CuttleStore
        return fill(CuttleStore(folder / "cuttle"))


@unittest.skipUnless(program.path(), "no program of CuttleSearch here")
class CuttleFromItsFiles(Contract, unittest.TestCase):
    """The same, asked by the next process: from the files, not from the memory of the one that wrote them."""

    @staticmethod
    def make(store, folder):
        from memcrumbs.cuttle.store import CuttleStore
        fill(CuttleStore(folder / "cuttle")).close()
        return CuttleStore(folder / "cuttle")


NAMED = os.environ.get("MEMCRUMBS_TEST_ENGINE")
if NAMED:
    _spec = importlib.util.spec_from_file_location("named_engine", NAMED)
    _module = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_module)

    class Named(Contract, unittest.TestCase):
        @staticmethod
        def make(store, folder):
            return _module.engine(store, folder)


class LeavesOut(Store):
    def matching(self, *a):
        return super().matching(*a)[:-1]


class IgnoresFilters(Store):
    def matching(self, expr, limit, kinds=None, filters=None):
        return super().matching(expr, limit)


class CountsWrong(Store):
    def count(self, expr):
        return super().count(expr) + 1


class TheTestsThemselves(unittest.TestCase):
    def test_a_faulty_engine_fails(self):
        for faulty, seen_by in ((LeavesOut, "test_bm25"), (IgnoresFilters, "test_filters"), (CountsWrong, "test_count")):
            case = type("Faulty", (Contract, unittest.TestCase), {
                "make": staticmethod(lambda store, folder, cls=faulty: cls(store.path))})
            result = unittest.TestResult()
            unittest.defaultTestLoader.loadTestsFromTestCase(case).run(result)
            failed = {t.id().rsplit(".", 1)[1] for t, _ in result.failures}
            self.assertIn(seen_by, failed, faulty.__name__)

    def test_only_the_engine_speaks_sql(self):
        package = Path(__file__).resolve().parent.parent / "memcrumbs"
        found = {f.name for f in package.rglob("*.py")
                 if re.search(r"^\s*import sqlite3|\.execute(?:many)?\(", f.read_text(encoding="utf-8"), re.M)}
        self.assertEqual(found, {"store.py", "doctor.py"})         # doctor asks whether this Python has FTS5


if __name__ == "__main__":
    unittest.main()
