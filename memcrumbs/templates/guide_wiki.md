# Writing the wiki (markdown pages under the project's `wiki/`)

- One topic a page, under 300 lines, frontmatter `title / summary / verified / tags / sources` (+ `status`, `aliases`):
  `memcrumbs template` prints a skeleton.
- `verified:` is the day you checked the facts against the live system or the code; `memcrumbs verify <page>` sets it.
- Update a page once at the end of a task, not after every step. Dated events go in the journal (`memcrumbs log`).
- Gotchas go in `gotchas.md` `## Top` (one line, the most expensive first, with a link to the detail page), standing rules
  in `rules.md` `## Top`. They reach the session header after the owner approves them (the memcrumbs-review skill).
- A trap that bit: if a gotcha line names it, `memcrumbs gotcha --hit "<words of the line>"`; if not, `memcrumbs gotcha
  --add "<the trap, one line>"`. At two bites memcrumbs offers the line for the header; never move it yourself.
- A current value (version, port, host) lives once, in `facts.md` (`| key | value | about | source | verified |`);
  elsewhere write `{{fact:key}}`.
- Never write secret values (passwords, keys, tokens): write where they live. `memcrumbs check` flags secret-looking text.
- Blocks between `<!-- memcrumbs:gen NAME -->` and `<!-- memcrumbs:end -->` are machine-written: do not edit them by hand.
- Refreshing pages costs tokens, so the owner decides which: `memcrumbs plan next` hands you the next approved one; update
  it from what changed, `memcrumbs verify <page>`, repeat, and stop when it says the budget is reached. A small fix to a
  page you are working on is fine; a sweeping refresh is not.
