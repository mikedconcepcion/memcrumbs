"""`memcrumbs share` and `memcrumbs join`: one wiki that several people keep, or one person on several computers.

    memcrumbs share --to FOLDER      once: the wiki moves into a folder that Git holds
    memcrumbs join FOLDER            everyone else, in their own clone

What is one computer's own stays in the project's place among this computer's projects (own.py). Git keeps the wiki;
memcrumbs only tells it how two people's lines become one page (merge_pages.py). Neither command adds, commits or
pushes. Both list what they change and ask first, and `--undo` puts every file back as it was."""
import base64
import json
import os
import re
import shutil
import stat
import sys
import tomllib
from pathlib import Path

from memcrumbs import merge_pages, own, project as proj, repo_signals as signals
from memcrumbs.lint_shared import ABSOLUTE, STRINGS
from memcrumbs.util import newline_of, posix

ATTRIBUTES = ".gitattributes"
MERGED = ("# text: one kind of line end in what Git holds, whatever each computer writes\n"
          "wiki/**/*.md text merge=memcrumbs\n"
          "# only added to: both people's lines are kept\n"
          "wiki/journal/*.md merge=union\nwiki/.review.json merge=union\n")
SHARED = "# Everybody's settings. What is one computer's own (where the code is, the engine, transcripts) is not here:\n" \
         "# `memcrumbs join` in this folder makes that file, among the projects of the one who joins.\n"
MINE = "# This project is shared: the wiki and everybody's settings are in this folder. The rest of this file is this\n" \
       "# computer's own, and wins.\nfolder = \"%s\"\n"
RECORD = "shared.json"
_TABLE = re.compile(r"\s*\[\[?\s*([\w-]+)[\w.\s\"'-]*\]\]?\s*(?:#.*)?$")
_REPOS = re.compile(r"^repos\s*=\s*\[[^\]]*\][^\n]*\n?", re.M)


def _repos(folders):
    return "repos = [%s]" % ", ".join('"%s"' % posix(f) for f in folders)


def stop(text):
    raise SystemExit("memcrumbs: " + text)


def _inside(p, root):
    p, root = Path(p).resolve(), Path(root).resolve()
    return p == root or root in p.parents


# ---- the settings file, in two
def _blocks(text):
    """[(table's name or "", the lines)]: the text cut before each table's head."""
    out = [["", ""]]
    for ln in text.splitlines(keepends=True):
        m = _TABLE.match(ln.rstrip("\r\n"))
        if m:
            out.append([m[1], ""])
        out[-1][1] += ln
    return out


def _full(text, project):
    """The place a setting names from outside the project's folder or by its full path; None when it is no such path."""
    if "\n" in text or not (ABSOLUTE.match(text) or text.startswith("..")):
        return None
    return (project.dir / Path(text).expanduser()).resolve()


def _portable(path, project):
    """How the shared file says this path; None when only this computer has it."""
    p = os.path.normcase(path)
    for i, root in enumerate([project.dir, *project.repos]):
        root = root.resolve()
        base = os.path.normcase(root)
        if p == base or p.startswith(base.rstrip("\\/") + os.sep):
            rest = posix(path)[len(posix(root)):]
            return "{code%s}%s" % (i if i > 1 else "", rest) if i else rest.strip("/") or "."
    return None


def split(text, project, folder, top):
    """(everybody's settings, this computer's): two texts that together say what `text` said."""
    nl, repos = newline_of(text), [r.resolve() for r in project.repos]

    def put(m):
        place = _full(tomllib.loads("x = " + m[0])["x"], project) if m[0][0] != "#" else None
        new = _portable(place, project) if place else None
        return m[0] if new is None else '"%s"' % new

    shared, mine = [], []
    for name, block in _blocks(text):
        table = tomllib.loads(block).get("docs") if name == "docs" else None
        root = _full(str(table[0].get("root", "")), project) if isinstance(table, list) else None
        personal = name in own.PERSONAL or root is not None and _portable(root, project) is None
        (mine if personal else shared).append(block if personal else STRINGS.sub(put, block))
    head, near = shared[0], [os.path.relpath(r, folder) for r in repos if _inside(r, top)]
    if repos:                                       # the code beside the wiki, in one repository: `join` finds it by itself
        found = _REPOS.search(head)
        if not found:
            stop("cannot find `repos = [...]` in %s: write it as one list" % posix(project.cfg_path))
        near = near if len(near) == len(repos) else []
        head = "%s%s%s%s" % (head[:found.start()], _repos(near), nl, head[found.end():])
    if "name" not in tomllib.loads(head):
        head = 'name = "%s"%s%s' % (project.name, nl, head)
    shared[0] = SHARED.replace("\n", nl) + head
    mine = [(MINE % posix(folder)).replace("\n", nl), _repos(repos) + nl] + mine
    return "".join(shared), "".join(b if b.endswith("\n") else b + nl for b in mine)


def _same(project, shared, mine, folder):
    """Whether the two files say what the one said: compared as they are read."""
    def flat(v, base):
        if isinstance(v, dict):
            return {k: flat(x, base) for k, x in v.items()}
        if isinstance(v, list):
            return [flat(x, base) for x in v]
        if isinstance(v, str) and (ABSOLUTE.match(v) or v.startswith("..")):
            full = (Path(base) / Path(v).expanduser()).resolve()
            return os.path.normcase(os.path.relpath(full, base) if _inside(full, base) else full)
        return v
    was = dict(flat(project.cfg, project.dir), name=project.name)
    now = flat(own.settings(tomllib.loads(shared), tomllib.loads(mine), folder, project.dir), folder)
    for cfg in (was, now):
        cfg["docs"] = sorted(map(repr, cfg.get("docs", [])))
    return now == was


# ---- files
def _read(paths):
    return {posix(p): base64.b64encode(p.read_bytes()).decode() if p.exists() else None for p in paths}


def _copy(src, dst, names):
    """These entries of `src`, copied and compared. Nothing is taken away here."""
    dst.mkdir(parents=True, exist_ok=True)
    for name in names:
        a, b = src / name, dst / name
        shutil.copytree(a, b, dirs_exist_ok=True) if a.is_dir() else shutil.copy2(a, b)
        for p in ([a] if a.is_file() else [p for p in a.rglob("*") if p.is_file()]):
            if (dst / p.relative_to(src)).read_bytes() != p.read_bytes():
                stop("%s was not copied right; nothing else was changed" % posix(p))


def _remove(folder, names):
    def writable(func, path, _):
        os.chmod(path, stat.S_IWRITE)
        func(path)
    retry = {"onexc" if sys.version_info >= (3, 12) else "onerror": writable}           # the same call, renamed in 3.12
    for name in names:
        p = folder / name
        shutil.rmtree(p, **retry) if p.is_dir() else p.unlink(missing_ok=True)


def _entries(folder, but=()):
    return sorted(p.name for p in folder.iterdir() if p.name not in (proj.CONFIG_NAME, *own.STAYS, *but))


def _keep(home, **what):
    p = home / ".memcrumbs" / RECORD
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(what, indent=1), encoding="utf-8")


def _kept(project, by):
    """What the command noted on this computer when it was run, or None."""
    try:
        what = json.loads((project.home / ".memcrumbs" / RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return what if what.get("by") == by and Path(what["folder"]) == project.dir else None


# ---- both commands
def _agree(out, args, lines, question):
    from memcrumbs.setup_repo import _ask, _interactive
    for ln in lines:
        out("  " + ln)
    if args.yes or _interactive(out) and _ask(out, question, True):
        return True
    out("nothing changed" + ("" if _interactive(out) else ". Ask the owner, then run it again with --yes"))
    return False


def _rewire(project, remove=False):
    """The instructions in the repos say where the wiki is: written again after a move, or taken out."""
    from memcrumbs import setup_repo, update, wire
    for repo, targets, allow, user_skill in update.wired(project):
        wire.wire(setup_repo.Collect(), project, repo, targets, apply=True, remove=remove, allow=allow,
                  user_skill=user_skill)


def share(out, project, args):
    if args.undo:
        return _unshare(out, project, args)
    if project.shared:
        stop("%s is shared: %s" % (project.name, posix(project.dir)))
    if not args.to:
        stop("name a folder that Git is to hold: memcrumbs share --to FOLDER (in the code's repository, or in one of "
             "its own)")
    folder, home = Path(args.to).expanduser().resolve(), project.home
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        stop("%s is not empty" % posix(folder))
    if _inside(folder, home) or _inside(folder, proj.projects_dir()):
        stop("%s is among this computer's projects; name a folder outside %s" % (posix(folder), posix(proj.projects_dir())))
    if (home / ".git").exists():
        stop("%s is a Git repository itself. Move it out of %s, then: memcrumbs join FOLDER"
             % (posix(home), posix(home.parent)))
    if not _inside(project.wiki, home):
        stop("the wiki, %s, is outside the project's folder: move it there first" % posix(project.wiki))
    if any(_inside(r, home) for r in project.repos):
        stop("the code is inside the project's folder, %s: move it out first" % posix(home))
    near = next(p for p in (folder, *folder.parents) if p.is_dir())
    top = signals.git_root(near)
    if top is None:
        stop("%s is in no Git repository. Name a folder of one, or run `git init` there first" % posix(folder))
    text = project.cfg_path.read_bytes().decode("utf-8")
    shared, mine = split(text, project, folder, top)
    if not _same(project, shared, mine, folder):
        stop("%s cannot be split by itself; nothing changed. Put paths and tables on lines of their own, as "
             "`memcrumbs init` writes them" % posix(project.cfg_path))
    if not _agree(out, args, [
            "%s: the wiki and everybody's settings go there" % posix(folder),
            "%s: keeps what is this computer's own (paths, engine, transcripts, the index, secrets.deny)" % posix(home),
            "Git's settings of %s: it calls memcrumbs when two people changed one page" % posix(top)],
            "Share %s this way?" % project.name):
        return 1
    files = home / proj.CONFIG_NAME, folder / proj.CONFIG_NAME, folder / ATTRIBUTES
    names, was = _entries(home), _read(files[:1])
    _copy(home, folder, names)
    files[1].write_bytes(shared.encode("utf-8"))
    rules = files[2].read_bytes() if files[2].exists() else b""
    files[2].write_bytes(rules + (b"" if rules.endswith(b"\n") or not rules else b"\n") + MERGED.encode("ascii"))
    files[0].write_bytes(mine.encode("utf-8"))                               # from here on the project is in `folder`
    _keep(home, by="share", folder=posix(folder), near=posix(near), top=posix(top), driver=merge_pages.install(top),
          was=was, rules=base64.b64encode(rules).decode(), now=_read(files))
    _remove(home, names)
    _rewire(proj.Project(files[0]))
    out("shared: %s" % posix(folder))
    if project.cfg.get("plugins"):
        out("its plugins are in a new place and wait for your yes again: memcrumbs plugins")
    out("next: commit that folder and push it. The others clone it and run: memcrumbs join %s" % posix(folder.relative_to(top)))
    out.set(folder=posix(folder), top=posix(top))
    return 0


def _unshare(out, project, args):
    kept, folder, home = _kept(project, "share"), project.dir, project.home
    if not kept:
        stop("%s was not shared from this computer (a wiki you joined: memcrumbs join FOLDER --undo)" % project.name)
    files = home / proj.CONFIG_NAME, folder / proj.CONFIG_NAME, folder / ATTRIBUTES
    if _read(files) != kept["now"]:
        stop("the settings or %s in %s were changed since it was shared: undo it by hand" % (ATTRIBUTES, posix(folder)))
    if not _agree(out, args, [
            "%s: the wiki and all settings come back" % posix(home),
            "%s: is taken away; whoever joined it loses it when you commit and push that" % posix(folder)], "Undo?"):
        return 1
    rules = base64.b64decode(kept["rules"])
    names = _entries(folder, () if rules else (ATTRIBUTES,))
    _copy(folder, home, names)
    if rules:
        (home / ATTRIBUTES).write_bytes(rules)
    files[0].write_bytes(base64.b64decode(kept["was"][posix(files[0])]))    # from here on the project is at home again
    (home / ".memcrumbs" / RECORD).unlink()
    _remove(folder, [p.name for p in folder.iterdir()])
    while folder != Path(kept["near"]) and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent
    if kept["driver"]:
        merge_pages.uninstall(kept["top"])
    _rewire(proj.Project(files[0]))
    out("no longer shared: %s" % posix(home))
    return 0


def join(out, args):
    from memcrumbs import setup_repo
    folder = Path(args.folder).expanduser().resolve()
    if not (folder / proj.CONFIG_NAME).is_file():
        stop("no memcrumbs.toml in %s: name the shared folder in your clone" % posix(folder))
    theirs = own.load(folder / proj.CONFIG_NAME)
    if "folder" in theirs or _inside(folder, proj.projects_dir()):
        stop("%s is among this computer's projects already" % posix(folder))
    name, projects = str(theirs.get("name") or folder.name), proj.all_projects()
    home = proj.projects_dir().resolve() / signals.slug(name)
    there = next((p for p in projects if p.name == name or p.home == home), None)
    if args.undo:
        return _leave(out, there, folder, args)
    if there and there.dir != folder:
        stop("you have a project named %s already: %s" % (name, posix(there.dir)))
    if there and _kept(there, "share"):
        stop("this is the computer it is shared from; nothing to join")
    if not there and home.exists() and any(home.iterdir()):
        stop("%s is not empty" % posix(home))
    top = signals.git_root(folder)
    code = there.repos if there and not args.code else _code(out, args, theirs, folder, top)
    other = proj._by_path([p for p in projects if p is not there], code[0])
    if other:
        stop("%s is set up as %s already: one folder of code, one project" % (posix(code[0]), other.name))
    if not there:
        lines = ["%s: names the shared folder and the code, %s" % (posix(home), ", ".join(map(posix, code)))]
        if top and not merge_pages.installed(top):
            lines.append("Git's settings of %s: it calls memcrumbs when two people changed one page" % posix(top))
        if not _agree(out, args, lines, "Join %s?" % name):
            return 1
        home.mkdir(parents=True, exist_ok=True)
        (home / proj.CONFIG_NAME).write_text(MINE % posix(folder) + _repos(code) + "\n", encoding="utf-8")
        _keep(home, by="join", folder=posix(folder), top=posix(top) if top else None,
              driver=bool(top) and merge_pages.install(top), now=_read([home / proj.CONFIG_NAME]))
        out("joined %s: %s" % (name, posix(folder)))
    elif top:
        merge_pages.install(top)
    args.repo, args.name, args.title, args.remove = [str(code[0])], None, None, False
    return setup_repo.init(out, args)


def _code(out, args, theirs, folder, top):
    """Where the code is on this computer: what was said, what stands beside the wiki in one repository, or the answer."""
    from memcrumbs.setup_repo import _interactive
    code = [Path(c).expanduser().resolve() for c in args.code]
    if not code and top:
        code = [(folder / str(r)).resolve() for r in theirs.get("repos", []) if not ABSOLUTE.match(str(r))]
        code = code if all(_inside(c, top) for c in code) else []
    if not code:
        here = signals.git_root(Path.cwd())
        here = here if here and here != top else None
        if not _interactive(out):
            stop("where is the code on this computer? Run it again with --code PATH")
        out.flush()
        try:
            said = input("Where is the code on this computer? %s" % ("[%s] " % posix(here) if here else "")).strip()
        except EOFError:
            said = ""
        if not said and not here:
            stop("nothing changed: say where the code is, or give --code PATH")
        code = [Path(said).expanduser().resolve() if said else here]
    for c in code:
        if not c.is_dir():
            stop("no folder %s" % posix(c))
    return code


def _leave(out, project, folder, args):
    kept = _kept(project, "join") if project and project.dir == folder else None
    if not kept:
        stop("%s was not joined on this computer" % posix(folder))
    home, mine = project.home, project.home / proj.CONFIG_NAME
    changed = _read([mine]) != kept["now"]
    if not _agree(out, args, [
            "%s: goes, with this computer's index%s" % (posix(home), " and your own settings" if changed else ""),
            "the wiring in %s goes; the shared wiki stays" % ", ".join(map(posix, project.repos))], "Leave?"):
        return 1
    _rewire(project, remove=True)
    if kept["driver"]:
        merge_pages.uninstall(kept["top"])
    _remove(home.parent, [home.name])
    out("left %s. The shared wiki is as it was: %s" % (project.name, posix(folder)))
    return 0
