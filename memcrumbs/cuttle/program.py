"""The program behind the index: which file it is on this computer, and whether it is there at all."""
import os
import sys
from pathlib import Path

NAME = "cuttlesearch-host"
VERSION = "1.1.0"                # the release a package of memcrumbs carries (scripts/wheels.py checks it)
PROGRAMS = ("build", "merge", "qtok", "find", "snip")         # what it runs, beside it as NAME.tbin


def system():
    """'windows-x64' or 'linux-x64', the two it is built for; else ''.

    On Windows it is what Python itself was built for: to ask for the processor (`platform.machine`) takes 50 ms there."""
    x64 = "AMD64" in sys.version if os.name == "nt" else os.uname().machine in ("x86_64", "amd64") and sys.maxsize > 2 ** 32
    name = {"win32": "windows", "linux": "linux"}.get(sys.platform)
    return name + "-x64" if x64 and name else ""


def _place():
    """Where the program's file belongs, or None. MEMCRUMBS_CUTTLE names another one (a build of your own)."""
    given = os.environ.get("MEMCRUMBS_CUTTLE")
    if given:
        return Path(given)
    if system():
        return Path(__file__).resolve().parent.parent / "bin" / system() / (NAME + (".exe" if os.name == "nt" else ""))
    return None


def path():
    """The program's file, or None."""
    p = _place()
    return p if p and p.is_file() else None


def taken():
    """Whether the program was installed and its file is gone: what it runs still lies beside the empty place."""
    p = _place()
    return bool(p) and not p.is_file() and p.with_name("find.tbin").is_file()


def why_not():
    """In words, why there is no program here."""
    if taken():
        return ("its file was taken away, as virus protections do with a program they do not know; their list of what they "
                "removed names it")
    if os.environ.get("MEMCRUMBS_CUTTLE"):
        return "MEMCRUMBS_CUTTLE names no file"
    if not system():
        return "it is built for Windows and Linux on x64, not for this computer"
    return "this package came without it"


def stamp(p):
    """Tells one build of the program from another."""
    st = Path(p).stat()
    return "%s:%d:%d" % (Path(p).as_posix(), st.st_size, st.st_mtime_ns)
