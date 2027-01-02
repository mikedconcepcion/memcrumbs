"""memcrumbs command line: resolve the project, open the index, run one command through `Out`."""
import argparse
import sys
from pathlib import Path

from memcrumbs import __version__, installed, project as proj
from memcrumbs.util import utf8_stdout

LOOKUPS = ("find", "page", "about", "sym")               # the commands with `index`


def _quiet_project(name):
    try:
        return proj.resolve(name)
    except SystemExit:
        return None


def _json_error(out, e):
    if out.json and isinstance(e.code, str):
        out.set(error=e.code.removeprefix("memcrumbs: "))


def _daily(project, api):
    """After the output, so that the daily scans never delay a lookup."""
    from memcrumbs import extend, lint, update
    lint.maybe_check(project)                # the daily secret check: its count reaches the header
    update.maybe_check(project)              # opt-in ([update] notify): at most once a day
    extend.tell("daily", project, api)


def _on_the_index(command, call):
    """If the program behind the engine ends on the way, the lookup is made again, on the engine that needs none; if a
    file of the index turns out to be damaged, on an index made anew."""
    from memcrumbs import index
    from memcrumbs.engine import EngineFailed, IndexBroken
    for again in (False, True):
        try:
            with index.fresh(call.project, call.api) as (call.store, did):
                if "skipped" in did:
                    call.out("(%s)" % did["skipped"])
                return command.run(call)
        except (EngineFailed, IndexBroken):
            if again:
                raise
            call.out.restart()


def run(command, args, project, api):
    """Run one command: a `Command` from the table, or None for a plugin's."""
    from memcrumbs import claude_settings
    from memcrumbs.command import Call
    from memcrumbs.output import Out
    out = Out(args.cmd, project, json_mode=args.json, full=args.full)
    call = Call(out, project, api, args)
    code = None
    try:
        if command is None or command.project:
            claude_settings.owner_gate(project, args)
        if command is None:
            api.commands[args.cmd][1](project, args)
        elif command.index:
            code = _on_the_index(command, call)
        else:
            code = command.run(call)
    except SystemExit as e:
        _json_error(out, e)
        raise
    finally:
        out.close()
    if command and command.daily:
        _daily(project, api)
    return code or 0


def _main(argv):
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("-p", "--project")
    known, rest = pre.parse_known_args(argv)
    first = next((a for a in rest if not a.startswith("-")), None)
    project = _quiet_project(known.project) if first not in ("init", "join", "merge", "template", None) else None
    if not project or first not in LOOKUPS:
        return _command(argv, rest, project)
    from memcrumbs import engines
    engines.start_early(project)
    try:
        return _command(argv, rest, project)
    finally:
        engines.end_early(project)


def _command(argv, rest, project):
    """What a command needs is loaded here and not at the top: by now the program of a lookup's index is starting."""
    from memcrumbs import commands, plugins
    from memcrumbs.command import build_parser, parse
    api = plugins.load(project) if project else None
    table = commands.table()
    args = parse(argv, rest, table, api.commands if api else None, api.errors if api else None)
    if args.version:
        print("memcrumbs %s" % __version__)
        return 0
    if not args.cmd:
        build_parser(table.values()).print_help()
        return 2
    command, name = table.get(args.cmd), getattr(args, "project", None)
    if (command is None or command.project) and (
            project is None or (name and name not in (project.name, project.home.name))):
        project = proj.resolve(name)
        api = plugins.load(project)
    return run(command, args, project, api)


def main(argv=None):
    utf8_stdout()
    argv = sys.argv[1:] if argv is None else argv
    hook = "status" in argv and "--hook" in argv
    try:
        if argv == ["status", "--hook"] and installed.as_plugin():      # the plugin's own hook: it runs everywhere
            said = installed.instead_of_header(Path.cwd())
            if said is not None:
                print(said, end="\n" if said else "")
                return
        code = _main(argv)
    except SystemExit as e:
        if hook and e.code not in (0, None):          # a SessionStart hook never fails the session
            print("memcrumbs: no header (%s)" % (e.code if isinstance(e.code, str) else "error"))
            sys.exit(0)
        raise
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:
        if hook:
            print("memcrumbs: header unavailable (%s); run memcrumbs status" % type(e).__name__)
            sys.exit(0)
        if isinstance(e, OSError):                    # disk full, a locked file, no permission: one line, exit 1
            sys.exit("memcrumbs: %s" % e)
        raise
    if code:
        sys.exit(code)


if __name__ == "__main__":
    main()
