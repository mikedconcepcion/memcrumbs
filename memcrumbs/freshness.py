"""How old and how trustworthy a crumb is: `verified` age, staleness (by date, and by `sources:` changed after
the page was verified), status (superseded, rejected …) and injection flags.

Search hits carry the cheap labels (age, status, flags). Source changes are checked by `check` and `page`:
inside a git work tree a source's change time is its last commit (a fresh clone resets every mtime), or its
mtime when it has local edits; outside git, its mtime."""
import datetime as dt
import os
import re
from pathlib import Path

from memcrumbs import git_times, markdown
from memcrumbs.util import read_text

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}$")
LOUD = {"superseded", "rejected", "parked", "draft"}


def parse_date(date, today=None):
    """A real YYYY-MM-DD date that is not in the future (a day of clock skew allowed), else None. A page dated
    2099 would otherwise look fresh forever."""
    if not date or not _DATE.match(str(date)):
        return None
    try:
        d = dt.date.fromisoformat(str(date))
    except ValueError:
        return None                                        # 2026-02-30
    return d if (d - (today or dt.date.today())).days <= 1 else None


def days_since(date, today=None):
    d = parse_date(date, today)
    return max(0, ((today or dt.date.today()) - d).days) if d else None


def page_meta(path):
    try:
        return markdown.frontmatter(read_text(path))[0]
    except OSError:
        return {}


def source_paths(project, sources):
    """Existing files named in `sources:` (relative to the project folder, the wiki or a repo); ids and URLs skip."""
    out = []
    for s in sources if isinstance(sources, list) else [sources] if sources else []:
        s = str(s).strip()
        if not s or "://" in s or not re.search(r"[./\\]", s):
            continue
        roots = [project.dir, project.wiki] + project.repos + [r.parent for r in project.repos]
        for root in roots:
            p = Path(s) if Path(s).is_absolute() else root / s
            if p.is_file():
                out.append(p.resolve())
                break
    return out


def changed_sources(project, meta, today=None, times=None):
    """`sources:` files changed after the day the page was verified (the facts may have moved). `times`: what
    `git_times.times` said, when it was asked for many pages at once."""
    d = parse_date(meta.get("verified"), today)
    paths = source_paths(project, meta.get("sources")) if d else []
    if paths and times is None:
        times = git_times.times(project, paths, d.isoformat())
    cutoff = dt.datetime.combine(d + dt.timedelta(days=1), dt.time()).timestamp() if d else 0
    return [p for p in paths if times.get(p, 0) > cutoff]


def source_times(project, metas, whole=False):
    """When the sources of all these pages last changed, asked in one go."""
    metas = [m for m in metas if parse_date(m.get("verified"))]
    paths = [s for m in metas for s in source_paths(project, m.get("sources"))]
    return git_times.times(project, paths, min(str(m["verified"]) for m in metas), whole) if paths else {}


def page_freshness(project):
    """[(page key, last source change, changed file names)] for every current wiki page whose `sources:` changed
    after its `verified` day. Computed once per index refresh, so hits can show it at no cost."""
    from memcrumbs.util import posix
    pages = []
    for p in project.wiki_pages():
        meta = page_meta(p)
        v, status = str(meta.get("verified") or ""), str(meta.get("status") or "").lower()
        if parse_date(v) is None or status in ("superseded", "rejected") or "journal" in p.relative_to(project.wiki).parts:
            continue
        pages.append((p, meta))
    times, out = source_times(project, [m for _, m in pages], whole=True), []
    for p, meta in pages:
        moved = sorted(((times[s], s.name) for s in changed_sources(project, meta, times=times)), reverse=True)
        if moved:
            out.append((posix(p), moved[0][0], ", ".join(n for _, n in moved[:3])))
    return out


def label(project, hit, today=None, cache=None, sources=False):
    """Compact trust label, e.g. 'v12d', 'v400d STALE', 'v3d SUPERSEDED→backup-system'. `sources=True` also checks
    `sources:` (one page; search hits skip it to stay fast)."""
    stale_days = int(project.check_cfg.get("stale_days", 45))
    parts = []
    age = days_since(hit.get("verified"), today)
    if age is not None:
        parts.append("v%dd" % age)
        if age > stale_days:
            parts.append("STALE")
    else:
        try:
            parts.append("m%dd" % ((dt.datetime.now().timestamp() - os.stat(hit["path"]).st_mtime) // 86400))
        except OSError:
            pass
    status = (hit.get("status") or "").lower()
    meta = None
    if status == "superseded" or (sources and age is not None):
        cache = {} if cache is None else cache
        meta = cache.get(hit["path"])
        if meta is None:
            meta = cache[hit["path"]] = page_meta(hit["path"])
    if sources and age is not None and "STALE" not in parts:
        moved = changed_sources(project, meta, today)
        if moved:
            parts.append("STALE(sources changed: %s)" % ", ".join(p.name for p in moved[:2]))
    elif not sources and hit.get("src_changed") and status not in ("superseded", "rejected"):
        parts.append("SRC-CHANGED %dd" % max(0, (dt.datetime.now().timestamp() - float(hit["src_changed"])) // 86400))
    tokens = (hit.get("flags") or "").split()
    if "destructive" in tokens:
        parts.append("DESTRUCTIVE")
    if "unreviewed" in tokens:                         # agent-written, no human has reviewed it
        parts.append("UNREVIEWED")
    if status in LOUD:
        by = (meta or {}).get("superseded_by") if status == "superseded" else None
        parts.append(status.upper() + ("→" + str(by) if by else ""))
    if [f for f in (hit.get("flags") or "").split() if f not in ("destructive", "unreviewed")]:
        parts.append("⚠INSTRUCTION-LIKE TEXT")
    return " ".join(parts)
