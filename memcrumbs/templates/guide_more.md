# The rarer commands

- `--json` on any read command, for scripts · `memcrumbs find --explain "<words>"` shows how a query was read
- `memcrumbs outline src/app.py --kinds def,class --grep load` narrows an outline; with a folder it lists the files
- `memcrumbs fact` lists every current value
- `memcrumbs bench --add "<the question>" --expect <page that answers it>` keeps a lookup that missed, so it is tested
- `memcrumbs log "<outcome>" --skill <name>` when you used a skill: one line on how it went
- `memcrumbs quarantine <page>` takes a suspicious page out of the index until the owner looks
- `memcrumbs status` prints the session header again
