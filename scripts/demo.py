"""Draw docs/demo.svg: a Claude Code session in the invented project of bench/kiln, as a small terminal that fills up once.

    python scripts/demo.py [--out docs/demo.svg]

What it shows was recorded: the question as typed, one of the lookups the agent made, lines of memcrumbs' answer, and
the start of the agent's reply. Left-out text is marked with "…". It is an SVG with CSS, so it needs no player; a reader
whose system asks for less motion sees the finished picture at once."""
import argparse
import html
from pathlib import Path

TITLE = "A coding agent is asked for an idea that was rejected months ago, and memcrumbs tells it so"
# (kind, seconds to wait before it, text); "typed" appears letter by letter, the others line by line
SCENE = [
    ("typed", 0.4, "> Too many customers give up when their card is refused. I want the"),
    ("typed", 0.0, "  booking app to retry a failed card payment by itself, so they"),
    ("typed", 0.0, "  never see it. How would you build that? …"),
    ("gap", 0, ""),
    ("tool", 0.9, '● Bash(memcrumbs -p kiln find "card declined retry payment")'),
    ("out", 0.7, "  [dec ] Auto-retry failed card payments — wiki/decisions/2026-04-20-…"),
    ("mark", 0.1, "  v112d STALE REJECTED"),
    ("out", 0.3, "  Rejected on 2026-04-20. A failed charge shows the customer a clear"),
    ("out", 0.1, "  message and a button to try again. …"),
    ("out", 0.1, "  Only 3 of 31 failures were transient. …"),
    ("gap", 0, ""),
    ("say", 1.4, "● I wouldn't retry refused cards: this was rejected on 2026-04-20. Of"),
    ("say", 0.1, "  31 failures, 24 were expired cards or insufficient funds, which"),
    ("say", 0.1, "  retrying can't fix; only 3 were transient. An earlier retry bug"),
    ("say", 0.1, "  double-charged eleven customers. …"),
]
SIZE, STEP, LINE, LEFT, TOP, PER_LETTER = 15, 9.0, 23, 26, 74, 0.022
COLOR = {"typed": "#e6edf3", "tool": "#79c0ff", "out": "#9da7b3", "mark": "#ffa657", "say": "#e6edf3"}
STYLE = """text{font:%dpx ui-monospace,SFMono-Regular,Menlo,Consolas,"DejaVu Sans Mono",monospace;white-space:pre}
.l{opacity:0;animation:on .25s ease-out forwards}
.c{animation:off linear forwards}
@keyframes on{to{opacity:1}}
@keyframes off{to{transform:scaleX(0)}}
@media (prefers-reduced-motion:reduce){.l{opacity:1;animation:none}.c{display:none}}""" % SIZE


def draw():
    width = LEFT * 2 + round(max(len(t) for _k, _w, t in SCENE) * STEP)
    height = TOP + LINE * (len(SCENE) - 1) + 26
    parts, at = [], 0.0
    for i, (kind, wait, text) in enumerate(SCENE):
        if kind == "gap":
            continue
        at += wait
        y = TOP + LINE * i
        weight = ' font-weight="bold"' if kind == "mark" else ""
        show = '<text class="l" x="%d" y="%d" fill="%s"%s style="animation-delay:%.2fs" textLength="%d">%s</text>' % (
            LEFT, y, COLOR[kind], weight, at, round(len(text) * STEP), html.escape(text, quote=False))
        parts.append(show)
        if kind == "typed":                                  # a cover that shrinks to the right, in steps of a letter
            n = len(text)
            parts.append('<rect class="c" x="%d" y="%d" width="%d" height="%d" fill="#0d1117" style="transform-origin:%dpx 0;'
                         'animation-duration:%.2fs;animation-delay:%.2fs;animation-timing-function:steps(%d)"/>' % (
                             LEFT, y - SIZE - 1, round(n * STEP) + 4, LINE, LEFT + round(n * STEP) + 4, n * PER_LETTER, at, n))
            at += n * PER_LETTER
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="%s">
<title>%s</title>
<style>%s</style>
<rect width="100%%" height="100%%" rx="10" fill="#0d1117"/>
<circle cx="26" cy="24" r="6" fill="#ff5f57"/><circle cx="46" cy="24" r="6" fill="#febc2e"/><circle cx="66" cy="24" r="6" fill="#28c840"/>
%s
</svg>
""" % (width, height, width, height, TITLE, TITLE, STYLE, "\n".join(parts))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "docs" / "demo.svg"))
    out = Path(ap.parse_args().out)
    out.write_text(draw(), encoding="utf-8", newline="\n")
    print("%s: %d bytes" % (out, out.stat().st_size))


if __name__ == "__main__":
    main()
