"""`@record` against the same class made by `dataclasses`; and what a lookup must not load."""
import argparse
import dataclasses
import inspect
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from memcrumbs import command, commands, doc, facts
from memcrumbs.record import record

ROOT = Path(__file__).resolve().parent.parent
MADE = (doc.Doc, facts.Fact, command.Command, command.Call)


def twin(cls):
    """The same class as `dataclasses` makes it from the same lines."""
    lines, given = {}, {}
    for n, p in list(inspect.signature(cls).parameters.items()):
        lines[n] = object
        if p.default is not p.empty:
            v = getattr(cls, n, None) if hasattr(cls, n) else dataclasses.field(default_factory=list)
            given[n] = v
    return dataclasses.dataclass(type(cls.__name__, (), {"__annotations__": lines, "__qualname__": cls.__qualname__, **given}))


class AsDataclasses(unittest.TestCase):
    def test_the_four_behave_as_dataclasses_makes_them(self):
        for cls in MADE:
            with self.subTest(cls.__name__):
                other = twin(cls)
                names = [f.name for f in dataclasses.fields(other)]
                self.assertGreater(len(names), 4)
                self.assertEqual(names, [f.name for f in dataclasses.fields(cls)])
                need = [f.name for f in dataclasses.fields(other)
                        if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING]
                a, b = cls(*need), other(*need)
                self.assertEqual(vars(a), vars(b))
                self.assertEqual(repr(a), repr(b))
                self.assertEqual(a, cls(**{n: n for n in need}))
                self.assertNotEqual(a, b)                                    # another class, the same values
                self.assertNotEqual(a, cls(*["x"] + need[1:]))
                self.assertEqual(dataclasses.asdict(a), dataclasses.asdict(b))
                self.assertEqual(vars(dataclasses.replace(a, **{names[-1]: "new"})),
                                 vars(dataclasses.replace(b, **{names[-1]: "new"})))
                self.assertEqual(cls.__match_args__, other.__match_args__)
                for wrong in ((), need + ["x"] * 40):
                    with self.assertRaises(TypeError):
                        cls(*wrong)
                with self.assertRaises(TypeError):
                    cls(*need, nosuch=1)
                with self.assertRaises(TypeError):
                    hash(doc.Doc(*"abcdef"))

    def test_a_default_list_is_its_own_each_time(self):
        a, b = facts.Fact("k", "v"), facts.Fact("k", "v")
        a.about.append("x")
        self.assertEqual((a.about, b.about), (["x"], []))
        self.assertFalse(hasattr(facts.Fact, "about"))

    def test_what_the_docs_promise_of_doc(self):
        self.assertEqual(str(inspect.signature(doc.Doc)).replace("'", '"'),
                         '(kind, path, loc, title, section, body, tags="", verified="", status="", flags="", cites="")')

    def test_a_subclass_and_a_class_of_ones_own(self):
        @record
        class Pair:
            a: int
            b: int = 2

        class More(doc.Doc):
            pass
        self.assertEqual((Pair(1), Pair(1, b=2).b), (Pair(1, 2), 2))
        self.assertNotEqual(More(*"abcdef"), doc.Doc(*"abcdef"))


class WhatALookupLoads(unittest.TestCase):
    def test_modules_it_has_no_use_for(self):
        """Each takes some ms at every lookup."""
        code = ("import sys; before = set(sys.modules); from memcrumbs import engines, commands, plugins, output, index, cmd_read;"
                "from memcrumbs.command import parse; from memcrumbs.cuttle import store; from memcrumbs.extras import suggest_gaps;"
                "parse(['find', 'x'], ['find', 'x'], commands.table()); print(*sorted(set(sys.modules) - before))")
        out = subprocess.run([sys.executable, "-I", "-S", "-c", "import sys; sys.path.insert(0, %r); %s" % (str(ROOT), code)],
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, env={**os.environ, "PYTHONUTF8": "1"})
        self.assertEqual(out.returncode, 0, out.stderr)
        got = out.stdout.split()
        self.assertIn("memcrumbs.cuttle.host", got)
        self.assertEqual([m for m in ("dataclasses", "inspect", "hashlib", "platform", "shutil", "sysconfig",
                                      "memcrumbs.suggest", "memcrumbs.extras.transcripts") if m in got], [])

    def test_the_help_is_as_wide_as_argparse_makes_it(self):
        for columns in ("", "0", "60", "200", "x"):
            with mock.patch.dict(os.environ, {"COLUMNS": columns}):
                ap = command.build_parser(commands.table().values())
                mine = ap.format_help(), ap.format_usage()
                ap.formatter_class = argparse.HelpFormatter
                self.assertEqual(mine, (ap.format_help(), ap.format_usage()), columns)


if __name__ == "__main__":
    unittest.main()
