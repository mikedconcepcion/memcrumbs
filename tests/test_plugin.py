"""memcrumbs as a Claude Code plugin: the folder `scripts/plugin.py` builds, run as Claude Code runs it, in invented
projects, and without the package's own command."""
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from memcrumbs import __version__, installed, update
from test_cli import ProjectCase, run
from test_wire import snapshot

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import demo  # noqa: E402
import plugin  # noqa: E402

WINDOWS = sys.platform == "win32"
ODD = ["find", "a & echo ran > ran.txt | b %PATH% ^x $HOME `c` 'd' e;f", "two\nlines", "", "ü · §"]
ECHO = "import json, sys\nprint(json.dumps(sys.argv[2:]))\n"


def _sh():
    """A POSIX shell: on Windows the one that Git brings (WSL's bash sees other paths)."""
    if not WINDOWS:
        return shutil.which("sh")
    git = shutil.which("git")
    return next((str(p) for up in (Path(git).resolve().parents if git else ()) for p in [up / "usr" / "bin" / "sh.exe"]
                 if p.is_file()), None)


class Plugin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.top = Path(cls.tmp.name).resolve()
        cls.home = cls.top / "a b" / "plugin"                         # a folder with a space, as a user's name has
        plugin.build(cls.home)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(dir=self.top))
        self.repo = self.dir / "shop"
        (self.repo / "src").mkdir(parents=True)
        (self.repo / "README.md").write_bytes(b"# Shop\n\nA small shop.\n\n## Cards\n\nA failed card is never retried.\n")
        (self.repo / "CLAUDE.md").write_bytes(b"# Notes\r\nby hand\r\n")
        (self.repo / "src" / "pay.py").write_bytes(b'def charge():\n    """Charge once."""\n')
        keep = {k: v for k, v in os.environ.items() if not k.startswith("MEMCRUMBS_") and k not in ("CLAUDECODE", "PYTHONPATH")}
        self.env = dict(keep, MEMCRUMBS_PROJECTS=str(self.dir / "projects"), HOME=str(self.dir), USERPROFILE=str(self.dir),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True, capture_output=True, env=self.env)

    def say(self, *args, cwd=None, code=0, called="bin/memcrumbs", **env):
        r = subprocess.run([sys.executable, str(self.home / "start.py"), str(self.home / called), *args],
                           capture_output=True, text=True, encoding="utf-8", cwd=str(cwd or self.repo), timeout=120,
                           env=dict(self.env, **env), stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def repo_files(self):
        return {k: v for k, v in snapshot(self.repo).items() if not k.startswith(".git/")}

    def test_what_is_in_it(self):
        bad, n, _size = plugin.problems(self.home)
        self.assertEqual(bad, [])
        self.assertGreater(n, 100)
        self.assertEqual(json.loads((self.home / ".claude-plugin" / "plugin.json").read_text("utf-8"))["version"], __version__)
        for name, tpl in plugin.SKILLS.items():
            self.assertEqual((self.home / "skills" / name / "SKILL.md").read_bytes(),
                             (ROOT / "memcrumbs" / "templates" / tpl).read_bytes().replace(b"\r\n", b"\n"))
        self.assertNotIn(b"\r", (self.home / "bin" / "memcrumbs").read_bytes())
        listed = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text("utf-8"))["plugins"]
        self.assertEqual([p["name"] for p in listed], ["memcrumbs"])

    def test_a_wrong_file_fails_the_build(self):
        copy = self.dir / "copy"
        shutil.copytree(self.home, copy)
        (copy / "tool.exe").write_bytes(b"MZ\0\0")
        (copy / "long.txt").write_bytes(b"x" * plugin.MOST_BYTES)
        (copy / "memcrumbs" / "cli.py").write_text("raise RuntimeError('no')\n", "utf-8")
        said = " ".join(plugin.problems(copy)[0])
        for part in ("tool.exe is neither", "long.txt: ", "does not start"):
            self.assertIn(part, said)
        for folder in (self.repo / "src", self.repo):                  # neither a folder with something in it is emptied,
            with self.assertRaises(SystemExit):                        # nor another repository
                plugin.build(folder)
        self.assertTrue((self.repo / "README.md").is_file())

    def test_a_checkout_is_staged_with_a_command_that_runs(self):
        out = self.dir / "branch"
        shutil.copytree(self.home, out)
        subprocess.run(["git", "-C", str(out), "init", "-q"], check=True, capture_output=True, env=self.env)
        (out / "gone.txt").write_text("from an older version\n", "utf-8")
        plugin.build(out)
        plugin.stage(out)
        said = subprocess.run(["git", "-C", str(out), "ls-files", "-s"], check=True, capture_output=True, text=True).stdout
        modes = {line.split("\t")[1]: line[:6] for line in said.splitlines()}
        self.assertEqual(modes["bin/memcrumbs"], "100755")
        self.assertEqual(modes["start.py"], "100644")
        self.assertNotIn("gone.txt", modes)

    def test_the_header_and_where_it_stays_silent(self):
        outside = self.dir / "elsewhere"
        outside.mkdir()
        self.assertEqual(self.say("status", "--hook", cwd=outside), "")
        said = self.say("status", "--hook")
        self.assertEqual(said.count("\n"), 1, said)
        self.assertIn("not set up in this repository", said)
        self.assertLess(len(said), 240)
        self.say("init", "--yes")
        for folder in (self.repo, self.repo / "src"):
            self.assertIn("memcrumbs · Shop", self.say("status", "--hook", cwd=folder))

    def test_one_header_where_the_package_has_wired_the_project(self):
        env = dict(self.env, PYTHONPATH=str(ROOT))
        subprocess.run([sys.executable, "-m", "memcrumbs", "init", "--yes"], cwd=str(self.repo), env=env, check=True,
                       capture_output=True, stdin=subprocess.DEVNULL)
        self.assertIn('memcrumbs -p shop status --hook', (self.repo / ".claude" / "settings.json").read_text("utf-8"))
        for folder in (self.repo, self.repo / "src"):
            self.assertEqual(self.say("status", "--hook", cwd=folder), "")
        self.assertIn("memcrumbs · Shop", self.say("-p", "shop", "status", "--hook"))       # the package's own form

    def test_setup_leaves_out_what_the_plugin_brings_and_is_undone(self):
        before = self.repo_files()
        self.assertIn("run memcrumbs init --yes", self.say("init"))
        self.assertEqual(self.repo_files(), before)
        self.assertIn("/memcrumbs:memcrumbs-review", self.say("init", "--yes"))
        now = self.repo_files()
        self.assertEqual(set(now) - set(before), {".claude/settings.json"})
        own = (self.dir / "projects" / "shop" / "memcrumbs.toml").read_text("utf-8")
        self.assertNotIn("transcripts = true", own)                    # a choice of its own, which the README names
        settings = json.loads(now[".claude/settings.json"])
        self.assertEqual(set(settings), {"permissions"})
        self.assertIn("Bash(memcrumbs review --approve:*)", settings["permissions"]["ask"])
        self.assertIn("nothing to do", self.say("init", "--yes"))
        self.assertIn("unwired", self.say("init", "--remove"))
        self.assertEqual(self.repo_files(), before)

    def test_doctor_times_the_plugins_header(self):
        self.say("init", "--yes")
        checks = json.loads(self.say("doctor", "--json"))["checks"]
        self.assertEqual([c for c in checks if c["status"] == "fail"], [])
        hook = [c for c in checks if c["check"] == "hook"]
        self.assertEqual(len(hook), 1, checks)
        self.assertIn("the plugin's session header", json.dumps(hook, ensure_ascii=False))

    def test_an_update_is_finished_in_the_plugin(self):
        self.say("init", "--yes")
        state = next((self.dir / "projects").rglob("wire.json"))
        state.write_text(json.dumps({**json.loads(state.read_text("utf-8")), "version": "0.1.0"}), "utf-8")
        self.assertIn("run memcrumbs update to finish", self.say("status", "--hook"))
        said = self.say("update")
        self.assertIn("Claude Code updates it", said)
        self.assertIn("shop: index ok", said)
        self.assertNotIn("FAILED", said)
        self.assertNotIn("to finish", self.say("status", "--hook"))

    def test_the_owners_decisions_need_the_command_claude_code_asks_about(self):
        self.say("init", "--yes")
        here = dict(CLAUDECODE="1")
        self.assertIn("run it as the memcrumbs command", self.say("review", "--approve", "all", called="again", code=1, **here))
        self.assertNotIn("run it as", self.say("review", "--approve", "all", **here))

    def _echo(self):
        """A copy of the plugin whose start only says what it was given."""
        copy = self.dir / "c d"
        shutil.copytree(self.home / "bin", copy / "bin")
        (copy / "start.py").write_text(ECHO, "utf-8")
        return copy

    @unittest.skipUnless(_sh(), "no POSIX shell")
    def test_the_shell_command_passes_every_text_unchanged(self):
        ask = self.dir / "ask.sh"
        ask.write_bytes(" ".join(map(shlex.quote, [(self._echo() / "bin" / "memcrumbs").as_posix(), *ODD])).encode() + b"\n")
        r = subprocess.run([_sh(), str(ask)], capture_output=True, cwd=str(self.repo),
                           env=dict(self.env, PYTHONIOENCODING="utf-8"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), ODD)
        self.assertFalse((self.repo / "ran.txt").exists())

    @unittest.skipUnless(WINDOWS and shutil.which("pwsh"), "no PowerShell 7 on Windows")
    def test_the_powershell_command_passes_every_text_unchanged(self):
        ask = self.dir / "ask.ps1"
        ask.write_text("& '%s' %s\nexit $LASTEXITCODE\n" % (self._echo() / "bin" / "memcrumbs.ps1", " ".join(
            "'%s'" % a.replace("'", "''") for a in ODD)), "utf-8-sig", newline="\n")
        r = subprocess.run(["pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ask)], capture_output=True,
                           cwd=str(self.repo), env=dict(self.env, PYTHONIOENCODING="utf-8"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), ODD)
        self.assertFalse((self.repo / "ran.txt").exists())

    @unittest.skipUnless(_sh(), "no POSIX shell")
    def test_without_a_python_it_says_what_is_missing(self):
        few = self.dir / "few"
        few.mkdir()
        tools = [str(few)]
        if WINDOWS:
            tools.append(str(Path(_sh()).parent))
        else:
            for t in ("sh", "dirname"):
                (few / t).symlink_to(shutil.which(t))
        env = dict(self.env, PATH=os.pathsep.join(tools), OS="Windows_NT" if WINDOWS else "")
        cmd = [_sh(), str(self.home / "bin" / "memcrumbs")]
        for old in (False, True):                                     # no Python at all, then only one that is too old
            if old:
                (few / "python").write_bytes(b"#!/bin/sh\nexit 97\n")
                (few / "python").chmod(0o755)
            for args, code in ((["find", "x"], 3), (["status", "--hook"], 0)):
                r = subprocess.run(cmd + args, capture_output=True, text=True, env=env, cwd=str(self.repo))
                self.assertEqual(r.returncode, code, r.stdout + r.stderr)
                self.assertIn("needs Python 3.11 or newer", r.stdout)


class Texts(unittest.TestCase):
    def test_the_install_line_is_the_same_everywhere_and_names_what_the_marketplace_lists(self):
        listed = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text("utf-8"))["plugins"][0]
        line = "/plugin install %s --marketplace %s" % (listed["name"], listed["source"]["repo"])
        for name in ("README.md", "plugin/README.md", "docs/adopting.md", "CHANGELOG.md"):
            self.assertIn(line, (ROOT / name).read_text("utf-8"), name)

    def test_the_picture_is_what_its_script_draws(self):
        self.assertEqual((ROOT / "docs" / "demo.svg").read_text("utf-8"), demo.draw())


class InThePlugin(ProjectCase):
    def test_nothing_asks_pypi(self):
        (self.projects / "t" / "memcrumbs.toml").write_text('name = "t"\nrepos = ["../../repo"]\n[update]\nnotify = true\n',
                                                            "utf-8")
        asked = []
        with mock.patch.object(update, "latest_release", lambda *a: asked.append(a) or "99.0.0"):
            for plug in (True, False):                                # the package does ask: the test can see it
                with mock.patch.object(installed, "as_plugin", return_value=plug):
                    for argv in (["update", "--check"], ["status"], ["check"], ["index"]):
                        run(argv)
                    header = run(["status"])[1]
                    self.assertEqual(bool(asked), not plug)
                    self.assertEqual("99.0.0 is available" in header, not plug)

    def test_a_schedule_is_refused(self):
        skill = self.repo / ".claude" / "skills" / "report"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: report\ndescription: x\n---\nx\n", "utf-8")
        (skill / "run.py").write_text("print(1)\n", "utf-8")
        argv = ["schedule", "add", "report", "--every", "daily", "--print"]
        with mock.patch.object(installed, "as_plugin", return_value=True):
            self.assertEqual(run(argv)[0], 1)
        self.assertEqual(run(argv)[0], 0)


if __name__ == "__main__":
    unittest.main()
