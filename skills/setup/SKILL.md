---
name: setup
description: Set up memcrumbs (project memory) in the repository that is open. Use when the user asks for project memory, asks to set up or start memcrumbs, or types /memcrumbs:setup.
---

# Set up memcrumbs in this repository

1. Run `memcrumbs init` from the repository. It makes the wiki outside the repository and indexes the documents and the
   code; nothing in the repository changes. If it says that Python is missing, tell the user and stop.
2. It names the files it would change next: a block in `CLAUDE.md`, and rules in `.claude/settings.json` that let you look
   things up without asking and make Claude Code ask before each decision that is the user's. Show the user that line and
   ask for a yes.
3. On the yes: `memcrumbs init --yes`. On a no: stop here; `memcrumbs find` works without it.
4. Ask the last question it prints, how the user wants work done, and run the form they choose.
5. Offer the first draft of the wiki (`memcrumbs guide start`): a few rules and traps taken from what the repository
   already says. The user approves each line with the memcrumbs-review skill. Never approve for them.

To undo it all: `memcrumbs init --remove` gives the repository's files back as they were and keeps the wiki.
