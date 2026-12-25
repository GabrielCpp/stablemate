from __future__ import annotations

from pathlib import Path
from typing import Any

from ostler import words
from ostler.layered import laws
from ostler.layered.effects_listing import screen_listing
from ostler.layered.effects_moves import silent_moves
from ostler.layered.effects_places import unsaid_place_facts
from ostler.layered.effects_reach import (
    unbroken_round_trips,
    unreached_places,
    unstarted_cores,
    unused_rules,
)
from ostler.layered.effects_screens import (
    silent_parts,
    unfilled_screens,
    unsaid_access,
)
from ostler.layered.walking import sub


def report(p: str | Path, ns: dict[str, Any]) -> tuple[list[str], list[str]]:
    """What each screen does, line by line, and everything the book leaves unsaid."""
    lines: list[str] = []
    bad: list[str] = []
    screens = sub(ns, words.Screen)
    for screen in screens:
        bad += silent_parts(ns, screen)
        listed_lines, unread = screen_listing(ns, screens, screen)
        lines += listed_lines
        bad += unread
    bad += unfilled_screens(ns, screens)
    bad += silent_moves(ns)
    bad += unsaid_access(ns, screens)
    bad += unsaid_place_facts(ns)
    bad += unstarted_cores(ns, screens)
    bad += unreached_places(ns)
    bad += unused_rules(p, ns)
    bad += unbroken_round_trips(ns)
    bad += laws.check(p, ns)
    return lines, list(dict.fromkeys(bad))
