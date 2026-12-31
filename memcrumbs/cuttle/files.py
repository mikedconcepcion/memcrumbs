"""The index on disk, in one folder under the project's `.memcrumbs/`:

    state.json    which files make up the index now, and what a command asks most: each file's stamp and counts
    N.snap        the rows, a CuttleDB snapshot        N.csidx   the words, a CuttleSearch index file
    N.sym.snap    the code symbols                     lock      held by the one process that writes

A writer makes new files under the next number and replaces state.json last, so a stopped write leaves the old index
whole. Files that state.json does not name are swept by the next writer. All of it can be made again from the project."""
import contextlib
import json
import os
import time

VERSION = 1
ROWID_BITS = 20                  # as in `memcrumbs.store`: a file owns 2**20 row numbers
# rows, sym: the number their files carry, "" when there are none · top: the highest file number in use · seq: symbols
# numbered so far · files: {path: [number, source, stamp, {kind: sections}, symbols, citations, further pieces, flags]}
EMPTY = dict(version=VERSION, gen=0, rows="", sym="", top=0, seq=0, meta={}, fresh={}, files={})


class Broken(Exception):
    """state.json is there and is not one."""


def read(folder):
    """The state; a new one when there is none or it is of another version. A replace on Windows can refuse a reader
    for a moment."""
    p = folder / "state.json"
    for i in range(40):
        try:
            text = p.read_text(encoding="utf-8")
            break
        except FileNotFoundError:
            return new()
        except PermissionError:
            time.sleep(0.01 * (i + 1))
        except (OSError, UnicodeDecodeError) as e:
            raise Broken("state.json: %s" % type(e).__name__) from None
    else:
        raise Broken("state.json cannot be opened")
    try:
        state = json.loads(text)
        if state["version"] != VERSION:
            return dict(new(), gen=int(state["gen"]))
        if not (isinstance(state["files"], dict) and isinstance(state["meta"], dict) and set(EMPTY) <= set(state)):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise Broken("state.json is damaged") from None
    return state


def new():
    return copy(EMPTY)


def copy(state):
    """Changed without changing the first: what a file's entry holds is replaced, never edited."""
    return dict(state, meta=dict(state["meta"]), fresh=dict(state["fresh"]), files=dict(state["files"]))


def counts(state):
    """({kind: sections}, symbols, files)"""
    kinds, syms = {}, 0
    for f in state["files"].values():
        syms += f[4]
        for k, n in f[3].items():
            kinds[k] = kinds.get(k, 0) + n
    return dict(sorted(kinds.items())), syms, len(state["files"])


def flagged(state, flag):
    """How many files carry a flag on their page's first line."""
    return sum(flag.lower() in f[7].split() for f in state["files"].values())


def write(folder, state):
    """Replace state.json. Readers hold it open for a moment only, so a refusal passes."""
    tmp = folder / ("state.%d.tmp" % os.getpid())
    tmp.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    for i in range(40):
        try:
            os.replace(tmp, folder / "state.json")
            return
        except PermissionError:
            time.sleep(0.01 * (i + 1))
    raise OSError("state.json is held by another program")


def sweep(folder, state):
    """Remove the files of older indexes and of writes that were stopped. One still being read stays until next time."""
    keep = {"state.json", "lock", state["rows"] + ".snap", state["rows"] + ".csidx", state["sym"] + ".sym.snap"}
    for p in folder.iterdir():
        if p.name not in keep and p.suffix in (".snap", ".csidx", ".tmp"):
            with contextlib.suppress(OSError):
                p.unlink()


def clear(folder):
    """Take the index away (the caller holds the lock). A file still being read stays: nothing names it any more."""
    (folder / "state.json").unlink(missing_ok=True)
    sweep(folder, EMPTY)


class Lock:
    """One writer at a time. The system lets go of it when its process ends, however it ends."""

    def __init__(self, folder):
        self.path, self.f = folder / "lock", None

    def take(self, wait):
        """True when it was got within `wait` seconds."""
        self.f = open(self.path, "a+b")
        end = time.monotonic() + wait
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    self.f.seek(0)
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
            except OSError:
                if time.monotonic() >= end:
                    self.f.close()
                    self.f = None
                    return False
                time.sleep(0.02)

    def free(self):
        if self.f:
            with contextlib.suppress(OSError):
                if os.name == "nt":
                    import msvcrt
                    self.f.seek(0)
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            self.f.close()
            self.f = None
