"""Merge what two people did to one wiki page. Git calls it in a shared wiki (`.gitattributes` names it, `memcrumbs share`
and `memcrumbs join` set it up in a clone): on its own Git stops wherever both added a line at the same place, which in
a list is every day.

Git's own merge comes first and stands where it finds no conflict. In a place where it does:
- lines that one side added stay; of lines that both added all stay, this side's first, a list's same line once;
- what one side changed or took out, and the other left alone, is changed or taken out;
- a line that both changed in two ways, or one changed and the other took out, stays a conflict with Git's marks. So do
  two things of one name that both added: a table's row with the same first cell, a section with the same heading, a
  page.
A page that both checked keeps the later date, with the name that belongs to it."""
import difflib
import re
import subprocess
import tempfile
from pathlib import Path

from memcrumbs import markdown

DATED = (("verified", "verified_by"), ("reviewed", "reviewed_by"))
SIZE = 41                        # signs in a mark while this works: a page may hold Git's seven
CONFLICT = 3                     # the exit status for "marks are left"; any other but 0 means this could not merge
# what Git runs. Where memcrumbs is missing or fails, Git's own merge does it, with its usual conflicts
DRIVER = "memcrumbs merge %O %A %B || { test $? -eq 3 && exit 3; git merge-file %A %O %B; }"
_LISTED = re.compile(r"\s*(?:[-*+] |\d+[.)] |\|)")
_RULE = re.compile(r"\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-*:?\s*$")          # the line under a table's head


def _dates(ours, base, theirs):
    """Both texts with the later of two dates that both sides set."""
    a, b, c = (markdown.frontmatter(t)[0] for t in (ours, base, theirs))
    for keys in DATED:
        was, one, two = ([str(m.get(k) or "") for k in keys] for m in (b, a, c))
        if one != two and was not in (one, two):
            last = {k: v or None for k, v in zip(keys, max(one, two))}
            ours, theirs = markdown.set_frontmatter(ours, last), markdown.set_frontmatter(theirs, last)
    return ours, theirs


def _changes(base, side):
    """{(from, to) in base: the side's lines there}; from == to where it only added."""
    ops = difflib.SequenceMatcher(None, base, side, autojunk=False).get_opcodes()
    return {(i, j): side[k:n] for tag, i, j, k, n in ops if tag != "equal"}


def _name(line):
    """What a line is the entry of: a table row's first cell, a section's heading; else None."""
    line = line.strip()
    if line.startswith("|"):
        return "|" + line.strip("|").split("|")[0].strip().lower()
    return line.lower() if re.match(r"#{1,6} ", line) else None


def _added(ours, theirs):
    """What both added at one place, or None when they are two versions of one thing."""
    if not ours or not theirs:
        return ours or theirs
    have = {ln.strip() for ln in ours if _LISTED.match(ln)}
    new = [ln for ln in theirs if ln.strip() not in have]
    names = {_name(ln) for ln in ours} - {None}
    if any(_name(ln) in names for ln in new) or any(map(_RULE.match, ours)) and any(map(_RULE.match, theirs)):
        return None
    return ours + new


def settle(ours, base, theirs):
    """The lines for one place where Git found a conflict, or None when it is one."""
    a, b = _changes(base, ours), _changes(base, theirs)
    for i, j in a:
        for k, n in b:
            if (i, j) == (k, n) and (i == j or a[i, j] == b[k, n]):
                continue                                         # both added there, or did the same
            if max(i, k) < min(j, n) or i == j and k < i < n or k == n and i < k < j:
                return None
    out, at = [], 0
    while True:
        new = _added(a.get((at, at), []), b.get((at, at), []))
        if new is None:
            return None
        out += new
        if at == len(base):
            return out
        span = next((s for s in (*a, *b) if s[0] == at < s[1]), None)
        out += (a[span] if span in a else b[span]) if span else [base[at]]
        at = span[1] if span else at + 1


def _config(top, *args):
    return subprocess.run(["git", "-C", str(top), "config", "--local", *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=30)


def installed(top):
    return _config(top, "merge.memcrumbs.driver").stdout.strip() == DRIVER


def install(top):
    """Git calls memcrumbs' merge in this clone. True when it was not set before."""
    if installed(top):
        return False
    _config(top, "merge.memcrumbs.name", "memcrumbs: both people's lines")
    r = _config(top, "merge.memcrumbs.driver", DRIVER)
    if r.returncode:
        raise SystemExit("memcrumbs: Git's settings of %s cannot be written: %s" % (top, r.stderr.strip()[:200]))
    return True


def uninstall(top):
    if installed(top):
        _config(top, "--remove-section", "merge.memcrumbs")


def _git(folder, texts, *options):
    """Git's merge of (ours, base, theirs): (its text, the number of conflicts)."""
    names = "ours", "base", "theirs"
    for n, t in zip(names, texts):
        (Path(folder) / n).write_bytes(t.encode("utf-8", "surrogateescape"))
    r = subprocess.run(["git", "merge-file", "-p", *options, *names], cwd=folder, capture_output=True)
    if r.returncode > 127:
        raise OSError("git merge-file: %s" % r.stderr.decode("utf-8", "replace").strip()[:200])
    return r.stdout.decode("utf-8", "surrogateescape"), r.returncode


def merge(ours, base, theirs):
    """(the merged text, how many conflicts are left in it). An editor that wrote every line's end anew (Windows' or not)
    changed no line: the text comes in the ends that `ours` has."""
    windows = ours.count("\r\n") * 2 > ours.count("\n")
    with tempfile.TemporaryDirectory(prefix="memcrumbs") as d:
        text, n = _git(d, (ours, base, theirs))
        if not n or not base.strip():                            # both made the page: two pages of one name
            return text, n
        ours, theirs = _dates(*(t.replace("\r\n", "\n") for t in (ours, base, theirs)))
        whole = [t + "\n" if t and not t.endswith("\n") else t for t in (ours, base.replace("\r\n", "\n"), theirs)]
        text, n = _git(d, whole, "--diff3", "--marker-size=%d" % SIZE)
    out, part, left = [], None, 0
    for ln in re.findall(r"[^\n]*\n", text):
        sign = ln[0] if ln[:SIZE] == ln[0] * SIZE else ""
        if sign == "<" and part is None:
            part = [[]]
        elif part and sign and sign == "<|="[len(part):len(part) + 1]:
            part.append([])
        elif sign == ">" and part and len(part) == 3:
            done = settle(*part)
            if done is None:
                left += 1
                done = ["<<<<<<< ours\n", *part[0], "=======\n", *part[2], ">>>>>>> theirs\n"]
            out, part = out + done, None
        else:
            (out if part is None else part[-1]).append(ln)
    text = "".join(out)
    return text.replace("\n", "\r\n") if windows else text, left


def files(base, ours, theirs):
    """Git's call: the merge goes into the file `ours`. The exit status Git reads."""
    a, b, c = (Path(p).read_bytes().decode("utf-8", "surrogateescape") for p in (ours, base, theirs))
    text, left = merge(a, b, c)
    Path(ours).write_bytes(text.encode("utf-8", "surrogateescape"))
    return CONFLICT if left else 0
