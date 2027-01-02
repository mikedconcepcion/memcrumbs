"""The shape of the program: a module uses only its own layer and the ones under it, nothing goes round in a circle, the
core never names an extra, and it works when the extras' folder is gone."""
import ast
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "memcrumbs"
LAYERS = (
    ("ground: text, files, secrets, what a command and a hit look like",
     "util guard jsonedit verdicts markdown redact query synonyms writeset usage output doc suggest dupes lint_records "
     "conflicts merge_pages command record extend outline outline.registry outline.braces outline.md outline.mql outline.ps outline.py packs"),
    ("the project: its settings, its people, the agent's settings", "project own identity repo_signals claude_settings"),
    ("the index", "git_times freshness facts cites rank engine store cuttle cuttle.program cuttle.files cuttle.host cuttle.rows "
     "cuttle.store engines indexer index sources"),
    ("the install", "installed update_install wire update"),
    ("the wiki: look up, record, review, check", "review plugin_trust plugins answer cmd_read bench bench_watch lint_shared lint plan curate "
     "cmd_write header packs.*"),
    ("setting up and looking after", "cmd_setup doctor setup_repo share"),
    ("the command line", "commands cli __main__"),
)
EXTRAS_ONLY = ("gotcha", "schedule", "reference", "reflect", "skills", "suggest", "dashboard")


def modules():
    out = {}
    for f in PACKAGE.rglob("*.py"):
        name = ".".join(f.relative_to(PACKAGE).with_suffix("").parts)
        out[name.removesuffix(".__init__") if name != "__init__" else ""] = f
    return out


def imports(path, known):
    """The memcrumbs modules a file imports, at its top or inside a function."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "memcrumbs":
            base = node.module.partition(".")[2]
            for a in node.names:
                full = (base + "." if base else "") + a.name
                found.add(full if full in known else base)
        elif isinstance(node, ast.Import):
            found |= {a.name.partition(".")[2] for a in node.names if a.name.split(".")[0] == "memcrumbs"}
    return found


class Shape(unittest.TestCase):
    def setUp(self):
        self.files = modules()
        self.uses = {name: imports(f, self.files) - {name, ""} for name, f in self.files.items()}
        self.core = {n for n in self.files if n and n.split(".")[0] != "extras"}
        self.packs = {n for n in self.core if n.startswith("packs.")}

    def test_every_module_has_one_layer_and_uses_no_higher_one(self):
        at = {}
        for level, (_, names) in enumerate(LAYERS):
            for n in [n for m in names.split() for n in ([m] if m != "packs.*" else self.packs)]:
                self.assertNotIn(n, at, "listed twice")
                at[n] = level
        self.assertEqual(sorted(at), sorted(self.core))
        up = ["%s uses %s" % (n, u) for n in sorted(self.core) for u in sorted(self.uses[n]) if at.get(u, 99) > at[n]]
        self.assertEqual(up, [])

    def test_no_circle(self):
        done, path = set(), []

        def walk(n):
            if n in path:
                self.fail("circle: " + " > ".join(path[path.index(n):] + [n]))
            if n in done:
                return
            path.append(n)
            for u in sorted(self.uses[n]):
                walk(u)
            path.pop()
            done.add(n)
        for n in sorted(self.uses):
            walk(n)
        self.assertGreater(len(done), 60)

    def test_the_core_names_no_extra(self):
        self.assertEqual([n for n in sorted(self.core) if any(u.split(".")[0] == "extras" for u in self.uses[n])], [])

    def test_every_attach_point_is_described_and_there(self):
        import importlib
        from memcrumbs import extend, extras
        for point, specs in extras.POINTS.items():
            self.assertIn("\n    %s(" % point, extend.__doc__)
            for spec in specs:
                module, fn = spec.split(":")
                self.assertTrue(callable(getattr(importlib.import_module("memcrumbs.extras." + module), fn)), spec)


class WithoutExtras(unittest.TestCase):
    """The program copied without `memcrumbs/extras`, on the sample project."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = cls.root = Path(cls.tmp.name)
        shutil.copytree(PACKAGE, root / "app" / "memcrumbs", ignore=shutil.ignore_patterns("extras", "__pycache__"))
        shutil.copytree(ROOT / "bench" / "kiln", root / "projects" / "kiln", ignore=shutil.ignore_patterns(".memcrumbs"))
        (root / "home").mkdir()
        cls.env = dict(os.environ, PYTHONPATH=str(root / "app"), MEMCRUMBS_PROJECTS=str(root / "projects"),
                       HOME=str(root / "home"), USERPROFILE=str(root / "home"), MEMCRUMBS_ALLOW_PLUGINS="1",
                       GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", PYTHONIOENCODING="utf-8")
        cls.env.pop("CLAUDECODE", None)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def say(self, *argv, code=0):
        # -S: an editable install would hand the missing extras over from the folder it was made of
        r = subprocess.run([sys.executable, "-S", "-m", "memcrumbs", "-p", "kiln"] + list(argv), cwd=self.root,
                           env=self.env, capture_output=True, text=True, encoding="utf-8")
        self.assertNotIn("Traceback", r.stderr, argv)
        self.assertEqual(r.returncode, code, (argv, r.stdout[-400:], r.stderr[-400:]))
        return r.stdout + r.stderr

    def test_the_core_works(self):
        self.assertIn("kiln-overfire", self.say("find", "kiln overfired typo"))
        self.assertIn("Top gotchas", self.say("status"))
        self.say("page", "gotchas")
        self.say("log", "a line")
        self.assertIn("wrote", self.say("decision", "Keep it small", "--status", "accepted", "--why", "it works"))
        self.assertIn("rules.md", self.say("rule", "Ask before a firing"))
        self.assertIn("Ask before a firing", self.say("review"))
        self.say("plan")
        self.say("index", "--full")
        self.say("stats", "--usage")
        self.say("check", code=1)                          # the sample holds planted secrets
        self.assertIn("ok   index", self.say("doctor"))

    def test_the_extras_commands_are_not_offered(self):
        said = self.say("--help")
        for name in EXTRAS_ONLY:
            self.assertNotIn("\n    %s " % name, said)
            self.assertIn("invalid choice", self.say(name, code=2))


if __name__ == "__main__":
    unittest.main()
