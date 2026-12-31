"""One indexed piece of text, as every source hands it to the index (plugins import it from `memcrumbs.sources`)."""
import re

from memcrumbs.record import record


@record
class Doc:
    kind: str
    path: str
    loc: int
    title: str
    section: str
    body: str
    tags: str = ""
    verified: str = ""
    status: str = ""
    flags: str = ""
    cites: str = ""          # `sources:` of the page, for the citation index (not searched)


def split_ident(s):
    """Identifier words, so `issue_refund`, `ProfileValidator` and `Register-Tasks` match "refund", "validator",
    "tasks" (the tokenizer keeps `issue_refund` whole for exact lookups)."""
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", s)
    words = [w for w in re.split(r"[^A-Za-z0-9]+", s.lower()) if w]
    return " ".join(words + [a + b for a, b in zip(words, words[1:]) if len(a) == 1])   # GZip: "gzip" too
