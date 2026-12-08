"""What a play does with the flags of a book: the cast made new for a journey that sets a flag, the flag steps, and the
comparison of the flag reads the app made with the value the model predicts for the caller."""

from __future__ import annotations

import copy
import time
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, cast

from ostler.book.cast import SOLE, Actor
from ostler.book.dependencies import Flag, SetFlag
from ostler.book.domain import Action, Select
from ostler.book.flags import ArrangedFlags, FlagRead, FlagService, UnknownFlag, flag_service
from ostler.book.journey import Journey, StepResult, difference
from ostler.book.outcome import CannotReach, Done, Outcome, Refusal
from ostler.book.scope import Held, Scope
from ostler.book.tapping import Landings

if TYPE_CHECKING:
    from ostler.book.service import Service

KINDS: dict[type, type] = {}


def renamed(actor: Actor, identity: str) -> Actor:
    """The cast member as the play knows it: the same handle and fields, the new account's identity."""
    kind = type(actor)
    if kind not in KINDS:
        KINDS[kind] = type(kind.__name__, (kind,), {"identity": property(lambda self: self.__dict__["_identity"])})
    twin = copy.copy(actor)
    object.__setattr__(twin, "__class__", KINDS[kind])
    object.__setattr__(twin, "_identity", identity)
    return twin


@dataclass
class Gate:
    """One element that a flag gates: an action or a screen, and the part of the app that serves it, when the book knows it."""

    element: str
    flags: tuple[Flag, ...]
    part: str


@dataclass
class Watch:
    """The flag reads to look for after one call: the mark taken before it and the gates it passes."""

    since: int
    gates: list[Gate]
    by: Actor | None


class Gating:
    """The flag side of a run. Class state, like `Deliveries`: a run is one process."""

    active = False
    service: Service[Any] | None = None
    flags: FlagService | None = None
    environment = ""
    tag = ""
    fresh: dict[str, Actor] = {}
    made: list[tuple[str, str]] = []
    holds: list[Held] = []
    settling = False
    passed: set[tuple[str, str, str]] = set()
    failed: set[tuple[str, str, str]] = set()
    met: dict[tuple[str, str], tuple[str, Flag]] = {}
    patience = 15.0
    pause = 0.1

    @classmethod
    def begin(cls, service: Service[Any], environment: Any) -> None:
        cls.end()
        cls.service = service
        cls.environment = environment.name
        cls.active = bool(service.dependencies)
        cls.tag = uuid.uuid4().hex[:6]
        cls.passed = set()
        cls.failed = set()
        cls.met = {}
        cls.made = []
        cls.holds = []
        cls.flags = flag_service(environment) if cls.active else None

    @classmethod
    def end(cls) -> None:
        cls.active = False
        cls.service = None
        cls.flags = None
        cls.fresh = {}
        cls.made = []
        cls.holds = []
        cls.settling = False

    @staticmethod
    def gates(request: object, surface: Any) -> list[Gate]:
        return gates_of(type(request))

    @classmethod
    def prepare(cls, journey: type[Journey], model: Any, surface: Any) -> None:
        """Before a journey: the value a new user reads for each flag it uses, and a new account for each member it uses when it sets a flag."""
        cls.finish()
        cls.fresh = {}
        cls.settling = False
        if isinstance(cls.flags, ArrangedFlags):
            cls.flags.surface = surface
        if not cls.active:
            return
        try:
            steps = list(journey().steps(model.today))
        except Exception:
            steps = []
        sets = [s for s in steps if isinstance(s, SetFlag)]
        used = {f.key: f for s in steps for g in cls.gates(s, surface) for f in g.flags}
        used.update({s.flag.key: s.flag for s in sets})
        if used and hasattr(model, "told"):
            model.told.values.clear()
            for flag in used.values():
                model.told.defaults.pop(flag.key, None)
                if cls.flags is not None:
                    try:
                        model.told.seed(flag, cls.flags.new_user(flag))
                    except (UnknownFlag, NotImplementedError):
                        pass
        if not sets:
            return
        members: dict[str, Actor] = {}
        for step in steps:
            for actor in (getattr(step, "by", None), getattr(step, "for_", None)):
                if isinstance(actor, Actor):
                    members.setdefault(actor.handle, actor)
        tag = uuid.uuid4().hex[:6]
        for handle, actor in members.items():
            make = getattr(surface, "fresh_account", None)
            cls.fresh[handle] = cast("Callable[[Actor], Actor]", make)(actor) if callable(make) else renamed(actor, f"{handle}+{tag}")
            cls.made.append((handle, cls.fresh[handle].identity))
            print(f"cast {handle}: {cls.fresh[handle].identity}")

    @classmethod
    def finish(cls) -> None:
        """Puts back what the journey set, newest first, so the next journey starts from what the flag service had."""
        while cls.holds:
            Scope.release(cls.holds.pop())

    @classmethod
    def dress(cls, step: object) -> None:
        """Gives the step the fresh account of the member it names."""
        by = getattr(step, "by", None)
        if isinstance(by, Actor) and by.handle in cls.fresh:
            object.__setattr__(step, "by", cls.fresh[by.handle])

    @classmethod
    def cast_lines(cls) -> list[str]:
        return [f"{handle}: {identity}" for handle, identity in cls.made]

    @staticmethod
    def settled(surface: Any, request: object, model_outcome: Outcome, answered: str, express: Any) -> str:
        """A read made right after a flag was set may be answered from before the change: it is asked again until it
        answers what the model says, at most `Landings.bound()` times, and the last answer is the one judged."""
        for reads in range(2, Landings.bound() + 1):
            try:
                again = surface.perform(request)
            except CannotReach:
                return answered
            if not isinstance(again, Done):
                return answered
            answered = difference(express(request, model_outcome), again.view) or ""
            if not answered:
                Landings.longest = max(Landings.longest, reads)
                return ""
        Landings.missed = True
        return answered

    @staticmethod
    def reshown(surface: Any, step: object, faults: list[str], check: Callable[[], list[str]]) -> list[str]:
        """A screen shown right after a flag was set may show it from before the change: the step is played again until
        every phase that holds shows as stated, at most `Landings.bound()` times, and the last showing is the one judged."""
        for shows in range(2, Landings.bound() + 1):
            try:
                again = surface.perform(step)
            except CannotReach:
                return faults
            if not isinstance(again, (Done, Refusal)):
                return faults
            faults = check()
            if not faults:
                Landings.longest = max(Landings.longest, shows)
                return []
        Landings.missed = True
        return faults

    @classmethod
    def set_flag(cls, step: SetFlag, model: Any) -> StepResult:
        fresh = cls.fresh.get(step.for_.handle)
        if fresh is None:
            return cls.refused(step, model, f"{step.for_.handle} is not a fresh member of this journey: a play sets a flag only for a cast member it made new")
        if cls.flags is None:
            return cls.refused(step, model, f"environment {cls.environment} binds no flag service a play can set: give it flags=, or "
                                                    "flags=AppFlags(sets=<the arrangement that sets a flag>)")
        if step.value not in step.flag.values:
            return cls.refused(step, model, f"{step.value!r} is not a value of flag {step.flag.key}: " + ", ".join(step.flag.values))
        flags, flag, user = cls.flags, step.flag, fresh.identity
        given: list[Callable[[], str | None]] = []
        held = Scope.hold(lambda: given[0]() if given else flags.clear(flag, user), f"put back {flag.key} for {user}")
        cls.holds.append(held)
        try:
            given.append(flags.give(flag, user, step.value))
        except UnknownFlag:
            Scope.drop(held)
            cls.holds.remove(held)
            return cls.refused(step, model, f"flag {flag.key} does not exist in {cls.environment}")
        model.told.give(step.flag, step.for_.handle, step.value)
        cls.settling = True
        return StepResult(step, None, None, model.rows(), (), True)

    @staticmethod
    def refused(step: object, model: Any, note: str) -> StepResult:
        return StepResult(step, None, None, model.rows(), (), False, note)

    @classmethod
    def watch(cls, request: object, surface: Any) -> Watch | None:
        if not cls.active:
            return None
        gates = cls.gates(request, surface)
        if not gates:
            return None
        for gate in gates:
            for flag in gate.flags:
                cls.met[(gate.element, flag.key)] = (gate.element, flag)
        since = cls.flags.mark() if cls.flags is not None and cls.flags.observed else 0
        return Watch(since, gates, getattr(request, "by", None))

    @staticmethod
    def reading(model: Any) -> bool:
        log = getattr(model, "log", None)
        return bool(log) and isinstance(log[-1].result, Select)

    @classmethod
    def judge(cls, watch: Watch, result: StepResult, model: Any) -> StepResult:
        return cls.compare(watch, result, model)

    @classmethod
    def record(cls, result: StepResult) -> None:
        """Counts the gate values a step reached, once its verdict is final."""
        if result.skipped or not result.gated:
            return
        reached = {(element, flag.key, value) for element, flag, value in result.gated}
        (cls.passed if result.ok else cls.failed).update(reached)

    @classmethod
    def compare(cls, watch: Watch, result: StepResult, model: Any) -> StepResult:
        """Sets what the call passed through on its result, and fails it when the flag reads of the part that serves it differ from the prediction."""
        by = watch.by
        user = (by if by is not None else SOLE).identity
        if not isinstance(result.model, Done):
            return result
        result.gated = tuple((g.element, flag, model.flag(flag, by)) for g in watch.gates for flag in g.flags)
        flags = cls.flags
        if flags is None or not flags.observed:
            result.reads = tuple(f"{flag.key} not observed" for flag in dict.fromkeys(f for g in watch.gates for f in g.flags))
            return result
        if not result.ok or result.skipped or not isinstance(result.app, Done):
            return result
        notes: list[str] = []
        rows: list[str] = []
        for gate in watch.gates:
            for flag in gate.flags:
                want = model.flag(flag, by)
                served: list[FlagRead] = []
                everything: list[FlagRead] = []
                deadline = time.monotonic() + cls.patience
                while True:
                    everything = [r for r in flags.reads(watch.since) if r.flag_key == flag.key and r.user == user]
                    served = [r for r in everything if cls.serves(gate.part, flag, r)]
                    if (served and served[-1].value == want) or time.monotonic() >= deadline:
                        break
                    time.sleep(cls.pause)
                if not served:
                    notes.append(f"{gate.element}: no read of {flag.key} by {user} from {gate.part} in {cls.patience:g} s, the model predicts {want}")
                elif served[-1].value != want:
                    notes.append(f"{gate.element}: {gate.part} read {flag.key} as {served[-1].value} for {user}, the model predicts {want}")
                for part in dict.fromkeys(r.part for r in everything):
                    last = [r for r in everything if r.part == part][-1]
                    rows.append(f"{part} {last.value}" + ("" if cls.serves(gate.part, flag, last) else " (not compared)"))
        result.reads = tuple(dict.fromkeys(rows))
        if notes:
            result.ok = False
            result.note = "; ".join(part for part in (result.note, *notes) if part)
        return result

    @staticmethod
    def serves(part: str, flag: Flag, read: FlagRead) -> bool:
        return bool(part) and read.part == part

    @classmethod
    def observed(cls) -> bool:
        return cls.flags is not None and cls.flags.observed

    @classmethod
    def stated(cls) -> list[tuple[str, Flag]]:
        """Every element of the book that a flag gates, with the flag."""
        service = cls.service
        if service is None:
            return []
        found: dict[tuple[str, str], tuple[str, Flag]] = dict(cls.met)
        for kind in (*service.endpoints, *service.interactions):
            for gate in gates_of(kind):
                for flag in gate.flags:
                    found[(gate.element, flag.key)] = (gate.element, flag)
        for screen in service.screens:
            for flag in getattr(screen, "reads", ()):
                found[(screen.__name__, flag.key)] = (screen.__name__, flag)
        return list(found.values())

    @classmethod
    def lines(cls) -> list[str]:
        """What the run proved of each gate, one line for each element and flag, and one for each flag."""
        if not cls.active:
            return []
        out: list[str] = []
        mark = "" if cls.observed() else " (not observed)"
        values: dict[str, list[str]] = {}
        for element, flag in cls.stated():
            got = [cls.verdict((element, flag.key, value)) for value in flag.values]
            out.append(f"{element} gated by {flag.key}: " + ", ".join(f"{value} {word}" for value, word in zip(flag.values, got)) + mark)
            values.setdefault(flag.key, []).extend(got)
        for key, got in values.items():
            if "failed" in got:
                line = f"failed in {got.count('failed')} of {len(got)} gate values"
            elif all(word == "passed" for word in got):
                line = "proven"
            else:
                line = f"{got.count('passed')} of {len(got)} gate values played"
            out.append(f"flag {key}: {line}{mark}")
        return out

    @classmethod
    def verdict(cls, reached: tuple[str, str, str]) -> str:
        if reached in cls.failed:
            return "failed"
        return "passed" if reached in cls.passed else "never played"

    @classmethod
    def unplayed(cls, names: frozenset[str] = frozenset()) -> list[str]:
        """The gate values no passed call reached, as lines of the never-played section. Given `names`, only the gates the
        named endpoints and interactions pass."""
        if not cls.active or cls.service is None:
            return []
        kinds = (*cls.service.endpoints, *cls.service.interactions)
        within = {gate.element for kind in kinds if kind.__name__ in names for gate in gates_of(kind)}
        return [f"gate {element} {flag.key}={value}: stated, never played; a journey that sets {flag.key} to {value} and calls it closes it"
                for element, flag in cls.stated() if not names or element in within
                for value in flag.values if cls.verdict((element, flag.key, value)) == "never played"]

    @classmethod
    def section(cls) -> list[str]:
        """The `## Dependencies` section of the report file: the dependencies, the gates and the cast."""
        if not cls.active or cls.service is None:
            return []
        out = ["## Dependencies", ""]
        mark = "" if cls.observed() else " (not observed)"
        for dependency in cls.service.dependencies:
            out.append(f"- {dependency}" + (mark if isinstance(dependency, Flag) else ""))
        out += [f"- {line}" for line in cls.lines()]
        out += [f"- {line}" for line in cls.cast_lines()]
        return [*out, ""]


def serving_part(element: type, reads: tuple[Flag, ...]) -> str:
    """The part of the app that serves a gated element: its `host`, else the one part every flag it reads names."""
    host = getattr(element, "host", "")
    if isinstance(host, str) and host:
        return host
    parts = {part for flag in reads for part in flag.settings}
    return next(iter(parts)) if len(parts) == 1 else ""


def gates_of(kind: type) -> list[Gate]:
    """The gates a call of this kind passes: its screen's for each flag the screen reads, the screen it leads to before
    the one it is on, and its action's for each flag the action reads and the screen does not show."""
    out: list[Gate] = []
    screen = getattr(kind, "leads_to", None) or getattr(kind, "screen", None)
    shown: tuple[Flag, ...] = tuple(getattr(screen, "reads", ())) if screen is not None else ()
    action = getattr(kind, "carries", None)
    if isinstance(action, type) and issubclass(action, Action):
        unshown = tuple(flag for flag in action.reads if flag not in shown)
        if unshown:
            out.append(Gate(action.__name__, unshown, serving_part(kind, unshown)))
    if screen is not None and shown:
        out.append(Gate(screen.__name__, shown, serving_part(screen, shown)))
    return out
