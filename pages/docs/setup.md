# Setting up a project

Two commands set up a repository, and the rest of this page is for the week after. You can follow it yourself or give it to
your coding agent. Steps marked **(ask the owner)** change the computer or how the agent works, so an agent should have your
yes before it takes them.

## In two commands (ask the owner)

In Claude Code, with Python 3.11 or newer on the computer:

```text
/plugin install memcrumbs --marketplace mikedconcepcion/memcrumbs
/memcrumbs:setup
```

With any other agent, or to have the command in your own terminal:

```bash
pip install memcrumbs
cd /code/myapp && memcrumbs init
```

`/memcrumbs:setup` has Claude run `memcrumbs init` for you, so both ways do the same.

`init` names the project after the repository, writes a starter wiki with a map drafted from your README and folders, and
indexes your code and documents. It then lists what it would add to Claude Code's setup and does that after one yes. At the
end it checks the whole of it with `memcrumbs doctor`.

An agent has no terminal to answer in, so there `init` stops before the wiring and shows the list. After your yes it runs
`memcrumbs init --yes`.

You can take it back. `memcrumbs init --remove` returns every file it changed in your repository to what it was, byte for
byte, and keeps the wiki. Running `init` again repairs and upgrades.

The wiki and its settings are yours and never lie in the memcrumbs package. They are in `~/.memcrumbs/projects/<name>/`, or
where [you say](https://mikedconcepcion.github.io/memcrumbs/docs/config.md#where-projects-live).

### The plugin or the package?

They are the same program and use the same wikis, and you can have both.

| | Claude Code plugin | `pip install memcrumbs` |
|---|---|---|
| For | Claude Code | Claude Code, other agents, your own terminal |
| In your repository | a block in `CLAUDE.md`, rules in `.claude/settings.json` | these, and a session hook and two skills |
| The review | `/memcrumbs:memcrumbs-review` | `/memcrumbs-review` |
| Skill offers from your transcripts | off until you [turn them on](https://mikedconcepcion.github.io/memcrumbs/docs/config.md) | part of the question `init` asks |
| The index | SQLite | CuttleSearch with CuttleDB where its program runs, else SQLite |
| Updates | by Claude Code | `memcrumbs update` |

Claude Code before version 2.1.275 takes two lines for the install: `/plugin marketplace add mikedconcepcion/memcrumbs`,
then `/plugin install memcrumbs@memcrumbs`. On Windows the text at the start of a session needs
[Git for Windows](https://git-scm.com/download/win).

## The first pages

Three short pages do most of the work, because every session starts with their top part. If you have ten minutes, spend them
here.

- **`rules.md`, under `## Top`:** what needs your approval and what is never done, a line each. "Ask the owner before
  deploying to production."
- **`gotchas.md`, under `## Top`:** the traps that have already cost you a day, worst first.
- **`index.md`, under `## Map`:** where things are, a line for each area, with links like `[[payments]]`.

Your agent can draft them from what the repository already says. Ask it to, and it brings you each line before any of them
counts. [Writing good crumbs](https://mikedconcepcion.github.io/memcrumbs/docs/writing.md) shows how to write pages that are found and stay true.

## From day to day

Write things down as they happen, one line at a time, or let the agent do it.

```bash
memcrumbs log "deployed api 2.4 to staging" --tag deploy
memcrumbs decision "Move bookings to Postgres" --status rejected --why "too much to run for our size"
memcrumbs incident "Nightly task died" --symptom "no reports since Tuesday" --cause "task time limit"
```

A rule or a trap that the agent wrote waits until you have seen it. Type `/memcrumbs-review` in Claude Code and it shows you
each one. Claude Code then asks you before the approval runs.

Old pages are marked and stay where they are. To bring them up to date costs your agent's tokens, so you choose the pages
and the budget with `memcrumbs plan`, or in the page that `memcrumbs dashboard --open` makes, and the agent stops when the
budget is used.

From time to time `memcrumbs suggest` has offers: two pages that say the same, a question the wiki keeps failing to answer,
work you repeat that could be a skill. Each shows its evidence, waits for your yes and can be undone.

## See whether lookups find the right page

Write down twenty questions from real work, each with the page that answers it.

```bash
memcrumbs bench --add "why did the nightly task stop after three days?" --expect task-time-limit
memcrumbs bench
```

`bench` tells you how many of them found their page among the first three answers and lists the others. Aim for 17 of 20. A
miss often means that the page uses other words than the person who asks. Put those words into its `summary`, a heading or
`aliases`.

## Tell it more about the project

`memcrumbs.toml` in the project's folder has the [settings](https://mikedconcepcion.github.io/memcrumbs/docs/config.md). These are the ones people change:

- `[[docs]]` adds other folders of Markdown, such as research notes. Old notes get `kind = "legacy"` and rank last.
- `[search] synonyms` lists words your team uses for the same thing, like `[["kiln", "furnace"]]`.
- `[security] secret_keys` names the settings that hold credentials in your files. Keys that end in password, secret, token
  or apikey are covered without it.
- `[security] never_index` adds files that must stay out. `.env` files and keys are out already.

Afterwards run `memcrumbs index` and `memcrumbs check`, and mend each line that begins with `E`, because that is a secret.

## Another agent, or by hand (ask the owner)

`init` connects Claude Code. For any other agent that can run a command, write a block into `AGENTS.md`:

```bash
memcrumbs wire --target agents --repo .             # shows what it would write
memcrumbs wire --target agents --repo . --apply
```

[`wire`](https://mikedconcepcion.github.io/memcrumbs/docs/cli.md#wire) without `--target` does by hand what `init` does for Claude Code.

## Upgrading (ask the owner)

```bash
memcrumbs update
```

This installs the newest release, indexes your projects again, renews the wiring and checks that memcrumbs still starts. If
pip broke it, the version you had is put back. Your wiki is never rewritten. After an upgrade by hand with pip, run
`memcrumbs update` once to finish it.

`memcrumbs update --check` only looks. With `notify = true` under `[update]` it looks once a day, and a session's opening
text has a line when there is something new.

## Something wrong?

`memcrumbs doctor` checks the install, the settings, the index and the session hook, and says how to mend what fails.

If memcrumbs no longer starts (`No module named 'memcrumbs'`), install it again with the Python it was installed with:
`python -m pip install --upgrade memcrumbs`. On Windows, `python -m memcrumbs update` works when `memcrumbs.exe` can't
replace itself.

To report a fault, attach what `memcrumbs doctor --share` prints to a
[bug report](https://github.com/mikedconcepcion/memcrumbs/issues/new/choose). It holds versions, counts and times, and no
paths, names or text of yours.
