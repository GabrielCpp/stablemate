"""The shell around a screen: the parts its frame shows, held to the frame's own cases."""

from __future__ import annotations

import copy
from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import Any

from ostler.servicebook import words
from ostler.servicebook.case_parts import Row
from ostler.servicebook.cases import Key
from ostler.servicebook.naming import EMAIL, filled
from ostler.servicebook.outcomes import Outcomes
from ostler.servicebook.seen import Seen, called, parts_of, placed, stands_in, touched
from ostler.servicebook.states import GoesTo, Shows
from ostler.servicebook.values import Asked, Mismatch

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
    name = part.called and filled(part.called if email is None else part.called.replace(EMAIL, str(email)), sends or {})
    if name == part.called and inside is part.inside:
        return part
    mine = copy.copy(part)
    mine.called, mine.inside = name, inside
    return mine


def framed(outcomes: Outcomes, of: type[words.Screen], asked: Asked, email: Any, seen: list[Seen], met: Mapping[Key, frozenset[str]]) -> list[words.Part]:
    """The parts the screen's frame shows here, once the page fits one of the frame's cases."""
    frame = frame_of(of)
    if frame is None:
        return []
    parts = {name: named(part, email) for name, part in frame.parts().items()}
    if getattr(frame, "result", None) is None:
        return list(parts.values())
    own = [part for part in of.parts().values() if placed(part, seen)]
    missed = list[Mismatch]()
    for row in outcomes.meant(frame, asked, {**met, (frame.__name__, "actor"): WHO}):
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
    shown = [part for part in parts.values() if stands_in(part, [*parts.values(), *own], seen)]
    return misfit(shown, [part for name, part in parts.items() if name in due], own, told[:300] or "nothing")


def elsewhere(outcomes: Outcomes, of: type[words.Screen], left: Sequence[Row], told: str) -> Mismatch:
    """Why no case left to a page stays on it: the screens those cases open, and each value that rules out a look at this one."""
    stays = [row for row in outcomes.rows(of) if isinstance(row.out[0], Shows)]
    settled = [
        f"{'.'.join(map(str, key))} is {' or '.join(sorted(values))}"
        for at, key in enumerate(outcomes.reader.groups(of))
        if (values := {each for row in left for each in row.values[at]}) and all(values.isdisjoint(row.values[at]) for row in stays)
    ]
    opens = dict.fromkeys(out.given[0].__name__ for row in left if isinstance(out := row.out[0], GoesTo))
    return Mismatch(f"opens {' or '.join(opens) or 'another screen'}{', because ' if settled else ''}{' and '.join(settled)}", f"showed {told}")


def misfit(
    shown: Collection[words.Part], due: Iterable[words.Part], beside: Collection[words.Part], told: str, unnamed: Collection[str] = ()
) -> Mismatch | None:
    """Everything a page shows otherwise than the book says, told at once so one play is enough to put it right."""
    due = list(due)
    lacks = _named(part for part in due if part not in shown)
    extra = _named(part for part in shown if part not in due and not same_part(part, beside))
    if not lacks and not extra:
        return None
    says = [f"{verb} {', '.join(names)}{end}" for verb, names, end in (("shows", lacks, ""), ("leaves out", extra, " here"), ("names no", unnamed, "")) if names]
    return Mismatch(", and ".join(says), f"showed {told}" if lacks else "showed it" if len(extra) == 1 else "showed them")


def _named(parts: Iterable[words.Part]) -> list[str]:
    return list(dict.fromkeys(called(part) for part in parts))


def same_part(part: words.Part, others: Iterable[words.Part]) -> bool:
    return any((part.role, part.called) == (each.role, each.called) for each in others)
