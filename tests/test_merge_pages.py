"""Two people's changes of one page, merged. The wanted pages are written by hand; the random cases check what must hold
for any merge: nothing that was added is lost or doubled, nothing that was taken out comes back."""
import os
import random
import shutil
import tempfile
import unittest
from pathlib import Path

from memcrumbs import conflicts, merge_pages as merge

CASES = int(os.environ.get("MEMCRUMBS_TEST_MERGES", "60"))
PAGE = "---\ntitle: Kilns\nverified: 2026-01-05\nverified_by: Ana\ntags: [kiln]\n---\n# Kilns\n\n- one\n- two\n"


def lines(*names):
    return "".join("- %s\n" % n for n in names)


@unittest.skipUnless(shutil.which("git"), "no git here")
class Merge(unittest.TestCase):
    def both(self, base, ours, theirs, want):
        self.assertEqual(merge.merge(ours, base, theirs), (want, 0))

    def stops(self, base, ours, theirs, *held):
        text, left = merge.merge(ours, base, theirs)
        self.assertEqual(left, 1, text)
        self.assertTrue(conflicts.first_mark(text), text)
        for line in held:
            self.assertIn(line, text.split("\n"))

    def test_lines_of_both_stay(self):
        self.both(lines("a", "b"), lines("a", "b", "c"), lines("a", "b", "d"), lines("a", "b", "c", "d"))
        self.both(lines("a", "b"), lines("a", "x", "b"), lines("a", "y", "b"), lines("a", "x", "y", "b"))
        self.both(lines("a"), lines("a", "c", "d"), lines("a", "d", "e"), lines("a", "c", "d", "e"))       # d once

    def test_beside_a_change(self):
        self.both(lines("a", "b"), lines("a", "B"), lines("a", "b", "c"), lines("a", "B", "c"))
        self.both(lines("a", "b"), lines("a"), lines("a", "b", "c"), lines("a", "c"))
        self.both(lines("a"), "", lines("a", "c"), lines("c"))
        self.both(lines("a", "b", "c"), lines("A", "b", "c"), lines("a", "B", "c"), lines("A", "B", "c"))

    def test_the_ends_of_lines_are_no_change(self):
        """One side's editor wrote Windows' line ends, or Linux's: the other side's lines are merged all the same."""
        base, ours, theirs, want = lines("a", "b"), lines("a", "b", "c"), lines("A", "b", "d"), lines("A", "b", "c", "d")
        for i in range(8):
            texts = [t.replace("\n", "\r\n") if i >> n & 1 else t for n, t in enumerate((base, ours, theirs))]
            self.both(*texts, want.replace("\n", "\r\n") if i & 2 else want)
        page = PAGE.replace("\n", "\r\n")
        ours, theirs = page.replace("01-05", "02-01") + "- three\r\n", PAGE.replace("01-05", "03-01") + "- four\n"
        text, left = merge.merge(ours, page, theirs)
        self.assertEqual((text, left), (page.replace("01-05", "03-01") + "- three\r\n- four\r\n", 0))

    def test_two_versions_of_one_line_stop(self):
        self.stops(lines("a", "b"), lines("a", "b1"), lines("a", "b2"), "- a", "- b1", "- b2")
        self.stops(lines("a", "b"), lines("a", "b1"), lines("a"), "- a", "- b1")
        self.stops(lines("80"), lines("new", "81"), lines("new", "82"), "- 81", "- 82")    # not "new" for 80, and two more

    def test_a_fact_has_one_value(self):
        head = "| key | value |\n|---|---|\n| port | 80 |\n"
        self.both(head, head + "| host | a |\n", head + "| zone | b |\n", head + "| host | a |\n| zone | b |\n")
        self.stops(head, head + "| host | a |\n", head + "| Host | b |\n", "| host | a |", "| Host | b |")

    def test_two_sections_or_tables_of_one_name_stop(self):
        self.stops("# P\n", "# P\n## Fix\nold way\n", "# P\n## Fix\nnew way\n", "old way", "new way")
        self.both("# P\n", "# P\n## Cause\nrain\n", "# P\n## Fix\nroof\n", "# P\n## Cause\nrain\n## Fix\nroof\n")
        self.stops("# P\n", "# P\n| a |\n|---|\n| 1 |\n", "# P\n| b |\n|---|\n| 2 |\n", "| 1 |", "| 2 |")
        self.stops("", "# P\nmine\n", "# P\nyours\n", "mine", "yours")                                 # a page of one name

    def test_the_later_check_counts_with_its_name(self):
        ours = PAGE.replace("2026-01-05", "2026-02-01").replace("Ana", "Ben")
        theirs = PAGE.replace("2026-01-05", "2026-02-03").replace("Ana", "Cy (agent)")
        for one, two in ((ours, theirs), (theirs, ours)):
            self.both(PAGE, one, two, theirs)
        self.both(PAGE, ours + "- three\n", theirs, theirs + "- three\n")
        self.both(PAGE, ours, PAGE + "- three\n", ours + "- three\n")

    def test_bytes_are_kept(self):
        self.both("a\r\nb\r\n", "a\r\nb\r\nc\r\n", "a\r\nb\r\nd\r\n", "a\r\nb\r\nc\r\nd\r\n")
        self.both("- a", "- a\n- c", "- a\n- d", "- a\n- c\n- d\n")
        bad = b"- \xff\n".decode("utf-8", "surrogateescape")
        self.both(bad, bad + "- c\n", bad + "- d\n", bad + "- c\n- d\n")
        marks = "- a\n<<<<<<< an example\n=======\n>>>>>>> of marks\n"
        self.both(marks, marks + "- c\n", marks + "- d\n", marks + "- c\n- d\n")

    def test_the_files_git_gives(self):
        with tempfile.TemporaryDirectory() as d:
            o, a, b = (Path(d) / n for n in "oab")
            o.write_text(lines("a"), encoding="utf-8")
            a.write_text(lines("a", "c"), encoding="utf-8")
            b.write_text(lines("a", "d"), encoding="utf-8")
            self.assertEqual(merge.files(o, a, b), 0)
            self.assertEqual(a.read_text(encoding="utf-8"), lines("a", "c", "d"))
            b.write_text(lines("a2"), encoding="utf-8")
            a.write_text(lines("a1"), encoding="utf-8")
            self.assertEqual(merge.files(o, a, b), merge.CONFLICT)


def edit(rnd, base, who):
    """(the page after one to three changes, the lines added, the lines of the base that are gone)."""
    out, new, gone = list(base), set(), set()
    for i in range(rnd.choice((1, 1, 2, 3))):
        at = rnd.choice((len(out), rnd.randrange(len(out) + 1)))
        ln = "- %s %d\n" % (who, i)
        if rnd.random() < .6 or not out:
            out.insert(at, ln)
            new.add(ln)
            continue
        at = min(at, len(out) - 1)
        if out[at] in new:
            continue
        gone.add(out[at])
        if rnd.random() < .5:
            out[at] = ln
            new.add(ln)
        else:
            del out[at]
    return out, new, gone


def wrong(seed):
    """Why the merge of one random case is wrong, or None; and what it was: Git's, settled, or left."""
    rnd = random.Random(seed)
    base = ["- line %d\n" % i for i in range(rnd.randrange(1, 9))]
    (a, added_a, gone_a), (b, added_b, gone_b) = edit(rnd, base, "ana"), edit(rnd, base, "ben")
    texts = ["".join(x) for x in (a, base, b)]
    with tempfile.TemporaryDirectory() as d:
        plain, n = merge._git(d, texts)
    text, left = merge.merge(*texts)
    if not n:
        return (None if (text, left) == (plain, 0) else "not Git's bytes"), "git"
    got, added = text.splitlines(True), added_a | added_b
    if left:
        return (None if all(ln in got for ln in added) else "a line is lost at a conflict"), "left"
    want = sorted(added) + [ln for ln in base if ln not in gone_a | gone_b]
    if sorted(got) != sorted(want):
        return "lines lost, doubled or back again", "settled"
    for side in (a, b):
        if [ln for ln in got if ln in side] != [ln for ln in side if ln in got]:
            return "a side's order is not kept", "settled"
    return None, "settled"


@unittest.skipUnless(shutil.which("git"), "no git here")
class Random(unittest.TestCase):
    def test_random_changes(self):
        kinds = {"git": 0, "settled": 0, "left": 0}
        for seed in range(CASES):
            why, kind = wrong(seed)
            self.assertIsNone(why, "seed %d" % seed)
            kinds[kind] += 1
        self.assertTrue(all(kinds.values()), kinds)                       # each kind was met


if __name__ == "__main__":
    unittest.main()
