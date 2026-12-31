# What we measured

Every figure on memcrumbs' pages comes from here, with the way to run it again. All of them are from
0.5.5.dev0, the development version that became 0.6.0, on one desktop computer (Ryzen 5 4600G, Windows 11, Python 3.13),
unless a line says otherwise. Tokens are counted as four characters to a token, which is an estimate.

## Does a lookup find the right place?

We let agents that had not seen the search write questions, each with the file that answers it, and counted how often that
file was among the first three hits.

**On a public project, before anybody wrote a page.** This is what you have on the first day. The project is
[httpx](https://github.com/encode/httpx) at commit `b5addb64`, and memcrumbs had its documents and code and nothing
else. The agent that wrote the 32 questions had read httpx and nothing of memcrumbs.

| 32 questions about httpx | among the first three | first |
|---|---|---|
| where something is in the code (10) | 9 | 5 |
| how the library behaves (5) | 4 | 2 |
| what changed in a version (5) | 5 | 3 |
| how to do something (12) | 6 | 4 |
| all of them | 24 of 32 | 14 |

An answer took 396 tokens on average.

Of the 8 that missed, 6 are how-to questions. For three of those the right file came up with another section of it.
The others use words that the page does not, such as "fake the responses for one third-party domain" for what httpx
calls mounting a transport. A line in your own wiki that uses the other words is the cure, and `memcrumbs bench` shows
you where you need one.

**On a project with a wiki.** The pottery studio in [bench/kiln](https://github.com/mikedconcepcion/memcrumbs/blob/main/bench/kiln/README.md) is invented, with 43 pages.
Another agent wrote 40 questions. For 38 of 40 the right page was among the first three, and for 32 it was the first.
An answer took 414 tokens. It is a small, tidy wiki, so expect less of a large or an old one.

```bash
git clone https://github.com/encode/httpx && git -C httpx checkout b5addb64
python scripts/day0.py httpx bench/httpx/questions-holdout.toml

MEMCRUMBS_PROJECTS=bench memcrumbs -p kiln plugins --allow all      # the sample's own two plugins
MEMCRUMBS_PROJECTS=bench memcrumbs -p kiln bench bench/holdout2.toml
```

These two sets of questions were never used to tune the search. The ones that were stand beside them, and
[bench/httpx](https://github.com/mikedconcepcion/memcrumbs/blob/main/bench/httpx/README.md) has the results of the versions before.

## How long does it take?

From typing a command to having its answer, in milliseconds. About 45 of them are Python starting. The two columns are the
two [engines](https://mikedconcepcion.github.io/memcrumbs/docs/config.md#the-index-engine) that can keep the index.

| | CuttleSearch with CuttleDB (the default) | SQLite |
|---|---|---|
| a lookup, 43 pages | 217 | 217 |
| a lookup, about 10,000 sections of notes and documents | 245 | 215 |
| a lookup, 5,000 files of code | 292 | 234 |
| a lookup, 10,000 files of code | 283 | 248 |
| the first lookup after a page changed, 43 pages | 372 | 526 |
| the same, about 10,000 sections | 796 | 1,019 |

So the default engine is the quicker one while you work on the wiki, and SQLite answers a plain lookup up to 60 milliseconds
sooner. In a project with thousands of code files SQLite is quicker at both. To take in one changed page among 10,000 files,
the default engine needs 471 milliseconds inside the program and SQLite 273. The first index of those 10,000 files took 80
and 73 seconds.

The projects of 5,000 and 10,000 files are made by the script itself. The others are the pottery studio above and a private
wiki.

```bash
python scripts/perf.py --files 10000
```

Each run is kept in [bench/results](https://github.com/mikedconcepcion/memcrumbs/tree/main/bench/results), except those of
the private wiki.

## What does it cost in tokens?

| | tokens |
|---|---|
| the opening text of a session | 1,000 at most |
| an answer of `find` | about 400, and 600 at most |
| the skill that tells Claude Code how to use memcrumbs, the first time in a session | about 800 |

Claude Code puts the text of a used skill back into the session after each summary, so in a long session the skill is paid
more than once. `memcrumbs stats --usage` and `memcrumbs skills` show what these come to in your project.

## Does it make an agent better or cheaper?

Not on the first day. With an earlier version we gave an agent 16 questions about httpx, twice each, with memcrumbs and
without it, before anybody had written a page. Both answered all of them, and the cost was about the same, a little higher
with memcrumbs. An agent that knows the name of what it looks for is best served by a plain search of the code, and
memcrumbs' own instructions have said so since.

memcrumbs is for what the code can't tell: what you tried and dropped, what broke and why, what nobody may do without
asking. Our own trials of what that is worth to an agent were small, and others can't repeat them yet. So no figure stands
here, and we don't claim that memcrumbs is cheaper for an agent than a folder of plain notes with a good index.

## Do two people's changes survive?

The test merges changes made at random by two people to one page, 60 cases at each run. A line that one of them added
must be there afterwards, a line that one of them removed must be gone, and two versions of one line must be left for
a person to choose. When the merge was written we ran 5,000 cases, and none lost or doubled a line.

```bash
MEMCRUMBS_TEST_MERGES=5000 python -m unittest tests.test_merge_pages
```

## What we have not shown

- **What a wiki is worth to an agent.** See above: there is no comparison yet that you could run yourself.
- **Other languages.** Every question was in English, and so are the word endings and synonyms it knows.
- **Large wikis kept for years.** The largest we use has about 10,000 sections, notes and documents together.
- **Speed on macOS and Linux.** The tests run there, and the timings above are from Windows only.
