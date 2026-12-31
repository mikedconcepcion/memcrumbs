"""Marks of a merge that was not finished. In a page they read like two facts at once, in a settings or state file
they make the file unreadable; `check` names each file, and the header shows it."""
import re

from memcrumbs.util import read_text, split_lines

# Git writes seven signs, a space and a branch at the start of a line; an indented or quoted example is text
MARK = re.compile(r"(<{7}|>{7}|\|{7}) \S")
SUFFIXES = (".md", ".json", ".toml", ".jsonl", ".txt")


def first_mark(text):
    """The line number of the first conflict mark, or None."""
    return next((i for i, ln in enumerate(split_lines(text), 1) if MARK.match(ln)), None)


def findings(project):
    """[(level, where, message)] for every file of the wiki and the project's settings."""
    out = []
    here = [p for p in sorted(project.wiki.rglob("*")) if p.suffix in SUFFIXES and p.is_file()]
    for p in here + [project.cfg_path]:
        try:
            n = first_mark(read_text(p))
        except OSError:
            continue
        if n:
            name = "memcrumbs.toml" if p == project.cfg_path else project.rel(p)
            out.append(("E", "%s:%d" % (name, n), "merge conflict: keep one side, or both, and take the marks out"))
    return out
