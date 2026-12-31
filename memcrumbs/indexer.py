"""Incremental refresh: re-index only files whose stamp (mtime + size) changed.

Parsing happens outside any lock; the writes go in short batches, each its own transaction, so readers are
never blocked and a second refresher waits at most `wait` seconds before giving up. A refresh that cannot
get the lock leaves the last index in place and reports {"skipped": ...}, which callers label as stale."""
import time
from pathlib import Path

from memcrumbs import freshness
from memcrumbs.doc import Doc
from memcrumbs.engine import Locked
from memcrumbs.util import posix

BATCH = 400


CLOSED = "closed"                                # the stamp of a file that could not be opened: it is tried again


def _load(key, st, loader, known):
    """(stamp, docs, symbols). None: it cannot be opened now, and what the index holds of it stays."""
    try:
        out = loader()
        return st, list(out[0]), list(out[1])
    except Exception as e:                       # one bad file must not stop the index; its text is not kept
        if isinstance(e, OSError):
            if known is not None:
                return None
            st = CLOSED
        return st, [Doc("log", key, 1, Path(key).name, "index error", type(e).__name__)], []


def _fresh(project):
    """Which pages' sources changed since they were verified (one git call per repo); None if it cannot tell."""
    try:
        return freshness.page_freshness(project)
    except Exception:
        return None


def _unloaded(api, store, force, stats, pending, claimed):
    """Files indexed by a source that nothing provides now. While a listed plugin fails to load they are kept, so a
    broken plugin never empties the index without a word; once every plugin loads, the source was taken out of the
    config and its files leave. Either way the refresh names the count."""
    for src, n in sorted(store.by_source().items()):
        if src in api.sources:
            continue
        if api.errors and not force:
            stats[src] = "%d files kept from the last index: a plugin did not load (memcrumbs doctor)" % n
            continue
        if not force:                                     # --full starts from empty tables anyway
            pending.extend(("drop", src, key, None, None) for key in sorted(store.known(src)) if key not in claimed)
        stats[src] = "%d files left the index: %s" % (n, "a plugin did not load (memcrumbs doctor)" if api.errors
                                                       else "no source provides them now")


def refresh(project, api, store, only=None, force=False, throttle=60, wait=0.25):
    """The wiki is checked on every call; other sources at most every `throttle` seconds unless forced."""
    now = time.time()
    last = float(store.get_meta("refreshed", 0) or 0)
    due = force or now - last >= throttle
    stats, pending, claimed = {}, [], set()
    for name, fn in api.sources.items():
        if (only and name not in only) or (name != "wiki" and not due):
            continue
        known, seen, n = store.known(name), set(), 0
        try:
            items = list(fn(project))
        except Exception as e:
            stats[name + " failed"] = type(e).__name__
            continue
        for path, st, loader in items:
            key = posix(path)
            if key in claimed:
                continue                                  # an earlier source owns this file
            claimed.add(key)
            seen.add(key)
            if force or known.get(key) != str(st):
                pending.append(("put", name, key, st, loader))
                n += 1
        for gone in sorted(set(known) - seen):
            if gone not in claimed:
                pending.append(("drop", name, gone, None, None))
            n += 1
        stats[name] = n
    if due and not only:
        _unloaded(api, store, force, stats, pending, claimed)
    try:
        late = _write(project, store, pending, force and not only, due, now, wait)
        if late:
            stats["skipped"] = "could not open %s%s; answers come from the text read before" % (
                Path(late[0]).name, " and %d more" % (len(late) - 1) if late[1:] else "")
    except Locked:
        stats["skipped"] = "another memcrumbs process is writing the index; answers come from the last index"
    return stats


def _write(project, store, pending, whole, due, now, wait):
    """Returns the files that could not be opened and whose earlier text stays."""
    late, changed = [], whole and bool(pending)
    with store.session(wait):
        if whole and pending:               # `index --full` rebuilds from empty tables
            with store.writer(wait):
                store.reset()
        for i in range(0, len(pending), BATCH):
            batch = []
            for op, name, key, st, loader in pending[i:i + BATCH]:
                known = None if whole else store.file_stamp(key)
                loaded = _load(key, st, loader, known) if op == "put" else ()
                if loaded is not None:
                    batch.append((name, key, loaded))
                elif known != CLOSED:
                    late.append(key)
            if not batch:
                continue
            changed = True
            with store.writer(wait):
                for name, key, loaded in batch:
                    if loaded:
                        store.replace(key, name, *loaded)
                    else:
                        store.drop(key)
        if due or changed:
            store.begin()
            fresh = _fresh(project)                  # git runs outside the lock
            with store.writer(wait):
                if due:
                    store.set_meta("refreshed", now)
                if fresh is not None:
                    store.set_fresh(fresh)
                if changed or store.get_meta("ndocs") is None:
                    store.set_meta("ndocs", store.count_docs())
    return late
