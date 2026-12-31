"""The documents say what the program does: every command and option they name exists, the reference names every one there
is, the settings shown are settings it knows, a reply they show is the reply it gives, and a figure stands on the page
that says how it was measured."""
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from memcrumbs import command, commands, doctor

ROOT = Path(__file__).resolve().parent.parent
TABLE = commands.table()
COMMON = {"--json", "--full", "--project", "--help", "--version"}
PAGES = [p for p in [ROOT / "README.md", ROOT / "SECURITY.md", ROOT / "CONTRIBUTING.md", *sorted((ROOT / "docs").glob("*.md")),
                     *sorted((ROOT / "website").glob("*.md")), *sorted((ROOT / "website").glob("*.html"))] if p.name != "migrating.md"]
FENCE = re.compile(r"^```.*?\n(.*?)^```", re.S | re.M)


def options(short=False):
    """{command: the options it takes}, asked of the program's own parser; `short`: {--kind: -k} for those with both."""
    parser = command.build_parser(TABLE.values())
    subs = next(a for a in parser._actions if a.dest == "cmd").choices
    if short:
        return {name: {a.option_strings[-1]: a.option_strings[0] for a in p._actions if len(a.option_strings) > 1}
                for name, p in subs.items()}
    return {name: {o for a in p._actions for o in a.option_strings if o.startswith("--")} for name, p in subs.items()}


def named(text):
    """Every `memcrumbs …` in a text's code, as (command, options, the words)."""
    code = [line for block in FENCE.findall(text) for line in block.splitlines()]
    code += re.findall(r"`([^`\n]+)`", FENCE.sub("", text)) + re.findall(r"<code>(.*?)</code>", text, re.S)
    for line in (c for c in code if "pip install" not in c or "&&" in c):
        for m in re.finditer(r"(?:^|[\s(;&!])memcrumbs((?:\s+-p\s+\S+)?)\s+([a-z][a-z-]+)([^#|\n]*)", line):
            yield m.group(2), set(re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", re.sub(r'"[^"]*"', '""', m.group(3)))), m.group(0).strip()


def wrong_names(text, known):
    """What a text names that the program does not have."""
    out = []
    for name, opts, words in named(text):
        if name not in known:
            out.append("no command: " + words)
        else:
            out += ["no option %s: %s" % (o, words) for o in sorted(opts - known[name] - COMMON)]
    return out


def sections(text):
    """The reference's sections: {command: its text}."""
    parts = re.split(r"^### (.+)$", re.sub(r"^## .*$", "### -", text, flags=re.M), flags=re.M)
    return {name.strip(): body for name, body in zip(parts[1::2], parts[2::2])}


def bare(text):
    """A reply without what changes from day to day: ages, and the marks around the words that matched."""
    text = re.sub(r"\b[vm]\d+d\b|\bSRC-CHANGED \d+d\b|\bSTALE\b|[\[\]]", "", text)
    return re.sub(r"\s+", " ", text)


def not_said(shown, reply):
    """The pieces of a shown reply (cut with …) that the program does not say."""
    pieces = [p.strip(" ·") for line in shown.splitlines() for p in bare(line).split("…")]
    return [p for p in pieces if p and p not in bare(reply)]


class Documents(unittest.TestCase):
    def test_every_command_and_option_named_exists(self):
        known, seen = options(), 0
        for p in PAGES:
            text = p.read_text(encoding="utf-8")
            seen += len(list(named(text)))
            self.assertEqual(wrong_names(text, known), [], p.name)
        self.assertGreater(seen, 60)

    def test_a_name_that_does_not_exist_is_seen(self):
        known = options()
        self.assertEqual(wrong_names("`memcrumbs find \"x\" --deeper`", known), ['no option --deeper: memcrumbs find "x" --deeper'])
        self.assertEqual(wrong_names("```\ncd a && memcrumbs -p b fetch\n```\n", known), ["no command: memcrumbs -p b fetch"])
        self.assertEqual(wrong_names('`memcrumbs log "a --strange word" --tag t`', known), [])

    def test_the_reference_has_every_command_and_option(self):
        text = (ROOT / "docs/cli.md").read_text(encoding="utf-8")
        known, told, short = options(), sections(text), options(short=True)
        self.assertEqual(sorted(set(known) - set(told)), [])
        for name, opts in known.items():
            said = set(re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", told[name]))
            said |= {long for long, s in short[name].items() if re.search(r"(?<![\w-])%s\b" % s, told[name])}
            self.assertEqual(sorted(opts - said - COMMON), [], "%s: options the reference leaves out" % name)
            self.assertEqual(sorted(said - opts - COMMON), [], "%s: options it does not have" % name)

    def test_the_settings_shown_are_known(self):
        text = (ROOT / "docs/config.md").read_text(encoding="utf-8")
        shown = tomllib.loads(re.search(r"^```toml\n(name = .*?)^```", text, re.S | re.M).group(1))

        class Project:
            cfg = shown
        found = list(doctor._config(Project))
        self.assertEqual([f[2] for f in found], ["schema v1, no unknown keys"])
        shown["index"]["engnie"] = "x"
        self.assertIn("index.engnie", list(doctor._config(Project))[0][2])

    def test_a_reply_shown_is_the_reply_given(self):
        blocks = FENCE.findall((ROOT / "README.md").read_text(encoding="utf-8"))
        hero = ROOT / "website/hero.html"                # not in the public copy
        if hero.exists():
            first = re.search(r"<pre><code>(.*?)</code></pre>", hero.read_text(encoding="utf-8"), re.S).group(1)
            blocks.append(re.sub(r"\n+# .*", "", html.unescape(re.sub(r"<[^>]+>", "", first))) + "\n")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            shutil.copytree(ROOT / "bench/kiln", Path(d) / "kiln", ignore=shutil.ignore_patterns(".memcrumbs", "__pycache__"))
            env = dict(os.environ, MEMCRUMBS_PROJECTS=d, MEMCRUMBS_ALLOW_PLUGINS="1", MEMCRUMBS_NO_USAGE="1", PYTHONPATH=str(ROOT),
                       PYTHONIOENCODING="utf-8", HOME=d, USERPROFILE=d)
            seen = 0
            for block in blocks:
                if not block.startswith("$ memcrumbs "):
                    continue
                asked, shown = block.split("\n", 1)
                words = re.findall(r'"[^"]*"|\S+', asked[len("$ memcrumbs "):])
                r = subprocess.run([sys.executable, "-m", "memcrumbs", "-p", "kiln"] + [w.strip('"') for w in words], env=env, cwd=d,
                                   capture_output=True, encoding="utf-8")
                self.assertEqual(not_said(shown, r.stdout), [], asked + "\n" + r.stdout + r.stderr)
                self.assertNotEqual(not_said(shown.replace("ooking", "aking"), r.stdout), [])     # a word changed is seen
                seen += 1
            self.assertEqual(seen, len([b for b in blocks if b.startswith("$ memcrumbs ")]))
            self.assertGreater(seen, 0)

    def test_a_figure_stands_where_it_is_explained(self):
        page = (ROOT / "docs/measured.md").read_text(encoding="utf-8")
        figure = re.compile(r"(?<![\w.,/-])(\d[\d,.]*\d|\d) (?:of (?:them|\d+)|of \w+'s \d+|tokens an answer|ms|milliseconds)\b")
        for p in [ROOT / "README.md", *(q for q in PAGES if q.parent.name == "website")]:
            for m in figure.finditer(p.read_text(encoding="utf-8")):
                self.assertRegex(page, r"(?<![\d.,])%s(?!\d|[.,]\d)" % re.escape(m.group(1)), "%s: %s" % (p.name, m.group(0)))


if __name__ == "__main__":
    unittest.main()
