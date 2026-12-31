"""The index is a disposable cache: versioned, rebuilt on mismatch or damage, identical after a rebuild, and safe
with ten processes reading and refreshing at once."""
import contextlib
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import index_tools
from memcrumbs import engines, indexer, plugins, project as proj, util
from test_cli import ProjectCase, run

ROOT = Path(__file__).resolve().parents[1]
QUERIES = ["deploy", "restart service", "config", "load_config", "rollback api", "backup", "worker", "queue retry"]


def make_corpus(projects, n_pages=40, n_code=40):
    wiki = projects / "c" / "wiki"
    (wiki / "runbooks").mkdir(parents=True)
    repo = projects.parent / "crepo"
    repo.mkdir()
    (projects / "c" / "memcrumbs.toml").write_text('name = "c"\nrepos = ["../../crepo"]\n', encoding="utf-8")
    words = "deploy restart service config rollback api backup worker queue retry cache disk".split()
    for i in range(n_pages):
        a, b = words[i % len(words)], words[(i * 7) % len(words)]
        (wiki / ("runbooks" if i % 3 == 0 else ".") / ("page%02d.md" % i)).write_text(
            "---\ntitle: Page %d %s\nsummary: about %s and %s\nverified: 2026-10-01\n---\n# Page %d\n## %s\n"
            "Steps for %s then %s.\n## Notes\nmore %s text\n" % (i, a, a, b, i, a.title(), a, b, b), encoding="utf-8")
    for i in range(n_code):
        (repo / ("mod%02d.py" % i)).write_text('"""Module %d."""\n\ndef load_config_%d(path):\n    """Load %s."""\n\n'
                                               'class Worker%d:\n    def retry(self):\n        pass\n'
                                               % (i, i, words[i % len(words)], i), encoding="utf-8")


def results(store):
    return [[(h["path"], h["loc"], round(h["score"], 9)) for h in store.search(q)] for q in QUERIES]


class IndexLifecycle(ProjectCase):
    def setUp(self):
        super().setUp()
        make_corpus(self.projects)
        self.p = proj.resolve("c")
        self.api = plugins.load(self.p)

    def test_delete_and_rebuild_gives_identical_results(self):
        st = engines.open_index(self.p)
        indexer.refresh(self.p, self.api, st, force=True)
        (self.p.wiki / "page01.md").write_text("---\ntitle: Changed\n---\n# Changed\nrollback now\n", encoding="utf-8")
        indexer.refresh(self.p, self.api, st)                               # incremental history differs …
        first = results(st)
        st.close()
        index_tools.remove(self.p)
        st = engines.open_index(self.p)
        indexer.refresh(self.p, self.api, st, force=True)
        self.assertEqual(results(st), first)                                # … the answers do not
        st.close()

    def test_schema_mismatch_rebuilds(self):
        index_tools.make_old(self.p)
        st = engines.open_index(self.p)
        self.assertGreater(indexer.refresh(self.p, self.api, st)["wiki"], 0)
        st.close()

    def test_broken_index_is_rebuilt_by_commands(self):
        index_tools.damage(self.p)
        code, out = run(["-p", "c", "find", "rollback"])
        self.assertEqual(code, 0)
        self.assertIn("page", out)

    @contextlib.contextmanager
    def closed(self, name):
        """The system does not open this file."""
        def read(path, real=util._bytes):
            if Path(path).name == name:
                raise PermissionError(13, "Permission denied")
            return real(path)
        with mock.patch.object(util, "_bytes", read):
            yield

    def test_a_page_that_cannot_be_opened_keeps_its_text_and_is_read_later(self):
        page = self.projects / "c" / "wiki" / "note.md"
        page.write_text("# Note\nzanzibar one\n", encoding="utf-8")
        run(["-p", "c", "find", "zanzibar"])
        page.write_text("# Note\nzanzibar and two\n", encoding="utf-8")
        with self.closed("note.md"):
            out = run(["-p", "c", "find", "zanzibar"])[1]
            self.assertIn("(could not open note.md; answers come from the text read before)", out)
            self.assertIn("note.md", out.split("\n", 1)[1])
            self.assertIn("could not open note.md", run(["-p", "c", "find", "zanzibar"])[1])     # it is not forgotten
        out = run(["-p", "c", "find", "zanzibar"])[1]                                           # and not edited since
        self.assertIn("zanzibar and two", out)
        self.assertNotIn("could not open", out)

    def test_a_new_page_that_cannot_be_opened_is_read_later(self):
        run(["-p", "c", "index"])
        (self.projects / "c" / "wiki" / "note.md").write_text("# Note\nzanzibar\n", encoding="utf-8")
        with self.closed("note.md"):
            for _ in range(2):
                self.assertEqual(run(["-p", "c", "find", "zanzibar"])[0], 0)
            with self.closed("page01.md"):
                out = run(["-p", "c", "index", "--full"])[1] + run(["-p", "c", "find", "PermissionError"])[1]
                self.assertIn("note.md", out)
        self.assertIn("zanzibar", run(["-p", "c", "find", "zanzibar"])[1].split("\n", 1)[1])
        self.assertIn("page01.md", run(["-p", "c", "find", "Page 1 restart"])[1])

    @unittest.skipIf(os.name != "nt", "only Windows closes a file to others")
    def test_a_file_that_is_closed_for_a_moment_is_waited_for(self):
        import ctypes
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.CreateFileW.restype = ctypes.c_void_p
        page = self.projects / "c" / "wiki" / "index.md"
        page.write_text("text", encoding="utf-8")
        handle = api.CreateFileW(str(page), 0x80000000, 0, None, 3, 0, None)       # shared with nobody
        with self.assertRaises(PermissionError):
            page.read_bytes()
        t = threading.Timer(0.02, api.CloseHandle, [ctypes.c_void_p(handle)])
        t.start()
        self.assertEqual(util.read_text(page), "text")
        t.join()

    @unittest.skipIf(os.name != "nt", "only Windows closes a file to others")
    def test_many_closed_files_do_not_hold_a_command_up(self):
        slept = []
        with mock.patch.object(util, "_patience", [0.3]), mock.patch.object(util.time, "sleep", slept.append), \
                mock.patch.object(Path, "read_bytes", side_effect=PermissionError(13, "Permission denied")):
            for _ in range(100):
                with self.assertRaises(PermissionError):
                    util.read_text(__file__)
        self.assertGreater(sum(slept), 0.2)
        self.assertLess(sum(slept), 0.31)

    def test_locked_refresh_answers_from_the_last_index(self):
        run(["-p", "c", "index"])
        (self.p.wiki / "page02.md").write_text("# New\nzanzibar\n", encoding="utf-8")
        with index_tools.held(self.p):
            code, out = run(["-p", "c", "find", "rollback"])
            self.assertEqual(code, 0)
            self.assertIn("another memcrumbs process is writing", out)
        code, out = run(["-p", "c", "find", "zanzibar"])                    # caught up once the lock is gone
        self.assertIn("page02", out)


class Concurrency(unittest.TestCase):
    def test_ten_processes_read_and_refresh(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            projects = Path(d) / "projects"
            make_corpus(projects, 60, 120)
            env = dict(os.environ, MEMCRUMBS_PROJECTS=str(projects), PYTHONPATH=str(ROOT))
            env.pop("MEMCRUMBS_PROJECT", None)
            code = ("import sys\nfrom memcrumbs import cli\nfor i in range(%d):\n"
                    "    try:\n        cli.main(sys.argv[1:])\n    except SystemExit as e:\n"
                    "        if e.code: raise\n")
            procs = []
            for i in range(10):
                argv = ["-p", "c", "index", "--full"] if i % 2 else ["-p", "c", "find", QUERIES[i % len(QUERIES)]]
                procs.append(subprocess.Popen([sys.executable, "-c", code % 4] + argv, env=env, cwd=d,
                                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True))
            errors = [(p.args[-3:], p.communicate(timeout=300)[1]) for p in procs]
            for args, err in errors:
                self.assertEqual(err.strip(), "", args)
            self.assertTrue(all(p.returncode == 0 for p in procs), [p.returncode for p in procs])
            store = engines.open_index(proj.Project(projects / "c" / "memcrumbs.toml"))
            self.assertTrue(store.sound())
            self.assertEqual(store.counts()[2], 180)
            store.close()


if __name__ == "__main__":
    unittest.main()
