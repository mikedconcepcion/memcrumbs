"""Code outliners: file -> symbols with line ranges, so an agent reads 40 lines instead of 4,000.

Each outliner takes the file text and returns a list of dicts:
  name, qual (dotted path), kind (class/def/method/const/input/define/function/heading), line, end, sig, doc, depth
Packs and project plugins can register more extensions via `register`.
"""
from memcrumbs.outline import md, mql, ps, py  # noqa: F401  (each registers itself)
from memcrumbs.outline.registry import REGISTRY, file_doc, outline, outline_text, register  # noqa: F401
