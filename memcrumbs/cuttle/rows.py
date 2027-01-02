"""What a change of the index does: to state.json's lists, and to the rows of CuttleDB.

A file owns the row numbers [its number << ROWID_BITS, …), as in `memcrumbs.store`, and a replaced file gets a new number:
so both engines break a tie the same way."""
from memcrumbs import cites
from memcrumbs.cuttle.files import ROWID_BITS
from memcrumbs.cuttle.host import LINE_MAX, cell, sql_line
from memcrumbs.engine import EngineFailed

DOCS = ("rid", "ridn", "kind", "path", "loc", "verified", "status", "flags", "title", "section", "body", "tags")
TABLES = (("docs", "rid:2,ridn:0,kind:2,path:2,loc:0,verified:2,status:2,flags:2,title:2,section:2,body:2,tags:2"),
          ("files", "path:2,id:0,test:0"), ("meta", "k:2,v:2"), ("pagefresh", "path:2,changed:2"),
          ("cites", "target:2,token:2,path:2,loc:0,kind:2,status:2,title:2,section:2,n:0"), ("syn", "k:2,alt:2"),
          ("more", "rid:2,part:0,body:2"))
T_DOCS, T_FILES, T_META, T_FRESH, T_CITES, T_SYN, T_MORE = range(7)
SYMBOLS = "path:2,name:2,qual:2,kind:2,line:0,last:0,sig:2,doc:2,n:0"
# a snapshot carries no index: what a question needs is made at the start, and the rest by the first change
ASKED, CHANGED = ((T_CITES, 0), (T_MORE, 0)), ((T_DOCS, 0), (T_FILES, 0), (T_CITES, 2))
MAX_DOCS = (1 << ROWID_BITS) - 1
SHORT = 4000                     # characters kept of a title, a section's name or the tags
PIECE = 15_000                   # characters of a piece of a long body: at most 60,000 bytes


def opening(snap):
    """The commands that open the database 0: read from a snapshot, or made empty."""
    if snap:
        return ["LOAD " + snap] + ["INDEX 0 %d %d" % at for at in ASKED]
    return ["OPEN"] + ["CREATE 0 %s %s" % t for t in TABLES] + ["INDEX 0 %d %d" % at for at in ASKED + CHANGED]


def keys(h):
    """The indexes by which a change finds the rows it takes out: 25 ms for 87,000 sections, so not at each lookup."""
    if not h.keyed:
        h.db(*["INDEX 0 %d %d" % at for at in CHANGED])
        h.keyed = True


def open_symbols(h, snap):
    if snap:
        sid = int(h.db("LOAD " + snap)[0])
    else:
        sid = int(h.db("OPEN")[0])
        h.db("CREATE %d symbols %s" % (sid, SYMBOLS))
    h.db("INDEX %d 0 0" % sid)
    return sid


def change(state, op):
    """One change of state.json's lists. Returns what the rows need: the file's old entry, and its new one."""
    had, old = state["files"], None
    if op[0] == "reset":
        state.update(files={}, fresh={}, top=0, seq=0)
    elif op[0] == "meta":
        state["meta"][op[1]] = op[2]
    elif op[0] == "fresh":
        state["fresh"] = {p: [t, names] for p, t, names in op[1]}
    else:
        old = had.pop(op[1], None)
        if old and old[0] == state["top"]:
            state["top"] = max((f[0] for f in had.values()), default=0)
    if op[0] != "put":
        return old, None
    _, path, source, stamp, docs, syms = op
    kinds, flags = {}, set()
    for d in docs[:MAX_DOCS]:
        kinds[d.kind] = kinds.get(d.kind, 0) + 1
        if d.loc == 1:
            flags.update((d.flags or "").lower().split())
    state["top"] += 1
    state["seq"] += len(syms)
    had[path] = new = [state["top"], source, stamp, kinds, len(syms), len(cites.rows(path, docs)),
                       sum(len(pieces(d.body)) - 1 for d in docs[:MAX_DOCS]), " ".join(sorted(flags))]
    return old, new


def pieces(body):
    """A body in pieces that each fit a line of CuttleDB: nearly always one."""
    body = body or ""
    if len(body) <= PIECE or len(cell(body).encode("utf-8", "surrogatepass")) <= PIECE * 4:
        return [body]
    return [body[i:i + PIECE] for i in range(0, len(body), PIECE)]


def _insert(hid, table, *values):
    return "INSERT %d %d %s" % (hid, table, ",".join(cell(v) for v in values))


class Work:
    """The changes of one session, ready to be sent: `rows` and `syms` say which of the two databases they touch, `anew`
    that both are started empty."""

    def __init__(self, state, ops):
        fresh, ndocs = state["fresh"], state["meta"].get("ndocs")
        last = max((i for i, op in enumerate(ops) if op[0] == "reset"), default=-1)
        self.anew, self.steps = last >= 0, []
        for i, op in enumerate(ops):
            seq = state["seq"]
            old, new = change(state, op)
            if i > last and (old or new):
                self.steps.append((op, old, new, seq))
        self.state = state
        self.told = self.anew or state["fresh"] != fresh or state["meta"].get("ndocs") != ndocs
        self.rows = self.told or bool(self.steps)
        self.syms = self.anew or any((o and o[4]) or (n and n[4]) for _, o, n, _ in self.steps)

    def _lines(self, sid):
        for op, old, new, seq in self.steps:
            path = op[1]
            if old:
                base, n = old[0] << ROWID_BITS, sum(old[3].values())
                for i in range(n):
                    yield sql_line(0, "DELETE FROM docs WHERE rid = ?", [str(base + i)])
                    if old[6]:
                        yield sql_line(0, "DELETE FROM more WHERE rid = ?", [str(base + i)])
                yield sql_line(0, "DELETE FROM files WHERE path = ?", [path])
                if old[5]:
                    yield sql_line(0, "DELETE FROM cites WHERE path = ?", [path])
                if old[4]:
                    yield sql_line(sid, "DELETE FROM symbols WHERE path = ?", [path])
            if new:
                yield from self._put(sid, new, seq, *op[1:])

    def _put(self, sid, new, seq, path, _source, _stamp, docs, syms):
        base = new[0] << ROWID_BITS
        for i, d in enumerate(docs[:MAX_DOCS]):
            body = pieces(d.body)
            yield _insert(0, T_DOCS, str(base + i), base + i, d.kind, d.path, d.loc, d.verified, d.status, d.flags,
                          (d.title or "")[:SHORT], (d.section or "")[:SHORT], body[0], (d.tags or "")[:SHORT])
            for part, text in enumerate(body[1:], 1):
                yield _insert(0, T_MORE, str(base + i), part, text)
        yield _insert(0, T_FILES, path, new[0], 0)
        for i, c in enumerate(cites.rows(path, docs)):
            yield _insert(0, T_CITES, *(v[:SHORT] if isinstance(v, str) else v for v in c), base + i)
        for i, s in enumerate(syms):
            yield _insert(sid, 0, path, s["name"], s["qual"], s["kind"], s["line"], s["end"], s["sig"], s["doc"], seq + i)

    def send(self, h, sid):
        if any(old for _, old, _, _ in self.steps):
            keys(h)
        lines = list(self._lines(sid))
        long = [ln for ln in lines if len(ln) > LINE_MAX // 4 and len(ln.encode("utf-8", "surrogatepass")) > LINE_MAX]
        if long:
            raise EngineFailed("a row is longer than a line of CuttleDB")
        if self.told:
            lines += ["SQL 0 DELETE FROM meta", "SQL 0 DELETE FROM pagefresh",
                      _insert(0, T_META, "ndocs", self.state["meta"].get("ndocs", "0"))]
            lines += [_insert(0, T_FRESH, p, repr(t)) for p, (t, _) in sorted(self.state["fresh"].items())]
        h.db(*lines)


def make_index(h, state):
    """The text index made again from the rows; it is what the matches that follow are asked of."""
    want = sum(sum(f[3].values()) for f in state["files"].values())
    if h.line("N 0") != "N %d" % want:
        raise EngineFailed("the index made does not hold the %d sections" % want)


def save(h, gen):
    """The rows, then the text index with the stamp of that file."""
    h.db("SAVE 0 %s.snap" % gen)
    r = h.line("W 0 %s.csidx\t%s.snap" % (gen, gen))
    if not r.startswith("W "):
        raise EngineFailed(r[:160])
