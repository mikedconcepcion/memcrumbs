# memcrumbs

**Project memory that tells your coding agent how old a fact is, where it came from, and when it may be wrong.**

![A coding agent is asked to retry failed card payments by itself. It looks the idea up with memcrumbs, which answers
REJECTED on 2026-04-20, and it advises against it, with the reasons.](https://raw.githubusercontent.com/mikedconcepcion/memcrumbs/main/docs/demo.svg)

*A Claude Code session, shortened, in the invented pottery studio of `bench/kiln`. The question says nothing of an
earlier decision or of memcrumbs.*

Your agent starts every session knowing nothing about your project. It searches, opens files, and works out again
what it worked out last week. Then it suggests retrying failed card payments, which you tried in April and dropped.

Notes help until they go out of date. An agent that reads an old runbook believes it, because nothing on the page says
that the code behind it changed two months ago.

memcrumbs keeps a small wiki for each project, in plain Markdown, and answers from it in a few hundred tokens. Every
answer names its file and line and the day it was last checked, and carries a warning when the code it describes has
changed since.

## Start

In Claude Code, on a computer with Python 3.11 or newer:

```text
/plugin install memcrumbs --marketplace mikedconcepcion/memcrumbs
/memcrumbs:setup
```

The first line brings the command, the skills and the opening text of each session. The second makes the wiki for the
repository you are in, and asks before it changes a file there. If Claude Code doesn't know it yet, type
`/reload-plugins` first.

With any other agent, or when you want the command in your own terminal too:

```bash
pip install memcrumbs
cd /code/myapp && memcrumbs init      # asks before it changes your agent's setup
```

Either way your docs and code are indexed at once, so `find` answers from the first minute, before you write a page.

## What an answer looks like

```text
$ memcrumbs find "retry failed card payments"
[dec ] Auto-retry failed card payments › Question — wiki/decisions/2026-04-20-….md:13 · v110d STALE REJECTED
## Question
Should the booking app silently retry a failed charge so fewer customers abandon checkout?
…
## Verdict
Rejected on 2026-04-20. A failed charge shows the customer a clear message and a button to try again.
## Why
Retries caused the [[2026-04-02-double-charge-on-retry]] incident and cost refunds. Only 3 of 31 failures were
transient. The customer must be the one to press retry. See [[payments]].
[wiki] Payments › Payments — wiki/components/payments.md:10 · v91d STALE SRC-CHANGED 82d
```

You tried it, the answer was no, and the reason is there to argue with. The page about payments was last checked 91 days
ago and its code changed 82 days ago, so the agent knows to look before it trusts that page. (Shortened; the same studio.)

We tried it without a single page too, on
[httpx](https://github.com/mikedconcepcion/memcrumbs/tree/main/bench/httpx) with 32 questions, written by an
agent that never saw how the search works. The right place was among the first three answers for 24 of them, at about
400 tokens an answer.

## What it does

- **Puts your rules first.** Each session opens with your standing rules, the project's map and its worst traps, in
  under 1,000 tokens.
- **Remembers what you decided against.** Decisions, incidents and runbooks are pages with a status, so a rejected idea
  comes back marked `REJECTED` instead of coming back as a new idea.
- **Says when it may be wrong.** `STALE` means nobody has checked the page for a while. `SRC-CHANGED` means the code it
  cites has changed since somebody did.
- **Speaks up before an edit.** `memcrumbs about payments.py` lists the decisions and incidents that cite the file.
- **Waits for your yes.** A rule your agent writes reaches the next session only after you approve it.
- **Keeps secrets out.** Everything it indexes or prints passes a filter for keys and passwords. No filter catches all of
  them, and [SECURITY.md](https://github.com/mikedconcepcion/memcrumbs/blob/main/SECURITY.md) says what this one misses.

## Who it is for

You, if you work with a coding agent on a project that will outlive this week. Claude Code has the plugin. Any other
agent that can run a command can use memcrumbs through an `AGENTS.md` block (`memcrumbs wire --target agents --apply`).

It will not record your conversations. You or your agent write down what is worth keeping, a line at a time, and that is
why the answers stay short:

```bash
memcrumbs log "rotated the API key"
memcrumbs decision "Move bookings to Postgres" --status rejected --why "too much to run for our size"
memcrumbs incident "Nightly task died" --symptom "no reports since Tuesday" --cause "task time limit"
```

## What it costs you

No service, no account, no model calls. memcrumbs sends nothing about your project anywhere; it goes online to ask PyPI
for a new release, when you run `memcrumbs update` or have turned that notice on. The Claude Code plugin never goes
online, because Claude Code updates it. Both need Python and no other package.
Your wiki is a folder of Markdown files, so you can read it, edit it, keep it in Git, and still have all of it on the day
you stop using memcrumbs.

In the Claude Code plugin the index beside it is SQLite, which comes with Python, and every file of the plugin can be
read. In the package from pip a small program keeps the index,
[CuttleSearch](https://github.com/mikedconcepcion/CuttleSearch) with
[CuttleDB](https://github.com/mikedconcepcion/CuttleDB), on Windows and Linux (x64). It runs only while a command runs
and is not signed. Where there is none, or your computer refuses it, memcrumbs uses SQLite there too and gives the same
answers.

## Read more

- [Setting up a project](https://github.com/mikedconcepcion/memcrumbs/blob/main/docs/adopting.md) and
  [writing good crumbs](https://github.com/mikedconcepcion/memcrumbs/blob/main/docs/writing-crumbs.md)
- [Sharing a wiki](https://github.com/mikedconcepcion/memcrumbs/blob/main/docs/sharing.md) with the people you work with,
  through a Git repository
- [Every command](https://github.com/mikedconcepcion/memcrumbs/blob/main/docs/cli.md),
  [settings](https://github.com/mikedconcepcion/memcrumbs/blob/main/docs/config.md) and
  [plugins](https://github.com/mikedconcepcion/memcrumbs/blob/main/docs/plugins.md)
- [What we measured](https://github.com/mikedconcepcion/memcrumbs/blob/main/docs/measured.md), and what we have not yet
- [Reporting a bug or helping out](https://github.com/mikedconcepcion/memcrumbs/blob/main/CONTRIBUTING.md), and
  [what changed](https://github.com/mikedconcepcion/memcrumbs/blob/main/CHANGELOG.md)

Alpha: we use it every day, and the commands may still change before 1.0.
[Apache-2.0](https://github.com/mikedconcepcion/memcrumbs/blob/main/LICENSE).
