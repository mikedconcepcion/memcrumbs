"""When files last changed, asked of git: a file's last commit, or its mtime when it has local edits or lies outside git (a
fresh clone resets every mtime).

`git log` over a long history takes seconds, so the answers are kept beside the index (`git.json`) with the commit they
were true at; the next call reads only the commits made since. Where the history was rewritten, or a merge came in, git is
asked again from the start."""
import json
import subprocess

from memcrumbs import writeset

CHUNK = 150                                  # names in one call: Windows caps a command line at ~32k characters


def root_of(path):
    for d in [path.parent] + list(path.parent.parents):
        if (d / ".git").exists():
            return d
    return None


def run(root, *args):
    try:
        r = subprocess.run(["git", "-C", str(root), "-c", "core.quotePath=false"] + list(args), capture_output=True,
                           text=True, timeout=20, encoding="utf-8", errors="replace")
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def _ask(root, names, *args):
    """One question about many names, in as many calls as the command line needs; None if git cannot answer."""
    parts = [run(root, *args, "--", *names[i:i + CHUNK]) for i in range(0, len(names), CHUNK)]
    return None if None in parts else "\n".join(parts)


def _commits(root, names, since, span="HEAD"):
    """{name: time of its last commit in `span` since that day}. The repository's first import is not a change."""
    log = _ask(root, names, "log", span, "--since=%sT00:00:00" % since, "--format=@%ct %P", "--name-only", "--no-renames")
    if log is None:
        return None
    times, t = {}, None
    for ln in log.splitlines():
        if ln.startswith("@"):
            when, *parents = ln[1:].split()
            t = int(when) if parents else None
        elif ln.strip() and t is not None:
            times[ln.strip()] = max(t, times.get(ln.strip(), 0))
    return times


def _follows(root, old, new):
    """Is `new` some plain commits on top of `old`, without a merge?"""
    at = new
    for ln in (run(root, "rev-list", "--parents", "%s..%s" % (old, new), "--") or "").splitlines():
        commit, *parents = ln.split()
        if commit != at or len(parents) != 1:
            return False
        at = parents[0]
    return at == old


def _last_commits(root, names, since, known, whole):
    """{name: time of its last commit, 0 for none since `since`}; `known` is what was kept, brought up to date here."""
    head = run(root, "rev-parse", "HEAD", "--is-shallow-repository")
    if not head:
        return None
    head, shallow = head.split()
    kept = known.get(str(root)) or {}
    times = kept.get("times") or {}
    if kept.get("shallow") != shallow or kept.get("since", "9") > since:
        times = {}
    elif times and kept["head"] != head:
        new = _commits(root, sorted(times), kept["since"], "%s..HEAD" % kept["head"]) \
            if _follows(root, kept["head"], head) else None
        times = {} if new is None else dict(times, **new)
    if not times:
        kept = {"since": since}
    missing = [n for n in names if n not in times]
    if missing:
        new = _commits(root, missing, kept["since"])
        if new is None:
            return None
        times = dict(times, **{n: new.get(n, 0) for n in missing})
    if whole:                                                          # these are all the files anyone asks about
        times = {n: times[n] for n in names}
    known[str(root)] = {"head": head, "shallow": shallow, "since": kept["since"], "times": times}
    return times


def _kept(project):
    try:
        found = json.loads((project.data / "git.json").read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def times(project, paths, since, whole=False):
    """{path: when it last changed} for many files; 0 when no commit since the day `since` (YYYY-MM-DD) touched it."""
    by_root, out, known = {}, {}, _kept(project)
    before = json.dumps(known)
    for p in set(paths):
        by_root.setdefault(root_of(p), {})[p] = None
    for root, files in by_root.items():
        commits = edited = None
        if root is not None:
            files = {p: p.relative_to(root).as_posix() for p in files}
            names = sorted(files.values())
            try:
                commits = _last_commits(root, names, since, known, whole)
            except (KeyError, TypeError, AttributeError):              # a damaged file: ask as if there were none
                known.pop(str(root), None)
                commits = _last_commits(root, names, since, known, whole)
            edited = _ask(root, names, "status", "--porcelain", "-uall")
        edits = {ln[3:].split(" -> ")[-1].strip().strip('"') for ln in (edited or "").splitlines() if len(ln) > 3}
        for p, name in files.items():
            if commits is not None and edited is not None and name not in edits:
                out[p] = commits[name]
            else:
                try:
                    out[p] = p.stat().st_mtime
                except OSError:
                    out[p] = 0
    if json.dumps(known) != before and project.data.is_dir():
        try:
            writeset.write_bytes(project, project.data / "git.json", json.dumps(known).encode("utf-8"))
        except OSError:
            pass                                                       # another process holds it: asked again next time
    return out
