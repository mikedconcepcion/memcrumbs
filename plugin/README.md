# memcrumbs for Claude Code

**Project memory that tells your coding agent how old a fact is, where it came from, and when it may be wrong.**

Your agent suggests retrying failed card payments, which you tried in April and dropped. memcrumbs keeps a small wiki for
each project, in plain Markdown, with your rules, decisions, past incidents and runbooks. The agent asks it before it digs,
and gets back a short answer with its file, the day it was last checked, and a mark such as `REJECTED` or `STALE`.

```text
/plugin install memcrumbs --marketplace mikedconcepcion/memcrumbs
/memcrumbs:setup
```

You need Python 3.11 or newer. Setup makes the wiki for the repository you are in and then asks you before it changes a file
there. After that you work as before, and the agent looks things up when a question comes up.

## What the plugin adds

- **The `memcrumbs` command**, which Claude can run. `memcrumbs find "deploy rollback"` searches the wiki, your documents and
  your code.
- **A text at the start of each session**, in 1,000 tokens at most: your standing rules, a map of the project and its worst
  traps. In a Git repository without a wiki it is one line that says how to set one up, and outside of Git there is none.
- **Three skills.** `/memcrumbs:setup` sets a repository up. `/memcrumbs:memcrumbs-review` takes you through the rules and
  pages that wait for your yes. The third tells Claude how to look things up and write them down.

## What it reads, writes and sends

It sends nothing. The plugin never goes online and makes no model calls, and there is no account and no service.

- **It writes** the wiki and its index to `~/.memcrumbs/` in your home folder. In your repository, after your yes, it adds a
  marked block to `CLAUDE.md` and rules to `.claude/settings.json`. Some of these rules let Claude run the lookups
  without asking you. The others make Claude Code ask you before each command that approves something in your name.
  When you choose a way of working for your agent, it keeps that as a small skill in `~/.claude/skills/`.
- **It reads** the repositories you set up, to index their documents and code. Everything it indexes or prints passes a filter
  for keys and passwords, and no filter catches all of them.
- **It looks at Claude Code's own files** for its suggestions: your settings, your skills, and the memory notes Claude keeps
  for the project, to find what the wiki already holds. It changes none of them before you say yes to that one change.
- **It reads your Claude Code transcripts only if you turn that on**, with `transcripts = true` under `[suggest]` in the
  project's `memcrumbs.toml`, or with `memcrumbs reference reflect on`. It then counts the work you repeat, and the counts
  stay on your computer.
- **It runs** Python from your computer, and Git to see what has changed. Python files that a project brings along run only
  after you have allowed them with `memcrumbs plugins --allow`.

`memcrumbs init --remove` gives every file in your repository back byte for byte and keeps the wiki. The wiki is a folder of
Markdown files, so it stays readable after you uninstall the plugin.

## Good to know

Claude Code updates the plugin: `claude plugin update memcrumbs@memcrumbs`. On Windows the text at the start of a session
needs [Git for Windows](https://git-scm.com/download/win); without it the command still works.

If you also have memcrumbs from pip, both use the same wikis, and a session opens with the text once.

Every file in this folder can be read, and the index is the SQLite that comes with Python. The
[package from pip](https://pypi.org/project/memcrumbs/) is the same program for your own terminal and for other agents.

The [guide](https://mikedconcepcion.github.io/memcrumbs/), the
[source code](https://github.com/mikedconcepcion/memcrumbs) and the place to
[report a bug](https://github.com/mikedconcepcion/memcrumbs/issues) are public. Licence:
[Apache-2.0](https://github.com/mikedconcepcion/memcrumbs/blob/main/LICENSE).
