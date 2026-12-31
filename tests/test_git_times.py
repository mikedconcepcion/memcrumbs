"""When a page's sources changed, asked of git with the answers kept between calls: after every step of a random history
the kept answers must be the ones worked out here, and the ones git gives when it is asked from the start."""
import os
import random
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from memcrumbs import git_times

SINCE = "2026-03-10"
DAY = 86400
START = 1772800000                                       # 2026-03-06, so the first commits lie before SINCE
AFTER = 1773100800 + 14 * 3600                           # SINCE is over in every time zone from here on
FILES = ["a.py", "b.py", "docs/c d.md", "docs/é.md", "e.toml", "late.py"]


class History:
    """A repository, and beside it what each file's last commit time must be."""

    def __init__(self, root, seed):
        self.root, self.rng, self.now = root, random.Random(seed), START
        self.last, self.before, self.edited, self.n = {}, [], set(), 0
        self.git("init", "-q", "-b", "main")
        for f in FILES[:-1]:
            self.write(f)
        self.git("add", ".")
        self.commit([])                                    # the first import is no change

    def git(self, *args):
        when = "%d +0000" % self.now
        env = dict(os.environ, GIT_COMMITTER_DATE=when, GIT_AUTHOR_DATE=when, GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_CONFIG_SYSTEM=os.devnull)
        me = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(["git", "-C", str(self.root)] + me + list(args), check=True, capture_output=True, env=env)

    def write(self, name):
        self.n += 1
        path = self.root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("text %d\n" % self.n, encoding="utf-8")

    def commit(self, names, *how):
        self.now += DAY
        self.git("commit", "-q", "-m", "c", *how)
        self.last = dict(self.last, **{f: self.now for f in names})

    def some(self, k=1):
        return self.rng.sample(sorted(set(FILES) - self.edited), k)

    # ---- the steps
    def change(self):
        self.before.append(self.last)
        names = self.some(2)
        for f in names:
            self.write(f)
        self.git("add", "--", *names)
        self.commit(names)

    def edit(self):
        name = self.some()[0]
        self.write(name)
        self.edited.add(name)

    def undo_edits(self):
        self.git("stash", "-q", "-u") if self.edited else None
        self.edited = set()

    def rewrite(self):
        """The last commit again, with another date and one more file."""
        self.undo_edits()
        self.change()
        self.now += DAY
        name = self.some()[0]
        self.write(name)
        self.git("add", "--", name)
        touched = [f for f, t in self.last.items() if t == self.now - DAY] + [name]
        self.commit(touched, "--amend")

    def go_back(self):
        """The last commit is dropped: what was kept about it is no longer true."""
        self.undo_edits()
        if not self.before:
            self.change()
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.last = self.before.pop()

    def merge(self):
        self.undo_edits()
        one, two = self.some(2)
        self.git("checkout", "-q", "-b", "side%d" % self.n)
        side = "side%d" % self.n
        self.write(one)
        self.git("add", "--", one)
        self.commit([one])
        self.git("checkout", "-q", "main")
        self.write(two)
        self.git("add", "--", two)
        self.commit([two])
        self.now += DAY
        self.git("merge", "-q", "--no-ff", "-m", "m", side)
        self.before = []

    def want(self, name):
        path = self.root / name
        if name in self.edited:
            return path.stat().st_mtime
        t = self.last.get(name, 0)
        return t if t > AFTER else 0


def memory(folder):
    folder.mkdir(parents=True)
    return SimpleNamespace(wiki=folder.parent / "wiki", data=folder, dir=folder.parent)


class Kept(unittest.TestCase):
    def walk(self, seed):
        """(differences of the kept answers, and of two faulty ways to keep them) over one random history."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            (tmp / "repo").mkdir()
            try:
                h = History(tmp / "repo", seed)
            except (OSError, subprocess.CalledProcessError):
                self.skipTest("no git")
            h.now = AFTER
            kept, stale, blind = (memory(tmp / n / "data") for n in ("kept", "stale", "blind"))
            steps = [h.change, h.edit, h.undo_edits, h.rewrite, h.go_back, h.merge]
            steps += h.rng.choices(steps, k=5) + [h.change, h.go_back]
            h.rng.shuffle(steps)
            wrong, calls, real = {"kept": 0, "stale": 0, "blind": 0}, [], git_times.run
            for i, step in enumerate([lambda: None] + steps):
                step()
                names = FILES if i % 3 else h.rng.sample(FILES, 3)
                paths = [h.root / f for f in names]
                want = {p: h.want(f) for p, f in zip(paths, names)}

                def ask(project, **k):
                    got = git_times.times(project, paths, SINCE, **k)
                    return {p: 0 if p.name == "late.py" and not p.exists() else t for p, t in got.items()}

                fresh = ask(SimpleNamespace(data=tmp / "none", wiki=tmp, dir=tmp))
                self.assertEqual(fresh, want, "git asked from the start, step %d of seed %d" % (i, seed))
                with mock.patch.object(git_times, "run", lambda *a: calls.append(a[1:]) or real(*a)):
                    wrong["kept"] += ask(kept, whole=len(names) == len(FILES)) != want
                with mock.patch.object(git_times, "_follows", lambda *a: True):
                    wrong["blind"] += ask(blind) != want                         # a rewritten history goes unseen
                    with mock.patch.object(git_times, "_commits", lambda r, n, s, span="HEAD", ask=git_times._commits:
                                           ask(r, n, s, span) if span == "HEAD" else {}):
                        wrong["stale"] += ask(stale) != want                     # a new commit goes unread
            logs = [c for c in calls if c[0] == "log"]
            self.assertTrue(any(c[1] != "HEAD" for c in logs), "the short question was never asked")
            return wrong

    def test_a_random_history(self):
        for seed in (1, 2):
            wrong = self.walk(seed)
            self.assertEqual(wrong["kept"], 0, "seed %d" % seed)
            self.assertGreater(wrong["stale"], 0, "the control must be caught")
            self.assertGreater(wrong["blind"], 0, "the control must be caught")

    def test_nothing_new_asks_git_two_short_questions(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            (tmp / "repo").mkdir()
            try:
                h = History(tmp / "repo", 3)
            except (OSError, subprocess.CalledProcessError):
                self.skipTest("no git")
            project, paths = memory(tmp / "p" / "data"), [h.root / f for f in FILES]
            first = git_times.times(project, paths, SINCE)
            calls, real = [], git_times.run
            with mock.patch.object(git_times, "run", lambda *a: calls.append(a[1]) or real(*a)):
                self.assertEqual(git_times.times(project, paths, SINCE), first)
                self.assertEqual(calls, ["rev-parse", "status"])
                (project.data / "git.json").write_text('{"%s": 5, "x": []}' % h.root.as_posix(), encoding="utf-8")
                self.assertEqual(git_times.times(project, paths, SINCE), first)      # a damaged file is no answer
                (project.data / "git.json").write_text("not json", encoding="utf-8")
                self.assertEqual(git_times.times(project, paths, SINCE), first)


if __name__ == "__main__":
    unittest.main()
