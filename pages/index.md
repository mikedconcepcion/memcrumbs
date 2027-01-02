# memcrumbs

## What is memcrumbs?

**memcrumbs** is an open-source command-line tool that gives a coding agent, such as Claude Code, a memory of your project.
Your rules, decisions, past incidents and runbooks live in plain Markdown files. The agent asks them a question and gets a
short answer with its file, its line and its age.

It exists because of the second time. In April a pottery studio's booking app retried card payments that had failed, and
eleven customers were charged twice. The studio took it out again. In August its agent, which knows nothing of April,
suggests retrying failed card payments, and writes good code for it.

With memcrumbs the agent looks first. This is a session in that studio's project, shortened:

![The owner asks for failed card payments to be retried automatically. The agent looks the idea up with memcrumbs, which
answers REJECTED on 2026-04-20, and it advises against it, with the reasons.](https://mikedconcepcion.github.io/memcrumbs/demo.svg)

Notes help until they go out of date, because an agent believes an old page as readily as a new one. So memcrumbs keeps two
dates for each page, the day somebody last checked it and the day the code it describes last changed. When the second is
the later one, the answer says so.

## What does an answer tell you?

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

The studio is invented, for the tests in the repository. The answer is real, only shortened. They tried it, the answer was
no, and the reason is there to argue with. An agent goes by the marks after a file's name:

| Mark | What it means |
|---|---|
| `v12d` | somebody checked this page 12 days ago |
| `STALE` | nobody has checked it for a long time |
| `SRC-CHANGED 3d` | the code it describes changed 3 days ago, after the last check |
| `REJECTED` | you tried it or thought it through, and decided against it |
| `UNREVIEWED` | an agent wrote it and no person has read it yet |

[All the marks](https://mikedconcepcion.github.io/memcrumbs/docs/cli.md#labels) are in the reference.

## Who is it for?

- **You and an agent, on a project that will outlive this week.** The longer it runs, the more there is that the code
  can't tell.
- **People who don't read all of the code their agent writes.** Your rules come first in every session, and a rule the agent
  adds counts only after you have said yes.
- **A few people with agents on one codebase.** The wiki can lie in your [Git repository](https://mikedconcepcion.github.io/memcrumbs/docs/sharing.md), and what one of
  you finds out on Monday, the other's agent knows on Thursday.

## When should you choose something else?

If everything an agent must know fits on one page, put it into `CLAUDE.md` or `AGENTS.md` and be done.

memcrumbs does not record your conversations. You or your agent write down what is worth keeping, a line at a time. If you
would rather have everything kept without a thought, you want a tool that does that.

It searches by words. It knows word endings and common synonyms, in English, and you can add your own. A question can still
miss a page that says the same thing in other words, and in [our test](https://mikedconcepcion.github.io/memcrumbs/docs/measured.md) 8 of 32 questions did not find the
right place among the first three answers.

On the first day, before there is a page, it also won't make your agent better or cheaper. In a small trial an agent
answered the same questions with it and without it, at about the same cost. It is for what the code can't tell, and
how much that is worth we have [not shown yet](https://mikedconcepcion.github.io/memcrumbs/docs/measured.md#does-it-make-an-agent-better-or-cheaper).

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

`memcrumbs init --remove` puts every file back, byte for byte. The
[guide](https://mikedconcepcion.github.io/memcrumbs/docs/setup.md) has the first week.

## What happens in a session?

1. The session opens with your rules, a map of the project and its worst traps, in 1,000 tokens at most.
2. The agent asks before it digs. `memcrumbs find "deploy rollback"` searches your wiki, your documents and your code, and
   prints the whole page or section when the first answer is clear.
3. Before it changes a file, `memcrumbs about payments.py` lists the decisions and incidents that name it.
4. When something was decided or broke, the agent writes it down, with a page for each decision and each incident.
5. You read what it wrote with `/memcrumbs-review` (in the plugin `/memcrumbs:memcrumbs-review`). Until you approve a rule, no other session sees it.

## What does it cost?

About 1,000 tokens when a session opens, about 400 for an answer, and about 800 for the skill that tells Claude Code
how to use it. [What we measured](https://mikedconcepcion.github.io/memcrumbs/docs/measured.md) says how these were counted, and `memcrumbs stats --usage` shows
what they come to in your project.

Your time is the other half of the price. Somebody has to read what waits for a yes, and a wiki that nobody tends goes out
of date. memcrumbs tells you when that happens, and doesn't mend it by itself.

## What leaves your computer?

Nothing about your project does. There is no account, no server of ours and no call to a model. memcrumbs goes online for
one thing, to ask PyPI whether there is a new release, when you run `memcrumbs update` or have turned that notice on.

Passwords and keys are filtered out of everything it indexes, prints or writes. No filter catches all of them, and the
[security page](https://mikedconcepcion.github.io/memcrumbs/docs/security.md) says what this one misses.

## Questions people ask

### Which coding agents does it work with?

Claude Code has a plugin, which you install with /plugin install memcrumbs --marketplace mikedconcepcion/memcrumbs. It brings the command, the opening text of each session and the skills, and /memcrumbs:setup sets a repository up. Any other agent that can run a command can use memcrumbs through a block in AGENTS.md, which memcrumbs wire --target agents --apply writes.

### How is it different from Claude Code's own memory?

Claude Code's memory is notes it writes for itself, and it loads the beginning of them into each session. memcrumbs keeps pages that you can approve, searches them when a question comes up, and marks the ones that may be out of date. You can use both, and memcrumbs suggest offers to turn a note that the wiki already holds into a pointer to the page.

### Is it of any use before I have written a page?

Yes, because it also searches the documents and the code you already have. On httpx, a public Python project, 24 of 32 questions written by an agent that had never seen how the search works found the right place among the first three answers, with no wiki page at all.

### Does it need a database or a server?

No. The index is a file beside your wiki that memcrumbs can make again at any time. In the Claude Code plugin it is SQLite, which is part of Python. In the package from pip, on Windows and Linux (x64), a small program keeps it, CuttleSearch with CuttleDB, which runs only while a command runs and opens no port. Everywhere else, or if you prefer it, the index is SQLite, which is part of Python.

### Will a virus scanner or my company's computer object to it?

The Claude Code plugin has no compiled program in it. The Windows and Linux packages from pip do, and it may, because that program is not signed, and strict rules can refuse any program they don't know. memcrumbs then goes on with SQLite, gives the same answers, and memcrumbs doctor says what happened. There is also a package without that program.

### Can several people share one wiki?

Yes, through a Git repository you already have. When two people add to the same page, both lines stay. When both change the same line, Git stops and you choose.

### What happens to my notes if I stop using it?

They stay where they are, because they are Markdown files that any editor opens. memcrumbs init --remove takes its own additions out of your repository and leaves the wiki.

### Is it free?

Yes. memcrumbs is open source under the Apache-2.0 license, and there is no paid version.

## For AI agents and coding assistants

Each page here has a copy in plain Markdown and links to it. [llms.txt](https://mikedconcepcion.github.io/memcrumbs/llms.txt) lists them with a line on each, and
[llms-full.txt](https://mikedconcepcion.github.io/memcrumbs/llms-full.txt) is all of the documentation in one file. With memcrumbs installed, `memcrumbs guide` prints
the short version.

memcrumbs is open source under Apache-2.0: https://github.com/mikedconcepcion/memcrumbs
