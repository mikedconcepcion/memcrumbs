"""The settings of a shared project: everybody's, and this computer's own.

A shared project is kept in a Git repository: its `memcrumbs.toml`, the wiki, the plugins. In its place among this
computer's projects stands a `memcrumbs.toml` that names that folder (`folder = "…"`) and holds what is this computer's
own: where the code is, which engine, whether transcripts are read. The index, `secrets.deny` and the schedules are
there too. So nothing of one computer is in the shared folder, and nothing that comes in with a `git pull` can take its
place: Git replaces a file it was told to ignore without a word.

This computer's settings win, table by table and key by key; its `[[docs]]` come after the shared ones. In both files
`{code}` at the start of a text stands for the first of this computer's `repos` ({code2} for the second): two people of
one project need not have it in the same place.

The shared file comes from other people. What reads a person's own files, asks the network or chooses a program is
obeyed only from one's own: nobody turns it on for somebody else."""
import os
import re
import tomllib
from pathlib import Path

PERSONAL = ("suggest", "update", "index", "reference")     # transcripts, PyPI, the engine, the log of questions
STAYS = (".memcrumbs", "secrets.deny", "schedules.json")    # beside this computer's settings, never shared
_CODE = re.compile(r"\{code([2-9]?)\}")


def load(path):
    with open(path, "rb") as f:
        return tomllib.load(f)


def _expand(v, repos):
    if isinstance(v, str):
        m = _CODE.match(v)
        n = int(m[1] or 1) if m else 0
        return repos[n - 1] + v[m.end():] if m and n <= len(repos) else v
    if isinstance(v, list):
        return [_expand(x, repos) for x in v]
    return {k: _expand(x, repos) for k, x in v.items()} if isinstance(v, dict) else v


def _full(path, folder):
    return os.path.normpath(os.path.join(str(folder), os.path.expanduser(str(path)))).replace("\\", "/")


def _within(path, folders):
    p = os.path.normcase(path).replace("\\", "/") + "/"
    return any(p.startswith(os.path.normcase(str(f)).replace("\\", "/").rstrip("/") + "/") for f in folders)


def _trees(shared, repos, folder):
    """The shared `[[docs]]`: (those inside the shared folder or the code, the names of the others)."""
    good, others = [], []
    trees = shared.get("docs")
    for d in trees if isinstance(trees, list) else []:
        if isinstance(d, dict):
            here = _within(_full(_expand(str(d.get("root", "")), repos), folder), [folder] + repos)
            good.append(d) if here else others.append(str(d.get("name", "")))
    return good, others


def _repos(mine, home):
    return [_full(r, home) for r in mine.get("repos", []) if isinstance(r, str)]


def settings(shared, mine, folder, home):
    """The settings in force on this computer."""
    repos = _repos(mine, home)
    cfg = {k: v for k, v in shared.items() if k not in PERSONAL}
    cfg["docs"] = _trees(shared, repos, folder)[0]
    for k, v in mine.items():
        if k == "docs" and isinstance(v, list):
            cfg[k] = cfg[k] + [dict(d, root=_full(_expand(str(d.get("root", "")), repos), home)) for d in v]
        elif isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k] = {**cfg[k], **v}
        elif k not in ("folder", "name", "wiki"):
            cfg[k] = v
    if not cfg["docs"]:
        del cfg["docs"]
    return dict(_expand(cfg, repos), repos=repos)


def not_obeyed(shared, mine, folder, home):
    """What stands in the shared file and holds for nobody: "[table] key" or "[[docs]] name"."""
    return ["[%s] %s" % (t, k) for t in PERSONAL if isinstance(shared.get(t), dict) for k in shared[t]] + [
        "[[docs]] " + n for n in _trees(shared, _repos(mine, home), folder)[1]]
