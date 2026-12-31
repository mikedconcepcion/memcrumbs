"""The extras' commands, in the form of the core's (memcrumbs/commands.py)."""
from memcrumbs.command import Command, arg, one_of


def _gotcha(c):
    from memcrumbs.extras import gotcha_hits
    if c.args.hit:
        gotcha_hits.hit(c.out, c.project, c.args.hit)
    elif c.args.add:
        gotcha_hits.add(c.out, c.project, c.args.add)
    else:
        gotcha_hits.show(c.out, c.project)


def _schedule(c):
    from memcrumbs.extras import schedule
    a = c.args
    if a.action and not a.name:
        raise SystemExit("memcrumbs: schedule %s needs the skill's name" % a.action)
    if a.action == "add":
        schedule.add(c.out, c.project, a.name, a.every, a.at, a.agent, a.print_only)
    elif a.action == "remove":
        schedule.remove(c.out, c.project, a.name)
    elif a.action == "run":
        return schedule.run(c.out, c.project, a.name)
    else:
        schedule.show(c.out, c.project)


def _reference(c):
    from memcrumbs import claude_settings
    from memcrumbs.extras import reference
    a = c.args
    claude_settings.owner_gate(c.project, a)            # set and reflect are the owner's decision
    if a.action == "set" and a.value:
        reference.set_(c.out, a.value)
    elif a.action == "reflect" and a.value in ("on", "off"):
        reference.reflect_switch(c.out, a.value == "on")
    elif a.action in ("set", "reflect"):
        raise SystemExit("memcrumbs: reference set default|PATH|software|agile|lean · reference reflect on|off")
    elif a.action:
        getattr(reference, a.action)(c.out)
    else:
        reference.show(c.out)


def _reflect(c):
    from memcrumbs.extras import reflect
    reflect.command(c.out)


def _skills(c):
    from memcrumbs.extras import skill_use
    skill_use.command(c.out, c.project, c.args.page, c.args.days)


def _suggest(c):
    from memcrumbs.extras import suggest
    return suggest.command(c.out, c.project, c.api, c.args)


def _dashboard(c):
    from memcrumbs.extras import dashboard
    dashboard.write(c.out, c.project, c.api, c.args.open)


COMMANDS = (
    Command("gotcha", "count a known trap's repeats: --add a first bite, --hit a repeat; alone, the counts", _gotcha, (
        one_of(arg("--hit", metavar="WORDS", help="words of the gotcha line that bit again"),
               arg("--add", metavar="LINE", help="a trap that bit for the first time: a new line under ## More")),),
        daily=True, after="sym"),
    Command("schedule", "routine skills in the OS scheduler: list; add/remove (the owner's decision); run", _schedule, (
        arg("action", nargs="?", choices=("add", "remove", "run")),
        arg("name", nargs="?", help="the skill (its folder name in .claude/skills)"),
        arg("--every", help="daily, weekdays, weekly[:mon], or Nd (2-30); default: the routine seen"),
        arg("--at", default="09:00", help="HH:MM (default 09:00)"),
        arg("--agent", action="store_true", help="no run script: each run is a Claude Code session (tokens)"),
        arg("--print", dest="print_only", action="store_true", help="only print the command to run by hand")),
        after="log"),
    Command("reference", "your development reference (machine-wide, optional): set default|PATH|software|agile|lean, "
            "reflect on|off, refresh, skip, off", _reference, (
                arg("action", nargs="?", choices=("set", "reflect", "refresh", "skip", "off")),
                arg("value", nargs="?", help="set: a folder or a starter; reflect: on or off")),
            project=False, after="schedule"),
    Command("reflect", "how the work goes across your projects, counted (opt-in: memcrumbs reference reflect on)",
            _reflect, project=False, after="reference"),
    Command("skills", "the project's skills: uses in the last 30 days, the last use, the last note", _skills, (
        arg("--page", action="store_true", help="also keep the table in the wiki page skills.md"),
        arg("--days", type=int, default=30)), after="reflect"),
    Command("suggest", "offers with evidence: duplicates, missing links, big pages, guards, gaps; apply on a yes", _suggest, (
        arg("action", nargs="?", choices=("show", "apply", "undo", "dismiss")),
        arg("id", nargs="?"),
        arg("--kind", help="comma list of kinds (list), or the kind to apply as a batch"),
        arg("--for", dest="period", help="dismiss for a period, e.g. 14d (default 14d)"),
        arg("--never", action="store_true", help="dismiss for good"),
        arg("--outside-wiki", action="store_true", help="apply a patch that writes outside the wiki"),
        arg("--allow-destructive", action="store_true", help="apply a destructive patch"),
        arg("--name", help="skill suggestions: the skill's name"),
        arg("--owner-only", action="store_true", help="skill suggestions: only the owner can start it"),
        arg("--agent-may-use", action="store_true", help="skill suggestions: the agent may start it too"),
        arg("--deny", action="store_true",
            help="guard suggestions: refuse the command instead of asking (the owner's choice)")), after="verify"),
    Command("dashboard", "write a static HTML dashboard (health, freshness, usage, refresh control)", _dashboard, (
        arg("--open", action="store_true", help="open it in the browser"),), daily=True, after="plan"),
)
