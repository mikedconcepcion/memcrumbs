"""One running program, asked a line at a time. A `D` line goes to CuttleDB, the others to CuttleSearch."""
import contextlib
import os
import re
import subprocess

from memcrumbs.engine import EngineFailed, IndexBroken
from memcrumbs.rank import BadMatch

# no console for the program: with CREATE_NO_WINDOW Windows makes a hidden one, and starts a second program for it (17 ms)
ALONE = getattr(subprocess, "DETACHED_PROCESS", 0)
KQ = 1000                        # the most rows it returns for one match
AHEAD = 4000                     # bytes sent before their replies are read. Windows' pipe holds 4,096: with more, both
                                 # sides could wait for each other, one to send the rest and one to be read
LINE_MAX = 65_000                # bytes of a line CuttleDB takes, less a margin
# what the system says when it does not let a program run: Windows' numbers, then EACCES and EPERM
REFUSED = {4551: "Windows' Smart App Control, or a rule of your company, does not let it run",
           1260: "a rule of this computer or your company does not let it run",
           225: "the virus protection took it for harmful and does not let it run",
           5: "this computer does not let it run", 13: "this computer does not let it run",
           1: "this computer does not let it run"}
_ESC = str.maketrans({"\\": "\\\\", ",": "\\,", "\n": "\\n", "\r": "\\r", "\0": " "})
_SQL = str.maketrans({"\\": "\\\\", "\n": "\\n", "\r": "\\r", "\x1f": "\\s"})
_BACK = {"n": "\n", "r": "\r", "s": "\x1f"}
_ESCAPED, _COMMA, _ROW = re.compile(r"\\(.)", re.S), re.compile(r"(?<!\\),"), re.compile(r"(?<!\\);")


def cell(v):
    """A value as INSERT reads it."""
    return str(v) if isinstance(v, (int, float)) else (v or "").translate(_ESC)


def sql_line(hid, statement, values=()):
    """One statement with its values beside it: they are never read as SQL."""
    vals = ["i%d" % v if isinstance(v, int) else "s" + v.translate(_SQL) for v in values]
    return "\x1f".join(["SQL %d %s" % (hid, statement.translate(_SQL))] + vals)


def plain(text):
    """A text of a reply without its escapes."""
    if "\\" not in text:
        return text
    return _ESCAPED.sub(lambda m: _BACK.get(m[1], m[1]), text)


def cells(reply, ends=","):
    """The cells of a reply, split at its unescaped commas and unescaped. With ends=",;" a list of rows."""
    if "\\" not in reply:
        return reply.split(",") if ends == "," else [r.split(",") for r in reply.split(";")]
    text = reply.replace("\\\\", "\0")               # no line of the program holds a NUL: a backslash left escapes a sign
    out = [[plain(c).replace("\0", "\\") for c in _COMMA.split(r)] for r in (_ROW.split(text) if ends == ",;" else [text])]
    return out[0] if ends == "," else out


class Host:
    def __init__(self, program, folder, index=None, first=()):
        """Started, not waited for. `index` is an index file in `folder`, or None for no rows; `first` are commands of
        CuttleDB it is given at once. File names are relative to the folder, so its own name may be in any script."""
        self.first, self.up = list(first), False
        self.keyed = index is None      # whether the indexes that only a change needs are made (rows.keys)
        self.asked = 0                  # questions about matches: a check that passes must have asked some
        try:
            self.p = subprocess.Popen([str(program), "idx:" + index if index else os.devnull, "--db"], cwd=str(folder),
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      creationflags=ALONE)
        except OSError as e:
            code = getattr(e, "winerror", None) or e.errno
            raise EngineFailed(REFUSED.get(code) or "it does not start (%s %s)" % (type(e).__name__, code),
                               refused=code in REFUSED) from None
        try:
            self._send([b"D %s\n" % c.encode("utf-8", "surrogatepass") for c in self.first])
        except OSError:
            pass                        # it has ended already: `ready` says why

    def _send(self, lines):
        self.p.stdin.write(b"".join(lines))
        self.p.stdin.flush()

    def _read(self):
        r = self.p.stdout.readline()
        if not r.endswith(b"\n"):
            raise EngineFailed("it ended while it was asked")
        return r.decode("utf-8", "surrogatepass").rstrip("\r\n")

    def ready(self):
        """Wait until it is up and has done its first commands; their replies, the first time."""
        if self.up:
            return []
        if not self.p.stdout.readline().startswith(b"ready "):
            self.p.kill()
            why = self.p.stderr.read().decode("utf-8", "replace").strip().splitlines()
            raise EngineFailed((why or ["it ended at its start"])[-1][:200])
        self.up = True
        return [self._ok(c, self._read()) for c in self.first]

    def leave(self):
        """It ends when its input does."""
        with contextlib.suppress(OSError):
            self.p.stdin.close()

    def close(self):
        for f in (self.p.stdin, self.p.stdout, self.p.stderr):
            try:
                f.close()
            except OSError:
                pass
        try:
            self.p.wait(5)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()

    def lines(self, texts):
        """Each line's reply. They are sent some ahead of the replies: a line costs 3 µs so, and 17 one by one."""
        self.ready()
        out, i = [], 0
        data = [t.encode("utf-8", "surrogatepass") + b"\n" for t in texts]
        try:
            while i < len(data):
                n, size = i + 1, len(data[i])
                while n < len(data) and size + len(data[n]) <= AHEAD:
                    size += len(data[n])
                    n += 1
                self._send(data[i:n])
                out += [self._read() for _ in range(i, n)]
                i = n
        except (OSError, ValueError) as e:
            raise EngineFailed("it ended while it was asked (%s)" % type(e).__name__) from None
        return out

    def line(self, text):
        return self.lines([text])[0]

    # ---- CuttleDB
    @staticmethod
    def _ok(command, reply):
        if not reply.startswith("D +OK"):
            raise EngineFailed("CuttleDB refused %s: %s" % (command.split(" ", 1)[0], reply[2:122]))
        return reply[6:]

    def db(self, *commands):
        """The reply to each command, without its +OK."""
        return [self._ok(c, r) for c, r in zip(commands, self.lines(["D " + c for c in commands]))]

    def sql(self, hid, statement, values=()):
        """Rows as lists of texts, or how many rows a change took."""
        r = self.db(sql_line(hid, statement, values))[0]
        if not r.startswith("["):
            return int(r.split(" ")[0])
        if not r.endswith("]"):
            raise EngineFailed("an answer was cut short")
        return cells(r[1:-1], ",;")[1:]

    def having(self, hid, table, value):
        """Every row whose first column is `value`. A reply holds 128 KB, so many rows are read one by one."""
        at = self.db("FIND %d %d 0 %s" % (hid, table, value.translate(_SQL)))[0].strip("[]")
        return self.get(hid, table, [int(x) for x in at.split(";") if x])

    def get(self, hid, table, rows):
        return [cells(r) for r in self.db(*["GET %d %d %d" % (hid, table, i) for i in rows])]

    # ---- CuttleSearch
    def rows(self, hid, rowids):
        """The rows of docs with these numbers: (its place in the table, its cells), or None for one that is not there.
        The text index knows the places, so CuttleDB needs no index of the numbers for it."""
        if not rowids:
            return []
        self.ready()
        try:
            self._send([b"G %d %s\n" % (hid, " ".join(map(str, rowids)).encode())])
            out = [self._read() for _ in rowids]
        except OSError as e:
            raise EngineFailed("it ended while it was asked (%s)" % type(e).__name__) from None
        if any(not r.startswith("G ") for r in out):
            raise IndexBroken("the text index and the rows are not of one time")
        return [None if r == "G -" else (int(r.split(" ", 2)[1]), cells(r.split(" ", 2)[2])) for r in out]

    def match(self, expr, k=KQ):
        """([(row, score as FTS5 gives it)], rows matched)."""
        self.asked += 1
        r = self.line("M %d %s" % (k, expr.replace("\r", " ").replace("\n", " "))).split()
        if not r or r[0] != "R":
            raise BadMatch(" ".join(r)[:120])
        n = int(r[1])
        return [(int(r[5 + 2 * i]), -int(r[6 + 2 * i]) / 2.0 ** 44) for i in range(n)], int(r[2])

    def mark(self, mode, rows=()):
        """The matches that follow see only these rows ('+'), all but these ('-'), or every row again ('0')."""
        if not self.line("A %s%s" % (mode, "".join(" %d" % i for i in rows))).startswith("A "):
            raise EngineFailed("it refused a set of rows")

    def phrases(self, expr):
        """What the snippets that follow mark."""
        r = self.line("P " + expr.replace("\r", " ").replace("\n", " "))
        if not r.startswith("P "):
            raise BadMatch(r[:120])

    def snippets(self, hid, table, column, rows):
        """FTS5's snippet(…, '[', ']', '…', 14) of that column, a row at a time."""
        out = self.lines(["S %d GET %d %d %d" % (column, hid, table, i) for i in rows])
        if any(not r.startswith("S ") for r in out):
            raise EngineFailed("it made no snippet")
        return [plain(r[2:]) for r in out]
