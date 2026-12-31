"""What memcrumbs does beyond looking up and keeping knowledge: offers from repeated work, skills with their use and
schedule, counted gotchas, a development reference, a dashboard. An extra may use the core; the core knows only the
points below (`memcrumbs/extend.py` says what each hands over). Without this folder every other command works the same."""

POINTS = {
    "offers": ("suggest:header_line",),
    "notices": ("schedule:header_line", "reference:header_line", "reflect:header_line"),
    "check": ("gotcha_hits:findings",),
    "lookup": ("suggest_gaps:looked_up",),
    "read": ("suggest_gaps:read",),
    "daily": ("suggest:maybe_scan", "skill_use:maybe_refresh", "reflect:maybe_refresh"),
    "doctor": ("suggest_gaps:health",),
    "init": ("reference:after_init",),
    "wiring": ("transcripts:wiring",),
    "unwire": ("transcripts:unwire",),
}
