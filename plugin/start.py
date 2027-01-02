"""Starts the memcrumbs in this folder: python start.py CALLED-AS ARGUMENTS. bin/memcrumbs calls it.

It ends with 97 when this Python is too old, before it reads anything newer than that Python knows; bin/memcrumbs then
tries the next one."""
import sys

if sys.version_info < (3, 11):
    sys.exit(97)

import os  # noqa: E402

here = os.path.dirname(os.path.abspath(__file__))
if here not in sys.path:
    sys.path.insert(0, here)
sys.argv = sys.argv[1:] or ["memcrumbs"]

from memcrumbs.cli import main  # noqa: E402

main()
