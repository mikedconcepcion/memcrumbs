"""Install a wheel as a user does and see that it works: in an empty environment, over an older release, and gone after.

    python scripts/wheel_check.py WHEEL [--from OLDER_WHEEL] [--engine cuttle|sqlite] [--pip PIP_WHEEL] [--keep]

Nothing outside a temporary folder is written (WHEEL_CHECK_DIR: where it is made). The older release makes a project, a
wiki page and its index; then WHEEL is installed over it, finds the page, takes an edit, passes `doctor`, and is removed
without a file left behind.
--pip: a pip wheel to run, for a Python without pip."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("wheel")
    ap.add_argument("--from", dest="older")
    ap.add_argument("--engine", default="cuttle", choices=("cuttle", "sqlite"))
    ap.add_argument("--pip")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    top, t0 = Path(tempfile.mkdtemp(prefix="wheel check ", dir=os.environ.get("WHEEL_CHECK_DIR"))), time.time()
    if any((p / ".git").exists() for p in top.parents):
        top.rmdir()
        raise SystemExit("wheel_check: %s lies in a repository, and `init` would take that one" % top.parent)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("MEMCRUMBS", "CLAUDE", "PYTHON"))}
    home, repo = top / "home", top / "a folder" / "demo"
    env.update(HOME=str(home), USERPROFILE=str(home), PYTHONUTF8="1", PIP_DISABLE_PIP_VERSION_CHECK="1", PIP_NO_INDEX="1")
    home.mkdir()
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "guide.md").write_text("# Guide\n\n## Restart\n\nThe bookings queue restarts by itself.\n")
    bin_, bad = top / "env" / ("Scripts" if os.name == "nt" else "bin"), []
    env["PATH"] = str(bin_) + os.pathsep + env.get("PATH", "")

    def run(*args, code=0, cwd=repo):
        r = subprocess.run([str(x) for x in args], env=env, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                           stdin=subprocess.DEVNULL)
        if code is not None and r.returncode != code:
            raise SystemExit("wheel_check: FAILED: %s: exit %d\n%s%s" % (args, r.returncode, r.stdout, r.stderr))
        return r.stdout + r.stderr

    def check(name, ok, more=""):
        print("%s %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "\n" + str(more)))
        bad.extend([] if ok else [name])

    def pip(*args):
        exe = bin_ / ("python.exe" if os.name == "nt" else "python")
        return run(exe, *([str(Path(a.pip).resolve() / "pip")] if a.pip else ["-m", "pip"]), *args)

    def files():
        return {p.relative_to(top / "env") for p in (top / "env").rglob("*")
                if p.is_file() and "__pycache__" not in p.parts}

    def mem(*args, code=0):
        return run(bin_ / ("memcrumbs.exe" if os.name == "nt" else "memcrumbs"), *args, code=code)

    try:
        run(sys.executable, "-m", "venv", *(["--without-pip"] if a.pip else []), top / "env", cwd=top)
        empty = files()
        if a.older:
            pip("install", "--no-deps", Path(a.older).resolve())
            old = mem("--version").strip()
            mem("init", "--yes")
            page = next(home.rglob("gotchas.md"))
            page.write_text(page.read_text(encoding="utf-8") + "\n- the kiln trips at 1200\n", encoding="utf-8")
            out = mem("-p", "demo", "find", "kiln trips")
            check("%s: finds the page" % old, "gotchas.md" in out and "no hits" not in out, out)
        pip("install", "--no-deps", "--upgrade", Path(a.wheel).resolve())
        new = mem("--version").strip()
        if not a.older:
            mem("init", "--yes")
            page = next(home.rglob("gotchas.md"))
            page.write_text(page.read_text(encoding="utf-8") + "\n- the kiln trips at 1200\n", encoding="utf-8")
        out = mem("-p", "demo", "find", "kiln trips")
        check("%s: finds the page" % new, "kiln trips at 1200" in out, out)
        page.write_text(page.read_text(encoding="utf-8").replace("1200", "1300 since May"), encoding="utf-8")
        out = mem("-p", "demo", "find", "kiln trips")
        check("sees an edit", "1300 since May" in out and "at 1200" not in out, out)
        out = mem("-p", "demo", "find", "bookings queue restarts")
        check("finds the repository's own document", "guide.md" in out, out)
        said = {c["check"]: c for c in json.loads(mem("-p", "demo", "doctor", "--json", code=None))["checks"]}
        want = {"cuttle": "CuttleSearch", "sqlite": "SQLite"}[a.engine]
        check("the engine is %s" % want, said["index engine"]["detail"].startswith(want) and
              said["index engine"]["status"] != "fail", said["index engine"])
        check("doctor finds no fault", not [c for c in said.values() if c["status"] == "fail"], said)
        data = page.parents[1] / ".memcrumbs"
        here = {"cuttle": (data / "cuttle" / "state.json").is_file(), "sqlite": (data / "index.db").is_file()}
        check("its index is on the disk", here[a.engine], here)
        pip("uninstall", "-y", "memcrumbs")
        left = files() - empty
        check("removed, nothing is left", not left, sorted(map(str, left))[:9])
        check("the wiki is", "1300 since May" in page.read_text(encoding="utf-8"))
    finally:
        if a.keep:
            print(top)
        else:
            shutil.rmtree(top, ignore_errors=True)
    print("wheel_check: %s (%.0f s)" % ("FAILED " + ", ".join(bad) if bad else "PASS", time.time() - t0))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
