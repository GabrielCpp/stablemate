"""The tap an environment gives an event run: what a run has seen of how long events take to land, the events read
off the tap, and the proof that an action's emissions arrived."""

from __future__ import annotations

from typing import Any, Callable, Iterable, TypeVar, cast

from ostler.book.delivery import Delivery
from ostler.book.event import Event
from ostler.book.http import Id, Identities, List, Object, Shape, canonical
from ostler.book.scope import Held, Scope

RETAKES = 1000
PATIENCE = 50
T = TypeVar("T")


def ownership(shape: Shape | None, value: object, ids: Identities) -> tuple[int, int]:
    """How many ids of a detail the run made, and how many it did not. An id the service takes from strangers is
    compared as written, so one the run never made counts as neither."""
    if isinstance(shape, Id):
        if value is None:
            return 0, 0
        if ids.model_of(shape.kind, str(value)) is not None:
            return 1, 0
        return (0, 0) if shape.strangers else (0, 1)
    if isinstance(shape, List) and isinstance(value, list):
        counts = [ownership(shape.of, item, ids) for item in value]
        return sum(c[0] for c in counts), sum(c[1] for c in counts)
    if isinstance(shape, Object) and isinstance(value, dict):
        counts = [ownership(spec.shape, value.get(name), ids) for name, spec in shape.fields.items()]
        return sum(c[0] for c in counts), sum(c[1] for c in counts)
    return 0, 0


def plain(value: object) -> object:
    if isinstance(value, dict):
        return {k: plain(v) for k, v in cast("dict[str, object]", value).items()}
    if isinstance(value, (list, tuple)):
        return tuple(plain(v) for v in cast("Iterable[object]", value))
    return value


def differences(want: dict[str, Any], got: object, where: str = "") -> list[str]:
    """Each path the book predicts whose value the tapped detail does not hold, with both values."""
    out: list[str] = []
    for name, expected in want.items():
        path = f"{where}.{name}" if where else name
        held = cast("dict[str, object]", got).get(name) if isinstance(got, dict) else None
        if isinstance(expected, dict):
            out += differences(cast("dict[str, Any]", expected), held, path)
        elif plain(expected) != plain(held):
            out.append(f"{path} tapped {held!r}, the book says {expected!r}")
    return out


class Landings:
    """What this run has seen of how long an event takes to land: the most
    reads one took, and whether one never landed."""

    longest = 0
    missed = False

    @classmethod
    def bound(cls) -> int:
        """How many reads the next event gets. Until an event fails to land,
        every one gets `RETAKES`. After that the run is red already, and an
        event gets three times the longest landing seen, so the cells behind a
        broken consumer fail in seconds each."""
        return max(3 * cls.longest, PATIENCE) if cls.missed else RETAKES


class Deliveries:
    """The way events reach the service in this run, as the environment names it. Class state, like `Landings`: a
    run is one process."""

    role: Delivery | None = None
    delivered = 0
    declared = 0
    failed = 0
    proven = 0
    failed_emissions = 0
    unproven = 0
    tapping = False
    cannot = False
    buffer: list[tuple[str, Any]] = []
    held: Held | None = None
    steps: dict[str, list[bool]] = {}

    @classmethod
    def begin(cls, role: Delivery | None) -> None:
        cls.close()
        cls.role = role
        cls.delivered = cls.declared = cls.failed = 0
        cls.proven = cls.failed_emissions = cls.unproven = 0
        cls.cannot = False
        cls.buffer = []
        cls.steps = {}

    @classmethod
    def carried(cls, role: Delivery | None, step: Callable[[], T]) -> T:
        """Takes one step of an owner's book. The owner's events travel the way its own book names, and a run that names
        that bus or no owner's way keeps its own."""
        if role is None or getattr(role, "name", role) == getattr(cls.role, "name", cls.role):
            return step()
        kept = cls.role, cls.cannot
        cls.role, cls.cannot = role, True
        try:
            return step()
        finally:
            cls.role, cls.cannot = kept

    @classmethod
    def watch(cls) -> None:
        """Opens the tap the first time an action that emits is about to be taken. An environment that names no delivery,
        or one that cannot tap, leaves the emissions unproven."""
        if cls.tapping or cls.cannot or cls.role is None:
            return
        try:
            cls.role.open_tap()
        except NotImplementedError:
            cls.cannot = True
            return
        cls.tapping = True
        cls.held = Scope.hold(cls.role.close_tap, f"removed tap {getattr(cls.role, 'tap_name', '')}".rstrip())

    @classmethod
    def close(cls) -> None:
        """Removes what the tap made. Safe to call when no tap is open."""
        if not cls.tapping:
            return
        cls.tapping = False
        held, cls.held = cls.held, None
        if held is not None:
            Scope.release(held)
        elif cls.role is not None:
            cls.role.close_tap()

    @classmethod
    def prove(cls, event: type[Event], wanted: dict[str, Any], ids: Identities, name: str) -> str:
        """Reads the tap again, at most `Landings.bound()` times, until an event of this name about a record the run made
        agrees with what the action announces. The events about the run's records that matched nothing stay buffered."""
        assert cls.role is not None and event.detail is not None
        most = Landings.bound()
        off: list[str] = []
        for reads in range(1, most + 1):
            cls.buffer.extend(cls.role.tapped())
            off = []
            position = 0
            while position < len(cls.buffer):
                tapped, raw = cls.buffer[position]
                if tapped != event.name:
                    position += 1
                    continue
                owned, strange = ownership(event.detail, raw, ids)
                if not (owned or not strange):
                    del cls.buffer[position]
                    continue
                seen = canonical(event.detail, raw, app=True, ids=ids, where=event.name)
                off = differences(wanted, seen)
                if not off:
                    del cls.buffer[position]
                    Landings.longest = max(Landings.longest, reads)
                    return ""
                position += 1
        Landings.missed = True
        if not off:
            return f"{name} should emit {event.name} about a record this run made; the tap read none in {most} reads"
        return f"{name} emitted {event.name} but it disagrees with the book: " + "; ".join(off)

    @classmethod
    def judge(cls, events: Iterable[type[Event] | None], result: Any) -> Any:
        """Counts the step for the source of each event it placed on the bus or awaited on the tap."""
        if cls.role is not None:
            for source in {event.source for event in events if event is not None}:
                cls.steps.setdefault(source, []).append(bool(result.ok))
        return result

    @classmethod
    def stream_lines(cls, service: Any) -> list[str]:
        """One line per event stream the service declares: the steps whose events travelled on it, and whether each passed."""
        from ostler.book.dependencies import EventStream

        out: list[str] = []
        for stream in (d for d in service.dependencies if isinstance(d, EventStream)):
            got = cls.steps.get(stream.source, [])
            out.append(f"event stream {stream}: {tallied(got.count(True), got.count(False))}")
        return out

    @classmethod
    def line(cls) -> str:
        """The run's second deliveries and emissions, or nothing when no hearing was delivered and no action emitted."""
        lines = []
        if cls.delivered:
            lines.append(f"repeats: {cls.delivered} delivered, {cls.declared} applied again as declared, {cls.failed} fail")
        if cls.proven or cls.failed_emissions or cls.unproven:
            lines.append(f"emissions: {cls.proven} proven, {cls.failed_emissions} fail, {cls.unproven} unproven")
        return "\n".join(lines)


def tallied(passed: int, failed: int) -> str:
    """What a run proved of one outside service, from the steps that reached it."""
    if failed:
        return f"failed in {failed} of {passed + failed} steps"
    if passed:
        return f"proven by {passed} step{'' if passed == 1 else 's'}"
    return "never played"
