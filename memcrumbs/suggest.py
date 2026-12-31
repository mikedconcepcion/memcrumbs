"""What a suggester returns: one offer, with its reason, its evidence and a patch the owner can read first. Plugins make
them too (`api.add_suggester`, docs/plugins.md); `memcrumbs suggest` lists and applies them."""
import hashlib
from dataclasses import dataclass, field


@dataclass
class Suggestion:
    kind: str
    key: str                       # the stable subject ("wiki/a.md|wiki/b.md"): the id is derived from it
    why: str                       # one line
    action: str                    # what applying does, in words
    evidence: list = field(default_factory=list)      # short lines: counts and dates, never raw transcript text
    risk: str = "safe"
    changes: list = field(default_factory=list)       # [(path, new text or None to delete)]: the patch
    agent: str = ""                # when there is no mechanical patch: what the agent does after the owner's yes
    score: float = 0.0
    cheap: bool = True             # cheap enough for the daily header scan
    tailor: object = None          # fn(suggestion, args) -> suggestion: apply-time options of a kind
    human: bool = False            # it loosens a guard: applied only by a human at a terminal

    @property
    def id(self):
        return "%s-%s" % (self.kind, hashlib.sha1(("%s|%s" % (self.kind, self.key)).encode("utf-8")).hexdigest()[:6])
