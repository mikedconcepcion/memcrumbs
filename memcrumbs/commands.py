"""The core's commands: one entry for each, with what it takes, what it needs and what runs it (docs/cli.md). The table
is frozen under semver from 1.0. What a command does lives in its own module, imported when the command runs."""
import os
import sys
import time

from memcrumbs import extend, project as proj
from memcrumbs.command import Command, arg, merge


def kinds(s):
    return [k.strip() for k in s.split(",") if k.strip()] if s else None


# --- look up

def _find(c):
    from memcrumbs import cmd_read
    q = " ".join(c.args.query)
    if c.args.explain:
        cmd_read.explain(c.out, c.store, q)
    cmd_read.find(c.out, c.project, c.store, q, kinds(c.args.kind), c.args.n)


def _page(c):
    from memcrumbs import cmd_read
    cmd_read.page(c.out, c.project, c.store, c.args.name, c.args.section, c.args.full)


def _outline(c):
    from memcrumbs import cmd_read, index
    a, p = c.args, c.project
    cmd_read.outline(c.out, a.path, kinds(a.kinds), a.grep, a.depth, p.blocked if p else proj.is_blocked, index.cited(p))


def _fact(c):
    from memcrumbs import facts
    return facts.command(c.out, c.project, c.args.key)


def _about(c):
    from memcrumbs import cmd_read
    cmd_read.about(c.out, c.project, c.store, c.args.path, c.args.full)


def _sym(c):
    from memcrumbs import cmd_read
    cmd_read.sym(c.out, c.project, c.store, c.args.name, c.args.path_like, c.args.body, c.args.n)


def _status(c):
    """The header reads the index without migrating it or waiting on a writer: a session never blocks on it."""
    from memcrumbs import engines, header
    seen = engines.peek(c.project)
    if seen == "version":                                 # a new project: not an error
        counts, stale, unreviewed = (0, 0), None, 0       # "index builds on the first lookup"
    elif seen is None:
        counts, stale, unreviewed = None, "not built, busy or unreadable", 0
    else:
        counts, stale, unreviewed = seen[:2], None, seen[2]
    header.status(c.out, c.project, c.api, counts, stale, unreviewed)


# --- record and curate

def _log(c):
    from memcrumbs import cmd_write
    cmd_write.log(c.out, c.project, " ".join(c.args.text), c.args.tag, c.args.skill)


def _decision(c):
    from memcrumbs import curate
    a = c.args
    curate.decision(c.out, c.project, a.title, a.status, a.why, a.tag, a.considered, a.evidence, a.revisit_if)


def _incident(c):
    from memcrumbs import curate
    a = c.args
    curate.incident(c.out, c.project, a.title, a.cause, a.fix, a.tag, a.symptom, a.guard, a.lucky)


def _verify(c):
    from memcrumbs import curate
    curate.verify(c.out, c.project, c.args.page, c.args.date)


def _rule(c):
    from memcrumbs import curate
    curate.rule(c.out, c.project, " ".join(c.args.text))


def _supersede(c):
    from memcrumbs import curate
    curate.supersede(c.out, c.project, c.args.page, c.args.by)


# --- the owner's decisions, and the state of the wiki

def _review(c):
    from memcrumbs import review
    return review.command(c.out, c.project, c.args.approve, c.args.kept)


def _quarantine(c):
    from memcrumbs import review
    review.quarantine(c.out, c.project, c.args.page, c.args.lift)


def _plugins(c):
    from memcrumbs import plugin_trust
    return plugin_trust.command(c.out, c.project, c.args.allow)


def _check(c):
    from memcrumbs import lint
    a = c.args
    return lint.check(c.out, c.project, c.api, a.baseline, a.all, a.strict, a.dupes)


def _plan(c):
    from memcrumbs import plan
    a = c.args
    plan.show(c.out, c.project, a.approve, a.budget, a.clear, a.action == "next")


def _bench(c):
    from memcrumbs import bench, index
    a = c.args
    if a.add:
        bench.add(c.out, c.project, a.add, a.expect, a.category)
    elif a.expect_add:
        bench.expect_add(c.out, c.project, *a.expect_add)
    else:
        with index.fresh(c.project, c.api) as (store, did):
            if "skipped" in did:
                c.out("(%s)" % did["skipped"])
            return bench.report(c.out, c.project, store, a.questions, a.min_recall3, a.k)


# --- the index and the install

def _index(c):
    from memcrumbs import index
    t0 = time.time()
    with index.fresh(c.project, c.api, force=c.args.full, wait=30) as (store, did):
        counts = _counts(c, store, did)
        c.out("refreshed in %.1fs: %s" % (time.time() - t0, ", ".join("%s %s" % kv for kv in did.items()) or "nothing due"))
        c.out(counts)


def _stats(c):
    from memcrumbs import index, usage
    with index.fresh(c.project, c.api) as (store, did):
        c.out(_counts(c, store, did))
        if c.args.usage:
            usage.report(c.out, c.project)


def _counts(c, store, did):
    from memcrumbs import engines
    docs, nsym, nfiles = store.counts()
    c.out.set(refreshed=did, files=nfiles, docs=docs, symbols=nsym)
    engine = engines.NAMES[engines.choose(c.project).name]
    c.out.set(engine=engine)
    return "files %d · docs %s · symbols %d · index in %s" % (nfiles, dict(sorted(docs.items())), nsym, engine)


def _update(c):
    from memcrumbs import update
    chosen = getattr(c.args, "project", None) or os.environ.get("MEMCRUMBS_PROJECT")
    return update.command(c.out, c.args, [proj.resolve(chosen)] if chosen else proj.all_projects())


def _scan(c):
    from memcrumbs import cmd_write
    from memcrumbs.redact import Redactor
    name = getattr(c.args, "project", None)
    redact = proj.resolve(name).redact if name or os.environ.get("MEMCRUMBS_PROJECT") else (
        c.project.redact if c.project else Redactor())
    return cmd_write.scan(c.out, redact, c.args.path)


def _doctor(c):
    from memcrumbs import doctor
    return doctor.run(c.out, c.project, c.api, c.args.share)


def _template(c):
    from memcrumbs import cmd_setup
    cmd_setup.template(c.out)


def _guide(c):
    from memcrumbs import cmd_setup
    cmd_setup.guide(c.out, c.args.topic)


def _secret_add(c):
    import getpass
    from memcrumbs import writeset
    from memcrumbs.redact import secret_hash
    v = getpass.getpass("secret (not echoed): ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\r\n")
    if len(v) < 4:
        raise SystemExit("too short")
    deny = c.project.home / "secrets.deny"
    writeset.append_text(c.project, deny, secret_hash(v) + "\n")
    c.out("added (hash only) -> %s" % deny)


def _init(c):
    from memcrumbs import setup_repo
    return setup_repo.init(c.out, c.args)


def _share(c):
    from memcrumbs import share
    return share.share(c.out, c.project, c.args)


def _join(c):
    from memcrumbs import share
    return share.join(c.out, c.args)


def _merge(c):
    from memcrumbs import merge_pages
    return merge_pages.files(c.args.base, c.args.ours, c.args.theirs)


def _wire(c):
    from memcrumbs import wire
    a = c.args
    wire.wire(c.out, c.project, a.repo, kinds(a.target), a.apply, a.remove, a.user_skill, a.allow)


CORE = (
    Command("find", "search the wiki, docs and code; ranked hits with path:line, age and status", _find, (
        arg("query", nargs="+"),
        arg("-k", "--kind", help="comma list: wiki (all wiki kinds), runbook, decision, incident, journal, "
                                 "doc, research, memory, code, bug, legacy, log"),
        arg("-n", type=int, default=8),
        arg("--explain", action="store_true", help="show how the query was read: terms, synonyms, intent")), index=True),
    Command("page", "a wiki page (a table of contents if long) or one section", _page, (
        arg("name"), arg("section", nargs="?")), index=True),
    Command("outline", "symbols + line ranges of a code/markdown file (or list a folder)", _outline, (
        arg("path"), arg("--kinds", help="e.g. def,class or input"), arg("--grep"),
        arg("--depth", type=int, default=9)), project=False),
    Command("fact", "a registered current value with its source and age (wiki/facts.md); no key lists all", _fact, (
        arg("key", nargs="?"),)),
    Command("about", "what the wiki records about a file: decisions with verdicts, incidents, gotchas", _about, (
        arg("path"),), index=True),
    Command("sym", "where a function/class/input is defined", _sym, (
        arg("name"), arg("--in", dest="path_like"),
        arg("--body", action="store_true", help="print the first match's source"),
        arg("-n", type=int, default=10)), index=True),
    Command("log", "append a dated line to the wiki journal", _log, (
        arg("text", nargs="+"), arg("--tag"),
        arg("--skill", metavar="NAME", help="the note a skill leaves when it is used (memcrumbs skills counts it)")),
        daily=True),
    Command("decision", "capture a decision or research verdict with a status", _decision, (
        arg("title"), arg("--status", required=True, choices=("accepted", "rejected", "parked", "superseded")),
        arg("--why", default=""), arg("--tag", action="append", default=[]),
        arg("--considered", default="", help="the options weighed, separated by ';'"),
        arg("--evidence", default="", help="the numbers behind the verdict, and where they came from"),
        arg("--revisit-if", default="", help="what would reopen this decision")), daily=True),
    Command("incident", "capture an incident: what you saw, root cause, fix, the guard against a repeat", _incident, (
        arg("title"), arg("--cause", default=""), arg("--fix", default=""), arg("--tag", action="append", default=[]),
        arg("--symptom", default="", help="what someone sees first, in their words (searched like the title)"),
        arg("--guard", default="", help="the check or rule that stops it recurring"),
        arg("--lucky", default="", help="where we got lucky (optional)")), daily=True),
    Command("verify", "set a page's verified date (after re-checking its facts)", _verify, (
        arg("page"), arg("--date", help="YYYY-MM-DD (default today)")), daily=True),
    Command("rule", "add a standing rule to rules.md ## Top (it waits for the owner's review)", _rule, (
        arg("text", nargs="+"),)),
    Command("review", "what waits for the owner's review: new header lines, agent-written pages", _review, (
        arg("--approve", metavar="IDS", help="all, kept, or ids from the list (refused inside an agent shell)"),
        arg("--kept", action="store_true", help="list the header lines kept without review at the upgrade"))),
    Command("quarantine", "keep a page on disk but out of the index and the header", _quarantine, (
        arg("page"), arg("--lift", action="store_true", help="put it back (refused inside an agent shell)"))),
    Command("plugins", "the project's plugins, and which wait for the owner's yes on this computer", _plugins, (
        arg("--allow", metavar="NAME", help="all, or one name: let it run here (the owner's decision)"),)),
    Command("supersede", "mark a page superseded (it ranks below current pages)", _supersede, (
        arg("page"), arg("--by", help="the page that replaces it")), daily=True),
    Command("check", "lint the wiki (+ plugin checks); exit 1 on errors", _check, (
        arg("--baseline", action="store_true", help="record today's findings; later runs list only new ones"),
        arg("--all", action="store_true", help="list baselined findings too"),
        arg("--strict", action="store_true", help="exit 1 on new warnings as well"),
        arg("--dupes", action="store_true", help="also list near-duplicate pages")), daily=True),
    Command("update", "upgrade memcrumbs from PyPI, then re-index and refresh what wire installed", _update, (
        arg("--check", action="store_true", help="only say whether a newer release exists"),
        arg("--no-wire", action="store_true", help="do not refresh the CLAUDE.md block, skill and allow rules")),
        project=False),
    Command("scan", "secret-scan a folder, file, sdist or wheel; exit 1 on hits", _scan, (
        arg("path", nargs="?", default="."),), project=False),
    Command("status", "the session header", _status, (
        arg("--hook", action="store_true", help="SessionStart mode: never fails, never blocks"),)),
    Command("index", "refresh the index (--full re-parses every file)", _index, daily=True),
    Command("stats", "index counts", _stats, (
        arg("--usage", action="store_true", help="output size and latency per command (no content logged)"),)),
    Command("bench", "recall@k, tokens and latency on a question file (default: wiki/bench.toml)", _bench, (
        arg("questions", nargs="?"), arg("--min-recall3", type=float, help="exit 1 if recall@3 is below this"),
        arg("-k", type=int, default=8, help="hits per question"),
        arg("--add", metavar="QUESTION", help="record a question the wiki should answer (wiki/bench.toml)"),
        arg("--expect", action="append", default=[], help="with --add: the page or file that answers it"),
        arg("--category", default="", help="with --add"),
        arg("--expect-add", nargs=2, metavar=("ID", "PAGE"),
            help="add a page to a question's expect (a newer page that answers it better)"))),
    Command("plan", "wiki refresh plan: what needs an agent, why, est. tokens; approve with a budget", _plan, (
        arg("action", nargs="?", choices=("next",), help="next: the next approved page (for the agent)"),
        arg("--approve", metavar="PAGES", help="comma list of pages, top:N or all"),
        arg("--budget", type=int, help="est. token budget for the approved refresh"),
        arg("--clear", action="store_true", help="forget approvals"))),
    Command("doctor", "check the install, config, plugins, index and the wired hook", _doctor, (
        arg("--share", action="store_true", help="a content-free summary that is safe to share"),), daily=True),
    Command("template", "print the wiki page skeleton", _template, project=False),
    Command("guide", "what the skill leaves out: writing the wiki, a first run, the labels, more commands", _guide, (
        arg("topic", nargs="?", default="wiki", choices=("wiki", "start", "labels", "more")),), project=False),
    Command("secret-add", "add a secret to the redaction list (stored only as a sha256 hash)", _secret_add),
    Command("init", "set up the repo you are in: project, index, Claude Code wiring (asks once), doctor", _init, (
        arg("name", nargs="?", help="project name (default: the repo folder's name)"),
        arg("--repo", action="append", default=[], help="the repo (default: the git root of this folder)"),
        arg("--title"),
        arg("--yes", action="store_true", help="wire without asking (an agent passes it after the owner's yes)"),
        arg("--no-wire", action="store_true", help="create and index only"),
        arg("--remove", action="store_true",
            help="take the wiring out of every repo the project wired, byte for byte; the wiki is kept"),
        arg("--delete-wiki", action="store_true", help="with --remove: delete the project folder too")), project=False),
    Command("share", "move the wiki into a Git repository, so that others can join it (asks first)", _share, (
        arg("--to", metavar="FOLDER", help="a new folder in a Git repository"),
        arg("--yes", action="store_true", help="do not ask (an agent passes it after the owner's yes)"),
        arg("--undo", action="store_true", help="put everything back as it was"))),
    Command("join", "use a wiki that somebody shares, from your clone (asks first)", _join, (
        arg("folder"),
        arg("--code", action="append", default=[], metavar="PATH", help="where the code is on this computer"),
        arg("--yes", action="store_true", help="do not ask (an agent passes it after the owner's yes)"),
        arg("--no-wire", action="store_true", help="join and index only"),
        arg("--undo", action="store_true", help="leave: take out what joining added on this computer")), project=False),
    Command("merge", "merge two people's changes of one page (Git calls it in a shared wiki)", _merge, (
        arg("base"), arg("ours"), arg("theirs")), project=False),
    Command("wire", "connect a repo to an agent (dry run unless --apply)", _wire, (
        arg("--repo"), arg("--target", default="claude", help="comma list: claude, agents"),
        arg("--apply", action="store_true"),
        arg("--remove", action="store_true", help="take out exactly what wire added"),
        arg("--user-skill", action="store_true", help="the skill goes to ~/.claude/skills"),
        arg("--allow", action="store_true", help="allow the read-only lookups (find, page, outline, sym, "
                                                 "status) without approval, for Bash and PowerShell"))),
)


def table():
    """{name: Command}: the core's commands, with the extras' where the extras are there."""
    return merge(CORE, extend.commands())
