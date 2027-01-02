"""How this memcrumbs came to the computer: as a Python package, or inside a Claude Code plugin.

The plugin is a folder with the package, `start.py` beside it, and a manifest (built by `scripts/plugin.py`). It brings
the session header, the skills and the `memcrumbs` command by itself, so `wire` leaves those out. Claude Code updates
it, so nothing here asks PyPI. Its folder changes with every version, so nothing that lasts may name it. And Python
does not find the package by name there: memcrumbs starts itself through `start.py`."""
import json
import sys
from pathlib import Path

TOP = Path(__file__).resolve().parent.parent
UPDATE = "/plugin, tab Installed, memcrumbs, Update now (or in a terminal: claude plugin update memcrumbs@memcrumbs)"


def as_plugin():
    return (TOP / "start.py").is_file() and (TOP / ".claude-plugin" / "plugin.json").is_file()


def command():
    """The words that start this memcrumbs in a new process. Never as `memcrumbs`: what the owner decides is taken
    only from the command that Claude Code asks about."""
    return [sys.executable, str(TOP / "start.py"), "again"] if as_plugin() else [sys.executable, "-m", "memcrumbs"]


def instead_of_header(cwd):
    """What the plugin's hook says in place of the header, or None when the header is due. Nothing outside a
    repository, and nothing where the project's own settings start memcrumbs already: one header is enough."""
    from memcrumbs import claude_settings, project as proj
    from memcrumbs.repo_signals import git_root
    from memcrumbs.util import read_text
    root = git_root(cwd)
    for folder in {root, Path(cwd)} - {None}:
        try:
            if claude_settings.has_hook(json.loads(read_text(folder / ".claude" / "settings.json"))):
                return ""
        except (OSError, ValueError, AttributeError):
            continue
    try:
        proj.resolve(cwd=cwd)
    except SystemExit:
        return "" if root is None else ("memcrumbs (project memory) is installed and not set up in this repository. "
                                        "When the user asks for it: the setup skill of memcrumbs.")
    return None
