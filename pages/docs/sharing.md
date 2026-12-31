# Sharing a wiki

Ana found out on Monday that cone 6 bends early on the top shelf. On Thursday Ben asks his agent about cone 6, on
another computer, and the answer is there. For that the wiki has to be in a place both of them can reach, and memcrumbs
uses the one you already have: a Git repository.

There is no server and no account. The pages travel with `git push` and `git pull`, you see every change in the history,
and a pull request works for a rule as it does for code.

## Share yours

Pick a folder in the repository the others can read. It may be the code's own repository or one that holds only wikis.

```
memcrumbs share --to team-notes
```

memcrumbs says what goes where and asks before it moves anything. Commit that folder and push it. That is all.

## Join one

Clone the repository, or pull it, and name the folder:

```
memcrumbs join team-notes
```

When the wiki lies in the code's repository, `join` knows where the code is. Otherwise it asks, or you say it with
`--code PATH`. It then makes the index and connects your agent, as `init` does.

Joining means trust. Whoever can push to that repository can write pages that your agent will read, and a rule that one
of you approved counts as approved for all. Plugins are programs, so each one waits for your own yes, on each computer,
and again after it changes (`memcrumbs plugins`).

## What is shared and what stays yours

| In the shared folder, for everybody | On your computer only |
|---|---|
| the wiki, with the journal and the record of approvals | the index |
| `memcrumbs.toml`: what to index, limits, synonyms, facts | where the code is, folders of documents outside the repository |
| plugins | `secrets.deny`, scheduled skills |
| `.gitattributes`: how Git merges the pages | `[index]`, `[update]`, `[suggest]` and `[reference]` |

Your own settings are in `<projects_dir>/<name>/memcrumbs.toml` ([where that is](https://mikedconcepcion.github.io/memcrumbs/docs/config.md#where-projects-live)). They win
over the shared ones, for you alone.

Some settings read what one person did: the transcripts of their sessions, the log of their questions, the daily look at
PyPI. If somebody turns one of these on in the shared file, nothing happens on your computer, and `memcrumbs check` tells
you that it is there. The same goes for a wiki, a folder of documents or a code folder that the shared file names outside
its own repository.

Run `memcrumbs check` before the first push. It names each setting and each page's `sources` that hold a path of your own
computer, and any text that looks like a secret, because after the push everybody with the repository has it.

## When two people change one page

Most days Ana and Ben each add a line at the end of the same list. Git alone stops there and calls it a conflict.
memcrumbs merges it. Both lines stay, and a line that one of them reworded or took out stays reworded or gone.

It leaves the decision to you when there is one to make. If both reworded the same rule, or gave one fact two values, Git
stops as it always does, both versions are in the file, and `check` and the session header name the line until somebody
has chosen.

In the journal each line carries the name of who wrote it, and an agent's line says so:

```
- 2026-03-12 14:05 cone 6 bends early on the top shelf · Ana (agent)
```

A clone where nobody ran `memcrumbs join` gets Git's usual merge. You see more conflicts there and lose nothing. The same
goes for the merge button of a website such as GitHub, which does not run memcrumbs. When it reports a conflict, merge the
branch in your clone and push the result.

## Going back

`memcrumbs share --undo`, on the computer that shared it, brings the wiki and the settings back to where they were.
`memcrumbs join FOLDER --undo` leaves a wiki you joined: your own settings, your index and the wiring go, and the shared
folder stays as it is.
