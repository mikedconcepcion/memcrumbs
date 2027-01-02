# Changelog

What changed for users, newest first. Versions follow [semver](https://semver.org/) from 1.0; before 1.0 the
command line and config may still change, and every such change is listed here.

## [0.7.0] — 2027-01-02

### Added

- **A Claude Code plugin.** `/plugin install memcrumbs --marketplace mikedconcepcion/memcrumbs`, then `/memcrumbs:setup`.
  It brings the command, the skills and the text at the start of a session, and needs only Python 3.11 or newer. It keeps its
  index with SQLite, never goes online, and leaves your transcripts alone until you turn that on. It uses the same wikis as
  the package from pip, and you can have both: [the plugin or the
  package](https://mikedconcepcion.github.io/memcrumbs/docs/setup.md#the-plugin-or-the-package).

## [0.6.0] — 2026-12-31

### Security

- **A plugin runs only after your yes on this computer.** A project's folder can come from someone else, and its
  `plugins/*.py` ran at the next session start. Now a plugin file, or a module that is not an installed package, waits:
  `memcrumbs plugins` lists the files, and `memcrumbs plugins --allow NAME` lets it run until its code changes. **After
  this update your own plugins wait once.** Packs that ship with memcrumbs and installed packages run as before.
- **A deleted record of approvals approves nothing.** Without `wiki/.review.json`, every rule and gotcha counted as
  approved, new ones included. Now none does, and `check` and `review` say that the file is missing.

### Fixed

- **A page no longer goes missing because it was closed for a moment.** When a file could not be opened just then (another
  program was saving or scanning it, which happens on Windows), it left the index and stayed out until its next edit.
  Now memcrumbs asks again, keeps the text it had, says so, and reads the page at the next lookup.

### Changed

- **`init` offers a default way of working.** Its last question used to be a list of method names where Enter meant
  "skip", so a person with no system of their own ended with none. Now Enter gives your agent a one-page default in plain
  words: small steps, checked before "done", ask before anything that is hard to undo. The page is yours to edit. Your own
  notes, an agile or a lean page, or none are still there to choose. If you skipped it before: `memcrumbs reference set
  default`.

- **The skill is half as long.** Claude Code puts the text of a used skill back into the session after every summary, so
  its length is paid again and again. It went from about 1,800 tokens to 800; the rest is printed by the new `memcrumbs
  guide wiki|start|labels|more` when it is needed. `init` or `wire --apply` updates it.
- **The index is kept by CuttleSearch with CuttleDB** where memcrumbs comes with their program (Windows and Linux, x64),
  and by SQLite everywhere else. Answers are the same on both. To stay with SQLite, put `engine = "sqlite"` under `[index]`
  in `memcrumbs.toml` or in `~/.memcrumbs/config.toml`. If your computer does not let the program run, memcrumbs uses
  SQLite by itself and `memcrumbs doctor` says why ([The index engine](https://mikedconcepcion.github.io/memcrumbs/docs/config.md#the-index-engine)). In a project of
  more than about 5,000 files SQLite is the quicker one, and `doctor` tells you.
- **`find` answers in one step.** When the first hit is clearly the answer, its whole section is printed, or its whole
  page when that is short, so an incident comes with its cause and fix. It used to take a second command, and every
  command sends the agent's conversation again. The other hits take one line each, so a lookup prints no more than before.
  Sections over 400 tokens show their size.
- **Lookups no longer wait for git's whole history.** Whether a page's sources changed was asked over the full history
  once a minute, which took seconds in a repository with many commits. Now only the commits since the last look are read.

### Added

- **Several people, one wiki.** `memcrumbs share --to FOLDER` moves a wiki into a Git repository you name, and the others
  run `memcrumbs join FOLDER` in their clone. What is one computer's own stays out of it: where the code is, the index,
  transcripts, `secrets.deny`. When two people add to one page, both lines stay; when both reword one line, Git stops and
  you choose. Each journal line says who wrote it. Both commands ask first and have an `--undo`. No server, no account:
  [sharing a wiki](https://mikedconcepcion.github.io/memcrumbs/docs/sharing.md).
- **[What we measured](https://mikedconcepcion.github.io/memcrumbs/docs/measured.md)** has every figure on memcrumbs' pages, how to run it again, and the results that
  are not good. The [command reference](https://mikedconcepcion.github.io/memcrumbs/docs/cli.md) now names every option, and a test compares the two.
- **`skills` shows what a skill's text costs:** its size and, with transcripts on, how often it was put back after a
  summary.
- **`check` reports unfinished merges:** conflict marks in a page, the settings or the record of approvals are errors,
  and the session header names the file.
- **Records say who.** `decision` and `incident` write `person:`, `verify` writes `verified_by:`, an approval writes
  `reviewed_by:`, and `.review.json` keeps who approved each line and when. The name is `name` in
  `~/.memcrumbs/config.toml`, else Git's `user.name`; never an email address.
- Two people's approvals merge: Git's union merge of `.review.json` stays valid and holds both.

## [0.5.4] — 2026-10-15

### Added

- **Paste error text into `find` as it is.**
  - It tries the exact text first, and the message after an exception's name, so a recorded incident leads.
  - When the text is not recorded, it says so: "exact text not recorded; the hits below only share words", or no
    hits. Either way, the failure is new.
  - The wired instructions now send error text to `find` first, then to Grep for where it is raised.
- **`memcrumbs check` runs your bench** (`wiki/bench.toml`) and explains each question it answered last time but
  misses now. It shows the expected page's rank, the page now first, and the fix for each cause: sharpen or
  supersede the old page, or `memcrumbs bench --expect-add ID PAGE`. It adds about a second for 60 questions.
- **Repeated traps are counted.**
  - `memcrumbs gotcha --add "<line>"` records a first bite under `## More`.
  - `memcrumbs gotcha --hit "<words>"` counts the next one.
  - At two bites, the line is offered for `## Top`, along with the Top line to merge or demote.
  - `check` notes a Top line that has not bitten in 90 days.
- **Skills leave a short note each time they are used.**
  - `memcrumbs log "<outcome>" --skill NAME` writes a dated journal line and prints `skill NAME used: …`. Skills
    that memcrumbs scaffolds end with that step.
  - `memcrumbs skills` lists each skill's uses in the last 30 days, its last use and its last note.
  - `--page` keeps that list in `wiki/skills.md`.
- **Routine skills can be scheduled, if you want.**
  - A skill used at a steady pace is offered for scheduling.
  - `memcrumbs schedule add NAME` adds it to Task Scheduler or cron, and Claude Code asks you first. `--print`
    only shows the command.
  - A skill with its own `run` script spends no tokens. Otherwise each run is a Claude Code session, which you
    accept with `--agent`.
  - Skills that push, publish or deploy are never scheduled.
  - A failed run shows in the session header until you look.
- **An optional development reference.**
  - After `memcrumbs init`, once per machine, you can point to a folder with your principles, pick a short starter
    (software development, agile or lean), or skip.
  - A personal Claude Code skill (`dev-reference`) points the agent at it.
  - About once a week, the header shows one line from it.
  - If you also turn on the reflection, `memcrumbs reflect` counts how the work goes across your projects: commits,
    open decisions and tokens, counts only. A project opts out with `[reference] reflect = false`.

### Changed

- **Offered skills have readable names**, such as `test-scan-and-push` or `push-and-watch-ci`, instead of a hash.
- **A memory pointer offer** no longer lists lines the page already holds in other words as "not in the wiki yet".
- **Claude Code now asks you before** `schedule add`, `schedule remove`, `reference set` and `reference reflect`.
  `memcrumbs update` or `init` brings existing wiring up to date.
- **When you have turned on transcript reading**, it also keeps the names of the skills and slash commands you used,
  and each reply's token counts. The cache is rebuilt once.

## [0.5.3] — 2026-10-13

### Changed

- **`memcrumbs init` works in a folder that is not a git repository.** It sets up the folder you are in, and says
  so. It still refuses a drive root, your home folder, the folder that holds your memcrumbs projects, or a folder
  with more than 20,000 files: run it in the project folder, or pass `--repo PATH`.

## [0.5.2] — 2026-10-13

### Changed

- **Agents grep for exact names and use `find` for project knowledge.** The skill, the CLAUDE.md block and the
  session header now say so. Before, they said to look everything up first, so an agent that already knew a
  function's or setting's name ran a lookup and then grepped anyway: one extra step per question.

### Fixed

- **The README no longer compares an answer's tokens with reading a whole file.** Agents rarely read whole files,
  so that comparison promised a saving they do not see.
- **`memcrumbs update` right after a release:** PyPI can announce a new version a few minutes before pip can
  download it. `update` then installed nothing newer and still said "installed". It now says that pip found nothing
  newer yet, changes nothing, and asks you to run it again shortly.

## [0.5.1] — 2026-10-12

### Added

- **`scripts/day0.py`:** measures what `init` alone gives on any repository, with your questions: recall and tokens
  per answer, against reading each answering file whole. The httpx questions and results are in `bench/httpx`.

### Changed

- **Better answers on a repo with no wiki written yet.** On a public repo (httpx) with 32 questions written
  blind, the answer was in the top 3 for 75% of them, up from 62%, and for 90% of the code questions, up from
  60%. Answers use about a third fewer tokens.
  - A test file ranks below the code it tests, unless you ask for tests.
  - `find` shows paths relative to the folder you work in.
  - "Where is … done?" questions look in the code first.
  - Code names match their words (`GZipDecoder` matches "gzip").
  - The empty starter pages no longer answer questions.
- The index is rebuilt once, a few seconds, on the first command after the upgrade.

## [0.5.0] — 2026-10-12

### Added

- **Approve in the Claude Code session: `/memcrumbs-review`.** You no longer open a second terminal to approve the
  rules and gotchas the agent drafted.
  - The new memcrumbs-review skill shows you each item in full, asks, then runs the approval.
  - Claude Code asks you before the approval runs, in every permission mode, and that answer is the approval.
  - It also takes you through suggestions, quarantined pages and the refresh budget.
- **`wire` and `init` add ask rules for your decisions:** `review --approve`, `quarantine --lift`, `suggest apply`
  and `undo`, `plan --approve`, `init --remove`.
  - Inside Claude Code, memcrumbs runs these only in the form the rules name (`memcrumbs review --approve …`), so
    the prompt cannot be skipped by writing them another way.
  - Other agent shells are still refused, and at a terminal you still type the code.
- **The secret check runs by itself.** `check` runs once a day after a slow command, and the session header names
  any page that holds secret-like text (never the text).
- **Skill offers from the work you repeat.** memcrumbs finds task flows and pipelines in Claude Code's
  transcripts: the same steps in the same order in 3 tasks on 2 days, or in 6 tasks.
  - Steps are named by what they run (`build.py`, `unittest discover`, `git tag`, `npm run build`).
  - A pipeline (no edits between its steps) could be a script; a task flow becomes a skill's checklist.
  - The check runs once a day by itself. The header pings with a count, and the agent lists the offers only when
    you say so, since listing costs tokens.
  - `init`'s wiring question now also asks to turn this on: the transcripts are read locally, and
    `init --remove` turns it off again.

### Changed

- `quarantine --lift` is written `memcrumbs quarantine --lift <page>`. `memcrumbs review` also lists quarantined
  pages.

### Fixed

- The map that `init` drafts no longer lists pip's `*.egg-info` folders, and they are left out of the index like a
  virtual environment.

## [0.4.2] — 2026-10-12

### Fixed

- **On Windows, `memcrumbs update` works through the `memcrumbs` command when Python's Scripts folder and %TEMP%
  are on different drives**, for example a Python folder that is a junction to another drive. pip could not move
  the running launcher across drives, so every upgrade failed there.
  - `update` now renames its launchers within their folder before pip runs, so pip has nothing to move.
  - The launcher that is still running stays as `memcrumbs.exe.old-…` until the next `update` deletes it.
  - **Upgrading from 0.4.1 or older on Windows:** run `python -m memcrumbs update` once.
- **`doctor` names the `~emcrumbs` folders a failed upgrade left in site-packages.** pip warns "Ignoring invalid
  distribution" until they are deleted.
- **Loading a pack by entry point no longer holds the `memcrumbs` launcher open.**

## [0.4.1] — 2026-10-11

### Fixed

- **`memcrumbs update` never leaves memcrumbs uninstalled without saying so.** pip can fail halfway, for example
  when another process holds a file open, and fail to put the old version back. After any pip run, `update` now
  checks in a new process that memcrumbs starts:
  - if pip left it uninstalled, `update` reinstalls the version you had and checks again;
  - if that fails too, it says plainly that memcrumbs is not installed and prints the one command that fixes it;
  - it no longer says "Nothing else was changed" without checking.
- **pip's own error is shown** (the file it could not replace), not its closing hint. pip's full output is kept in
  the project's `.memcrumbs/update.log`, redacted.
- **On Windows, a permission failure is retried once** after 5 seconds: antivirus and indexers hold new files
  briefly.

## [0.4.0] — 2026-10-11

### Added

- **One-command setup:** `cd your-repo && memcrumbs init`. It names the project after the repo and writes a starter
  wiki whose map is drafted from the repo (its README, languages, folders, test command and CI). It indexes the
  code and the repo's own markdown, skipping generated folders such as a virtual environment. It asks once before
  wiring Claude Code (`--yes` answers ahead), then runs `doctor`, all in at most 8 lines. Running it again
  repairs and upgrades, and says when nothing changed. `memcrumbs init --remove` takes the wiring out byte for
  byte and keeps the wiki (`--delete-wiki` deletes it too). `memcrumbs init NAME` outside a repo still makes a wiki
  on its own.
- **A first-run step:** a new wiki's header says rules and gotchas are empty, and the skill tells the agent to
  draft them from CLAUDE.md, the README and the code. The drafts wait for your `memcrumbs review`.

### Changed

- **`memcrumbs update` finishes an upgrade made by hand** (`pip install --upgrade`, `git pull`): it re-indexes and
  refreshes the wiring once, and a second run changes nothing. The header and `doctor` say when an upgrade is not
  finished.
- **A new wiki starts clean:** `rules.md` and `gotchas.md` start empty (no placeholder lines), and the header
  skips a section with nothing in it.
- **A plugin that does not load:**
  - `doctor` says how to keep it (copy it into the project's `plugins/` folder) or take it out;
  - its documents stay in the index, no longer refreshed, and `index` says how many;
  - once it is out of `plugins`, they leave the index.
- **Runbook skill offers are owner-only in more cases:** also when the runbook's summary, tags or aliases say live
  or production, or a step in its code runs on a remote host or deploys.
- **`suggest`:** `split` is offered only for a page with sections to split; a long table is already returned row by
  row.

### Fixed

- `wire` no longer calls its own skill "different from this version" when only the line endings differ, as on
  every Windows checkout with git's `autocrlf`. Such a skill is now refreshed and removed like any other.

### Upgrading from 0.2.0

0.2.0 has no `update` command: run `pip install --upgrade memcrumbs`, then `memcrumbs update` once to finish.

## [0.3.0] — 2026-10-11

### Added

- **`memcrumbs update`** upgrades to the newest release in one step. It uses the tool that installed memcrumbs
  (pip, pipx or uv), then re-indexes your projects and refreshes the block, skill and allow rules `wire` put in your
  repos. `update --check` only says whether a newer release exists.
- **An opt-in update notice:** with `[update] notify = true`, memcrumbs checks PyPI at most once a day, after slow
  commands such as `check` or `index`, and the session header says when a newer release is out.

### Changed

- Install from PyPI: `pip install memcrumbs`.
- The PyPI page links to the website, the source, the issues and this changelog, and its links work.
- The only network use is updating: `memcrumbs update` when you run it, and the daily check if you turn it on.

## [0.2.0] — 2026-10-11, the first public release

### Find and trust what the wiki knows

- **`find`** returns a few ranked hits with `path:line`, the age of each (`v12d`) and its status (`STALE`,
  `SUPERSEDED→page`, `REJECTED`, `SRC-CHANGED 3d` when the code a page cites changed after it was checked).
  Questions in plain words work: question words are dropped, a small thesaurus and your own synonyms bridge
  vocabulary, and identifiers match by their parts. Inline filters: `kind:decision status:rejected path:booking`.
- **`about <file>`** lists what the wiki says about a file before an agent edits it: decisions and their
  verdicts, incidents, gotchas, runbooks. Code hits carry the same line.
- **`fact <key>`** answers current values (versions, ports, hosts) from one table, optionally read from the
  source file every time; `{{fact:key}}` in a page prints today's value, and `check` flags pages that state an
  old one.
- **`outline` and `sym --body`** show functions and classes with line ranges, so an agent reads 40 lines, not the
  whole file. Python, PowerShell, MQL and Markdown are built in.

### Record what happened

- **`decision`** (with the options considered, the evidence and when to revisit), **`incident`** (keyed on the
  symptom someone will see next time), **`log`** for the journal, **`rule`** for a standing rule.
- **`verify`** and **`supersede`** keep pages current; superseded pages rank below current ones.
- **`check`** lints the wiki: secrets, broken links, stale pages, conflicting facts, runbooks without
  preconditions, verify and rollback steps, and instruction-like text. `--baseline` lets an old wiki start
  clean.

### Let memcrumbs notice things, and decide yourself

- **`suggest`** offers, with evidence: near-duplicate pages, pages to split or link, questions the wiki could not
  answer (opt-in local log), gotchas that can become permission prompts, repeated command sequences that could
  become a skill (opt-in reading of local session transcripts), and auto-memory notes the wiki already holds.
  `suggest apply ID` writes one after your yes; `suggest undo ID` restores every byte.
- **Review of agent-written knowledge:** pages an agent wrote say `UNREVIEWED` until a human checks them, and
  new rules and gotchas reach the session header after `memcrumbs review`.

### Stay in control

- **A session header** under a hard token cap (default 1,000): rules first, then the map, top gotchas and recent
  journal lines.
- **`plan` and `dashboard`**: see which pages need a refresh and what it would cost in tokens, approve pages and a
  budget, and the agent works through exactly that.
- **`doctor`** checks the install, config, index and the wired hook; `doctor --share` gives a summary you can
  paste into a bug report safely.
- **`wire`** connects a repo to Claude Code (a CLAUDE.md block, a session hook, a skill, optional allow rules for
  read-only lookups) or other agents (`--target agents`), and `wire --remove` undoes it byte for byte.

### Safe by default

- Secrets are redacted from everything indexed, printed or written, and redaction fails closed. `secret-add`
  stores only a hash of a value you want blocked. `.env` files, keys and credential files are never indexed.
- memcrumbs writes only inside the project's wiki, its index folder and the files `wire` names.
- `scan` checks a folder, an sdist or a wheel for secret-like values before you publish.
- Standard library only: no model calls, no network, no background service, no per-tool-call hooks.

### Speed (generated 10k-file repo)

Full index in about 10 s on a desktop (5 s on Linux CI), incremental refresh 0.1 s, and `find` in about
25–100 ms depending on the machine.

## [0.1.0]

First version: wiki and SQLite FTS5 index, outliners (Python, PowerShell, MQL, Markdown), `find`, `page`,
`outline`, `sym`, `log`, `check`, `scan`, `status` and `wire`.
