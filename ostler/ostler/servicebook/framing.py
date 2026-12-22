"""The shell around a screen: the parts its frame shows, held to the frame's own cases."""

from __future__ import annotations

import copy
from collections.abc import Iterable, Mapping
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.naming import filled
from ostler.servicebook.outcomes import Outcomes
from ostler.servicebook.seen import Seen, part_shown, parts_of, stands_in, touched
from ostler.servicebook.states import Shows
from ostler.servicebook.values import Asked, Mismatch, View

EMAIL = "{actor.email}"
WHO = frozenset({"anyone", "signed in"})


def frame_of(of: type[words.Screen]) -> type[words.Frame] | None:
    return of.frame if isinstance(of.frame, type) and issubclass(of.frame, words.Frame) else None


def introduced(of: type[words.Interaction], sends: Mapping[str, Any]) -> str | None:
    """The email a person gives on a page open to anyone, which is who that browser is from then on."""
    if of.on is None or of.on.role is not None or "email" not in {part.name for part in touched(of)}:
        return None
    return str(sends["email"])


def named(part: words.Part, email: Any, sends: Mapping[str, Any] | None = None) -> words.Part:
    """The part as this person sees it, with their email and what they send where the book leaves a place for each."""
    inside = part.inside if part.inside is None else named(part.inside, email, sends)
    called = part.called and filled(part.called if email is None else part.called.replace(EMAIL, str(email)), sends or {})
    if called == part.called and inside is part.inside:
        return part
    mine = copy.copy(part)
    mine.called, mine.inside = called, inside
    return mine


def framed(outcomes: Outcomes, of: type[words.Screen], asked: Asked, email: Any, seen: list[Seen], answer: View) -> list[words.Part]:
    """The parts the screen's frame shows here, once the page fits one of the frame's cases."""
    frame = frame_of(of)
    if frame is None:
        return []
    parts = {name: named(part, email) for name, part in frame.parts().items()}
    if getattr(frame, "result", None) is None:
        return list(parts.values())
    own = [part for part in of.parts().values() if any(part_shown(part, each) for each in seen)]
    missed = list[Mismatch]()
    for row in outcomes.meant(frame, asked, {**answer.met, (frame.__name__, "actor"): WHO}):
        if not isinstance(row.out[0], Shows):
            continue
        due = {part.name for part in parts_of(row.out[0], frame)}
        wrong = _misses(parts, due, own, seen)
        if wrong is None:
            outcomes.see(frame, row)
            return [part for name, part in parts.items() if name in due]
        missed.append(wrong)
    if missed:
        raise missed[-1]
    return []


def _misses(parts: dict[str, words.Part], due: set[str], own: list[words.Part], seen: list[Seen]) -> Mismatch | None:
    told = ", ".join(f'{each.role} "{each.name}"' for each in seen if each.name)
    for name, part in parts.items():
        shown = stands_in(part, [*parts.values(), *own], seen)
        if name in due and not shown:
            return Mismatch(f'shows {part.role} "{part.called}"', f"showed {told[:300] or 'nothing'}")
        if shown and name not in due and not same_part(part, own):
            return Mismatch(f'leaves out {part.role} "{part.called}" here', "showed it")
    return None


def same_part(part: words.Part, others: Iterable[words.Part]) -> bool:
    return any((part.role, part.called) == (each.role, each.called) for each in others)
