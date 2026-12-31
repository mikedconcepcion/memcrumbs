# Security

## What memcrumbs promises, and what it does not

memcrumbs keeps secrets **out** of its index, its output and the files it writes. It is not a secrets manager
and never holds a secret on purpose.

**Redaction is best effort.** The filter (`memcrumbs/redact.py`) recognises the shapes in the redaction corpus
(`tests/corpus/redaction.json`): key=value pairs whose key ends in a secret word, CLI flags, auth headers,
credentials in URLs, XML values, bot tokens, private keys and long random strings. It cannot recognise a
secret that looks like ordinary text (a word-list passphrase under an unusual key, a short password in prose).
For values you know, add them to the project's deny list with `memcrumbs secret-add`: it stores only
`sha256:<length>:<hash>`, never the value.

What is enforced:

- Every text that is indexed, printed (text and `--json`) or written passes the filter. If the filter itself
  fails, the file is not indexed and the line is not printed (fail closed).
- `[security] never_index` (defaults: `.env*`, `*.pem`, `*.key`, `*.p12`, `id_rsa*`, `credentials*`,
  `secrets.*`, `.netrc`, `.pgpass`, `.npmrc`, `.pypirc`, `.ssh/`, `.aws/`, `*.tfstate` …) keeps whole files out
  of the index, `page`, `outline` and `sym --body`.
- memcrumbs writes only inside its write set: the project's wiki, its index folder, its `secrets.deny`, and the
  files `wire` names (`CLAUDE.md`, `AGENTS.md`, `.claude/settings.json`, the skill). Any other path raises.
- `memcrumbs scan PATH` checks a folder, a file, an sdist or a wheel; CI runs it on the repo and the built
  artifacts. Lines containing `memcrumbs:allow` are intentional test fixtures and are skipped.
- `check` flags instruction-like text in wiki pages (possible prompt injection); search hits from such pages are
  marked and `page` prints a warning. Treat flagged text as data.
- Code from a project's folder (`plugins/*.py`, or a module that is not an installed package) runs only after a yes on
  this computer, and waits again when it changes. The yes is kept in your user folder, not in the project.
- The owner's review (`review --approve`, `quarantine --lift`, `plugins --allow`, `suggest apply` outside the wiki) asks for a
  typed code at a terminal and refuses when it sees an agent's environment (`CLAUDECODE`, `MEMCRUMBS_AGENT`).
  This is a speed bump that keeps an agent from approving its own lines by habit. It is **not** a security
  boundary: an agent that can run any shell command can get around it, for example by editing the review
  state file or faking a terminal. The boundary is your agent's permission settings.

**The packages for Windows and Linux on x64 carry one program**, CuttleSearch with CuttleDB, which keeps the index
([The index engine](https://mikedconcepcion.github.io/memcrumbs/docs/config.md#the-index-engine)). memcrumbs starts it by its full path inside the package, never by a
name looked up on `PATH`, and only while a command runs. It opens no network port, and memcrumbs passes it nothing but the
index, whose text has gone through the filter above. The file is not signed, so a computer with strict rules can refuse it;
lookups then go on with SQLite. To have no such program at all, install the package without it, which is the same Python
code: `pip install --no-binary memcrumbs memcrumbs`. `engine = "sqlite"` under `[index]` never starts it.

memcrumbs runs no service and installs no per-tool-call hooks. Its only network use is asking PyPI for the newest
release: when you run `memcrumbs update`, and once a day if you turn on `[update] notify`. Nothing about your
projects is sent; the request is a plain read of PyPI's public package index. Its only hook is a
SessionStart command (`memcrumbs -p NAME status --hook`), which never fails the session.

## Reporting a vulnerability

Please report security problems privately through GitHub's "Report a vulnerability" (Security tab of the
repository) rather than in a public issue. Include the memcrumbs version, the command, and — for a redaction
miss — the *shape* of the leaked value with the value itself replaced. We aim to acknowledge reports within a
week.

## Supported versions

Before 1.0 only the latest release gets fixes. From 1.0, the latest minor release of the current major does.
