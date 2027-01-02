"""Skill suggester: repeated work becomes a private skill or a rule, on the owner's yes.

Sources (deterministic, no model):
- session transcripts (opt-in `[suggest] transcripts = true`): command sequences of 2–4 steps that repeat across
  sessions (wrappers and everyday commands skipped), and status queries run over and over; ranked by
  occurrences × days, with a floor;
- read counts: a runbook agents keep re-reading;
- the wiki: one imperative rule restated on two or more pages and missing from rules.md.

memcrumbs scaffolds; it never writes the steps. `apply` writes `.claude/skills/NAME/SKILL.md` in the repo with a
name, pointers to wiki pages and the counts; the session's agent writes the steps after the owner's yes, from
what `suggest show` lists. The skill's name is read from the steps' names (a tool and its subcommand, a script's
stem: `skill_names`); no other command text from transcripts (arguments, paths, hosts) goes into a file. A live or
destructive procedure defaults to `disable-model-invocation: true` (only the owner starts it, and its description
costs nothing).
Apply-time options: `--name NAME`, `--owner-only`, `--agent-may-use`. Unused skills: the host's `/skill-doctor`."""
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path

from memcrumbs import engines, markdown, plan
from memcrumbs.curate import rule_key, with_rule
from memcrumbs.extras import skill_names, suggest_flow as sf, transcripts
from memcrumbs.extras.steps import EVERYDAY, head
from memcrumbs.suggest import Suggestion
from memcrumbs.util import read_text, shq

LIVE = re.compile(r"(?i)ssh|scp|rsync|plink|pscp|invoke-command|enter-pssession|deploy|restart|stop|kill|remove|"
                  r"delete|drop|reboot|publish|release|push")
LIVE_WORDS = re.compile(r"(?i)\b(live|prod|production)\b")
CODE_SPANS = re.compile(r"```.*?```|~~~.*?~~~|`[^`\n]+`", re.S)
STATUS_WORD = re.compile(r"(?i)status|health|ping|uptime|ready|alive")
READ_ONLY = re.compile(r"(?i)^(get-|test-|show\b|list\b|ps\b|uptime|ping|curl|wget|invoke-webrequest|invoke-restmethod|"
                       r"systemctl status|sc(\.exe)? query|docker ps|kubectl get|service \S+ status)")
COPY = {"scp", "rsync", "cp", "mv", "copy-item", "move-item", "robocopy", "xcopy", "pscp"}
MIN_SEQ, MIN_RUNS, MIN_SESSIONS, MIN_READS = 10, 20, 2, 8
TOP = 3                                    # skill offers listed; --kind skill --full lists the rest
RULE = re.compile(r"(?i)^\s*[-*]\s+.*\b(always|never|must|do not|don't|only)\b")


def sequences(events):
    """{(heads…): (runs, sessions, days, forms, steps)} for repeated 2–4 step sequences of non-everyday commands, one
    per cycle. The cycle is represented by its best-evidenced form (runs × days), not its longest; a form
    folds into it when its steps are all steps of the cycle, when it contains the cycle's most frequent step (a
    longer variant or a fragment), or when it is a rotation. `forms` counts what folded in; `runs` stays the
    representative's own count, since the runs of overlapping forms are the same runs counted again."""
    per = {}
    for day, sess, kind, val in events:
        if kind == "cmd":
            h = head(val)
            if h and h.split()[0] not in EVERYDAY:
                seq = per.setdefault(sess, [])
                if not seq or seq[-1][1] != h:
                    seq.append((day, h))
    runs, where = Counter(), {}
    for sess, seq in per.items():
        for n in (2, 3, 4):
            for i in range(len(seq) - n + 1):
                gram = tuple(h for _, h in seq[i:i + n])
                if len(set(gram)) < 2:
                    continue
                runs[gram] += 1
                where.setdefault(gram, set()).add((sess, seq[i][0]))
    keep = {g: (n, len({s for s, _ in where[g]}), len({d for _, d in where[g]})) for g, n in runs.items()
            if n >= MIN_SEQ and len({s for s, _ in where[g]}) >= MIN_SESSIONS}
    count = Counter(h for seq in per.values() for _, h in seq)
    families = []                                  # best evidence first; variants and fragments fold in
    for g in sorted(keep, key=lambda g: (-keep[g][0] * keep[g][2], -len(set(g)), g)):
        fam = next((f for f in families if set(g) <= f["steps"] or f["top"] in g or _inside(f["rep"], g + g)), None)
        if fam is None:
            families.append(dict(rep=g, steps=set(g), forms=1, top=max(g, key=lambda h: (count[h], h))))
        else:
            fam["forms"] += 1
            fam["steps"] |= set(g)
    return {f["rep"]: keep[f["rep"]] + (f["forms"], tuple(sorted(f["steps"]))) for f in families}


def _inside(short, long):
    return any(long[i:i + len(short)] == short for i in range(len(long) - len(short) + 1))


def statuses(events):
    """{head: (runs, days)} for read-only status queries run at least MIN_RUNS times on MIN_SESSIONS days."""
    runs, days = Counter(), {}
    for day, _, kind, val in events:
        if kind != "cmd":
            continue
        h = head(val)
        if not h or h.split()[0] in EVERYDAY or h.split()[0] in COPY or not READ_ONLY.match(val):
            continue
        if STATUS_WORD.search(val) or h in ("get-service", "get-process", "get-scheduledtask", "get-scheduledtaskinfo"):
            runs[h] += 1
            days.setdefault(h, set()).add(day)
    return {h: (n, len(days[h])) for h, n in runs.items() if n >= MIN_RUNS and len(days[h]) >= MIN_SESSIONS}


def _named(book, steps, used):
    """(name, title): a matching runbook's name, else one read from the steps (`skill_names`); unique in `used`."""
    if book and slug(book) not in used:
        name, title = slug(book), "Run the %s runbook" % book.replace("-", " ")
    else:
        name, title = skill_names.readable(steps, used)
    used.add(name)
    return name, title


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "procedure"


def skill_path(project, name):
    repo = project.repos[0] if project.repos else project.dir
    return Path(repo) / ".claude" / "skills" / name / "SKILL.md"


def scaffold(name, title, evidence, pages, owner_only):
    lines = ["---", "name: %s" % name,
             "description: %s (suggested by memcrumbs; the agent writes the steps and this description after the "
             "owner's yes)" % title]
    if owner_only:
        lines.append("disable-model-invocation: true")
    lines += ["---", "# %s" % title, "", "Suggested by memcrumbs: %s." % evidence, "", "## When to use", "",
              "(the agent writes this after the owner's yes)", "", "## Steps", "",
              "(the agent writes the steps; facts stay in the wiki and are pointed to, not copied)"]
    if pages:
        lines += ["", "## Wiki", ""] + ["- `memcrumbs page %s`" % shq(p) for p in pages]
    lines += ["", "## When done", "", "Leave a one-line note of the outcome (it goes to the wiki journal and the "
              "terminal):", "`memcrumbs log \"<what happened, one line>\" --skill %s`" % name]
    return "\n".join(lines) + "\n"


def _skill(project, kind, key, why, action, evidence_line, name, title, pages, live, score, cheap=False):
    def make(n, owner_only, t=title):
        return [(skill_path(project, n), scaffold(n, t, evidence_line, pages, owner_only))]

    def tailor(s, args):
        n = slug(getattr(args, "name", None) or name)
        if n != name and skill_path(project, n).exists():
            raise SystemExit("memcrumbs: the skill %s already exists; pick another --name (nothing written)" % n)
        owner = (live or getattr(args, "owner_only", False)) and not getattr(args, "agent_may_use", False)
        return replace(s, changes=make(n, owner, n.replace("-", " ").capitalize() if n != name else title))
    if skill_path(project, name).exists():
        return None
    return Suggestion(kind, key, why, action + (" (owner-only: it touches live systems)" if live else ""),
                      [evidence_line], risk="writes-outside-wiki", changes=make(name, live),
                      agent="write the skill's description, When to use and Steps from the evidence and the wiki "
                            "pages listed; keep facts in the wiki", score=score, cheap=cheap, tailor=tailor)


def live_runbook(meta, body, stem):
    """A runbook touches live systems when it says `destructive:`, its name holds a live verb, its summary, tags or
    aliases name live or production, or a step in its code runs remotely or deploys: its skill is then owner-only."""
    if markdown.truthy(meta.get("destructive")) or LIVE.search(stem):
        return True
    said = " ".join(" ".join(map(str, v)) if isinstance(v, list) else str(v)
                    for v in (meta.get(k) for k in ("summary", "tags", "aliases")) if v)
    return bool(LIVE_WORDS.search(said)) or any(LIVE.search(span) for span in CODE_SPANS.findall(body))


def _runbook(project, words):
    if not engines.built(project):
        return None
    try:
        store = engines.open_index(project)
    except Exception:
        return None
    try:
        hits = store.search(words, kinds=["runbook"], limit=1)
    finally:
        store.close()
    return Path(hits[0]["path"]).stem if hits else None


def _flows(project, evs, sequences_offered, used):
    """Task flows and pipelines (suggest_flow), unless a sequence offer already covers the flow's own steps."""
    covered = [set(s.key[4:].split(" > ")) for s in sequences_offered]
    out = []
    for f in sf.flows(evs)[:sf.TOP]:
        steps, what = f["steps"], "pipeline" if f["pipeline"] else "task flow"
        if any(f["own"] <= c for c in covered):
            continue
        book = _runbook(project, " ".join(steps))
        name, title = _named(book, steps, used)
        more = " (and %d variant(s))" % (f["forms"] - 1) if f["forms"] > 1 else ""
        s = _skill(project, "skill", "flow:" + " > ".join(steps), "the %s %s ran in %d tasks on %d day%s%s" % (
                   what, " → ".join(steps), f["tasks"], f["days"], "s" if f["days"] != 1 else "", more),
                   "scaffold the skill %s: %s" % (name, "a script would do, or a skill that runs it" if f["pipeline"]
                                                  else "its steps as a checklist"),
                   "%d tasks on %d day(s), in %d form(s)" % (f["tasks"], f["days"], f["forms"]), name, title,
                   [book] if book else [], bool(LIVE.search(" ".join(steps))), f["tasks"] * f["days"] * len(steps),
                   cheap=True)
        if s:
            out.append(s)
    return out


def _skills(project, cheap_only=False):
    """Skill offers. The transcript scans run in the daily scan too: parsing is cached per file and the mining is
    fast, so an offer pings the header once usage passes a threshold; the owner decides whether to look."""
    out = []
    evs = transcripts.events(project)                  # [] unless transcripts are opted in
    if evs:
        used = set()
        for gram, (runs, sess, days, forms, steps) in sorted(sequences(evs).items(),
                                                             key=lambda kv: -kv[1][0] * kv[1][2]):
            book = _runbook(project, " ".join(steps))
            name, title = _named(book, gram, used)
            more = " (and %d longer or partial form(s) of it; steps seen: %s)" % (forms - 1, ", ".join(steps)) \
                if forms > 1 else ""
            s = _skill(project, "skill", "seq:" + " > ".join(gram), "the sequence %s ran %d times in %d sessions on %d "
                       "days%s" % (" → ".join(gram), runs, sess, days, more), "scaffold the skill %s" % name,
                       "%d runs in %d sessions on %d days, in %d form(s)" % (runs, sess, days, forms), name, title,
                       [book] if book else [], bool(LIVE.search(" ".join(steps))), runs * days, cheap=True)
            if s:
                out.append(s)
        for h, (runs, days) in sorted(statuses(evs).items(), key=lambda kv: -kv[1][0] * kv[1][1]):
            name, title = skill_names.unique(skill_names.slug(h + " status"), used), "Status check with %s" % h
            used.add(name)
            s = _skill(project, "skill", "status:" + h, "a status query (%s) ran %d times on %d days" % (h, runs, days),
                       "scaffold a status skill %s (a script or skill beats repeating it; a schedule is up to you)"
                       % name, "%d runs on %d days" % (runs, days), name, title, [], False,
                       runs * days, cheap=True)
            if s:
                out.append(s)
        out += _flows(project, evs, [s for s in out if s.key.startswith("seq:")], used)
    reads = plan.hits(project)
    for p in project.wiki_pages():
        n = reads.get(project.rel(p), 0)
        if n < MIN_READS or not (p.parent.name == "runbooks" or
                                 str(markdown.frontmatter(read_text(p))[0].get("kind") or "") == "runbook"):
            continue
        meta, body, _ = markdown.frontmatter(read_text(p))
        live = live_runbook(meta, body, p.stem)
        s = _skill(project, "skill", "runbook:" + p.stem, "the runbook %s was read %d times" % (project.rel(p), n),
                   "scaffold a skill that runs it", "the runbook was read %d times" % n, slug(p.stem),
                   str(meta.get("title") or p.stem), [p.stem], live, n, cheap=True)
        if s:
            out.append(s)
    return out


def _rules(project, cheap_only=False):
    """An imperative line restated on two or more pages (or the journal) and missing from rules.md."""
    rules_page = project.wiki / "rules.md"
    have = {rule_key(ln) for ln in read_text(rules_page).splitlines()} if rules_page.exists() else set()
    seen = {}
    for p in project.wiki_pages():
        if p == rules_page:
            continue
        for ln in markdown.frontmatter(read_text(p))[1].splitlines():
            if RULE.match(ln) and len(rule_key(ln)) > 20:
                seen.setdefault(rule_key(ln), {})[project.rel(p)] = ln.strip()
    out = []
    for key, where in sorted(seen.items()):
        if len(where) < 2 or key in have:
            continue
        line = next(iter(where.values()))
        new = with_rule(read_text(rules_page) if rules_page.exists() else "# Rules\n", line)
        out.append(Suggestion("rule", key[:80], "a rule is restated on %d pages but is not in rules.md" % len(where),
                              "add it to rules.md ## Top (it reaches the header after the owner's review)",
                              ["on: " + ", ".join(sorted(where))], changes=[(rules_page, new)], score=len(where)))
    return out


SUGGESTERS = {"skill": _skills, "rule": _rules}
