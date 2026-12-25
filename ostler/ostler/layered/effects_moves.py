from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ostler import words
from ostler.layered.walking import sub


def silent_moves(ns: dict[str, Any]) -> Iterator[str]:
    """What each move leaves unsaid: its rows, its wait and its answers."""
    for move in sub(ns, words.Move):
        yield from unpicked_rows(move)
        if move.to and not getattr(move, "within", None) and move.to.at.surface not in (words.clock,):
            yield f"{move.__name__} does not say how long it waits. Add within"
        yield from missing_answers(move)
        yield from unsaid_reasons(move)


def unpicked_rows(move: Any) -> Iterator[str]:
    """The inputs of a read or a delete that pick no rows."""
    if not (
        move.to
        and move.to.at.surface is words.store
        and move.does in ("read", "delete")
        and isinstance(getattr(move, "rows", None), words.Listed)
    ):
        return
    of = move.rows.k.get("of", ())
    picks = of if isinstance(of, tuple) else (of,)
    used = picking_names(move.to, picks)
    kept_as = {
        id(value.of[0]): attr
        for attr, value in vars(move.to).items()
        if isinstance(value, words.Keeps)
    }
    for pick in picks:
        if isinstance(pick, words.Field) and id(pick) in kept_as:
            yield (
                f"{move.__name__} picks its rows by {kept_as[id(pick)]}, a field of the record. "
                f"Name the one the place keeps: Listed(of={move.to.__name__}.{kept_as[id(pick)]})"
            )
            used.add(kept_as[id(pick)])
    for taken in move.takes:
        after = words.many(move.rows.k.get("after", ()))
        if taken not in used and not any(move.takes[taken] is mark for mark in after):
            yield (
                f"{move.__name__} takes {taken}, and nothing says which rows that picks. "
                f"Name the kept field it must equal, as in Listed(of={move.to.__name__}.{taken}), or a rule that takes {taken}"
            )


def picking_names(place: Any, picks: tuple[Any, ...]) -> set[str]:
    names: set[str] = set()
    for pick in picks:
        if isinstance(pick, words.Keeps):
            names |= {attr for attr, value in vars(place).items() if value is pick}
        elif hasattr(pick, "__code__"):
            names |= set(pick.__code__.co_varnames[: pick.__code__.co_argcount])
    return names


def missing_answers(move: Any) -> Iterator[str]:
    """The answers a move of a file, a store or a cloud thing has to name and does not."""
    if not (move.to and move.to.at.surface in (words.file, words.store, words.cloud)):
        return
    kept = {id(value): value for value in vars(move.to).values() if isinstance(value, words.Keeps)}
    written = [value for value in words.many(getattr(move, "changes", ())) if id(value) in kept]
    if move.does == "read" and "rows" in move.answers:
        if not isinstance(getattr(move, "rows", None), words.Listed) or "by" not in move.rows.k:
            yield f"{move.__name__} gives a list and does not say its order. Add rows = Listed(..., by=)"
    elif (
        move.does in ("read", "look")
        and not isinstance(getattr(move, "rows", None), words.Listed)
        and "nothing" not in move.answers
    ):
        yield f"{move.__name__} does not say 'nothing', the answer when nothing is there"
    if getattr(move, "only_if", None) is not None and "nothing" not in move.answers:
        yield f"{move.__name__} does not say 'nothing', the answer when only_if does not hold"
    if (
        move.does == "add"
        and "taken" not in move.answers
        and any(v.k.get("unique") and "drawn" not in getattr(v.of[0], "k", {}) for v in written)
    ):
        yield f"{move.__name__} does not say 'taken', the answer when a unique value is there already"


def unsaid_reasons(move: Any) -> Iterator[str]:
    for answer in move.answers.values():
        if isinstance(answer, words.refused) and isinstance(answer.reason, str) and not answer.otherwise:
            yield f"{move.__name__} does not say what stands for a reason that is missing"
