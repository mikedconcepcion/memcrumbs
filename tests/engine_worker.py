"""A process of its own for test_engine_crash: `python engine_worker.py WHAT FOLDER ...`."""
import os
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
from memcrumbs.cuttle import files, rows  # noqa: E402
from memcrumbs.cuttle.store import CuttleStore  # noqa: E402
from memcrumbs.doc import Doc  # noqa: E402
from memcrumbs.engine import Locked  # noqa: E402

FILES, SECTIONS = 40, 12


def named_too_early():
    """Fault: state.json names the new files before they are written."""
    real = rows.save

    def save(h, gen):
        state = files.read(Path(sys.argv[2]))
        files.write(Path(sys.argv[2]), dict(state, rows=gen, gen=int(gen)))
        real(h, gen)
    rows.save = save


def no_lock():
    """Fault: every writer thinks that it is alone."""
    files.Lock.take = lambda self, wait: True


def say(text):
    sys.stdout.write("%s\n" % text)
    sys.stdout.flush()


def generations(folder):
    """Writes every file anew, again and again, and says each number once it is written."""
    st = CuttleStore(folder)
    n = int(st.get_meta("n", 0))
    while True:
        n += 1
        with st.writer(5):
            for f in range(FILES):
                st.replace("c:/f%d.md" % f, "s", str(n), [
                    Doc("wiki", "c:/f%d.md" % f, 1 + i, "T%d" % n, "", "generation g%d " % n + "filler words " * 50)
                    for i in range(SECTIONS)], [dict(name="s%d" % n, qual="", kind="def", line=1, end=2, sig="", doc="")])
            st.set_meta("n", n)
        say(n)


def pages(folder, who, count):
    """Adds its own pages one by one."""
    st = CuttleStore(folder)
    for i in range(int(count)):
        path = "c:/%s%d.md" % (who, i)
        while True:
            try:
                with st.writer(5):
                    st.replace(path, "s", "1", [Doc("wiki", path, 1, "T", "", "zanzibar")], [])
                break
            except Locked:
                time.sleep(0.01)
    st.close()
    say("done")


def number(p):
    """What the file says. Windows refuses to open a file in the moment in which another process replaces it."""
    for _ in range(200):
        try:
            return int(p.read_text() or 0)
        except PermissionError:
            time.sleep(0.005)
    raise SystemExit("BAD the counter stays closed")


def asks(folder, name, seconds):
    """Asks the project through the command line, and compares each answer with what the page said before it asked."""
    from test_cli import run
    page, end, n, late = Path(folder), time.time() + float(seconds), 0, 0
    while time.time() < end:
        before = number(page / "counter")
        code, out = run(["-p", name, "find", "zanzibar"])
        found = [int(w[1:]) for w in out.replace(".", " ").replace("[", " ").replace("]", " ").split()
                 if w[0] == "v" and w[1:].isdigit() and len(w) > 5]
        if code or not found:
            say("BAD code %s: %s" % (code, ascii(out)[:300]))
            return
        if max(found) < before:
            if "answers come from the" not in out:                   # the last index, or the text read before
                say("BAD old answer %d < %d, not said: %s" % (max(found), before, ascii(out)[:300]))
                return
            late += 1
        n += 1
    say("asked %d late %d" % (n, late))


if __name__ == "__main__":
    for fault in os.environ.get("ENGINE_FAULT", "").split():
        globals()[fault]()
    globals()[sys.argv[1]](*[Path(sys.argv[2])] + sys.argv[3:])
