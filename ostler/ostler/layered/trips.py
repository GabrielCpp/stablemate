from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from ostler import words
from ostler.layered import walking
from ostler.layered.chains import sample


class Answer:
    def __init__(self, refused: bool = False, reason: str = "", answer: Any = 200, **facts: Any):
        self.__dict__.update(facts, refused=refused, reason=reason, answer=answer)

    def __getattr__(self, n: str) -> Any:
        return "…"


def inside(w: Any) -> list[Any]:
    """The moves a yielded thing holds."""
    if isinstance(w, words.Move):
        return [w]
    if not hasattr(w, "__dict__") or isinstance(w, (type, words.Field)):
        return []
    parts = (*getattr(w, "of", ()), *vars(w).get("k", {}).values())
    return [move for part in parts for move in inside(part)]


def drive(core: Any, inputs: dict[str, Any], reply: Callable[[Any, list[Any]], Any]) -> tuple[Any, list[Any]]:
    """Runs a core, answering each move as reply says, and gives its end and its moves."""
    run = core().run(**inputs)
    sent = None
    log: list[Any] = []
    try:
        while True:
            yielded = run.send(sent)
            if isinstance(yielded, words.Field):
                sent = "new"
                continue
            got = []
            for move in inside(yielded):
                log.append(move)
                got.append(reply(move, log))
            sent = next((x for x in got if x.refused), got[0] if got else Answer())
    except StopIteration as stop:
        return stop.value, log


def tup(x: Any) -> tuple[Any, ...]:
    return x if isinstance(x, tuple) else () if x is None else (x,)


def stands(f: Any) -> Any:
    """The value that stands for a field in a trip."""
    value = sample(f) if f is not None else None
    return "k" if value is None or isinstance(value, (str, list)) else value


def saving_run(page: Any, core: Any) -> Any:
    return next(v for v in vars(page).values() if type(v) is words.Runs and v.of[0] is core)


def sent_inputs(page: Any, core: Any, run: Any, field: Any, held: Any) -> dict[str, Any]:
    """What the save is run with: the old value, the typed one, or a stand-in."""
    names = core.run.__code__.co_varnames[1 : core.run.__code__.co_argcount]
    wired = run.k.get("with_", {})
    return {
        n: "Before"
        if wired.get(n) is field
        else "Sent"
        if getattr(page, n, None) is held or wired.get(n) is held
        else stands(core.run.__annotations__.get(n))
        for n in names
    }


@dataclass
class Save:
    """One trip being asked: the page, its save and what the save is sent."""

    ns: dict[str, Any]
    trip: Any
    page: Any
    act: Any
    inputs: dict[str, Any]
    name: str

    def is_save(self, move: Any) -> bool:
        return move.to is self.trip.truth and not walking.looks(move)

    def answers_of(self, type_of_end: Any) -> tuple[Any, ...]:
        return tup((self.act.k.get("on") or {}).get(type_of_end))

    def after(self, reply: Callable[[Any, list[Any]], Any]) -> tuple[Any, Any, list[Any]]:
        """What the page shows after a save that was answered this way."""
        field = self.trip.value
        result, log = drive(self.trip.saved_by, self.inputs, reply)
        shown = "Before"
        for attr, value in vars(type(result)).items():
            if value is field:
                shown = getattr(result, attr)
            elif value is field.owner:
                shown = getattr(getattr(result, attr), self.name)
        for effect in self.answers_of(type(result)):
            if isinstance(effect, words.Sets) and effect.of[0] is field:
                shown = "Sent"
            if isinstance(effect, words.Loads) and self.trip.truth in walking.reads(effect.of[0], self.ns):
                shown = "Kept"
        return shown, result, log

    def good(self, move: Any, log: list[Any]) -> Answer:
        facts: dict[str, Any] = {
            name: x
            for name, v in vars(move.to).items()
            if isinstance(v, words.Keeps)
            for x in [stands(v.of[0])]
            if x != "k"
        }
        facts[self.name] = "Kept"
        return Answer(**facts)

    def fail_save(self, move: Any, log: list[Any]) -> Answer:
        return Answer(refused=True, reason="no") if self.is_save(move) else self.good(move, log)

    def fail_read(self, move: Any, log: list[Any]) -> Answer:
        if move.to is self.trip.truth and walking.looks(move) and any(self.is_save(x) for x in log):
            return Answer(refused=True)
        return self.good(move, log)


def wipes(effects: tuple[Any, ...], held: Any) -> bool:
    return any(isinstance(d, words.Sets) and d.of[0] is held and "to" in d.k for d in effects)


def typed_text(save: Save, on_refusal: tuple[Any, ...]) -> str:
    """Whether what the person typed survives a refused save."""
    held = save.trip.typed_in
    reopen = [
        d
        for a in save.page.acts
        if a is not save.act and a.of[1] == "press"
        for d in tup(a.k.get("does"))
    ]
    closes = any(
        isinstance(d, words.Sets) and d.of[0] is not held and d.k.get("to") is False for d in on_refusal
    )
    dropped = wipes(on_refusal, held) or closes and wipes(tuple(reopen), held)
    return "Dropped" if dropped else "KeptInBox"


def changed_meanwhile(save: Save, log: list[Any]) -> str | None:
    """What a save does to a change that someone else made after the read."""
    saved = next(move for move in log if save.is_save(move))
    first = next(move for move in log if move.to is save.trip.truth)
    if walking.looks(first):
        return None
    return "Refused" if getattr(saved, "only_if", None) else "LastWins"


def is_told(screen: Any) -> bool:
    return any(a.of[1] in ("changes", "message", "event") for a in screen.acts)


def changed_by_others(save: Save) -> str:
    others = [
        screen
        for screen in walking.sub(save.ns, words.Screen)
        if id(save.trip.value) in walking.fields(screen.layout)
    ]
    return "Pushed" if all(is_told(screen) for screen in others) else "NextRead"


def loaders(save: Save) -> list[Any]:
    return [
        v
        for v in vars(save.page).values()
        if isinstance(v, words.Loads) and save.trip.truth in walking.reads(v.of[0], save.ns)
    ]


def late_reads(loads: list[Any]) -> str | None:
    """Which of two reads of the page wins."""
    if any("overlap" not in load.k for load in loads):
        return None
    return "Newest" if all(load.k["overlap"] == "newest" for load in loads) else "LastToArrive"


def covering(save: Save) -> list[Any]:
    """The conditions of the layout that hide the field behind something else."""
    field = save.trip.value
    return [
        w
        for w in walking.walk(save.page.layout)
        if type(w).__name__ == "When"
        and "otherwise" in w.k
        and id(field) in walking.fields(w.k["otherwise"])
        and id(field) not in walking.fields(w.of[1:])
        and isinstance(w.of[0], words.Held)
    ]


def stays_covered(cover: list[Any], effects: tuple[Any, ...]) -> bool:
    return any(
        not any(
            isinstance(d, words.Sets) and d.of[0] is w.of[0] and d.k.get("to") is False for d in effects
        )
        for w in cover
    )


def covered_questions(save: Save) -> set[str]:
    """The questions whose answer the person cannot see, because the field stays hidden."""
    cover = covering(save)

    def hidden_after(reply: Callable[[Any, list[Any]], Any]) -> bool:
        return stays_covered(cover, save.answers_of(type(save.after(reply)[1])))

    hid = {
        "at_once": stays_covered(cover, tup(save.act.k["does"])),
        "refused": hidden_after(save.fail_save),
        "no_answer": hidden_after(save.fail_save),
        "confirmed": hidden_after(save.good),
        "not_read_again": hidden_after(save.fail_read),
    }
    return {question for question, hidden in hid.items() if hidden}


def asked_save(trip: Any, ns: dict[str, Any]) -> Save:
    field, core = trip.value, trip.saved_by
    page = next(
        screen for screen in walking.sub(ns, words.Screen) if any(v is trip.typed_in for v in vars(screen).values())
    )
    run = saving_run(page, core)
    act = next(a for a in page.acts if run in tup(a.k.get("does")))
    inputs = sent_inputs(page, core, run, field, trip.typed_in)
    name = next(attribute for attribute, v in vars(field.owner).items() if v is field)
    return Save(ns, trip, page, act, inputs, name)


def answers(rb: "Trip", ns: dict[str, Any]) -> dict[str, str | None]:
    """What happens to a typed value on each way its save can go."""
    save = asked_save(rb, ns)
    field = rb.value
    out: dict[str, str | None] = {}
    set_at_once = any(isinstance(d, words.Sets) and d.of[0] is field for d in tup(save.act.k["does"]))
    out["at_once"] = "Sent" if set_at_once else "Before"
    out["confirmed"], _, log = save.after(save.good)
    out["refused"], result, _ = save.after(save.fail_save)
    out["no_answer"] = out["refused"]
    out["typed_text"] = typed_text(save, save.answers_of(type(result)))
    out["not_read_again"] = save.after(save.fail_read)[0]
    out["changed_meanwhile"] = changed_meanwhile(save, log)
    out["changed_by_others"] = changed_by_others(save)
    out["elsewhere"] = out["changed_by_others"]
    loads = loaders(save)
    out["late_reads"] = late_reads(loads)
    out["after_restart"] = "Kept" if loads else "Before"
    rb.COVERED = covered_questions(save)
    return out


class Trip:
    def __init__(self, page: Any, attr: str, held: Any, run: Any, truth: Any):
        self.page, self.attr, self.value, self.typed_in, self.saved_by, self.truth = (
            page,
            attr,
            held.of[0],
            held,
            run.of[0],
            truth,
        )
        self.COVERED: set[str] = set()

    def __str__(self) -> str:
        owner = self.value.owner
        field = next(attribute for attribute, v in vars(owner).items() if v is self.value)
        return f"{owner.__name__}.{field}, typed in {self.page.__name__}.{self.attr}, saved by {self.saved_by.__name__} in {self.truth.__name__}"


def saved_in(ns: dict[str, Any], core: Any, field: Any) -> list[Any]:
    """The places where a core writes a field."""
    return [
        move.to
        for move in walking.moves(core, ns)
        if not walking.looks(move)
        and move.to
        and any(isinstance(v, words.Keeps) and v.of[0] is field for v in vars(move.to).values())
    ]


def trips(ns: dict[str, Any]) -> Iterator[Trip]:
    """Each value a person types that a run of the page saves."""
    for page in walking.sub(ns, words.Screen):
        helds = {
            name: v
            for name, v in vars(page).items()
            if isinstance(v, words.Held) and isinstance(v.of[0], words.Field)
        }
        for run in vars(page).values():
            if type(run) is words.Runs:
                yield from run_trips(ns, page, helds, run)


def run_trips(ns: dict[str, Any], page: Any, helds: dict[str, Any], run: Any) -> Iterator[Trip]:
    """The typed values one run of a page saves."""
    core = run.of[0]
    names = core.run.__code__.co_varnames[1 : core.run.__code__.co_argcount]
    wired = run.k.get("with_", {})
    for attr, held in helds.items():
        if not any(wired.get(n) is held or n == attr and n not in wired for n in names):
            continue
        saves = saved_in(ns, core, held.of[0])
        if saves:
            yield Trip(page, attr, held, run, saves[0])
