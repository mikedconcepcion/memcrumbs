"""When a lookup's first hit is printed whole. Opening the section a list has just named is one more step for the
agent, and every step sends its whole conversation again; so a first hit that is clearly the answer, or short, is
printed at once. The text is the file's, as `page` prints it: the index holds a long section in pieces."""
from memcrumbs import facts, markdown
from memcrumbs.output import est_tokens
from memcrumbs.util import read_text, split_lines

HOLDS = 0.7                      # a clear hit holds this much of the question's words, by weight
AHEAD = 1.15                     # and scores this many times the second hit
CLEAR_CHARS = 1600               # a clear hit's section is printed whole up to this length
SHORT_CHARS = 600                # any other first hit's
BIG_TOKENS = 400                 # a section over this says its size in the list
HARMLESS = {"unreviewed"}        # flags a page may carry and still be printed whole; the hit's label shows them


def clear(hits, exact=None):
    """Whether the first hit is the answer rather than one of several: pasted error text found word for word, or a
    hit that holds most of the question and leads the second by a margin. Code is read with `sym`, not here."""
    if not hits or hits[0]["kind"] == "code" or "answers" not in hits[0]:
        return False
    return bool(exact) or hits[0]["answers"] >= HOLDS and (
        len(hits) < 2 or hits[0]["score"] <= AHEAD * hits[1]["score"])         # scores are negative: lower is better


def section(hit, cache):
    """(the lines of the section a hit lies in, its subsections included; the page's lines). For a page's own entry,
    which holds the summary and the headings, both are the page. None for the first when the file no longer has that
    section at that line, and for both when it is no page."""
    path = str(hit["path"])
    if hit["kind"] in ("code", "fact") or not path.lower().endswith((".md", ".markdown")):
        return None, None
    if path not in cache:
        try:
            _, body, fm = markdown.frontmatter(read_text(path))
        except OSError:
            body, fm = "", 0
        lines = split_lines(body)
        cache[path] = lines, fm, markdown.headings(lines)
    lines, fm, heads = cache[path]
    if not hit["section"] or hit["section"].startswith("symptom: "):
        return lines, lines
    above = [h for h in heads if h[0] <= hit["loc"] - 1 - fm]
    if not above or above[-1][2].strip() != hit["section"].strip():
        return None, None
    start, level, _ = above[-1]
    return lines[start:next((i for i, lvl, _ in heads if i > start and lvl <= level), len(lines))], lines


def whole(project, hit, is_clear, cache):
    """(text, whether it is the whole page): the page when it is short enough (an incident's cause and fix stand
    beside what happened), else the hit's section, empty lines left out. ("", False) when the snippet is to stand for
    it: too long, replaced by another page, aimed at an agent, or steps that cannot be undone (its page says so)."""
    if set((hit.get("flags") or "").split()) - HARMLESS or (hit.get("status") or "").lower() == "superseded":
        return "", False
    part, page = section(hit, cache)
    for lines in (page, part):
        text = "\n".join(ln.rstrip() for ln in (lines or ()) if ln.strip())
        if text and len(text) <= (CLEAR_CHARS if is_clear else SHORT_CHARS):
            if lines is not page:
                text = text.partition("\n")[2]              # the hit's own line names the section
            return facts.substitute(project, text), lines is page
    return "", False


def size(hit, cache):
    """The section's tokens when reading it is a decision (over BIG_TOKENS), else 0."""
    n = est_tokens(sum(len(ln) + 1 for ln in section(hit, cache)[0] or ())) if hit["section"] else 0
    return n if n > BIG_TOKENS else 0
