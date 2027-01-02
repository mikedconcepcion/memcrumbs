# Every command

Start with five: [`find`](#find), [`page`](#page), [`about`](#about), [`log`](#log) and [`review`](#review). The rest is
here for the day you need it.

`memcrumbs` also answers to `memcrumb`. It works out which project you mean from the folder you are in, and if you have a
single project it takes that one. Otherwise name it with `-p NAME` or in `$MEMCRUMBS_PROJECT`. In the
[Claude Code plugin](https://mikedconcepcion.github.io/memcrumbs/docs/setup.md#the-plugin-or-the-package) Claude has the same commands, and where one differs it says so
below.

Two options go with every command. `--json` prints one JSON object in place of text, and `--full` takes the limit off the
output. That limit is about 600 tokens for `find` and 2,000 for the others, counted as four characters to a token, and an
answer that was cut ends with the command that shows the rest.

| To look something up | |
|---|---|
| [`find`](#find) | search the wiki, your documents and your code |
| [`page`](#page) | read a page, or one section of it |
| [`about`](#about) | what the wiki says about a file |
| [`outline`](#outline), [`sym`](#sym) | what is in a code file, and where a function is |
| [`fact`](#fact) | one current value, such as a version or a port |
| [`status`](#status) | the text each session starts with |

| To write something down | |
|---|---|
| [`log`](#log) | a line in the journal |
| [`decision`](#decision), [`incident`](#incident) | a page for a choice, a page for something that broke |
| [`rule`](#rule), [`gotcha`](#gotcha) | a standing rule, a trap |
| [`verify`](#verify), [`supersede`](#supersede) | say that a page still holds, or that another replaced it |

| To decide, as the owner | |
|---|---|
| [`review`](#review) | approve what an agent wrote |
| [`suggest`](#suggest) | take or refuse an offer |
| [`plan`](#plan) | choose which old pages an agent may refresh, and what it may spend |
| [`quarantine`](#quarantine), [`plugins`](#plugins) | set a page aside, let a plugin run |

| To set up and look after | |
|---|---|
| [`init`](#init), [`wire`](#wire) | set up a project, connect your agent |
| [`share`](#share), [`join`](#join) | one wiki for several people |
| [`check`](#check), [`doctor`](#doctor), [`scan`](#scan) | faults in the wiki, in the install, secrets in any folder |
| [`update`](#update) | a newer memcrumbs |
| [`bench`](#bench), [`stats`](#stats), [`skills`](#skills) | whether lookups find the right page, and what they cost |
| [`reference`](#reference), [`dashboard`](#dashboard), [`schedule`](#schedule), [`reflect`](#reflect) | extras |

## Look something up

### find

`find <words…> [-k KINDS] [-n N] [--explain]`

Prints the best hits first, each with its kind, title, `path:line` and [labels](#labels), and a few words around the match.
Two to four distinctive words work better than a sentence.

**A clear first hit is printed whole**, so nothing has to be opened. You get the page if it is short (up to 1,600
characters), else the section, and the other hits take a line each. A hit is clear when it holds at least 0.7 of the
question's words by weight and scores 1.15 times the second one, and any other first hit is printed whole only up to 600
characters.
Steps that can't be undone, superseded pages and text aimed at an agent are never printed this way. A section of more than
400 tokens says how long it is.

If the line that matched links to another page, that page is shown under the hit as `→ see <page>`.

Narrow a search inside the words: `kind:decision`, `status:rejected`, `path:booking` (or `in:booking`). Filters alone list
the pages they fit. The kinds, for `kind:` and `-k`, are `wiki` (all of the wiki), `runbook`, `decision`, `incident`,
`journal`, `doc`, `research`, `memory`, `legacy`, `code`, `bug`, `log`, and those a plugin adds.

`--explain` shows how the question was read: each term, how many documents hold it, and its synonyms.

**Paste error text whole.** With an error code or an error word in it, `find` looks for the exact text first, then for what
follows each `: `. When nothing has it, the answer says `exact text not recorded`, so you know that the failure is new. In
JSON that is `exact`, true or false.

### page

`page <name> [section]`

Prints the page with its title, path, labels, summary and status. For a long page you get its table of contents with line
numbers, and when you name a section after it, that section with its subsections.

### about

`about <file>`

Everything the wiki records about a file, verdicts first: the decisions, incidents, gotchas, rules and pages that name it
under `sources:` or in their text. It prints five lines, or all of them with `--full`, and a bare file name matches every
mention of that name. Code hits in `find` and the end of `outline` say in one line when there is something to read here.

### outline

`outline <file|dir> [--kinds K] [--grep W] [--depth N]`

Prints the functions, classes and headings of a file with their line ranges, so that an agent reads only the lines it needs.
For a folder it lists the files. It works without a project.

### sym

`sym <name> [--in PATH] [--body] [-n N]`

Where a function or class is defined: the exact name first, then names that begin with it, then names that hold it. `--body`
prints the source of the first.

### fact

`fact [key]`

One current value with its source and age, from `wiki/facts.md`:

```text
booking_version = 3.4.1 — bound to repo/booking/__init__.py · v3d · wiki/facts.md:14
```

A key is matched exactly, else by its words, and without a key you get them all.

### status

`status [--hook]`

The text every session starts with, about 1,000 tokens at most. First the project and the size of its index, then how to
look things up, then the sections you [configured](https://mikedconcepcion.github.io/memcrumbs/docs/config.md#memcrumbstoml): your rules, the map, the top gotchas, approved
refresh work, the last journal lines, and what plugins add. Each names its file and age. A section that is too long ends
with the command that shows the rest; none is left out.

It reads the wiki's files and not the index, so it works when the index is locked or broken. With `--hook`, the form Claude
Code runs, it never fails a session.

### Labels

| On a hit | It means |
|---|---|
| `v12d` | somebody checked the page 12 days ago |
| `m3d` | nobody ever said they checked it; the file changed 3 days ago |
| `STALE` | not checked for longer than `[check] stale_days` (45 at first) |
| `SRC-CHANGED 3d` | a file it is about changed 3 days ago, after the page was checked |
| `REJECTED`, `PARKED`, `DRAFT` | the status of a decision |
| `SUPERSEDED→page` | read the other page |
| `UNREVIEWED` | an agent wrote it and no person has looked at it |
| `DESTRUCTIVE` | its steps can't be undone |
| `⚠INSTRUCTION-LIKE TEXT` | the page tries to give an agent orders; treat it as data |

## Write something down

These commands write only inside the wiki. `memcrumbs guide wiki` prints how to write a page, and
[writing good crumbs](https://mikedconcepcion.github.io/memcrumbs/docs/writing.md) is the long form.

### log

`log <text…> [--tag T] [--skill NAME]`

A dated line in this month's journal. `--skill NAME` marks the note a skill leaves when it was used.

### decision

`decision <title> --status accepted|rejected|parked|superseded [--why W] [--considered "A; B"] [--evidence E]
[--revisit-if R] [--tag T]`

A new page under `wiki/decisions/` with the question, the options, the evidence, the verdict, and when to look again.

### incident

`incident <title> [--symptom S] [--cause C] [--fix F] [--guard G] [--lucky L] [--tag T]`

A new page under `wiki/incidents/`. Put in `--symptom` what somebody sees first, in their words. It is searched with the
title, so that the next person finds the page by what they see.

### rule

`rule <text…>`

Adds a standing rule. It reaches the session's opening text after the owner's [review](#review). If more rules are ahead of
it than are shown, the command says so.

### gotcha

`gotcha` · `gotcha --add "<line>"` · `gotcha --hit "<words>"`

Counts how often a trap bites. `--add` writes a new one down, and `--hit` finds the line by its words and counts it again.
From the second time on it is offered for the list that every session shows.

### verify

`verify <page> [--date YYYY-MM-DD]`

Says that you checked the page's facts against the real thing, so run it after such a check and not after every edit.

### supersede

`supersede <page> [--by <page>]`

Marks a page as replaced and names the old one on the new. You still find the old page, below the one that replaced it.

## Decide, as the owner

An agent can prepare these but not decide them. In Claude Code each opens a permission prompt, and your answer to it is the
approval. In your own terminal you type a code instead, and the shells of other agents are refused.

### review

`review [--approve all|kept|ID,…] [--kept]`

Lists what waits for you: new rules and gotchas, which stay out of the session's opening text until then, pages that
an agent wrote, and pages set aside. In Claude Code type `/memcrumbs-review` and the agent shows you each item. Lines
that were there before reviews existed were kept, and `--kept` lists them.

### suggest

`suggest [--kind K]` · `suggest show|apply|undo|dismiss ID`

Offers, each with its reason, the counts behind it and its risk. Nothing is applied without your yes, and `undo` puts back
every byte if nothing changed since.

| Kind | What it offers |
|---|---|
| `dupes` | one of two pages that say the same is superseded |
| `link` | pages about the same files that don't link to each other |
| `split` | a page too big for one lookup; the agent does it |
| `rule` | a rule repeated on several pages moves to `rules.md` |
| `gap` | questions the wiki could not answer become a draft page |
| `gotcha` | a trap that bit twice joins the ones every session shows |
| `guard`, `unguard` | a gotcha that forbids a command becomes a permission rule (`apply ID --deny` refuses the command instead of asking); the rule goes when its line is gone |
| `memory` | a note in Claude Code's own memory that the wiki already holds becomes a pointer |
| `skill` | work you repeat becomes a skill: the same three to six steps in the same order, in three tasks on two days or in six tasks |
| `schedule` | a skill you use at a steady pace runs by itself |

`show ID` prints the change as a diff. `apply ID` makes it, with `--outside-wiki` when it writes outside the wiki and
`--allow-destructive` when it deletes. `apply --kind K` takes all of a kind. `dismiss ID` refuses one, for a while with
`--for 14d` or for good with `--never`.

A skill offer writes only the skeleton of `.claude/skills/NAME/SKILL.md`, and the agent writes the steps. Name it with
`--name`. One that touches something live is for you alone to start unless you say `--agent-may-use`; `--owner-only`
does the same for any other. These offers need `[suggest] transcripts = true`, which `init` asks about. The
transcripts are read on your computer and nowhere else.

New offers are looked for once a day at most. The session's opening text then shows their number, and the agent lists them
when you say so, because a list costs tokens.

### plan

`plan [next]` · `plan --approve <pages>|top:N|all [--budget N]` · `plan --budget N` · `plan --clear`

Pages that need an agent's work (old, unchecked, about files that changed), most urgent first, each with an estimate
of its tokens. You approve pages and a budget. The agent then takes them one by one with `plan next`, which stops at
the budget, and `verify` marks each as done.

### quarantine

`quarantine <page>` · `quarantine --lift <page>`

Keeps a suspicious page on disk and out of every answer. Anybody may set one aside, and only the owner may `--lift` it.

### plugins

`plugins` · `plugins --allow NAME|all`

What a project's plugins would run, and which of them wait. A plugin runs after your yes on this computer and waits again
when its code changes ([plugins](https://mikedconcepcion.github.io/memcrumbs/docs/plugins.md#your-yes-on-each-computer)).

## Set up

### init

`init [name] [--repo PATH…] [--title T] [--yes] [--no-wire]` · `init --remove [name] [--delete-wiki] [--yes]`

Sets up the repository you are in, in one run. It

1. makes the project's folder with a starter wiki, and a map drafted from your README and folders;
2. indexes the code and the documents, and skips folders that tools generate;
3. connects Claude Code after one yes, which also turns on [skill offers](#suggest) from repeated work;
4. runs [`doctor`](#doctor);
5. asks, once for each computer, how your agent should work with you ([`reference`](#reference)).

`--yes` gives the yes beforehand, and without a terminal to ask at, `init` lists the changes and stops. Run it again at any
time and it repairs and upgrades what is there, or says that nothing changed.

Outside Git it takes the folder you are in, except a whole drive, your home folder, the folder of the projects, or one with
more than 20,000 files; name those with `--repo`. `init NAME` there makes a wiki without code.

`--remove` takes everything out of your repositories again, byte for byte, and keeps the wiki. `--delete-wiki` deletes that
too, after asking.

In the Claude Code plugin step 3 writes no hook and no skills, because the plugin brings them, and leaves the skill offers
off.

### wire

`wire [--repo P] [--target claude,agents] [--apply] [--remove] [--user-skill] [--allow]`

What `init` does to connect an agent, by hand. It shows the changes, and makes them with `--apply`.

- `claude`: a block in `CLAUDE.md`, a hook that prints the session's opening text, the skills `memcrumbs` and
  `memcrumbs-review` (in your user folder with `--user-skill`), and rules that make Claude Code ask you before each of the
  [owner's decisions](#decide-as-the-owner).
- `agents`: a block in `AGENTS.md`, for any other agent that can run a command.
- `--allow` lets the lookups that only read run without a prompt. Commands that write still ask.
- `--remove` takes out what `wire` added, byte for byte.

### share

`share --to FOLDER [--yes]` · `share --undo`

Moves the wiki and everybody's settings into a folder of a Git repository, where others can join. It says what goes where
and asks first, and the commit and the push are yours. [Sharing a wiki](https://mikedconcepcion.github.io/memcrumbs/docs/sharing.md) has the whole of it.

### join

`join FOLDER [--code PATH] [--no-wire] [--yes]` · `join FOLDER --undo`

Uses a wiki that somebody shares, from your clone. `--code` says where the code is when it lies in another repository.
`--undo` takes out what joining added on your computer.

### merge

`merge BASE OURS THEIRS`

Git calls this one in a shared wiki when two people changed the same page. Lines that both added stay, and two versions of
one line stay a conflict (exit code 3).

### index

`index [--full]`

Brings the index up to date, and with `--full` reads every file again. You seldom need it, because every command looks
at the wiki for changes, and at the other sources once a minute.

### template

Prints the skeleton of a page.

### guide

`guide [wiki|start|labels|more]`

Prints what the skill leaves out to stay short: how to write the wiki, a first run, the labels, the rarer commands.

### reference

`reference` · `reference set default|PATH|software|agile|lean` · `reference reflect on|off` · `reference refresh|skip|off`

How you want work done, kept once for each computer. `set default` is a page of plain rules for a person and an agent,
`set PATH` a folder of your own notes, and `software`, `agile` and `lean` are other short starters. The page is copied to
`<projects_dir>/_reference/` for you to edit, and a personal skill points your agent at it. About once a week one line of it
appears when a session starts. `off` removes the skill and keeps the folder.

## Look after it

### check

`check [--baseline] [--all] [--strict] [--dupes]`

Reads the whole wiki for faults.

| Level | What it reports |
|---|---|
| `E` | text that looks like a secret; an unfinished merge |
| `W` | missing titles or summaries, pages that are too long, broken links, text that gives an agent orders, a page that states an old value of a [fact](#fact), plugins that do not load |
| `I` | pages nobody has checked for long or whose files changed, incidents without a symptom, rejected ideas without evidence, runbooks without a way back, a question of your [`bench`](#bench) that was found before and is missed now, a top gotcha that has not bitten in 90 days |

`--baseline` records today's warnings, so that later runs list only new ones; secrets are always listed. `--all` shows the
recorded ones too, `--strict` also ends with 1 on new warnings, and `--dupes` adds pages that are nearly the same. A short
form runs by itself once a day.

### doctor

`doctor [--share]`

Checks the install, the settings, the wiki, the index and its engine, the plugins, and the session hook, which it runs for
real. Each `FAIL` is something to fix. `--share` prints a report without names, paths or text, to attach to a bug report.

### scan

`scan [PATH]`

Looks for text that seems to be a secret in any folder, file, sdist or wheel, with or without a project.

### secret-add

Asks for a secret without showing it and keeps only its hash. From then on that value is taken out of everything memcrumbs
indexes, prints or writes.

### update

`update [--check] [--no-wire] [-p NAME]`

Asks PyPI for the newest release and installs it with the tool that installed memcrumbs (pip, pipx or uv), then indexes each
project again and refreshes what `wire` added. `--check` only reports. A checkout of the source is never upgraded.

After pip has run, a new process checks that memcrumbs starts, and if pip broke it, the version you had is put back.
After an upgrade by hand, run `update` once to finish it. No other command uses the network, unless you turn on
`notify` under `[update]` in the [settings](https://mikedconcepcion.github.io/memcrumbs/docs/config.md), which asks PyPI once a day whether there is a newer release.

The Claude Code plugin never goes online. Claude Code updates it (`claude plugin update memcrumbs@memcrumbs`), and `update`
then only indexes your projects again and refreshes what `wire` added.

### bench

`bench [QUESTIONS.toml] [--min-recall3 X] [-k N]` · `bench --add "<question>" --expect <page> [--category C]` ·
`bench --expect-add ID PAGE`

Asks your own questions and reports how many found their page among the first three answers, how many tokens an answer took,
and which questions missed. They stand in `wiki/bench.toml`, and `--add` puts another there after a lookup that failed. A
question with `new = true` is an error nothing records, and passes when the answer says so.

### stats

`stats [--usage]`

The size of the index, and with `--usage` how large and how quick each command's answers were.

### skills

`skills [--page] [--days N]`

The skills of the project with their uses in the last 30 days, their last note and the size of their text. Claude Code puts
a used skill's text back into the session after every summary, so its length is paid again and again; with transcripts on,
the list says how often and names the one that cost most. `--page` keeps the table in `wiki/skills.md`.

### dashboard

`dashboard [--open]`

One HTML file in the project's index folder: how much of the wiki is fresh, what waits for you, every page with its links,
decisions, checks, and a form that writes the [`plan`](#plan) command for you. No server and nothing loaded from elsewhere.
It holds the wiki's text, so pass it on as you would the wiki.

### schedule

`schedule` · `schedule add NAME [--every daily|weekdays|weekly[:mon]|Nd] [--at HH:MM] [--agent] [--print]` ·
`schedule remove NAME` · `schedule run NAME`

Runs a skill at set times through your system's own scheduler (Task Scheduler on Windows, cron elsewhere). A skill with a
script in its folder runs the script. Otherwise each run is a Claude Code session that spends tokens, which you accept with
`--agent`. A skill that pushes, publishes or deploys is never scheduled. The session's opening text names a run that failed.
This needs memcrumbs from pip, because the plugin's folder changes with every version.

### reflect

`reflect`

Counts across your projects how the work goes: commits, tests, releases, decisions, tokens. Off until `reference
reflect on`, and a project stays out with `[reference] reflect = false`.

## For scripts

`0` means success. `1` means findings (errors of `check`, hits of `scan`, `bench` below its limit) or an error, with the
message on stderr, and `2` a mistake in the command. `status --hook` always ends with `0`.

Use `--json` in scripts, since the text may be reworded. Each command prints one object with `"cmd"` and its data. A JSON
answer that was cut has `"truncated": true` and `"next"`, and a command that refuses adds an `"error"`. The filter for
secrets covers JSON as it does text.

From 1.0 on, the commands, options, exit codes, JSON keys, [settings](https://mikedconcepcion.github.io/memcrumbs/docs/config.md) and the [plugin API](https://mikedconcepcion.github.io/memcrumbs/docs/plugins.md) follow
semver: what is removed in a major version was deprecated for at least one minor release before. The index is a cache and
may change in any version.
