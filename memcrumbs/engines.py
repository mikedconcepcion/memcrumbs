"""Which engine keeps a project's index, and opening it.

CuttleSearch with CuttleDB is the default where memcrumbs has its program; SQLite is the choice, and what is used where
there is no program or it fails. `[index] engine = "auto" | "cuttle" | "sqlite"` stands in the project's memcrumbs.toml
or in ~/.memcrumbs/config.toml; MEMCRUMBS_ENGINE is for one run. Either index is a cache made from the project's files, so
a change of engine loses nothing: the next lookup builds what is missing."""
import contextlib
import json
import os
import time
from typing import NamedTuple

from memcrumbs import synonyms
from memcrumbs.cuttle import files, program
from memcrumbs.engine import EngineFailed, IndexBroken, Locked
from memcrumbs.project import user_config
from memcrumbs.util import posix

NAMES = {"cuttle": "CuttleSearch with CuttleDB", "sqlite": "SQLite"}
ASKED = ("auto", "cuttle", "sqlite")
LARGE = 5000                     # files from which SQLite answers sooner (docs/measured.md)
RETRY = 3600                     # seconds after which a program that failed is tried again; one refused, never by itself


class Choice(NamedTuple):
    name: str                    # "cuttle" or "sqlite"
    asked: str                   # what the settings say
    why: str                     # in words


def _asked(project):
    """What the settings ask for, and where they say it."""
    for value, where in ((os.environ.get("MEMCRUMBS_ENGINE"), "MEMCRUMBS_ENGINE"),
                         (project.cfg.get("index", {}).get("engine"), "the project's memcrumbs.toml"),
                         (user_config().get("index", {}).get("engine"), "~/.memcrumbs/config.toml")):
        if value:
            if value not in ASKED:
                raise SystemExit("memcrumbs: %s asks for the index engine %r; it is one of: %s" % (
                    where, value, ", ".join(ASKED)))
            return value, "chosen in " + where
    return "auto", "the default"


def choose(project):
    asked, where = _asked(project)
    if asked == "sqlite":
        return Choice("sqlite", asked, where)
    p = program.path()
    if p is None:
        return Choice("sqlite", asked, "%s has no program here: %s" % (NAMES["cuttle"], program.why_not()))
    failed = _failure(project, p)
    if failed:
        return Choice("sqlite", asked, "the program of %s: %s" % (NAMES["cuttle"], failed))
    return Choice("cuttle", asked, where)


def folder(project):
    return project.data / "cuttle"


# ---- a program that failed is left alone for an hour, one that was refused until it is another one: each try may show
# the system's warning again
def _failure(project, p):
    try:
        note = json.loads((folder(project) / "failed.json").read_text(encoding="utf-8"))
        rests = note["refused"] or 0 <= time.time() - note["at"] < RETRY
        return note["why"] if note["program"] == program.stamp(p) and rests else ""
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def refused(project):
    """Whether this computer did not let the program run."""
    try:
        return bool(json.loads((folder(project) / "failed.json").read_text(encoding="utf-8"))["refused"])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def note_failure(project, why):
    """SQLite answers from now on. Not written (a full disk): the program is tried again by the next command."""
    p = program.path()
    with contextlib.suppress(OSError):
        folder(project).mkdir(parents=True, exist_ok=True)
        (folder(project) / "failed.json").write_text(json.dumps(
            dict(why=str(why)[:300], at=time.time(), program=program.stamp(p) if p else "",
                 refused=getattr(why, "refused", False))), encoding="utf-8")


def forget_failure(project):
    with contextlib.suppress(OSError):
        (folder(project) / "failed.json").unlink()


# ---- opening
_early = None                    # (the project's data folder, its index): opened before the command was loaded


def start_early(project):
    """Open the index and start its program, if it has one: it reads its files while Python loads the command. Whatever
    is wrong is left for the command to meet and to say."""
    global _early
    try:
        choice = choose(project)
        if choice.name == "sqlite" or not built(project, choice):
            return
        store = open_index(project, choice)
        store.warm_beside()
        _early = project.data, store
    except (SystemExit, IndexBroken, Locked, OSError, ValueError):
        pass


def end_early(project):
    """The command did not ask for it."""
    global _early
    if _early:
        (_, store), _early = _early, None
        try:
            store.warm()
        except EngineFailed as e:                        # noted, so that the next command does not try it again
            note_failure(project, e)
        except Exception:                                # nobody asked: the next lookup meets it
            pass
        store.close()


def open_index(project, choice=None):
    """The index of the engine in use, made empty when there is none. IndexBroken, Locked."""
    global _early
    choice = choice or choose(project)
    if _early and choice.name == "cuttle" and _early[0] == project.data:
        store, _early = _early[1], None
        return store
    table = synonyms.for_project(project)
    if choice.name == "cuttle":
        from memcrumbs.cuttle.store import CuttleStore
        store = CuttleStore(folder(project), table)
    else:
        from memcrumbs.store import Store
        store = Store(project.index_path, table)
    store.roots = tuple(posix(r).lower().rstrip("/") + "/" for r in project.repos)
    return store


def _parts(project, choice):
    """The files that are the index, the main one first."""
    if choice.name == "cuttle":
        return [folder(project) / "state.json"]
    return [project.index_path.with_name(project.index_path.name + s) for s in ("", "-wal", "-shm", "-journal")]


def built(project, choice=None):
    """Whether the engine in use has an index already."""
    return _parts(project, choice or choose(project))[0].exists()


def marks(project, choice):
    """The index files' sizes and times: if they change while we wait, another process is writing them."""
    out = []
    for p in _parts(project, choice):
        with contextlib.suppress(OSError):
            st = p.stat()
            out.append((p.name, st.st_size, st.st_mtime_ns))
    return out


def set_aside(project, choice):
    """Take a damaged index away; the next opening makes a new one. Raises OSError when another process holds it.

    SQLite's file moves together with its -wal and -shm: on Linux and macOS a delete succeeds even while other processes
    hold the file, and a new database next to an old -wal corrupts both."""
    from memcrumbs import writeset
    if choice.name == "cuttle":
        lock = files.Lock(folder(project))
        if not lock.take(1):
            raise OSError("another process is writing it")
        try:
            files.clear(folder(project))
        finally:
            lock.free()
        return
    stamp = "%d-%d" % (os.getpid(), time.time() * 1000)
    for f in _parts(project, choice)[:3]:
        if f.exists():
            writeset.delete(project, writeset.move(project, f, f.with_name(f.name + ".broken-" + stamp)))


def peek(project, flag="unreviewed"):
    """For the session header: (docs, symbols, files flagged `flag`), read without a program, a change or a wait.
    'version' when there is no index yet or it is of another version, None when it is busy or damaged."""
    choice = choose(project)
    if not built(project, choice):
        return "version"
    if choice.name == "sqlite":
        from memcrumbs.store import peek as look
        return look(project.index_path, flag)
    try:
        state = files.read(folder(project))
    except files.Broken:
        return None
    if not state["gen"]:
        return "version"
    kinds, syms, _ = files.counts(state)
    return sum(kinds.values()), syms, files.flagged(state, flag)
