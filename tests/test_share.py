"""One wiki that two people keep in Git: `memcrumbs share`, `memcrumbs join`, what each of them owns, and the way back."""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from memcrumbs import cli, lint_shared, merge_pages, own, project as proj
from memcrumbs.util import posix
from test_cli import ProjectCase, run
from test_review import human

HERE = Path(__file__).resolve().parents[1]


def files(*roots):
    """{path: bytes} of everything under the folders, but Git's own objects and logs."""
    return {posix(p): p.read_bytes() for r in roots for p in sorted(Path(r).rglob("*")) if p.is_file()
            and (".git" not in p.parts or p.name == "config")}


@unittest.skipUnless(shutil.which("git"), "no git here")
class Shared(ProjectCase):
    """Ana has project `t` and its code; `team` is her clone of the repository that is to hold the wiki."""

    def setUp(self):
        super().setUp()
        self.root = Path(self.tmp.name).resolve()
        tools = self.root / "tools"
        tools.mkdir()
        (tools / "memcrumbs").write_text('#!/bin/sh\nexec "%s" -m memcrumbs "$@"\n' % posix(sys.executable),
                                         encoding="utf-8", newline="\n")
        (tools / "memcrumbs").chmod(0o755)
        os.environ.update({"GIT_%s_%s" % (a, b): "t" if b == "NAME" else "t@example.com" for a in ("AUTHOR", "COMMITTER")
                           for b in ("NAME", "EMAIL")})
        os.environ.update(PATH=str(tools) + os.pathsep + os.environ["PATH"], PYTHONPATH=str(HERE))
        self.config = self.projects / "t" / "memcrumbs.toml"
        for page in ("rules.md", "gotchas.md"):
            text = (HERE / "memcrumbs/templates" / page).read_text(encoding="utf-8").replace("{today}", "2026-01-05")
            (self.wiki / page).write_text(text, encoding="utf-8", newline="\n")
        self.known("Ana", proj.USER_DIR)
        self.git(self.root, "init", "-q", "--bare", "hub.git")
        self.git(self.root, "clone", "-q", "hub.git", "team")
        self.team = self.root / "team"
        (self.team / "README.md").write_text("# Team\n", encoding="utf-8")
        self.commit("Ana", self.team, "start")
        self.git(self.team, "push", "-q", "origin", "HEAD")

    def known(self, name, folder):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "config.toml").write_text('name = "%s"\n' % name, encoding="utf-8")

    def git(self, folder, *args, ok=True):
        r = subprocess.run(["git", "-C", str(folder), "-c", "core.autocrlf=false", *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if ok and r.returncode:
            self.fail("git %s: %s%s" % (" ".join(args), r.stdout, r.stderr))
        return r.stdout

    def commit(self, who, folder, what):
        self.git(folder, "add", "-A")
        self.git(folder, "commit", "-qm", "%s: %s" % (who, what))

    @contextlib.contextmanager
    def ben(self):
        """The commands inside are run on Ben's computer."""
        home = self.root / "ben"
        self.known("Ben", home / ".memcrumbs")
        with mock.patch.dict(os.environ, MEMCRUMBS_PROJECTS=str(home / "projects")), \
                mock.patch.object(proj, "USER_DIR", home / ".memcrumbs"):
            yield home

    def ok(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                code = cli.main(list(argv))
            except SystemExit as e:
                code = e.code
        self.assertIn(code, (0, None), "%s: %s" % (argv, out.getvalue()))
        return out.getvalue()

    def refused(self, *argv):
        with self.assertRaises(SystemExit) as e:
            with contextlib.redirect_stdout(io.StringIO()):
                cli.main(list(argv))
        return str(e.exception.code)

    def shared(self):
        """Ana shares, Ben clones and joins with his code elsewhere; returns the two folders."""
        self.ok("-p", "t", "share", "--to", str(self.team / "kiln"), "--yes")
        self.commit("Ana", self.team, "the wiki")
        self.git(self.team, "push", "-q", "origin", "HEAD")
        with self.ben() as home:
            self.git(home, "clone", "-q", str(self.root / "hub.git"), "team")
            shutil.copytree(self.repo, home / "src")
            self.ok("join", str(home / "team/kiln"), "--code", str(home / "src"), "--yes", "--no-wire")
        return self.team / "kiln", home / "team/kiln"

    def test_two_people_and_one_wiki(self):
        ana, ben = self.shared()
        self.assertEqual(proj.resolve("t").dir, ana)
        head = "# Facts\n## Current\n| key | value | about | source | verified |\n|---|---|---|---|---|\n"
        (ana / "wiki/facts.md").write_text(head + "| cone | 6 | glaze | Ana | 2026-01-05 |\n", encoding="utf-8",
                                           newline="\n")
        self.commit("Ana", self.team, "facts")
        self.git(self.team, "push", "-q", "origin", "HEAD")
        with self.ben() as home:
            self.git(home / "team", "pull", "-q")

        def work(who, folder):
            for i in range(3):
                self.ok("-p", "t", "log", "%s fired kiln %d" % (who, i), "--tag", "fire")
            self.ok("-p", "t", "gotcha", "--add", "The %s shelf bends" % who)
            self.ok("-p", "t", "rule", "Ask %s before firing" % who)
            self.ok("-p", "t", "decision", "Glaze of %s" % who, "--status", "accepted", "--why", "tested")
            with open(folder / "wiki/facts.md", "a", encoding="utf-8", newline="\n") as f:
                f.write("| of %s | 1 | test | %s | 2026-01-06 |\n" % (who.lower(), who))
        work("Ana", ana)
        self.commit("Ana", self.team, "Ana's day")
        self.git(self.team, "push", "-q", "origin", "HEAD")
        with self.ben() as home:
            work("Ben", ben)
            self.commit("Ben", home / "team", "Ben's day")
            self.git(home / "team", "pull", "-q", "--no-rebase", "--no-edit")
            self.assertEqual(self.git(home / "team", "status", "--porcelain"), "")
            text = "\n".join(p.read_text(encoding="utf-8") for p in (ben / "wiki").rglob("*.md"))
            for who in ("Ana", "Ben"):
                for line in ["%s fired kiln %d · %s #fire" % (who, i, who) for i in range(3)] + [
                        "The %s shelf bends" % who, "Ask %s before firing" % who, "| of %s | 1 " % who.lower()]:
                    self.assertEqual(text.count(line), 1, line)
            self.assertIn("Ana", self.ok("-p", "t", "find", "shelf bends"))
            self.assertNotIn("merge conflict", run(["-p", "t", "check", "--all"])[1])

    def test_the_journal_is_read_in_order_of_time(self):
        ana, _ = self.shared()
        f = ana / "wiki/journal/2026-01.md"
        f.parent.mkdir(exist_ok=True)
        lines = ["- 2026-01-%02d 10:00 day %d · Ana" % (d, d) for d in (1, 4, 5, 2, 3)]           # as two branches leave it
        f.write_text("\n".join(lines) + "\n", encoding="utf-8")
        from memcrumbs.cmd_write import journal_tail
        self.assertEqual([ln[11] for ln in journal_tail(proj.resolve("t"), 3)[0]], ["3", "4", "5"])

    def test_a_month_that_both_began(self):
        """Each wrote the first line of one month's journal on another day: one page, one head, both lines."""
        ana, ben = self.shared()
        import datetime as dt
        from memcrumbs import cmd_write
        def log(day, text):
            with mock.patch.object(cmd_write.dt, "datetime", wraps=dt.datetime) as clock:
                clock.now.return_value = dt.datetime(2026, 2, day, 9, 30)
                self.ok("-p", "t", "log", text)
        log(3, "Ana lit it")
        with self.ben():
            log(5, "Ben lit it")
        self.commit("Ana", self.team, "log")
        self.commit("Ben", ben.parent, "log")
        self.git(self.team, "push", "-q", "origin", "HEAD")
        with self.ben():
            self.git(ben.parent, "pull", "-q", "--no-rebase", "--no-edit")
            page = (ben / "wiki/journal/2026-02.md").read_text(encoding="utf-8")
            self.assertEqual([page.count(x) for x in ("title:", "verified:", "Ana lit it", "Ben lit it")], [1] * 4, page)
            self.assertNotIn("2026-02", self.ok("-p", "t", "check", "--all"))

    def test_two_versions_of_a_line_stop_the_merge(self):
        ana, ben = self.shared()
        for folder, who, text in ((ana, "Ana", "- the red map line\n"), (ben, "Ben", "- the blue map line\n")):
            p = folder / "wiki/index.md"
            p.write_text(p.read_text(encoding="utf-8").replace("- the map line\n", text), encoding="utf-8", newline="\n")
            self.commit(who, folder.parent, "map")
        self.git(self.team, "push", "-q", "origin", "HEAD")
        with self.ben():
            self.git(ben.parent, "pull", "-q", "--no-rebase", ok=False)
            self.assertIn("UU kiln/wiki/index.md", self.git(ben.parent, "status", "--porcelain"))
            text = (ben / "wiki/index.md").read_text(encoding="utf-8")
            self.assertIn("- the red map line\n", text)
            self.assertIn("- the blue map line\n", text)
            self.assertRegex(run(["-p", "t", "check", "--all"])[1], r"index\.md:\d+.*merge conflict")

    def test_without_memcrumbs_git_merges_as_ever(self):
        ana, ben = self.shared()
        merge_pages.uninstall(ben.parent)
        for folder, who in ((ana, "Ana"), (ben, "Ben")):
            with open(folder / "wiki/index.md", "a", encoding="utf-8", newline="\n") as f:
                f.write("- a line of %s\n" % who)
            self.commit(who, folder.parent, "map")
        self.git(self.team, "push", "-q", "origin", "HEAD")
        with self.ben():
            self.assertIn("memcrumbs join", run(["-p", "t", "check", "--all"])[1])
        self.git(ben.parent, "pull", "-q", "--no-rebase", ok=False)
        text = (ben / "wiki/index.md").read_text(encoding="utf-8")
        for part in ("<<<<<<< ", "- a line of Ana\n", "- a line of Ben\n"):
            self.assertIn(part, text)

    def test_what_one_approves_counts_for_the_other(self):
        self.approve_lines()
        ana, ben = self.shared()
        self.ok("-p", "t", "rule", "Never open a hot kiln")
        self.assertNotIn("hot kiln", self.ok("-p", "t", "status"))
        with human():
            self.ok("-p", "t", "review", "--approve", "all")
        self.commit("Ana", self.team, "a rule")
        self.git(self.team, "push", "-q", "origin", "HEAD")
        with self.ben():
            self.git(ben.parent, "pull", "-q")
            self.assertIn("hot kiln", self.ok("-p", "t", "status"))
            p = ben / "wiki/rules.md"
            p.write_text(p.read_text(encoding="utf-8").replace("a hot kiln", "a warm kiln"), encoding="utf-8", newline="\n")
            out = self.ok("-p", "t", "status")
            self.assertIn("1 new rule/gotcha line", out)
            self.assertNotIn("warm kiln", out)

    def test_a_plugin_waits_for_each_computers_yes(self):
        (self.projects / "t/plugins").mkdir()
        (self.projects / "t/plugins/extra.py").write_text("def register(api):\n    raise RuntimeError('it ran')\n",
                                                          encoding="utf-8")
        with open(self.config, "a", encoding="utf-8") as f:
            f.write('plugins = ["plugins/extra.py"]\n')
        self.allow_plugins()
        self.shared()
        with self.ben():
            self.assertIn("plugins that do not run until the owner allows them", self.ok("-p", "t", "status"))

    def test_nobody_turns_on_what_reads_another_persons_files(self):
        ana, ben = self.shared()
        p = ben / "memcrumbs.toml"
        p.write_text(p.read_text(encoding="utf-8") + '\n[suggest]\ntranscripts = true\n[update]\nnotify = true\n'
                     '[index]\nengine = "cuttle"\n[reference]\nlog = true\n'
                     '[[docs]]\nname = "x"\nroot = "C:/Users/ben/notes"\n',
                     encoding="utf-8")
        with self.ben():
            project = proj.resolve("t")
            for table in own.PERSONAL:
                self.assertNotIn(table, project.cfg)
            out = run(["-p", "t", "check", "--all"])[1]
            for what in ("[suggest] transcripts", "[update] notify", "[index] engine", "[reference] log",
                         "a path of one computer"):
                self.assertIn(what, out)
            with open(project.own_path, "a", encoding="utf-8") as f:
                f.write("[update]\nnotify = true\n")
            self.assertEqual(proj.resolve("t").cfg["update"], {"notify": True})             # one's own yes counts

    def test_the_shared_folder_reaches_nothing_else(self):
        """What somebody else puts into the repository under the names of one's own files is not read."""
        ana, ben = self.shared()
        with self.ben() as home:
            project = proj.resolve("t")
            for place in (project.data, project.index_path, project.own_path):
                self.assertIn(home / "projects", place.resolve().parents)
            (ben / "secrets.deny").write_text("kiln\n", encoding="utf-8")
            (ben / ".memcrumbs").mkdir()
            (ben / ".memcrumbs/shared.json").write_text('{"by": "join", "folder": "%s"}' % posix(home), encoding="utf-8")
            (ben / "schedules.json").write_text('{"evil": {"every": "day", "at": "08:00"}}', encoding="utf-8")
            self.ok("-p", "t", "log", "fired the kiln")
            self.assertIn("fired the kiln", self.ok("-p", "t", "find", "fired kiln"))
            self.assertNotIn("evil", self.ok("-p", "t", "schedule"))
            theirs = (ben / "memcrumbs.toml").read_text(encoding="utf-8")
            (home / "private").mkdir()
            (home / "private/diary.md").write_text("# Diary\nzanzibar\n", encoding="utf-8")
            more = '[[docs]]\nname = "%s"\nroot = "%s"\ninclude = ["*.md"]\n'
            more = "".join(more % x for x in (("a", "../../private"), ("b", posix(home / "private")),
                                              ("c", "{code}/../private")))
            (ben / "memcrumbs.toml").write_text(theirs + more, encoding="utf-8")
            self.ok("-p", "t", "index", "--full")
            self.assertNotIn("diary", self.ok("-p", "t", "find", "zanzibar"))
            out = run(["-p", "t", "check", "--all"])[1]
            for name in "abc":
                self.assertIn("[[docs]] %s is each computer's own" % name, out)
            (ben / "memcrumbs.toml").write_text('repos = ["%s"]\n' % posix(home / "private")
                                                + theirs.replace("repos = []\n", ""), encoding="utf-8")
            self.assertEqual(proj.resolve("t").repos, [home / "src"])
            (ben / "memcrumbs.toml").write_text(theirs.replace('name = "t"\n', 'name = "t"\nwiki = "../../private"\n'),
                                                encoding="utf-8")
            self.assertIn("is inside its folder", self.refused("-p", "t", "status"))

    def test_undone_everything_is_as_before(self):
        self.git(self.repo, "init", "-q")
        (self.repo / "CLAUDE.md").write_bytes(b"# Repo\r\nhand notes\r\n")
        (self.projects / "t/secrets.deny").write_bytes(b"sha256:00\n")
        (self.team / ".gitignore").write_bytes(b"*.tmp")
        with mock.patch.object(Path, "cwd", return_value=self.repo):
            self.ok("init", "--yes")
        before = files(self.projects / "t", self.repo, self.team)
        said = self.ok("-p", "t", "share", "--to", str(self.team / "wikis/kiln"), "--yes")
        self.assertIn("run: memcrumbs join wikis/kiln", said)
        moved = files(self.projects / "t", self.repo, self.team)
        self.assertEqual({p.name for p in (self.projects / "t").iterdir()},
                         {"memcrumbs.toml", ".memcrumbs", "secrets.deny"})
        self.assertNotIn(b"/projects/t/wiki", moved[posix(self.repo / "CLAUDE.md")])
        self.assertIn("merge.memcrumbs", self.git(self.team, "config", "--local", "--list"))
        self.ok("-p", "t", "share", "--undo", "--yes")
        after = files(self.projects / "t", self.repo, self.team)

        def kept(all_files):                                       # the index is made again; it is no one's text
            return {p: b for p, b in all_files.items() if "/.memcrumbs/" not in p or p.endswith("wire.json")}
        self.assertEqual(kept(after), kept(before))
        self.assertFalse((self.team / "wikis").exists())

    def test_leaving_what_was_joined(self):
        _, ben = self.shared()
        with self.ben() as home:
            self.git(home / "src", "init", "-q")
            was = files(home / "src")
            self.ok("join", str(ben), "--undo", "--yes")
            shared = files(home / "team")
            self.ok("join", str(ben), "--code", str(home / "src"), "--yes")
            self.assertTrue((home / "src/CLAUDE.md").exists())
            self.assertEqual(proj.resolve("t").repos, [home / "src"])
            self.ok("join", str(ben), "--undo", "--yes")
            self.assertEqual((files(home / "src"), files(home / "team")), (was, shared))
            self.assertEqual(proj.all_projects(), [])

    def test_the_wiki_beside_its_code(self):
        """The wiki goes into the code's own repository: the shared file says where from itself, and join asks nothing."""
        self.git(self.repo, "init", "-q")
        self.ok("-p", "t", "share", "--to", str(self.repo / "docs/wiki"), "--yes")
        text = (self.repo / "docs/wiki/memcrumbs.toml").read_text(encoding="utf-8")
        self.assertIn('repos = ["../.."]', text)
        self.assertEqual(proj.resolve("t").repos, [self.repo.resolve()])
        self.commit("Ana", self.repo, "all")
        with self.ben() as home:
            self.git(home, "clone", "-q", str(self.repo), "code")
            self.ok("join", str(home / "code/docs/wiki"), "--yes", "--no-wire")
            self.assertEqual(proj.resolve("t").repos, [home / "code"])
            self.assertEqual(self.git(home / "code", "status", "--porcelain"), "")
            self.assertIn("app.py", self.ok("-p", "t", "sym", "main"))

    def test_the_settings_in_two_files(self):
        """Everything that is one computer's goes to its own file; what both say together is what one said."""
        out = self.root / "notes"
        out.mkdir()
        text = ('name = "t"  # C:/not/a/setting\r\nrepos = [\r\n  "../../repo",\r\n]\r\n[suggest]\r\ntranscripts = true\r\n'
                '[code]\r\nexclude = ["**/x/**"]\r\n[[docs]]\r\nname = "in"\r\nroot = "%s/docs"\r\n'
                '[[docs]]\r\nname = "out"\r\n'
                'root = \'%s\'\r\n[check]\r\nmax_lines = 9\r\n' % (posix(self.repo.resolve()), out))
        self.config.write_bytes(text.encode("utf-8"))
        was = proj.resolve("t").cfg
        self.ok("-p", "t", "share", "--to", str(self.team / "kiln"), "--yes")
        shared, mine = (p.read_bytes().decode("utf-8") for p in (self.team / "kiln/memcrumbs.toml", self.config))
        self.assertEqual((shared.count("\n"), mine.count("\n")), (shared.count("\r\n"), mine.count("\r\n")))
        for part in ('root = "{code}/docs"', "exclude", "max_lines = 9", "# C:/not/a/setting"):
            self.assertIn(part, shared)
        for part in ("transcripts = true", '"out"', 'repos = ["%s"]' % posix(self.repo.resolve())):
            self.assertIn(part, mine)
            self.assertNotIn(part, shared)
        now = proj.resolve("t")
        self.assertEqual([d["name"] for d in now.cfg["docs"]], ["in", "out"])
        self.assertEqual(now.cfg["docs"][0]["root"], posix(self.repo.resolve()) + "/docs")
        self.assertEqual({k: v for k, v in now.cfg.items() if k not in ("docs", "repos", "shared")},
                         {k: v for k, v in was.items() if k not in ("docs", "repos")})
        self.assertFalse([f for f in lint_shared.findings(now) if "path of one computer" in f[2]])

    def test_what_is_refused_changes_nothing(self):
        def all_files():
            return {p: b for p, b in files(self.projects, self.team).items() if "/.memcrumbs/" not in p}
        before = all_files()
        for argv, why in ((["share", "--to", str(self.root / "plain"), "--yes"], "is in no Git repository"),
                          (["share", "--yes"], "name a folder that Git is to hold"),
                          (["share", "--to", str(self.projects / "u"), "--yes"], "is among this computer's projects"),
                          (["share", "--to", str(self.team), "--yes"], "is not empty"),
                          (["share", "--undo", "--yes"], "was not shared from this computer"),
                          (["join", str(self.projects / "t"), "--yes"], "is among this computer's projects already"),
                          (["join", str(self.team), "--yes"], "no memcrumbs.toml")):
            self.assertIn(why, self.refused("-p", "t", *argv), argv)
        code, out = run(["-p", "t", "share", "--to", str(self.team / "kiln")])                      # no terminal, no yes
        self.assertEqual((code, all_files()), (1, before))
        self.assertIn("Ask the owner", out)
        ana, ben = self.shared()
        self.assertIn("the computer it is shared from", self.refused("join", str(ana), "--yes"))
        with open(ana / "memcrumbs.toml", "a", encoding="utf-8") as f:
            f.write("\n[status]\njournal = 5\n")
        self.assertIn("were changed since", self.refused("-p", "t", "share", "--undo", "--yes"))
        with self.ben() as home:
            shutil.copytree(ben, home / "team/second")
            self.assertIn("you have a project named t already", self.refused("join", str(home / "team/second"), "--yes"))


if __name__ == "__main__":
    unittest.main()
