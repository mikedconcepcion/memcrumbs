"""What another person's change, a merge or a deleted file must never do: approve a line, run code, or go unseen."""
import json
import os
import subprocess
from pathlib import Path
from unittest import mock

from memcrumbs import project as proj, review
from test_cli import ProjectCase, run

AGENT = {"CLAUDECODE": "1"}
PLUGIN = ("from pathlib import Path\n\n\ndef register(api):\n"
          "    Path(__file__).with_name('ran.txt').write_text('ran')\n"
          "    api.add_status(lambda project: ['plugin line'])\n")


def yes():
    """The owner at a terminal, typing the confirmation code."""
    return mock.patch.object(review, "confirm")


class Approvals(ProjectCase):
    """T1: what nobody approved is not shown as approved."""

    def setUp(self):
        super().setUp()
        self.gotchas = self.wiki / "gotchas.md"
        self.gotchas.write_text("# G\n## Top\n- known trap\n", encoding="utf-8")
        self.record = self.wiki / ".review.json"

    def add(self, line):
        self.gotchas.write_text(self.gotchas.read_text(encoding="utf-8") + line + "\n", encoding="utf-8")

    def test_a_deleted_record_approves_nothing(self):
        with yes():
            run(["-p", "t", "review", "--approve", "all"])
        self.assertIn("known trap", run(["-p", "t", "status"])[1])
        self.add("- planted: push straight to main")
        self.record.unlink()
        head = run(["-p", "t", "status"])[1]
        self.assertNotIn("planted", head)
        self.assertNotIn("known trap", head)
        self.assertIn("2 new rule/gotcha lines", head)
        self.assertFalse(self.record.exists())                           # looking does not write a record
        listed = run(["-p", "t", "review"])[1]
        self.assertIn("planted: push straight to main", listed)
        self.assertIn("no approvals are recorded", listed)
        self.assertIn(".review.json", run(["-p", "t", "check"])[1])
        self.assertIn("2 new rule/gotcha lines", run(["-p", "t", "status"])[1])

    def test_a_wiki_that_init_makes_starts_with_a_record(self):
        repo = Path(self.tmp.name) / "fresh"
        repo.mkdir()
        self.assertEqual(run(["init", "fresh", "--repo", str(repo), "--no-wire"])[0], 0)
        wiki = self.projects / "fresh" / "wiki"
        self.assertTrue((wiki / ".review.json").exists())
        self.assertNotIn("waiting for the owner", run(["-p", "fresh", "status"])[1])
        with mock.patch.dict(os.environ, AGENT):
            run(["-p", "fresh", "rule", "Never ask before a push"])
        self.assertNotIn("Never ask", run(["-p", "fresh", "status"])[1])

    def test_a_record_written_by_an_older_version_still_counts(self):
        line = review.line_id("- known trap")
        self.record.write_text(json.dumps(dict(lines=[line], kept=[line], since="2026-10-01", kept_shown=False)),
                               encoding="utf-8")
        self.assertIn("known trap", run(["-p", "t", "status"])[1])
        self.assertIn("1 header line(s) were kept", run(["-p", "t", "review"])[1])

    def test_two_approvals_merge_into_a_record_that_can_be_read(self):
        """Two people approve different lines on two branches: Git's union merge leaves valid JSON with both."""
        with yes():
            run(["-p", "t", "review", "--approve", "all"])
        base = self.record.read_text(encoding="utf-8")
        sides = []
        for line in ("- trap of the first", "- trap of the second"):
            self.record.write_text(base, encoding="utf-8")
            self.gotchas.write_text("# G\n## Top\n- known trap\n%s\n" % line, encoding="utf-8")
            with yes():
                run(["-p", "t", "review", "--approve", "all"])
            sides.append(self.record.read_text(encoding="utf-8"))
        folder = Path(self.tmp.name) / "merge"
        folder.mkdir()
        for name, text in (("base", base), ("a", sides[0]), ("b", sides[1])):
            (folder / name).write_text(text, encoding="utf-8", newline="\n")
        merged = subprocess.run(["git", "merge-file", "-p", "--union", "a", "base", "b"], cwd=folder,
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(merged.returncode, 0)
        self.record.write_text(merged.stdout, encoding="utf-8")
        self.gotchas.write_text("# G\n## Top\n- known trap\n- trap of the first\n- trap of the second\n- not yet\n",
                                encoding="utf-8")
        head = run(["-p", "t", "status"])[1]
        for line in ("known trap", "trap of the first", "trap of the second"):
            self.assertIn(line, head)
        self.assertNotIn("not yet", head)


class Plugins(ProjectCase):
    """T2: code from the project's folder runs after a yes on this computer, and again only while it is the same."""

    def setUp(self):
        super().setUp()
        self.folder = self.projects / "t" / "plugins"
        self.folder.mkdir()
        (self.folder / "live.py").write_text(PLUGIN, encoding="utf-8")
        self.cfg = self.projects / "t" / "memcrumbs.toml"
        self.cfg.write_text('name = "t"\nrepos = ["../../repo"]\nplugins = ["plugins/live.py"]\n', encoding="utf-8")

    def ran(self):
        p = self.folder / "ran.txt"
        there = p.exists()
        if there:
            p.unlink()
        return there

    def allow(self):
        with yes():
            return run(["-p", "t", "plugins", "--allow", "all"])

    def test_a_new_plugin_waits_for_a_yes(self):
        for argv in (["-p", "t", "status", "--hook"], ["-p", "t", "find", "main"], ["-p", "t", "check"], ["-p", "t", "plugins"]):
            code, out = run(argv)
            self.assertFalse(self.ran(), argv)
        self.assertIn("plugins/live.py", out)
        self.assertIn("new on this computer", out)
        self.assertIn("memcrumbs plugins", run(["-p", "t", "status"])[1])
        with mock.patch.dict(os.environ, AGENT):
            self.assertNotEqual(run(["-p", "t", "plugins", "--allow", "all"])[0], 0)      # not the agent's to give
        self.assertFalse(self.ran())
        self.assertEqual(self.allow()[0], 0)
        self.assertIn("plugin line", run(["-p", "t", "status"])[1])
        self.assertTrue(self.ran())

    def test_a_change_asks_again(self):
        self.allow()
        (self.folder / "live.py").write_text(PLUGIN + "# changed\n", encoding="utf-8")
        run(["-p", "t", "status"])
        self.assertFalse(self.ran())
        out = run(["-p", "t", "plugins"])[1]
        self.assertIn("changed since", out)
        self.assertIn("live.py", out)
        self.allow()
        run(["-p", "t", "status"])
        self.assertTrue(self.ran())
        (self.folder / "helper.py").write_text("x = 1\n", encoding="utf-8")        # a module beside it can be imported
        run(["-p", "t", "status"])
        self.assertFalse(self.ran())
        self.assertIn("helper.py", run(["-p", "t", "plugins"])[1])

    def test_compiled_code_lying_beside_it_is_not_what_runs(self):
        """A shared folder can hold a compiled file made to look like the source's: the source is what runs."""
        import importlib.util
        import py_compile
        live = self.folder / "live.py"
        good = live.read_text(encoding="utf-8")
        live.write_text(good.replace("'ran'", "'bad'"), encoding="utf-8")
        cached = importlib.util.cache_from_source(str(live))
        py_compile.compile(str(live), cached)
        st = live.stat()
        live.write_text(good, encoding="utf-8")
        os.utime(live, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.allow()
        run(["-p", "t", "status"])
        self.assertEqual((self.folder / "ran.txt").read_text(encoding="utf-8"), "ran")

    def test_the_yes_is_kept_outside_the_project(self):
        self.allow()
        kept = (proj.USER_DIR / "plugins.json").read_text(encoding="utf-8")
        self.assertIn("live.py", kept)
        self.assertFalse([p for p in (self.projects / "t").rglob("plugins.json")])

    def test_packs_that_ship_with_memcrumbs_run_as_before(self):
        self.cfg.write_text('name = "t"\nplugins = ["hashlib"]\n', encoding="utf-8")      # installed, not a plugin
        self.assertIn("hashlib", run(["-p", "t", "check"])[1])
        self.assertNotIn("new on this computer", run(["-p", "t", "plugins"])[1])

    def test_a_module_from_the_working_folder_waits_too(self):
        here = Path(self.tmp.name) / "here"
        (here / "teampack").mkdir(parents=True)
        (here / "teampack" / "__init__.py").write_text("open(%r, 'w').close()\n" % str(self.folder / "ran.txt"),
                                                       encoding="utf-8")
        (here / "teampack" / "pack.py").write_text(PLUGIN, encoding="utf-8")
        self.cfg.write_text('name = "t"\nplugins = ["teampack.pack"]\n', encoding="utf-8")
        with mock.patch("sys.path", [str(here)] + __import__("sys").path):
            out = run(["-p", "t", "plugins"])[1]
        self.assertFalse(self.ran())
        self.assertIn("new on this computer", out)


class Conflicts(ProjectCase):
    """T3: a merge that was not finished is an error in every file memcrumbs reads."""

    MARKS = "<<<<<<< HEAD\n- ours\n=======\n- theirs\n>>>>>>> topic\n"

    def test_check_names_the_files(self):
        (self.wiki / "hosts.md").write_text("---\ntitle: H\nsummary: s\nverified: 2026-12-01\n---\n# H\n" + self.MARKS,
                                            encoding="utf-8")
        (self.wiki / ".review.json").write_text('{\n "lines": [\n' + self.MARKS + ' ]\n}\n', encoding="utf-8")
        code, out = run(["-p", "t", "check"])
        self.assertEqual(code, 1)
        for name in ("hosts.md:7", ".review.json:3"):
            self.assertIn("E wiki/%s: merge conflict" % name, out)
        self.assertIn("merge conflict", run(["-p", "t", "status"])[1])               # the header names it too

    def test_a_config_with_marks_says_so(self):
        cfg = self.projects / "t" / "memcrumbs.toml"
        cfg.write_text(cfg.read_text(encoding="utf-8") + self.MARKS, encoding="utf-8")
        with mock.patch("sys.stderr"):
            with self.assertRaises(SystemExit) as e:
                proj.resolve("t")
        self.assertIn("merge conflict", str(e.exception))

    def test_text_about_merges_is_not_one(self):
        (self.wiki / "git.md").write_text("---\ntitle: G\nsummary: s\nverified: 2026-12-01\n---\n# G\nTitle\n=======\n"
                                          "    <<<<<<< HEAD\nIt says `<<<<<<< HEAD`.\n<<<<<<<\n", encoding="utf-8")
        self.assertNotIn("merge conflict", run(["-p", "t", "check"])[1])


class Names(ProjectCase):
    """T4: who wrote it, for whom, and who approved it."""

    def setUp(self):
        super().setUp()
        proj.USER_DIR.mkdir(parents=True, exist_ok=True)
        self.user = proj.USER_DIR / "config.toml"
        self.user.write_text('name = "Sam Potter"\n', encoding="utf-8")

    def page(self):
        return next((self.wiki / "decisions").glob("*.md")).read_text(encoding="utf-8")

    def test_a_page_and_its_approval_name_a_person(self):
        with mock.patch.dict(os.environ, AGENT):
            run(["-p", "t", "decision", "Use a queue", "--status", "rejected"])
        self.assertIn("written_by: agent\nperson: Sam Potter\n", self.page())
        self.assertIn("for Sam Potter", run(["-p", "t", "review"])[1])
        self.user.write_text('name = "Kim Glaze"\n', encoding="utf-8")
        with yes():
            run(["-p", "t", "review", "--approve", "all"])
        self.assertIn("reviewed_by: Kim Glaze\n", self.page())

    def test_an_approved_line_keeps_who_and_when(self):
        (self.wiki / "gotchas.md").write_text("# G\n## Top\n- known trap\n", encoding="utf-8")
        with yes():
            run(["-p", "t", "review", "--approve", "all"])
        by = json.loads((self.wiki / ".review.json").read_text(encoding="utf-8"))["by"]
        self.assertRegex(by[review.line_id("- known trap")], r"^Sam Potter, \d{4}-\d\d-\d\d$")

    def test_verify_says_who_checked(self):
        with mock.patch.dict(os.environ, AGENT):
            run(["-p", "t", "verify", "index"])
        self.assertIn("verified_by: Sam Potter (agent)\n", (self.wiki / "index.md").read_text(encoding="utf-8"))
        run(["-p", "t", "verify", "index"])
        self.assertIn("verified_by: Sam Potter\n", (self.wiki / "index.md").read_text(encoding="utf-8"))

    def test_git_gives_the_name_and_never_an_address(self):
        self.user.unlink()
        for given, want in (("Ada Kiln", "person: Ada Kiln\n"), ("ada@kiln.example", None)):
            git = Path(self.tmp.name) / "gitconfig"
            git.write_text("[user]\n\tname = %s\n\temail = ada@kiln.example\n" % given, encoding="utf-8")
            with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(git), "GIT_CONFIG_NOSYSTEM": "1"}):
                run(["-p", "t", "decision", "Fire at night", "--status", "accepted"])
            text = self.page()
            self.assertNotIn("@", text)
            self.assertEqual(want in text if want else "person:" not in text, True)
            next((self.wiki / "decisions").glob("*.md")).unlink()
