"""What `check` says of a shared project (own.py): what in it is one computer's, and whether Git knows memcrumbs' merge."""
import re

from memcrumbs import markdown, merge_pages, own, repo_signals as signals
from memcrumbs.util import posix, read_text

STRINGS = re.compile(r'"""(?:[^\\]|\\.)*?"""|\'\'\'.*?\'\'\'|"(?:[^"\\\n]|\\.)*"|\'[^\'\n]*\'|#[^\n]*', re.S)
ABSOLUTE = re.compile(r"[A-Za-z]:[\\/]|[\\/]|~")


def findings(project):
    """[(level, where, message)]"""
    if not project.shared:
        return []
    out, text = [], read_text(project.cfg_path)
    for m in STRINGS.finditer(text):
        if m[0][0] != "#" and ABSOLUTE.match(m[0].strip("\"'")):
            out.append(("W", "memcrumbs.toml:%d" % (text.count("\n", 0, m.start()) + 1),
                        "a path of one computer in the shared settings: {code}/… names the code wherever it is"))
    for what in own.not_obeyed(own.load(project.cfg_path), own.load(project.own_path), project.dir, project.home):
        out.append(("W", "memcrumbs.toml", "%s is each computer's own and is not obeyed in the shared settings: whoever "
                                           "wants it writes it into %s" % (what, posix(project.own_path))))
    for p in project.wiki_pages():
        src = markdown.frontmatter(read_text(p))[0].get("sources") or []
        if any(ABSOLUTE.match(str(s)) for s in (src if isinstance(src, list) else [src])):
            out.append(("W", project.rel(p), "`sources` names a path of one computer: write it from the code's folder"))
    top = signals.git_root(project.dir)
    if top and not merge_pages.installed(top):
        out.append(("W", "memcrumbs.toml", "Git does not know memcrumbs' merge in this clone, so lines that two people "
                                           "added are conflicts: memcrumbs join %s" % posix(project.dir)))
    return out
