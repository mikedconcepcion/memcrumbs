"""Build the Claude Code plugin: the package, its two skills and the plugin's own files in one folder.

    python scripts/plugin.py --out DIR

DIR must be empty, missing, or a git checkout of the plugin (the `plugin` branch, which holds nothing but this folder);
there, files that are no longer part of it are removed and the result is staged. The plugin is what `.claude-plugin/marketplace.json` points at.
It is all readable text but for the icon: no compiled program, so memcrumbs keeps its index with Python's SQLite there.

Checks, each of which fails the build: the limits of Claude's plugin directory (at most 512 files, each under 256 KiB,
text or an image), line ends that a shell can read, and a start of the built plugin that gives this version."""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = {"memcrumbs": "skill.md", "memcrumbs-review": "skill_review.md"}
MOST_FILES, MOST_BYTES = 512, 256 * 1024


def version():
    text = (ROOT / "memcrumbs" / "__init__.py").read_text(encoding="utf-8")
    return text.split('__version__ = "', 1)[1].split('"', 1)[0]


def _files(top):
    return [p for p in sorted(top.rglob("*")) if p.is_file() and "__pycache__" not in p.parts
            and ".memcrumbs" not in p.parts and p.suffix != ".pyc"]


def clear(out):
    """Empty a git checkout (but for `.git`); refuse any other folder that holds something."""
    out.mkdir(parents=True, exist_ok=True)
    held = [p for p in out.iterdir() if p.name != ".git"]
    if held and not ((out / ".git").exists() and (out / "start.py").is_file()):       # any other repository stays whole
        raise SystemExit("plugin: %s is neither empty nor a git checkout of the plugin; refusing to write into it" % out)
    for p in held:
        shutil.rmtree(p) if p.is_dir() else p.unlink()


def build(out):
    clear(out)
    parts = [(p, p.relative_to(ROOT / "plugin")) for p in _files(ROOT / "plugin")]
    parts += [(p, p.relative_to(ROOT)) for p in _files(ROOT / "memcrumbs")] + [(ROOT / "LICENSE", Path("LICENSE"))]
    parts += [(ROOT / "memcrumbs" / "templates" / t, Path("skills") / n / "SKILL.md") for n, t in SKILLS.items()]
    for src, rel in parts:
        data = src.read_bytes()
        if b"\0" not in data:
            data = data.replace(b"\r\n", b"\n")              # a shell cannot read a script with Windows line ends
        if rel.as_posix() == ".claude-plugin/plugin.json":
            data = json.dumps({**json.loads(data), "version": version()}, indent=2).encode() + b"\n"
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_bytes(data)
    (out / ".gitattributes").write_bytes(b"* -text\n")       # Git on Windows leaves the line ends as they are
    (out / "bin" / "memcrumbs").chmod(0o755)


def stage(out):
    """In a checkout: stage the folder, with the command marked as one that runs (Windows keeps no such mark)."""
    for args in (["add", "--all"], ["update-index", "--chmod=+x", "bin/memcrumbs"]):
        subprocess.run(["git", "-C", str(out), *args], check=True, capture_output=True)


def problems(out):
    files = [p for p in _files(out) if ".git" not in p.relative_to(out).parts]
    bad = ["%d files, %d at most" % (len(files), MOST_FILES)] if len(files) > MOST_FILES else []
    for p in files:
        data, rel = p.read_bytes(), p.relative_to(out).as_posix()
        if len(data) >= MOST_BYTES:
            bad.append("%s: %d bytes" % (rel, len(data)))
        if b"\0" in data and not data.startswith(b"\x89PNG"):
            bad.append("%s is neither text nor an image" % rel)
    r = subprocess.run([sys.executable, str(out / "start.py"), "memcrumbs", "--version"], capture_output=True, text=True,
                       cwd=str(out.parent))
    if r.stdout.strip() != "memcrumbs %s" % version():
        bad.append("the plugin does not start: %s" % (r.stderr.strip().splitlines() or [r.stdout.strip()])[-1][:200])
    for d in out.rglob("__pycache__"):                       # left by that start
        shutil.rmtree(d)
    return bad, len(files), sum(p.stat().st_size for p in files)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True, help="the plugin's folder: empty, missing, or a git checkout")
    out = Path(ap.parse_args().out).resolve()
    if out == ROOT or ROOT in out.parents and out.relative_to(ROOT).parts[0] != "build":
        raise SystemExit("plugin: --out must be outside this repository, or under build/")
    build(out)
    bad, n, size = problems(out)
    print("memcrumbs %s as a Claude Code plugin: %d files, %.0f KB in %s" % (version(), n, size / 1e3, out))
    for p in bad:
        print("PROBLEM " + p)
    if not bad and (out / ".git").exists():
        stage(out)
        print("staged; look at it (git diff --cached --stat), then commit")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
