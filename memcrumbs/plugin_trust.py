"""A plugin is Python code that runs with your rights at every command, and a project's folder can come from someone
else. So a plugin file, or a module that is not an installed package, runs only after a yes on this computer.

The yes is kept in ~/.memcrumbs/plugins.json, outside every project, with the sha256 of each file Python could import
from the plugin's folder. When one of them changes, or a new one appears, the plugin waits again. Packs that ship with
memcrumbs and installed packages run without asking: installing them was the yes.

`MEMCRUMBS_ALLOW_PLUGINS=1` is for a machine with nobody at it, such as a test runner."""
import datetime as dt
import importlib.util
import json
import os
import re
import site
import sys
from pathlib import Path

from memcrumbs import project as proj
from memcrumbs.util import posix, read_text

CODE = (".py", ".pyw", ".pyc", ".pyd", ".so", ".dll", ".dylib")
SKIP = {"__pycache__", ".git", ".memcrumbs"}             # compiled copies are not read (`run_file`, `own_cache`)


class Waiting(Exception):
    """This plugin has no yes on this computer, or it changed since."""


def _store():
    return proj.USER_DIR / "plugins.json"


def _load():
    try:
        data = json.loads(read_text(_store()))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _key(path):
    return posix(os.path.normcase(str(Path(path).resolve())))


def _files(root):
    """{relative path: sha256} of what Python could import from this folder. Linked folders are followed once."""
    import hashlib                       # here, as sysconfig below: a project without plugins needs neither
    out, seen = {}, set()
    for dp, dns, fns in os.walk(root, followlinks=True):
        real = os.path.realpath(dp)
        if real in seen:
            dns[:] = []
            continue
        seen.add(real)
        dns[:] = sorted(d for d in dns if d not in SKIP)
        for f in sorted(fns):
            if f.lower().endswith(CODE):
                p = Path(dp) / f
                out[posix(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def _installed(path):
    """True for the standard library, memcrumbs itself and packages in this Python's own folders."""
    import sysconfig
    p = Path(path).resolve()
    roots = [Path(__file__).parent, sysconfig.get_path("stdlib"), sysconfig.get_path("platstdlib"),
             site.getusersitepackages(), sysconfig.get_path("purelib"), sysconfig.get_path("platlib")]
    return any(r and Path(r).resolve() in p.parents for r in roots)


def _home(module):
    """The folder a module's code comes from when that is not an installed package, else None. Only the first name is
    looked up: looking for `a.b` would already run `a`."""
    top = module.split(".")[0]
    if top in sys.modules and top not in sys.builtin_module_names:
        origin = getattr(sys.modules[top], "__file__", None)
        places = list(getattr(sys.modules[top], "__path__", []))
    else:
        spec = importlib.util.find_spec(top)
        if spec is None or spec.origin in ("built-in", "frozen"):
            return None
        origin, places = spec.origin, list(spec.submodule_search_locations or [])
    paths = [Path(p) for p in places] or ([Path(origin)] if origin else [])
    outside = [p for p in paths if not _installed(p)]
    return (outside[0] if outside[0].is_dir() else outside[0].parent) if outside else None


def target(project, spec):
    """(what the yes is given for, the folder its code lies in), or None when no yes is needed."""
    if spec.endswith(".py"):
        path = (project.dir / spec).resolve()
        return path, path.parent
    if "." not in spec and importlib.util.find_spec("memcrumbs.packs." + spec):
        return None
    home = _home(spec)
    return (home, home) if home else None


def state(project, spec):
    """(word, day, names): 'free' (needs no yes), 'missing', 'new', 'changed' (since day: the files) or 'allowed'."""
    t = target(project, spec)
    if t is None:
        return "free", None, []
    if not t[0].exists():
        return "missing", None, []
    files, rec = _files(t[1]), _load().get(_key(t[0]))
    if not isinstance(rec, dict) or not isinstance(rec.get("files"), dict):
        return "new", None, sorted(files)
    diff = sorted(f for f in set(files) | set(rec["files"]) if files.get(f) != rec["files"].get(f))
    return ("changed" if diff else "allowed"), rec.get("at"), diff or sorted(files)


def require(project, spec):
    """Raise Waiting unless this plugin may run here."""
    if os.environ.get("MEMCRUMBS_ALLOW_PLUGINS") == "1":
        return
    if state(project, spec)[0] in ("new", "changed"):
        raise Waiting("it waits for your yes on this computer: memcrumbs plugins")


def allow(project, specs):
    data = _load()
    for spec in specs:
        t = target(project, spec)
        data[_key(t[0])] = dict(at=dt.date.today().isoformat(), files=_files(t[1]))
    p = _store()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name("%s.%d.tmp" % (p.name, os.getpid()))
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def shown(spec):
    """A plugin's name comes from the project's settings: in the header it is shown only when it looks like one."""
    return spec if re.fullmatch(r"[\w./-]{1,80}", spec) else "(a plugin with an odd name)"


def waiting(project):
    return [s for s in _specs(project) if state(project, s)[0] in ("new", "changed")]


def _specs(project):
    return [str(s) for s in project.cfg.get("plugins", [])]


def command(out, project, approve=None):
    """`memcrumbs plugins`: what this project would run here. `--allow NAME|all`: the owner's yes."""
    specs, wait = _specs(project), waiting(project)
    if approve:
        from memcrumbs import review
        pick = wait if approve == "all" else [s for s in wait if s == approve]
        if approve != "all" and approve not in specs:
            raise SystemExit("memcrumbs: no plugin %r in memcrumbs.toml (it lists: %s)" % (
                approve, ", ".join(specs) or "none"))
        if not pick:
            out("nothing waits: no plugin here needs a yes")
            return 0
        review.confirm("let %s run on this computer" % ", ".join(pick), project, ("plugins", "--allow"))
        allow(project, pick)
        out.set(allowed=pick)
        out("allowed on this computer: %s (until the code changes)" % ", ".join(pick))
        return 0
    rows = [(s,) + state(project, s) for s in specs]
    out.list_key = "plugins"
    out.set(plugins=[dict(name=s, state=w, since=at, files=names) for s, w, at, names in rows])
    if not rows:
        out("no plugins in memcrumbs.toml")
    for s, word, at, names in rows:
        where = "" if word in ("free", "missing") else " in %s" % posix(target(project, s)[1])
        out("%s: %s" % (s, {
            "free": "comes with memcrumbs or an installed package: runs",
            "missing": "not found", "allowed": "allowed on %s: runs" % at,
            "new": "new on this computer, does not run yet: %s%s" % (", ".join(names), where),
            "changed": "changed since %s, does not run now: %s%s" % (at, ", ".join(names), where)}[word]))
    if wait:
        out("A plugin is code that runs with your rights at every command. Read it first; then the owner allows it: "
            "memcrumbs plugins --allow %s" % (wait[0] if len(wait) == 1 else "all (or one name)"))
    return 0


def offer(out, project, ask):
    """For `init`: say what waits, and take the yes there when someone sits at the terminal (`ask`, else None)."""
    wait = waiting(project)
    if not wait:
        return
    out("plugins: %s: code in this project that has no yes on this computer yet" % ", ".join(wait))
    if ask and ask("Did you read it, and may it run here?"):
        allow(project, wait)
        out("plugins: allowed on this computer")
    else:
        out("plugins: not run. Read them, then: memcrumbs plugins --allow all")


def own_cache():
    """Compiled copies of what plugins import are kept in the user's folder, never read from the project's: a shared
    folder could hold a compiled file that does not match its source."""
    sys.pycache_prefix = str(proj.USER_DIR / "pycache")


def run_file(path, name):
    """The module of a plugin file, compiled from the very source that was allowed."""
    ms = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(ms)
    exec(compile(Path(path).read_bytes(), str(path), "exec"), mod.__dict__)
    return mod
