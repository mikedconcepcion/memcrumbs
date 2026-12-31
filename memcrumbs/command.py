"""How a command is described, and the argument parser made from the descriptions."""
import argparse
import os
import sys

from memcrumbs.record import record


@record
class Command:
    name: str
    help: str
    run: object                # fn(Call) -> the exit code, or None for 0
    args: tuple = ()           # of `arg(…)` and `one_of(arg(…), …)`
    project: bool = True       # False: it also runs where no project is set up
    index: bool = False        # the index is opened and refreshed before it runs
    daily: bool = False        # the daily scans may run after it: its speed does not matter
    after: str = ""            # an extra's command: the one it follows in the help


@record
class Call:
    """What a command gets."""
    out: object
    project: object
    api: object
    args: object
    store: object = None       # for a command with `index`


def arg(*names, **kw):
    return names, kw


def one_of(*args):
    return list(args)


def merge(core, extras):
    """The core's commands with the extras' among them, each after the one it names."""
    out = list(core)
    for c in extras:
        out.insert([x.name for x in out].index(c.after) + 1, c)
    return {c.name: c for c in out}


def _columns():
    """How wide the help may be, as `shutil.get_terminal_size` finds it."""
    try:
        n = int(os.environ["COLUMNS"])
    except (KeyError, ValueError):
        n = 0
    if n <= 0:
        try:
            n = os.get_terminal_size(sys.__stdout__.fileno()).columns
        except (AttributeError, ValueError, OSError):
            n = 0
    return n or 80


class _Help(argparse.HelpFormatter):
    """argparse makes one for every argument it is told of, and without a width it loads `shutil` to ask for one."""

    def __init__(self, prog, **kw):
        super().__init__(prog, **{"width": _columns() - 2, **kw})


class _Parser(argparse.ArgumentParser):
    def __init__(self, **kw):
        super().__init__(**{"formatter_class": _Help, **kw})


def build_parser(commands, plugins=None, errors=None):
    """`commands`: the entries to offer. `plugins`: {name: (setup, run, help)} from the project's plugins; one that
    cannot be set up is skipped and named in `errors`."""
    ap = _Parser(prog="memcrumbs", description="memcrumbs: project wiki + token-efficient index")
    ap.add_argument("-p", "--project", help="project name (default: from cwd)")
    ap.add_argument("--version", action="store_true", help="print the version")
    sp = ap.add_subparsers(dest="cmd", prog=ap.prog)     # named: else a whole help text is made to find it out
    common = _Parser(add_help=False)     # accepted after the subcommand too
    common.add_argument("-p", "--project", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    common.add_argument("--json", action="store_true", help="one JSON object instead of text")
    common.add_argument("--full", action="store_true", help="lift the output cap (index: re-parse every file)")
    for c in commands:
        s = sp.add_parser(c.name, parents=[common], help=c.help)
        for a in c.args:
            to = s.add_mutually_exclusive_group() if isinstance(a, list) else s
            for names, kw in a if isinstance(a, list) else [a]:
                to.add_argument(*names, **kw)
    for name, (setup, _, hlp) in (plugins or {}).items():
        if name not in sp.choices:
            try:
                setup(sp.add_parser(name, parents=[common], help=hlp))
            except Exception as e:
                sp.choices.pop(name, None)
                if errors is not None:
                    errors.append(("command %s" % name, "%s: %s" % (type(e).__name__, str(e)[:120])))
    return ap


def parse(argv, rest, table, plugins=None, errors=None):
    """The arguments of one command line. When it starts with a known command only that command's parser is made (a
    lookup should not wait for the forty others); whatever that one cannot take goes to the whole parser, for the
    usual message. `rest`: argv without `-p NAME`."""
    if rest and rest[0] in table:
        args, left = build_parser([table[rest[0]]]).parse_known_args(argv)
        if not left:
            return args
    return build_parser(table.values(), plugins, errors).parse_args(argv)
