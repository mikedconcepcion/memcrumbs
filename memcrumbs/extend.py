"""Where the extras attach. The core names a point and hands over what it has; it never names an extra, and it works the
same when the `extras` folder is not there. `memcrumbs/extras/__init__.py` says which function serves which point:

    offers(project, api)               one header line: something new to decide
    notices(project)                   header lines: a failed run, a reminder
    check(project)                     findings for `check`
    lookup(project, query, hits, n)    a `find` was answered
    read(project)                      a wiki page was read
    daily(project, api)                after a command whose speed does not matter
    doctor(project)                    [(status, name, detail, data)]
    init(out, interactive)             after `init` finished
    wiring(project)                    what the first wiring's yes also turns on, or None
    unwire(project)                    turn it off again: what was turned off, or ""

An extra is imported only when its point is reached, so a lookup does not pay for the others."""
import importlib

PACKAGE = "memcrumbs.extras"


def _load(name=""):
    """The extras package or one module of it; None when the package is not there."""
    try:
        return importlib.import_module(PACKAGE + name)
    except ModuleNotFoundError as e:
        if e.name != PACKAGE:                        # something inside it is missing: not the same as no extras
            raise
        return None


def each(point, *args):
    """What every extra at this point returns, in the order the extras list them."""
    package = _load()
    for spec in package.POINTS.get(point, ()) if package else ():
        module, fn = spec.split(":")
        yield getattr(_load("." + module), fn)(*args)


def tell(point, *args):
    """The same where nothing is expected back."""
    for _ in each(point, *args):
        pass


def commands():
    """The extras' own commands, as `command.Command` entries."""
    table = _load() and _load(".commands")
    return table.COMMANDS if table else ()
