"""Which engine answers, and that a lookup is answered whatever happens to CuttleSearch's program or to its files."""
import contextlib
import errno
import io
import os
import random
import shutil
import subprocess
import threading
import time
import unittest
from unittest import mock

from memcrumbs import cli, commands, engines, index, plugins, project as proj
from memcrumbs.cuttle import files, host, program
from memcrumbs.engine import EngineFailed
from test_cli import ProjectCase, run

HAS = program.path()


class Case(ProjectCase):
    def setUp(self):
        super().setUp()
        os.environ.pop("MEMCRUMBS_ENGINE", None)
        self.p = proj.resolve("t")

    def config(self, text):
        (self.projects / "t" / "memcrumbs.toml").write_text('name = "t"\nrepos = ["../../repo"]\n' + text, encoding="utf-8")
        self.p = proj.resolve("t")

    def finds(self):
        """The lookup answers, and says nothing of the engine, on the error stream neither."""
        said, err, code = io.StringIO(), io.StringIO(), 0
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(err):
            try:
                cli.main(["-p", "t", "find", "map line"])
            except SystemExit as e:
                code = e.code
        out = said.getvalue()
        self.assertEqual((code, err.getvalue()), (0, ""), out)
        self.assertIn("the map line", out)
        self.assertNotIn("SQLite", out)
        return out

    def doctor(self):
        out = run(["-p", "t", "doctor"])[1]
        return next(ln for ln in out.splitlines() if "index engine" in ln)


class Choice(Case):
    def test_where_there_is_no_program_sqlite_is_used(self):
        with mock.patch.dict(os.environ, {"MEMCRUMBS_CUTTLE": str(self.repo / "none")}):
            self.assertEqual(engines.choose(self.p).name, "sqlite")
            self.finds()
            self.assertTrue(self.doctor().startswith("ok "), self.doctor())
            self.config('[index]\nengine = "cuttle"\n')                    # asked for by name: that is worth a warning
            self.assertTrue(self.doctor().startswith("WARN"), self.doctor())
            self.finds()

    @unittest.skipUnless(HAS, "no program of CuttleSearch here")
    def test_a_very_large_project_is_told_what_is_quicker(self):
        def told():
            return [ln for ln in run(["-p", "t", "doctor"])[1].splitlines() if "SQLite answers" in ln]
        self.finds()
        self.assertEqual(told(), [])
        with mock.patch.object(engines, "LARGE", 1):
            self.assertEqual(len(told()), 1)
            for name in ("cuttle", "sqlite"):                              # who chose one is not told
                self.config('[index]\nengine = "%s"\n' % name)
                self.finds()
                self.assertEqual(told(), [])

    def test_a_name_that_is_no_engine(self):
        self.config('[index]\nengine = "duck"\n')
        with self.assertRaisesRegex(SystemExit, "memcrumbs.toml asks for the index engine 'duck'; it is one of: auto"):
            engines.choose(self.p)

    @unittest.skipUnless(HAS, "no program of CuttleSearch here")
    def test_who_is_asked_first(self):
        user = proj.USER_DIR / "config.toml"
        user.parent.mkdir(parents=True)
        self.assertEqual(engines.choose(self.p)[:2], ("cuttle", "auto"))
        user.write_text('[index]\nengine = "sqlite"\n', encoding="utf-8")
        self.assertEqual(engines.choose(self.p).name, "sqlite")
        self.config('[index]\nengine = "auto"\n')
        self.assertEqual(engines.choose(self.p).name, "cuttle")
        with mock.patch.dict(os.environ, {"MEMCRUMBS_ENGINE": "sqlite"}):
            self.assertEqual(engines.choose(self.p).name, "sqlite")

    @unittest.skipUnless(HAS, "no program of CuttleSearch here")
    def test_changing_the_engine_loses_nothing(self):
        for name in ("cuttle", "sqlite", "cuttle"):
            with mock.patch.dict(os.environ, {"MEMCRUMBS_ENGINE": name}):
                (self.wiki / (name + ".md")).write_text("# Page of %s\nzanzibar\n" % name, encoding="utf-8")
                self.assertIn(engines.NAMES[name], run(["-p", "t", "index"])[1])
                self.finds()
                self.assertIn("wiki/%s.md" % name, run(["-p", "t", "find", "zanzibar"])[1])


@unittest.skipUnless(HAS, "no program of CuttleSearch here")
class Early(Case):
    """The program starts before the command is loaded, and leaves nothing behind when it was not needed."""

    def setUp(self):
        super().setUp()
        self.finds()
        self.hosts, was = [], host.Host.__init__

        def init(h, *a, **k):
            was(h, *a, **k)
            self.hosts.append(h)
        patch = mock.patch.object(host.Host, "__init__", init)
        patch.start()
        self.addCleanup(patch.stop)

    def ended(self, n):
        """n programs were started, and each has ended: of itself, or (not on Windows) by the system's signal for writing
        where nobody reads any more."""
        self.assertEqual([h.p.poll() in (0, -13) for h in self.hosts], [True] * n, [h.p.poll() for h in self.hosts])
        self.assertIsNone(engines._early)

    def test_a_lookup_starts_one_and_uses_it(self):
        at = []
        with mock.patch.object(engines, "end_early", lambda p, was=engines.end_early: (at.append(engines._early), was(p))):
            self.finds()
        self.assertEqual(at, [None])                                       # taken by the lookup
        self.ended(1)

    def test_not_needed(self):
        for argv, code in ((["find", "--help"], 0), (["find", "--nosuch", "x"], 2), (["page"], 2)):
            out, err = io.StringIO(), io.StringIO()
            with self.subTest(argv), self.assertRaises(SystemExit) as e, contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(err):
                cli.main(["-p", "t"] + argv)
            self.assertEqual(e.exception.code, code)
            self.assertNotIn("Error", out.getvalue() + err.getvalue().replace("error:", ""))
        self.ended(3)
        for argv in (["status"], ["log", "x"], ["fact"]):                  # no lookup in the index
            run(["-p", "t"] + argv)
        self.ended(3)
        with mock.patch.dict(os.environ, {"MEMCRUMBS_ENGINE": "sqlite"}):
            self.finds()
        self.ended(3)

    def test_it_ends_when_the_last_question_is_asked(self):
        with index.fresh(self.p, plugins.load(self.p)) as (store, _):
            hits = store.search("map line")
            store.done()
            store.done()
            self.hosts[-1].p.wait(5)                                       # nothing else tells it to
            self.assertEqual(store.search("map line"), hits)               # asked again: another one
            store.done()
        self.ended(2)

    def test_a_start_that_fails_is_noted(self):
        for wrong in (EngineFailed("no"), OSError("no")):
            with mock.patch.object(host.Host, "__init__", side_effect=wrong):
                engines.start_early(self.p)
                engines.end_early(self.p)
            self.assertIsNone(engines._early)
            self.assertEqual((engines.folder(self.p) / "failed.json").exists(), isinstance(wrong, EngineFailed))
            engines.forget_failure(self.p)
        self.ended(0)

    def test_what_is_wrong_is_said_once_by_the_command(self):
        self.config('[index]\nengine = "duck"\n')
        with self.assertRaisesRegex(SystemExit, "'duck'"):
            cli.main(["-p", "t", "find", "map line"])
        self.ended(0)

    def test_a_page_changed_meanwhile_is_found(self):
        real = engines.start_early

        def then_edit(project):
            real(project)
            (self.wiki / "late.md").write_text("# Late\nzanzibar\n", encoding="utf-8")
            with index.fresh(project, plugins.load(project)):              # another command's refresh, in between
                pass
            real(project)
            (self.wiki / "later.md").write_text("# Later\nzanzibar\n", encoding="utf-8")
        with mock.patch.object(engines, "start_early", then_edit):
            out = run(["-p", "t", "find", "zanzibar"])[1]
        self.assertIn("late.md", out)
        self.assertIn("later.md", out)

    def test_the_lookups_are_the_commands_on_the_index(self):
        self.assertEqual(sorted(cli.LOOKUPS), sorted(n for n, c in commands.table().items() if c.index))


@unittest.skipUnless(HAS, "no program of CuttleSearch here")
class Trouble(Case):
    def starts(self):
        """Counts the program's starts from here on."""
        count, was = [], subprocess.Popen

        def popen(argv, *a, **k):
            if "cuttlesearch" in str(argv[0]):
                count.append(argv)
            return was(argv, *a, **k)
        patch = mock.patch.object(host.subprocess, "Popen", popen)
        patch.start()
        self.addCleanup(patch.stop)
        return count

    def program(self, folder="bin"):
        """A copy of the program, to be spoiled."""
        to = self.repo.parent / folder
        to.mkdir()
        for f in [HAS] + [HAS.with_name(n + ".tbin") for n in program.PROGRAMS]:
            shutil.copy(f, to)
        os.environ["MEMCRUMBS_CUTTLE"] = str(to / HAS.name)
        return to / HAS.name

    def test_long_questions_with_long_answers(self):
        """Sent all at once they would fill the pipe one way and the answers the other, and both sides would wait."""
        h = host.Host(HAS, self.repo)
        stop = threading.Timer(20, h.p.kill)
        stop.start()
        try:
            h.db("OPEN", "CREATE 0 t a:2", *["INSERT 0 0 " + "x" * 3000] * 20)
            ask = host.sql_line(0, "SELECT a FROM t WHERE a <> ? LIMIT 3", ["y" * 200])
            out = h.db(*[ask] * 300)
        finally:
            stop.cancel()
            h.close()
        self.assertEqual({len(r) for r in out}, {len(out[0])})
        self.assertGreater(len(out[0]), 9000)

    def test_it_runs_in_a_folder_of_any_name(self):
        self.program("Program Ł 東京")
        self.finds()
        self.assertIn("ok ", self.doctor()[:4])
        self.assertIn("CuttleSearch", self.doctor())

    def test_refused_by_the_system(self):
        """Smart App Control's error: SQLite answers, nothing is started again, and `doctor` says what happened."""
        tries = []

        was = subprocess.Popen

        def refuse(argv, *a, **k):
            if "cuttlesearch" not in str(argv[0]):                   # git, and what `doctor` runs
                return was(argv, *a, **k)
            tries.append(1)
            e = OSError(errno.EACCES, "An Application Control policy has blocked this file")
            e.winerror = 4551
            raise e
        with mock.patch.object(host.subprocess, "Popen", refuse):
            for _ in range(11):
                self.finds()
            self.assertEqual(len(tries), 1)
            line = self.doctor()
            self.assertEqual(len(tries), 1)
            for part in ("WARN", "SQLite", "Smart App Control", "nothing is lost", 'engine = "sqlite"'):
                self.assertIn(part, line)
            os.utime(self.projects / "t" / "memcrumbs.toml")
            with mock.patch.object(engines.time, "time", lambda now=time.time: now() + 9 * engines.RETRY):
                self.finds()                                         # not after hours either
            self.assertEqual(len(tries), 1)
            run(["-p", "t", "index", "--full"])                      # asked for: once more
            self.assertEqual(len(tries), 2)
        run(["-p", "t", "index", "--full"])
        self.assertIn("CuttleSearch", self.doctor())

    @unittest.skipIf(os.name != "nt", "the rights are Windows' own")
    def test_no_right_to_run_it(self):
        exe = self.program()
        user = os.environ["USERNAME"]
        subprocess.run(["icacls", str(exe), "/deny", user + ":(X)"], capture_output=True, check=True)
        self.addCleanup(subprocess.run, ["icacls", str(exe), "/remove:d", user], capture_output=True)
        starts = self.starts()
        self.finds()
        self.finds()
        self.assertEqual(len(starts), 1)
        self.assertIn("does not let it run", self.doctor())

    def test_taken_away_between_two_commands(self):
        """As after a quarantine. A package that came without the program is no reason for a warning."""
        package = self.repo.parent / "site"
        (package / "bin").mkdir(parents=True)
        exe = self.program("site/bin/" + program.system())
        del os.environ["MEMCRUMBS_CUTTLE"]
        with mock.patch.object(program, "__file__", str(package / "cuttle" / "program.py")):
            self.finds()
            self.assertIn("CuttleSearch with CuttleDB (the default)", self.doctor())
            exe.unlink()
            self.finds()
            line = self.doctor()
            self.assertTrue(line.startswith("WARN") and "taken away" in line, line)
            shutil.rmtree(exe.parent)
            self.finds()
            self.assertTrue(self.doctor().startswith("ok "), self.doctor())

    def test_a_file_that_is_no_program(self):
        exe = self.program()
        exe.write_bytes(b"not a program")
        self.finds()
        self.assertIn("does not start", self.doctor())
        shutil.copy(HAS, exe)                                        # another build is tried at once
        self.finds()
        self.assertIn("CuttleSearch with CuttleDB (the default)", self.doctor())

    def test_a_part_of_it_missing(self):
        for name in ("find", "build"):
            with self.subTest(part=name):
                part = self.program("without " + name).with_name(name + ".tbin")
                part.write_bytes(b"")
                self.finds()
                self.assertTrue(self.doctor().startswith("WARN"), self.doctor())
                part.unlink()
                self.finds()
                self.assertTrue(self.doctor().startswith("WARN"), self.doctor())

    def test_it_ends_while_it_is_asked(self):
        run(["-p", "t", "index"])
        with mock.patch.object(host.Host, "match", side_effect=host.EngineFailed("it ended while it was asked")):
            self.finds()
            self.assertIn("ended while it was asked", engines.choose(self.p).why)

    def test_damaged_files(self):
        folder = engines.folder(self.p)
        rnd = random.Random(3)
        self.finds()
        for what in ("*.snap", "*.csidx", "*.sym.snap", "state.json"):
            for how in ("cut", "bytes", "empty", "gone", "foreign"):
                with self.subTest(file=what, how=how):
                    f = sorted(folder.glob(what), key=lambda f: f.stat().st_mtime_ns)[-1]
                    data = bytearray(f.read_bytes())
                    if how == "gone":
                        f.unlink()
                    else:
                        data[len(data) // 2] ^= 255
                        f.write_bytes(bytes({"cut": data[:len(data) // 2], "bytes": data, "empty": b"",
                                             "foreign": rnd.randbytes(900)}[how]))
                    self.finds()
                    self.assertIn("def main", run(["-p", "t", "sym", "main"])[1])
                    self.assertIn("CuttleSearch", self.doctor())

    def test_a_full_disk(self):
        """The change can't be written: the command answers with it all the same, and the next one makes it again."""
        self.finds()
        (self.wiki / "new.md").write_text("# New\nzanzibar\n", encoding="utf-8")
        real = host.Host.db
        full = host.EngineFailed("CuttleDB refused SAVE: -ERR save")

        def db(h, *commands):
            if commands and commands[0].startswith("SAVE"):
                raise full
            return real(h, *commands)
        gen = files.read(engines.folder(self.p))["gen"]
        with mock.patch.object(host.Host, "db", db):
            self.assertIn("wiki/new.md", run(["-p", "t", "find", "zanzibar"])[1])
        with mock.patch.object(files, "write", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            self.assertIn("wiki/new.md", run(["-p", "t", "find", "zanzibar"])[1])
        self.assertEqual(files.read(engines.folder(self.p))["gen"], gen)
        self.assertIn("wiki/new.md", run(["-p", "t", "find", "zanzibar"])[1])
        self.assertEqual(files.read(engines.folder(self.p))["gen"], gen + 1)


if __name__ == "__main__":
    unittest.main()
