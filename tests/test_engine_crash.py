"""CuttleSearch's index when a writer is stopped in the middle, and when many processes use it at once."""
import os
import random
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import engine_worker as w
from memcrumbs import engines, project as proj
from memcrumbs.cuttle import files, program
from memcrumbs.cuttle.store import CuttleStore
from memcrumbs.engine import EngineFailed, IndexBroken
from test_cli import ProjectCase, run

KILLS = int(os.environ.get("MEMCRUMBS_TEST_KILLS", "8"))
WORKER = str(Path(w.__file__).resolve())


def start(*args, fault=""):
    return subprocess.Popen([sys.executable, WORKER, *map(str, args)], stdout=subprocess.PIPE, text=True,
                            env=dict(os.environ, ENGINE_FAULT=fault), stderr=subprocess.PIPE)


def end(p):
    out, err = p.communicate(timeout=90)
    return out.strip() or "BAD " + err.strip()[-300:]


def whole(folder, said):
    """What is wrong with the index after a kill, or ''. It is all of one generation: the last told, or the one after it
    (stopped after it was written and before it was told)."""
    st = CuttleStore(folder)
    try:
        n = int(st.get_meta("n", 0))
        if n not in (said, said + 1):
            return "generation %d, told %d" % (n, said)
        if n and (st.count('"g%d"' % n), st.count('"generation"'), len(st.symbols("s%d" % n, 99)), st.sound()) != (
                w.FILES * w.SECTIONS, w.FILES * w.SECTIONS, w.FILES, True):
            return "generation %d is not whole" % n
        return ""
    except (IndexBroken, EngineFailed) as e:
        return "%s: %s" % (type(e).__name__, e)
    finally:
        st.close()


def under_way(folder):
    """Whether there are files that state.json does not name yet."""
    named = files.read(folder)["gen"]
    return any(f.suffix == ".tmp" or f.name[0].isdigit() and int(f.name.split(".")[0]) > named for f in folder.iterdir())


def kills(folder, times, seed=5, fault=""):
    """[(what is wrong, ms after a generation was told)] over that many kills, and in how many the files of a change were
    being written: some are there that state.json does not name yet."""
    rnd, bad, cut = random.Random(seed), [], 0
    for k in range(times):
        p = start("generations", folder, fault=fault)
        said = 0
        for _ in range(rnd.randrange(1, 4)):
            said = int(p.stdout.readline())
        wait = rnd.random() * (0.06 if k % 4 == 0 else 0.012)
        end_at = time.time() + 5
        while k % 4 and not under_way(folder) and time.time() < end_at:      # three of four: once a new file is there
            pass
        time.sleep(wait)
        p.kill()
        said = int(([str(said)] + p.stdout.read().split())[-1])
        p.communicate()
        cut += under_way(folder)
        why = whole(folder, said)
        if why:
            bad.append((why, round(wait * 1000)))
            break
    return bad, cut


@unittest.skipUnless(program.path(), "no program of CuttleSearch here")
class Crash(unittest.TestCase):
    def test_a_writer_that_is_killed_leaves_a_whole_index(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            self.assertEqual(kills(Path(d), KILLS)[0], [])

    def test_naming_files_before_they_are_written_is_seen(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            self.assertNotEqual(kills(Path(d), 30, fault="named_too_early")[0], [])

    def two_writers(self, fault=""):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            ps = [start("pages", d, who, 25, fault=fault) for who in "ab"]
            said = [end(p) for p in ps]
            try:
                st = CuttleStore(Path(d))
                try:
                    return said, len(st.paths()), st.count('"zanzibar"')
                finally:
                    st.close()
            except (IndexBroken, EngineFailed) as e:
                return said, 0, str(e)

    def test_two_writers_lose_nothing(self):
        self.assertEqual(self.two_writers(), (["done", "done"], 50, 50))

    def test_writers_without_the_lock_are_seen(self):
        self.assertNotEqual(self.two_writers("no_lock"), (["done", "done"], 50, 50))


class AtOnce(ProjectCase):
    """For the engine in use, whichever it is."""

    def test_two_who_change_pages_and_eight_who_ask(self):
        """No error, and no answer older than the page was when it was asked for, unless the answer says so."""
        page, n = self.wiki / "count.md", 10_000
        (self.wiki / "counter").write_text(str(n))
        page.write_text("# Count\nzanzibar v%d\n" % n, encoding="utf-8")
        run(["-p", "t", "index"])
        with mock.patch.dict(os.environ, {"USERPROFILE": self.tmp.name, "HOME": self.tmp.name, "MEMCRUMBS_NO_USAGE": "1"}):
            ps = [start("asks", self.wiki, "t", 5) for _ in range(8)]
        stop = time.time() + 6
        while time.time() < stop:                                    # the first writer is this loop's `index` ...
            n += 1
            tmp = self.wiki.parent / "tmp"
            for to, text in ((page, "# Count\nzanzibar v%d\n" % n), (self.wiki / "counter", str(n))):
                tmp.write_text(text, encoding="utf-8")
                for _ in range(50):
                    try:
                        os.replace(tmp, to)
                        break
                    except PermissionError:
                        time.sleep(0.01)
            run(["-p", "t", "index"])                                # ... and every asker writes what it finds changed
            time.sleep(0.05)
        said = [end(p) for p in ps]
        self.assertEqual([s for s in said if not s.startswith("asked ")], [])
        self.assertGreater(sum(int(s.split()[1]) for s in said), 15)
        self.assertFalse((engines.folder(proj.resolve("t")) / "failed.json").exists())


if __name__ == "__main__":
    unittest.main()
