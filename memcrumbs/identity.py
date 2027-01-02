"""Who is at work: a person or an agent working for one. What is written into the wiki says so.

The name is `name` in ~/.memcrumbs/config.toml, else Git's `user.name`. An address is never taken for a name, and
without a name the record says only what it knows."""
import os
import re
import subprocess
import tomllib

from memcrumbs import project as proj

AGENT_ENV = ("CLAUDECODE", "MEMCRUMBS_AGENT")
MAX_NAME = 60


def writer():
    """'agent' when CLAUDECODE is set at all (even empty) or MEMCRUMBS_AGENT is true; else 'human'."""
    if "CLAUDECODE" in os.environ:
        return "agent"
    v = os.environ.get("MEMCRUMBS_AGENT")
    return "agent" if v is not None and v.strip().lower() not in ("", "0", "false", "no") else "human"


def _clean(name):
    """A name as one plain line that any page or JSON file can hold; an address gives nothing."""
    name = " ".join(str(name or "").split())
    if "@" in name:
        return ""
    return re.sub(r"[^\w .'’-]", "", name).strip()[:MAX_NAME]


def person():
    """The person's name, or "" when none is set."""
    cfg = proj.USER_DIR / "config.toml"
    try:
        with open(cfg, "rb") as f:
            name = _clean(tomllib.load(f).get("name"))
    except (OSError, ValueError):
        name = ""
    if name:
        return name
    try:
        r = subprocess.run(["git", "config", "user.name"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return _clean(r.stdout) if r.returncode == 0 else ""


def signed():
    """The person, and "(agent)" when an agent did it for them; None when neither is known."""
    name, agent = person(), writer() == "agent"
    return ("%s (agent)" % name if name else "agent") if agent else name or None
