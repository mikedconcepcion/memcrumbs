"""An index engine in plain Python, without SQL: every question of `memcrumbs.engine.Engine` answered by a loop over the
rows. It is slow and it is small: it shows that the interface is enough to answer a lookup."""
import math
import re

from memcrumbs import cites
from memcrumbs.engine import FIELDS, WEIGHTS, Engine
from memcrumbs.rank import BadMatch

TEXT = ("title", "section", "body", "tags")
WORD = re.compile(r"\w+")
TERM = re.compile(r'"([^"]*)"(\*?)')
K1, B = 1.2, 0.75


def stem(word):
    """Enough of a stemmer for the words of these tests."""
    for ends in (("s",), ("ing", "ed")):
        for end in ends:
            if word.endswith(end) and len(word) - len(end) >= 3:
                word = word[:-len(end)]
    return word


def words(text):
    return [stem(w) for w in WORD.findall((text or "").lower())]


def phrases(expr):
    """[(stemmed words, last one is a prefix)] of `"a b" OR ("c"* OR "d")`."""
    if TERM.sub("", expr).strip(" ()").replace("OR", "").strip(" ()"):
        raise BadMatch("cannot read %r" % expr)
    return [(words(m.group(1)), bool(m.group(2))) for m in TERM.finditer(expr) if words(m.group(1))]


def hits(tokens, phrase):
    ws, prefix = phrase

    def same(i, k):
        return tokens[i + k] == ws[k] or (prefix and k == len(ws) - 1 and tokens[i + k].startswith(ws[k]))
    return [i for i in range(len(tokens) - len(ws) + 1) if all(same(i, k) for k in range(len(ws)))]


class Plain(Engine):
    def __init__(self, files, changed=()):
        """files: [(path, [Doc, ...])], in the order they were indexed; changed: {path: time}."""
        self.rows, self.files, self._changed, self._cites = [], [p for p, _ in files], dict(changed), []
        for n, (path, docs) in enumerate(files, 1):
            self._cites += cites.rows(path, docs)
            for i, d in enumerate(docs):
                self.rows.append(dict(rowid=n * 1000 + i, kind=d.kind, path=d.path, loc=d.loc, title=d.title,
                                      section=d.section, body=d.body, tags=d.tags, verified=d.verified, status=d.status,
                                      flags=d.flags, words={c: words(getattr(d, c)) for c in TEXT}))

    def _passing(self, kinds, filters):
        filters = filters or {}
        like = [re.compile(".*%s.*" % re.escape(p.replace("\\", "/")).replace("%", ".*").replace("_", "."), re.I | re.S)
                for p in filters.get("path", [])]
        for r in self.rows:
            if (not kinds or r["kind"] in kinds) and all(rx.fullmatch(r["path"]) for rx in like) and (
                    not filters.get("status") or (r["status"] or "").lower() in filters["status"]):
                yield r

    def _found(self, expr):
        """{rowid: score} over the whole index: BM25 as SQLite's FTS5 reckons it, the best one lowest."""
        size = {r["rowid"]: sum(len(w) for w in r["words"].values()) for r in self.rows}
        mean, out = sum(size.values()) / (len(self.rows) or 1), {}
        for ph in phrases(expr):
            tf = {r["rowid"]: sum(WEIGHTS[c] * len(hits(r["words"][c], ph)) for c in TEXT) for r in self.rows}
            n = sum(1 for f in tf.values() if f)
            idf = max(math.log((len(self.rows) - n + 0.5) / (n + 0.5)), 1e-6)
            for rowid, f in tf.items():
                if f:
                    out[rowid] = out.get(rowid, 0.0) - idf * f * (K1 + 1) / (f + K1 * (1 - B + B * size[rowid] / mean))
        return out

    def scores(self, expr, limit, kinds=None, filters=None):
        found, ok = self._found(expr), {r["rowid"] for r in self._passing(kinds, filters)}
        return dict(sorted(((r, s) for r, s in found.items() if r in ok), key=lambda x: (x[1], x[0]))[:limit])

    def matching(self, expr, limit, kinds=None, filters=None):
        by, looked = {r["rowid"]: r for r in self.rows}, phrases(expr)
        return [dict({f: by[r].get(f) for f in FIELDS}, score=s, snippet=self._snippet(by[r]["body"], looked))
                for r, s in self.scores(expr, limit, kinds, filters).items()]

    @staticmethod
    def _snippet(body, looked):
        spans = list(WORD.finditer(body or ""))
        tokens, marks = [stem(m.group().lower()) for m in spans], set()
        for ph in looked:
            marks |= {i + k for i in hits(tokens, ph) for k in range(len(ph[0]))}
        return " ".join("[%s]" % m.group() if i in marks else m.group() for i, m in enumerate(spans[:14]))

    def count(self, expr):
        return len(self._found(expr))

    def among(self, expr, rowids, count):
        return set(rowids) & set(self._found(expr))

    def listed(self, kinds, filters, limit, chars, heads):
        rows = sorted(self._passing(kinds, filters), key=lambda r: (r["path"], r["rowid"] if heads else r["loc"]))
        if heads:
            rows = [r for i, r in enumerate(rows) if not i or rows[i - 1]["path"] != r["path"]]
        return [dict({f: r.get(f) for f in FIELDS}, score=0, snippet=(r["body"] or "")[:chars]) for r in rows[:limit]]

    def sizes(self, paths):
        return {p: n for p in paths if (n := sum(r["path"] == p for r in self.rows))}

    def body(self, rowid):
        return next((r["body"] for r in self.rows if r["rowid"] == rowid), "")

    def head(self, path):
        return next(((r["loc"], r["title"]) for r in self.rows if r["path"] == path), None)

    def pages(self):
        return sorted((p for p in self.files if p.lower().endswith(".md")), key=lambda p: (len(p), p))

    def changed(self, paths):
        return {p: self._changed[p] for p in paths if p in self._changed}

    def cites(self, target):
        return [r[1:] for r in self._cites if r[0] == target]

    def total(self):
        return len(self.rows)
