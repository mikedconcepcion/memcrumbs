# Writing good crumbs

On 14 March, at 06:12, the program that watches the kiln in our invented pottery studio stopped answering in the middle of a
firing. It had done so three days earlier and somebody had called it a crash. The cause was a setting of Windows that ends
any task after 72 hours. The page they wrote names that cause, and its symptom reads "stops answering every third day and
nothing is logged", because that is what the next person will see, and what they will type.

That is a good crumb. It holds one fact somebody needs in order to act, in the words they would use to look for it, with the
place it came from and the day it was last true.

## A page

**Keep to one topic a page**, under 300 lines or so. Split by what people ask and not by how the code is laid out: "deploy
the booking app" and "roll back the booking app" are two pages, even if one script does both.

The top of the file is what a search weighs most:

```yaml
---
title: Roll back the booking app
summary: How to go back to the last working release in under a minute.
verified: 2026-10-08
sources: [ops/Deploy-Booking.ps1]
aliases: [undo a release]
---
```

- **`title` and `summary`** say what the page is for, not only what it is about.
- **`verified`** is the day somebody checked the facts against the real thing. Editing the page is not checking it. After a
  check, run `memcrumbs verify <page>`.
- **`sources`** lists the files the facts come from. When one of them changes after `verified`, every answer from the page
  says `SRC-CHANGED`.
- **`aliases`** holds other words people use for it, such as `furnace` for the kiln. Take only real ones, because a heap of
  keywords makes every search worse. Words that hold for the whole project go into `[search] synonyms`.

**A search lands on a heading**, and the answer is often that one section, printed whole. So let a heading say what is under
it ("Where the key lives"), and let the section make sense without the one before.

A page of steps goes into `runbooks/`, or gets `kind: runbook`, and then a question that begins with "how do I" finds it
first. Give it what must be true before you start, the steps, how to see that it worked, and the way back, or "Rollback:
none" if there is no way back. With `destructive: true` its answers say that the steps can't be undone.

**Never write a password or a key.** Write where it is kept.

## What every session reads

Three lists are read at the start of every session, so each line in them is paid for every time:

- `rules.md`, under `## Top`: what always holds, one line each, such as "ask the owner before deploying to web-srv";
- `index.md`, under `## Map`: what is where, on one screen;
- `gotchas.md`, under `## Top`: traps that are cheap to say and dear to find out again, the dearest first, each with a
  link to its page.

## Decisions, also the ones against

A rejected idea is worth writing down more than an accepted one, because the code shows what you did and never what you
decided not to do.

```bash
memcrumbs decision "Move bookings to Postgres" --status rejected --why "one writer, and SQLite is enough" \
  --considered "Postgres; SQLite" --evidence "a write takes 12 ms, 40 on Postgres (load test, 2026-02-08)" \
  --revisit-if "more than one writer"
```

The evidence is what lets somebody argue with the verdict later, and `check` asks for it on every idea you rejected or
parked.

In a long log of experiments, put the verdict into the heading ("## Read-through cache — REJECTED"), or on a line
`Verdict: rejected` under it, or in a table column of its own named Verdict, Status or Outcome. A lookup then shows it
as the status of the hit, and `find "cache" status:rejected` finds it.

## When something broke

```bash
memcrumbs incident "Double charge on retry" --symptom "a customer sees two charges" --cause "…" --fix "…" --guard "…"
```

`--symptom` is what somebody sees first, in their words. If it can happen again, add the trap to `gotchas.md` as well.

## A value that changes

A version, a port or a host name belongs in one place, `wiki/facts.md`:

```markdown
| key | value | about | source | verified |
|---|---|---|---|---|
| booking_version | 3.4.1 | live booking version; booking app version | repo/booking/__init__.py | 2026-10-08 |
```

Elsewhere write `{{fact:booking_version}}`, and `memcrumbs page` prints today's value there. If the value stands in a file,
[bind it](https://mikedconcepcion.github.io/memcrumbs/docs/config.md#memcrumbstoml) and it is read from that file at each lookup. Under `about` write it the way people ask
for it, in several forms, because a question about "the live version" finds the fact only when a phrase like that is there.

`check` then warns about a page that still states an older value. It leaves the past alone: dated lines, journals,
incidents, decisions and sections called History.

## Links

`[[payments]]` links to a page by its name. Say before the link what it answers: with "changing the gain without a restart:
[[live-tuning]]" on a page, a lookup that lands on this line shows the other page under it.

When a page is replaced, don't delete it. `memcrumbs supersede old-page --by new-page` leaves it to be found, below the new
one, with `SUPERSEDED` on every answer.

## Read what your agent wrote

An agent writes most of a wiki, and it can be wrong with a straight face. So its pages say `UNREVIEWED` until a person has
looked at them, and a new rule or trap reaches no other session before your yes. In Claude Code type `/memcrumbs-review` and
it shows you each of them, or use [`memcrumbs review`](https://mikedconcepcion.github.io/memcrumbs/docs/cli.md#review) in your own terminal. Who approved what, and when, is
kept in `wiki/.review.json`; keep that file with the wiki, because without it nothing counts as approved.

If a page looks planted, `memcrumbs quarantine <page>` keeps it on disk and out of every answer until you lift it.
Text pasted from a vendor's manual or a ticket is the usual way such orders to an agent get in, so quote the lines you
need and leave the rest.

## Keep it true

- `memcrumbs log "deployed booking 3.4.1 to web-srv"` leaves a dated line, once for each thing that happened and not after
  every step.
- `memcrumbs check` after editing finds secrets, broken links, pages that grew too long and pages nobody has checked for a
  while.
- `memcrumbs suggest` offers repairs it can find by itself, such as two pages that say the same or questions the wiki keeps
  failing to answer. [Each offer](https://mikedconcepcion.github.io/memcrumbs/docs/cli.md#suggest) shows its reason and its change, and nothing happens without your yes.
