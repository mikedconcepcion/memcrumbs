"""The answer about the development reference, kept once for the machine in the projects folder."""
import json

from memcrumbs import project as proj
from memcrumbs.util import read_text


def _state_path():
    return proj.projects_dir() / ".memcrumbs-reference.json"


def load():
    try:
        data = json.loads(read_text(_state_path()))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data):
    p = _state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(p)
