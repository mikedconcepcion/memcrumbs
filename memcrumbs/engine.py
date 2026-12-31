"""The lookup: ranking and listing, written on the few questions an index engine answers.

`Engine` is the base of every engine. What it asks stands in one block below ("what an engine answers"); how the index is
kept is the engine's own affair. Two engines that answer those questions alike give the same hits in the same order, and
`tests/test_engine.py` holds what each answer must be. SQLite's engine (`store.Store`) is the default and the reference."""
import re
from pathlib import Path

from memcrumbs import rank
from memcrumbs.query import clean, split_filters, term_pairs, wants_code, wants_procedure, wants_tests
from memcrumbs.rank import BadMatch
from memcrumbs.synonyms import TABLE

WIKI_KINDS = ("wiki", "runbook", "decision", "incident", "journal", "fact")
WEIGHTS = {"title": 6.0, "section": 3.0, "body": 1.0, "tags": 2.0}          # BM25's, a column each
# ranking: hand-curated wiki first, raw legacy notes last; superseded crumbs below current ones
BOOST = {"fact": 1.8, "wiki": 1.8, "runbook": 1.8, "decision": 1.8, "incident": 1.8, "journal": 1.0, "doc": 1.15,
         "research": 1.15, "memory": 1.0, "code": 1.0, "bug": 0.9, "legacy": 0.75, "log": 0.5}
STATUS_BOOST = {"superseded": 0.35, "draft": 0.8}
COVERAGE_FLOOR = 0.5             # score x (floor + IDF-weighted share of query terms matched): 0.5 .. 1.5
CODE_INTENT_BOOST = 2.5          # code hits when the question asks for code ("which function …")
PROCEDURE_BOOST = 1.5            # runbook hits when the question asks for steps ("how do I …")
SAME_FILE_DECAY = 0.5            # each further hit from one file scores half the one before
TEST_FACTOR = 0.5                # a test file scores half, unless the question is about tests: tests restate the
TEST_PATH = re.compile(r"/(tests?|testing|__tests__|specs?)/|/test_[^/]*$|_test\.\w+$|\.(test|spec)\.\w+$", re.I)
                                 # words of the code they test, and the answer is usually the code
CANDIDATES = 300
LISTING_SCAN = 2000              # filter-only listings look at this many matching docs
FIELDS = ("rowid", "kind", "path", "loc", "title", "section", "snippet", "verified", "status", "flags", "score")


def expand_kinds(kinds):
    out = []
    for k in kinds or ():
        out += WIKI_KINDS if k == "wiki" else (k,)
    return out or None


def _first_line(text):
    """The telling line of a listed part: a table group's first data row, else its first non-empty line."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if len(lines) >= 3 and lines[0].startswith("|") and set(lines[1]) <= set("|-: "):
        return lines[2]
    return lines[0] if lines else ""


class IndexBroken(Exception):
    """The index's files are unreadable (damaged, or not an index)."""


class Locked(Exception):
    """Another process holds the write lock longer than we are willing to wait."""


class EngineFailed(Exception):
    """The program behind the engine did not start, or ended; the files of the project are untouched. `refused`: this
    computer's protection does not let it run, so trying again only shows the warning again."""

    def __init__(self, why, refused=False):
        super().__init__(why)
        self.refused = refused


class Engine:
    synonyms = TABLE                 # query expansion table (synonyms.build)
    roots = ()                       # the project's repos ("c:/code/app/"): a test path is judged inside them

    def begin(self):
        """In a session and outside a `writer`: the files are read, and what is still to come takes a while. An engine may
        start on its work."""

    def done(self):
        """No more questions are expected: an engine with a program of its own lets it end while the answer is written."""

    # ---- what an engine answers. A doc is a row: a number, its file's `path` and line `loc`, `kind`, `status`, `flags`,
    # `verified`, and the text columns title, section, body and tags. `expr` is a match as `query.term_pairs` writes it,
    # in FTS5's words: "a word" or "a phrase" in quotes, * after the quote for a prefix, OR between them, brackets round
    # a word with its synonyms. Words are stemmed (porter). A string that cannot be read: BadMatch.
    # `kinds` is a list, or None for all; `filters` holds lists under "status" (exact, any case) and "path" (each a part
    # of the path, any case, with LIKE's _ and %).
    def matching(self, expr, limit, kinds=None, filters=None):
        """The best `limit` docs as dicts of FIELDS: BM25 by WEIGHTS (lower is better), a snippet with [the words]."""
        raise NotImplementedError

    def scores(self, expr, limit, kinds=None, filters=None):
        """The same docs, as {rowid: score}."""
        raise NotImplementedError

    def count(self, expr):
        """How many docs match."""
        raise NotImplementedError

    def among(self, expr, rowids, count):
        """Which of these docs match, as a set; `count` is what count(expr) said."""
        raise NotImplementedError

    def listed(self, kinds, filters, limit, chars, heads):
        """Docs by kind and filters alone, as dicts of FIELDS (score 0, the first `chars` of the body as snippet), by path
        and line. `heads`: only the first of them on each path, by path."""
        raise NotImplementedError

    def sizes(self, paths):
        """{path: how many docs it holds}."""
        raise NotImplementedError

    def body(self, rowid):
        raise NotImplementedError

    def head(self, path):
        """(line, title) of a file's first doc, or None."""
        raise NotImplementedError

    def pages(self):
        """The paths of the Markdown files, the shortest first, then by name."""
        raise NotImplementedError

    def changed(self, paths):
        """{path: when its sources last changed}, for the pages whose sources changed after they were verified."""
        raise NotImplementedError

    def cites(self, target):
        """Who cites a file name: [(token, path, loc, kind, status, title, section)]."""
        raise NotImplementedError

    def total(self):
        """How many docs the index holds."""
        raise NotImplementedError

    # ---- the lookup
    def attach_fresh(self, hits):
        """Each hit whose page has sources changed since it was verified gets `src_changed` (a time)."""
        got = self.changed(sorted({h["path"] for h in hits})) if hits else {}
        for h in hits:
            if h["path"] in got:
                h["src_changed"] = got[h["path"]]
        return hits

    def listing(self, kinds, filters, limit):
        """Filters alone (`kind:decision status:rejected`): one hit per matching page, by path. With a status
        filter, a page that only *contains* that verdict (table rows, a section) lists those parts instead, each
        with its path:line, after the pages whose own status matches."""
        if not filters.get("status"):
            hits = self.listed(kinds, filters, limit, 160, heads=True)
        else:
            matched = self.listed(kinds, filters, LISTING_SCAN, 400, heads=False)
            totals = self.sizes(sorted({h["path"] for h in matched}))
            pages, parts = [], []
            for path in dict.fromkeys(h["path"] for h in matched):
                mine = [h for h in matched if h["path"] == path]
                if len(mine) >= totals.get(path, 0):       # every doc of the page carries it: the page's own status
                    pages.append(mine[0])
                else:
                    parts += mine
            hits = (pages + parts)[:limit]
            for h in hits:
                h["snippet"] = _first_line(h["snippet"])
        for h in hits:
            h.pop("rowid", None)
        return self.attach_fresh(hits)

    def _test(self, path):
        s = str(path).replace("\\", "/").lower()
        root = next((r for r in self.roots if s.startswith(r)), None)
        s = s[len(root) - 1:] if root else "/" + "/".join(s.split("/")[-3:])
        return bool(TEST_PATH.search(s))

    def search(self, q, kinds=None, limit=8, per_path=2):
        """Ranked hits as dicts: kind, path, loc, title, section, snippet, verified, status, flags, score.
        Candidates match any query term (BM25 favours docs matching more, and rarer, terms); docs that match
        every term get a bonus."""
        q, filters = split_filters(clean(q))
        kinds = expand_kinds((kinds or []) + filters.get("kind", []))
        pairs = term_pairs(q, self.synonyms)                      # [(term with synonyms, term as typed)]
        if not pairs:
            return self.listing(kinds, filters, limit) if filters else []
        if rank.is_long(pairs):
            pairs = rank.effective_pairs(self, pairs)
        expanded, plain = " OR ".join(e for e, _ in pairs), " OR ".join(p for _, p in pairs)
        try:
            hits = self.matching(expanded, CANDIDATES, kinds, filters)
        except BadMatch:
            hits = []
        if expanded != plain and rank.is_long(pairs):
            try:
                typed = self.scores(plain, CANDIDATES, kinds, filters)
            except BadMatch:
                typed = {}
            rank.damp(typed, hits)
        cover, known = rank.coverage(self, pairs, [h["rowid"] for h in hits], self.total())
        code, proc, tests = wants_code(q), wants_procedure(q), wants_tests(q)
        for h in hits:
            intent = (CODE_INTENT_BOOST if code and h["kind"] == "code" else
                      PROCEDURE_BOOST if proc and h["kind"] == "runbook" else 1.0)
            if not tests and self._test(h["path"]):
                intent *= TEST_FACTOR
            h["score"] = h["score"] * BOOST.get(h["kind"], 1.0) * STATUS_BOOST.get(h["status"], 1.0) * (
                COVERAGE_FLOOR + cover.get(h["rowid"], 1.0)) * intent
            h["answers"] = round(cover.get(h["rowid"], 1.0) * known, 3)     # how much of the question it holds
        hits.sort(key=lambda h: (h["score"], h["path"], h["loc"]))      # deterministic on ties
        seen = {}
        for h in hits:                         # a file's second hit counts half: distinct files come first
            n = seen[h["path"]] = seen.get(h["path"], 0) + 1
            h["score"] *= SAME_FILE_DECAY ** (n - 1)
        hits.sort(key=lambda h: (h["score"], h["path"], h["loc"]))
        rank.follow_links(self, hits, self._stems(),             # one hop: the page a top hit points at
                          [p.strip('"*').lower() for _, p in pairs])
        hits.sort(key=lambda h: (h["score"], h["path"], h["loc"]))
        shown = set()
        for h in hits:
            h.pop("rowid", None)
        out, seen = [], {}
        for h in hits:
            seen[h["path"]] = seen.get(h["path"], 0) + 1
            if seen[h["path"]] <= per_path:
                out.append(h)
                shown.add(h["path"])
            if len(out) >= limit:
                break
        for h in out:                          # a pointer is worth a line only if its page is not listed anyway
            see = h.pop("see", None)
            if see and see["path"] not in shown:
                h["see"] = dict(path=see["path"], loc=see["loc"], title=see["title"], section=see["section"])
        return self.attach_fresh(out)

    def _stems(self):
        """Markdown page slug → path, for following [[links]] (cached per engine)."""
        if getattr(self, "_stem_map", None) is None:
            self._stem_map = {}
            for p in self.pages():
                self._stem_map.setdefault(Path(p).stem.lower(), p)
        return self._stem_map
