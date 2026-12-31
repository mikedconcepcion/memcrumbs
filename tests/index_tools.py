"""What the tests do to an index from outside, whichever engine holds it: damage it, hold its lock, make it old."""
import contextlib
import json
import sqlite3

from memcrumbs import engines
from memcrumbs.cuttle import files


def _cuttle(project):
    return engines.choose(project).name == "cuttle"


def main_file(project):
    return engines.folder(project) / "state.json" if _cuttle(project) else project.index_path


def damage(project):
    main_file(project).parent.mkdir(parents=True, exist_ok=True)
    main_file(project).write_bytes(b"this is not an index" * 100)


def remove(project):
    """Every file of the index, as someone who clears the cache would."""
    for p in list(engines.folder(project).glob("*")) + list(project.data.glob("index.db*")):
        p.unlink()


def make_old(project):
    """An index of a version this program does not read."""
    main_file(project).parent.mkdir(parents=True, exist_ok=True)
    if _cuttle(project):
        main_file(project).write_text(json.dumps(dict(files.EMPTY, version=0, gen=3)), encoding="utf-8")
        return
    with contextlib.closing(sqlite3.connect(str(project.index_path))) as db:
        db.executescript("CREATE TABLE files(path TEXT PRIMARY KEY, source TEXT, mtime REAL); PRAGMA user_version = 1;")


@contextlib.contextmanager
def held(project, how="IMMEDIATE"):
    """Another process is writing."""
    if _cuttle(project):
        lock = files.Lock(engines.folder(project))
        if not lock.take(5):
            raise RuntimeError("the lock was not free")
        try:
            yield
        finally:
            lock.free()
        return
    db = sqlite3.connect(str(project.index_path), timeout=0, isolation_level=None)
    db.execute("BEGIN " + how)
    try:
        yield
    finally:
        db.execute("ROLLBACK")
        db.close()


def due(project):
    """The next refresh looks at every source, past the 60 s throttle."""
    store = engines.open_index(project)
    with store.writer(5):
        store.set_meta("refreshed", 0)
    store.close()


def held_bytes(project):
    """What the index's files hold."""
    found = [p.read_bytes() for p in ([project.index_path] if not _cuttle(project) else
                                      sorted(engines.folder(project).glob("*.*")))]
    if not sum(map(len, found)):
        raise RuntimeError("the index has no files")
    return b"\n".join(found)
