"""Runs a core of the book on what the places hold, and gives the Result it ends in."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from typing import Any

from ostler import words
from ostler.layered.links import inputs as names_of
from ostler.layered.links import many, said
from ostler.layered.play.draws import Unsaid
from ostler.layered.play.companies import Reply
from ostler.layered.play.memory import Memory

UNTIL_IT_WORKS = "until it works"


class Several(Reply):
    """The answer of a Together: one answer for each move, or read as the one that matters."""

    def __init__(self, parts: list[Any]) -> None:
        chosen = next((part for part in parts if part.refused), parts[0])
        super().__init__(chosen.answer, refused=chosen.refused, values=chosen.values, fields=chosen.fields,
                         rows=chosen.rows, reason=chosen.reason)
        self.parts = parts

    def __iter__(self) -> Any:
        return iter(self.parts)


def run(core: Any, given: dict[str, Any], memory: Memory) -> Any:
    ran = core().run(**dict(handed(core, given, memory)))
    if not hasattr(ran, "send"):
        return ran
    later: list[Any] = []
    sent = None
    while True:
        try:
            asked = ran.send(sent)
        except StopIteration as end:
            for each in later:
                _one(each, memory, later)
            return end.value
        sent = _one(asked, memory, later)


def handed(core: Any, given: dict[str, Any], memory: Memory) -> Iterator[tuple[str, Any]]:
    """Each input of a core by its name. A setting is read by itself."""
    for name in names_of(core):
        source = given[name] if name in given else said(core).get(name)
        if isinstance(source, words.Setting):
            yield name, memory.setting(source)
        elif name in given:
            yield name, source
        else:
            raise Unsaid(f"the input `{name}` of {core.__name__}, which nothing gives")


def _one(asked: Any, memory: Memory, later: list[Any]) -> Any:
    if isinstance(asked, words.Move):
        return memory.play(asked)
    if isinstance(asked, words.Core):
        return run(type(asked), dict(vars(asked)), memory)
    if isinstance(asked, words.Field):
        return memory.draws.draw(asked)
    step = STEPS.get(type(asked).__name__)
    if step is None:
        raise Unsaid(f"what `{type(asked).__name__}` gives")
    return step(asked, memory, later)


def _together(asked: Any, memory: Memory, later: list[Any]) -> Reply:
    before = memory.snapshot()
    parts = [_one(move, memory, later) for move in asked.of]
    if any(part.refused for part in parts):
        memory.restore(before)
    return Several(parts)


def _after_answer(asked: Any, memory: Memory, later: list[Any]) -> None:
    later.extend(asked.of)


def _each(asked: Any, memory: Memory, later: list[Any]) -> list[Any]:
    items, work = asked.of[0], asked.of[1]
    taken: tuple[str, ...] = names_of(work) if issubclass(work, words.Core) else tuple(work.takes)
    out = []
    for item in _listed(items):
        given = {name: _part(item, name) for name in taken} if len(taken) > 1 else {name: item for name in taken}
        out.append(_one(work(**given), memory, later))
        if getattr(out[-1], "refused", False) and asked.k.get("on_refusal") == "stop":
            break
    return out


def _listed(items: Any) -> Iterable[Any]:
    return items.rows if isinstance(items, Reply) else items


def _part(item: Any, name: str) -> Any:
    return getattr(item, name)


def _again(asked: Any, memory: Memory, later: list[Any]) -> Any:
    times, on = asked.k.get("times"), many(asked.k.get("on"))
    out = None
    for _ in range(1 if times == UNTIL_IT_WORKS else int(times)):
        out = _one(asked.of[0], memory, later)
        if not (out.answer in on if on else out.refused):
            return out
    if times == UNTIL_IT_WORKS:
        raise Unsaid("a try that goes on until it works, on a thing that never answers")
    return out


def _until(asked: Any, memory: Memory, later: list[Any]) -> Any:
    out = _one(asked.of[0], memory, later)
    out.late = out.refused
    return out


def _nothing(asked: Any, memory: Memory, later: list[Any]) -> None:
    return None


STEPS: dict[str, Callable[[Any, Memory, list[Any]], Any]] = {
    "Together": _together,
    "AfterAnswer": _after_answer,
    "ForEach": _each,
    "Again": _again,
    "Until": _until,
    "Wait": _nothing,
    "Stop": _nothing,
    "Emit": _nothing,
}
