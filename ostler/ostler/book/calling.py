"""What a play does with the HTTP services of a book: the answers a journey tells the stand-in, the requests a call
predicts in its action's `calls` compared with the requests that reached the stand-in, and the journeys a vendor
binding cannot play."""

from __future__ import annotations

import time
import urllib.parse
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable

from ostler.book.dependencies import Answered, Answers, HttpService, Request, StandIn, Vendor
from ostler.book.domain import Action
from ostler.book.errors import BookError
from ostler.book.flags import StandInFlags
from ostler.book.journey import Journey, JourneyResult, StepResult
from ostler.book.outcome import Done, Refusal
from ostler.book.scope import Held, Scope

if TYPE_CHECKING:
    from ostler.book.environment import Environment
    from ostler.book.service import Service

NEEDS = "needs the stand-in"


@dataclass(frozen=True)
class Called:
    """One request that reached the stand-in: the service, the part of the app that sent it, its method, path and body."""

    service: str
    part: str
    method: str
    path: str
    body: Any

    def __str__(self) -> str:
        return f"{self.method} {self.path}"

    def fits(self, request: Request) -> bool:
        if (self.service, self.method, self.path) != (request.service.name, request.method.upper(), request.path):
            return False
        body = self.body if isinstance(self.body, dict) else {}
        return all(name in body and body[name] == value for name, value in request.fields.items())


class StandInServices:
    """The HTTP services the stand-in ostler runs forwards for, reached through its admin API."""

    observed = True

    def __init__(self, address: str, timeout: float = 10.0) -> None:
        self.address = address.rstrip("/")
        self.admin = StandInFlags(address, timeout)

    def tell(self, service: HttpService, method: str, path: str, status: int, body: Any) -> Callable[[], None]:
        """Makes the service answer the method and path, and returns the undo that puts back what it answered before."""
        where = f"/admin/services/{urllib.parse.quote(service.name, safe='')}/answers"
        before = self.admin.call("PUT", where, {"method": method, "path": path, "status": status, "body": body})["before"]

        def undo() -> None:
            if before is None:
                self.admin.call("DELETE", where, {"method": method, "path": path})
            else:
                self.admin.call("PUT", where, {"method": method, "path": path, **before})

        return undo

    def mark(self) -> int:
        return int(self.admin.call("GET", "/admin/requests/mark")["seq"])

    def requests(self, since: int) -> list[Called]:
        return [Called(r["service"], r["part"], r["method"], r["path"], r["body"])
                for r in self.admin.call("GET", f"/admin/requests?since={since}")]

    def route(self, service: str, part: str) -> str:
        return f"{self.address}/services/{service}/parts/{part}"


@dataclass
class CallWatch:
    """The requests to look for after one call: the mark taken before it, the predictions, and the part that sends them."""

    since: int
    calls: tuple[Request, ...]
    action: type[Action[Any, Any]]
    part: str


class Calling:
    """The HTTP service side of a run. Class state, like `Gating`: a run is one process."""

    active = False
    service: Service[Any] | None = None
    environment: Environment | None = None
    services: StandInServices | None = None
    holds: list[Held] = []
    passed: dict[str, int] = {}
    failed: dict[str, int] = {}
    patience = 15.0
    pause = 0.1

    @classmethod
    def begin(cls, service: Service[Any], environment: Environment) -> None:
        cls.end()
        cls.service = service
        cls.environment = environment
        cls.active = any(isinstance(d, HttpService) for d in service.dependencies)
        cls.passed, cls.failed = {}, {}
        if cls.active and any(isinstance(b, StandIn) for b in environment.services.values()):
            cls.services = StandInServices(environment.address("flags"))

    @classmethod
    def end(cls) -> None:
        cls.active = False
        cls.service = None
        cls.environment = None
        cls.services = None
        cls.holds = []

    @classmethod
    def binding(cls, service: HttpService) -> StandIn | Vendor | None:
        return cls.environment.services.get(service) if cls.environment is not None else None

    @classmethod
    def needs(cls, journey: type[Journey], model: Any) -> str:
        """Why the journey cannot play here: an `Answers` step for a service the environment binds to the vendor (R4)."""
        if not cls.active:
            return ""
        try:
            steps = list(journey().steps(model.today))
        except Exception:
            return ""
        for step in steps:
            if isinstance(step, Answers) and isinstance(cls.binding(step.service), Vendor):
                vendor = cls.binding(step.service)
                assert isinstance(vendor, Vendor)
                return (f"{NEEDS}: {journey.__name__} tells {step.service} what to answer, and "
                        f"{cls.environment.name if cls.environment else ''} binds it to the vendor at {vendor.url}, which cannot be told")
        return ""

    @classmethod
    def skips(cls, journey: type[Journey], model: Any, result: JourneyResult) -> bool:
        """Skips a journey that cannot play here, or makes ready for it: the answers a journey before it told are gone."""
        needed = cls.needs(journey, model)
        if needed:
            result.steps.append(StepResult(journey, None, None, model.rows(), (), True, f"skipped: {needed}", skipped=needed))
            result.state = model.describe()
            return True
        cls.prepare(model)
        return False

    @classmethod
    def prepare(cls, model: Any) -> None:
        cls.finish()
        if cls.active and hasattr(model, "told"):
            model.told.answered.clear()

    @classmethod
    def finish(cls) -> None:
        """Makes each service forget what the journey told it, newest first."""
        while cls.holds:
            Scope.release(cls.holds.pop())

    @classmethod
    def answer(cls, step: Answers, model: Any) -> StepResult:
        binding = cls.binding(step.service)
        if not isinstance(binding, StandIn) or cls.services is None:
            name = cls.environment.name if cls.environment else ""
            note = f"environment {name} binds no stand-in for {step.service}: give it services={{{step.service.name.upper()}: StandIn()}}"
            return StepResult(step, None, None, model.rows(), (), False, note)
        told: list[Callable[[], None]] = []
        held = Scope.hold(lambda: told[0]() if told else None,
                          f"forgot {step.service}'s answer to {step.method.upper()} {step.path}")
        cls.holds.append(held)
        try:
            told.append(cls.services.tell(step.service, step.method.upper(), step.path, step.status, step.body))
        except BookError:
            Scope.drop(held)
            cls.holds.remove(held)
            raise
        model.told.answered[(step.service.name, step.method.upper(), step.path)] = Answered(step.status, step.body)
        result = StepResult(step, None, None, model.rows(), (), True)
        result.called = (step.service.name,)
        return result

    @classmethod
    def watch(cls, request: object) -> CallWatch | None:
        if not cls.active:
            return None
        action = getattr(type(request), "carries", None)
        if not (isinstance(action, type) and issubclass(action, Action)) or not action.calls:
            return None
        http_calls = tuple(c for c in action.calls if isinstance(c, Request))
        if not http_calls:
            return None
        observed = [c for c in http_calls if isinstance(cls.binding(c.service), StandIn)]
        since = cls.services.mark() if observed and cls.services is not None else 0
        host = getattr(type(request), "host", "")
        return CallWatch(since, http_calls, action, host if isinstance(host, str) else "")

    @classmethod
    def judge(cls, watch: CallWatch | None, result: StepResult) -> StepResult:
        """Fails the call when a request its action predicts did not reach the stand-in (R7). A vendor binding shows no
        request, so its predictions are listed as not observed (R17)."""
        if watch is None or not result.ok or result.skipped or not cls.made_calls(watch, result):
            return result
        result.called = tuple(dict.fromkeys(c.service.name for c in watch.calls))
        unseen = [c for c in watch.calls if not isinstance(cls.binding(c.service), StandIn) or cls.services is None]
        rows = [f"{c.service} {c.method.upper()} {c.path} not observed" for c in unseen]
        notes: list[str] = []
        compared = [c for c in watch.calls if c not in unseen]
        if compared and cls.services is not None:
            got = cls.arrived(watch, compared)
            for call in compared:
                fit = [r for r in got if r.fits(call)]
                if fit:
                    rows.append(f"{call.service} {fit[-1]} from {fit[-1].part}")
                    continue
                part = watch.part or next(iter(call.service.settings), "")
                reached = [r for r in got if r.service == call.service.name and (not watch.part or r.part == watch.part)]
                fields = "".join(f" {name}={value!r}" for name, value in call.fields.items())
                notes.append(f"predicted request did not come: {call.service} {call.method.upper()} {call.path}{fields}; "
                             f"watched {cls.services.route(call.service.name, part)}; received: "
                             + (", ".join(f"{r} {r.body}" if r.body is not None else str(r) for r in reached) or "nothing"))
        result.requests = tuple(rows)
        if notes:
            result.ok = False
            result.note = "; ".join(part for part in (result.note, *notes) if part)
        return result

    @staticmethod
    def made_calls(watch: CallWatch, result: StepResult) -> bool:
        """A call the model answers, or refuses by a rule of its own action, made its requests. A refusal by the state's
        rules came before the action ran."""
        if isinstance(result.model, Done):
            return True
        return isinstance(result.model, Refusal) and result.model.rule in watch.action.rules

    @classmethod
    def arrived(cls, watch: CallWatch, calls: list[Request]) -> list[Called]:
        assert cls.services is not None
        deadline = time.monotonic() + cls.patience
        while True:
            got = cls.services.requests(watch.since)
            if all(any(r.fits(c) for r in got) for c in calls) or time.monotonic() >= deadline:
                return got
            time.sleep(cls.pause)

    @classmethod
    def record(cls, result: StepResult) -> None:
        if result.skipped:
            return
        for name in result.called:
            tally = cls.passed if result.ok else cls.failed
            tally[name] = tally.get(name, 0) + 1

    @classmethod
    def stated(cls) -> list[HttpService]:
        if not cls.active or cls.service is None:
            return []
        return [d for d in cls.service.dependencies if isinstance(d, HttpService)]

    @classmethod
    def lines(cls) -> list[str]:
        """One line per HTTP service: the steps that reached it, and whether every one passed."""
        out: list[str] = []
        for service in cls.stated():
            passed, failed = cls.passed.get(service.name, 0), cls.failed.get(service.name, 0)
            mark = "" if isinstance(cls.binding(service), StandIn) else " (not observed)"
            if failed:
                word = f"failed in {failed} of {passed + failed} steps"
            elif passed:
                word = f"proven by {passed} steps"
            else:
                word = "never played"
            out.append(f"service {service}: {word}{mark}")
        return out

    @classmethod
    def unplayed(cls) -> list[str]:
        return [f"service {s}: stated, never played; a journey whose call lists it in its action's calls closes it"
                for s in cls.stated() if not cls.passed.get(s.name) and not cls.failed.get(s.name)]

    @staticmethod
    def needing(reasons: list[str]) -> list[str]:
        """The "Needs the stand-in" listing of a run, from the reasons its journeys were skipped."""
        needed = [reason.removeprefix(f"{NEEDS}: ") for reason in dict.fromkeys(reasons) if reason.startswith(NEEDS)]
        return ["Needs the stand-in", *(f"  - {reason}" for reason in needed)] if needed else []
