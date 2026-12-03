"""A play of a book whose app calls an HTTP service: the answers a journey tells the stand-in, the requests a call
predicts compared with those that reached it, and the journeys a vendor binding cannot play."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable, cast

import pytest

from ostler.book import Action, Actor, Collection, Create, Done, Environment, Journey, Refusal, Rule, Select, Service, State, Unique, cli
from ostler.book import calling, gating
from ostler.book.calling import Called
from ostler.book.dependencies import Answers, HttpService, Request, StandIn, Vendor
from ostler.book.runner import attempt
from ostler.book.scope import Scope

from book_fakes import Quiet, no_stack

DAY = date(2026, 12, 3)
SIGN_IN = HttpService("sign-in", settings={"api": "AUTH_DOMAIN"})
ROUTE = "http://stand-in/services/sign-in/parts/api"


@dataclass
class Item:
    id: str


class Board(State):
    items = Collection(Item, Unique("id"))

    def rows(self) -> tuple[object, ...]:
        return tuple(i.id for i in self.items)

    def row(self, entity: object) -> object:
        return entity.id if isinstance(entity, Item) else entity


SIGN_IN_DOWN = Rule[str, Board]("sign-in unavailable",
                                lambda a, s, by: s.answer(SIGN_IN, "GET", "/jwks").status >= 500, 503)


class Put(Action[str, Board]):
    @staticmethod
    def reduce(a: str, s: Board, by: Any) -> Create:
        return Create(Board.items, Item(a))


class ListItems(Action[str, Board]):
    calls = (Request(SIGN_IN, "GET", "/jwks"),)
    rules = (SIGN_IN_DOWN,)

    @staticmethod
    def reduce(a: str, s: Board, by: Any) -> Select[Item]:
        return Select(Board.items)


class Step:
    carries: Any = None
    host = ""

    def __init__(self, of: str = "", by: Actor | None = None) -> None:
        self.of = of
        self.by = by

    def input(self) -> str:
        return self.of

    def __str__(self) -> str:
        return f"{type(self).__name__} {self.of}".strip()


class Puts(Step):
    carries = Put


class Lists(Step):
    carries = ListItems
    host = "api"


class FakeServices:
    """The stand-in's answers and request log, in memory."""

    observed = True

    def __init__(self) -> None:
        self.answers: dict[tuple[str, str, str], tuple[int, Any]] = {}
        self.log: list[Called] = []

    def tell(self, service: HttpService, method: str, path: str, status: int, body: Any) -> Callable[[], None]:
        key = (service.name, method, path)
        before = self.answers.get(key)
        self.answers[key] = (status, body)

        def undo() -> None:
            if before is None:
                self.answers.pop(key, None)
            else:
                self.answers[key] = before

        return undo

    def mark(self) -> int:
        return len(self.log)

    def requests(self, since: int) -> list[Called]:
        return self.log[since:]

    def route(self, service: str, part: str) -> str:
        return f"http://stand-in/services/{service}/parts/{part}"

    def hit(self, method: str, path: str, body: Any = None, part: str = "api") -> int:
        self.log.append(Called("sign-in", part, method, path, body))
        return self.answers.get(("sign-in", method, path), (200, None))[0]


class App(Quiet):
    """An app whose list fetches the sign-in service's keys first, and answers 503 when that fetch fails."""

    name = "board"

    def __init__(self, services: FakeServices, path: str = "/jwks", body: Any = None, calls: bool = True) -> None:
        self.services = services
        self.path = path
        self.body = body
        self.calls = calls
        self.board = Board(DAY)

    def reset(self) -> None:
        self.board = Board(DAY)

    def perform(self, step: Any) -> Any:
        if not isinstance(step, Lists):
            return self.board.perform(step)
        if step.by is None:
            return Refusal("unauthorized", 401)
        if self.calls and self.services.hit("GET", self.path, self.body) >= 500:
            return Refusal("sign-in unavailable", 503)
        return Done(self.board.rows(), self.board.rows())

    def express(self, request: Any, outcome: Any) -> Any:
        return outcome.view

    def rows(self) -> tuple[object, ...]:
        return self.board.rows()


VI = Actor("vi")


class Reads(Journey):
    """Vi lists the board."""

    def steps(self, today: date) -> Any:
        yield Puts("a")
        yield Lists(by=VI)


class SignInDown(Journey):
    """The sign-in service fails, and Vi's list is refused with 503."""

    def steps(self, today: date) -> Any:
        yield Answers(SIGN_IN, "GET", "/jwks", status=503)
        yield Lists(by=VI)


def board_book(*journeys: type[Journey], binding: Any = StandIn(), app: App | None = None) -> Service[Board]:
    environment = Environment("local", {"flags": "http://stand-in"}, services={SIGN_IN: binding})
    return Service[Board](name="board", new_model=Board, surface=lambda environment: cast(Any, app), journeys=journeys or (Reads,),
                          stack=no_stack, dependencies=(SIGN_IN,), environments={"local": environment}, default_environment="local")


def run_board(monkeypatch: pytest.MonkeyPatch, service: Service[Any], services: FakeServices, out: Path, capsys: Any) -> tuple[int, str]:
    monkeypatch.setattr(cli, "load", lambda name: service)
    monkeypatch.setattr(cli, "broken", lambda found, module: False)
    monkeypatch.setattr(cli, "register_path", lambda module: str(out / "register.txt"))
    monkeypatch.setattr(gating, "flag_service", lambda environment: None)
    monkeypatch.setattr(calling, "StandInServices", lambda address: services)
    code = cli.main(["run", __name__, "--no-stack", "--out", str(out)])
    seen = capsys.readouterr()
    return code, seen.out + seen.err


@pytest.fixture(autouse=True)
def clean(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(calling.Calling, "patience", 0.2)
    monkeypatch.setattr(calling.Calling, "pause", 0.01)
    yield
    Scope.close()
    calling.Calling.end()
    gating.Gating.end()


def test_a_told_error_answer_is_refused_as_the_rule_says_and_forgotten_when_the_play_ends(monkeypatch, tmp_path, capsys):
    services = FakeServices()
    code, out = run_board(monkeypatch, board_book(Reads, SignInDown, app=App(services)), services, tmp_path, capsys)
    assert code == 0, out
    assert "service sign-in: proven by 3 steps" in out
    assert "forgot sign-in's answer to GET /jwks" in out
    assert services.answers == {}
    report = (tmp_path / "board.md").read_text() if (tmp_path / "board.md").exists() else "\n".join(p.read_text() for p in tmp_path.glob("*.md"))
    assert "requests: sign-in GET /jwks from api" in report


def test_a_predicted_request_that_never_came_fails_the_call_and_prints_the_watched_address(monkeypatch, tmp_path, capsys):
    services = FakeServices()
    code, out = run_board(monkeypatch, board_book(app=App(services, calls=False)), services, tmp_path, capsys)
    assert code != 0
    assert f"predicted request did not come: sign-in GET /jwks; watched {ROUTE}; received: nothing" in out
    assert "service sign-in: failed in 1 of 1 steps" in out


def test_a_request_to_another_path_is_listed_as_received(monkeypatch, tmp_path, capsys):
    services = FakeServices()
    code, out = run_board(monkeypatch, board_book(app=App(services, path="/keys")), services, tmp_path, capsys)
    assert code != 0
    assert f"watched {ROUTE}; received: GET /keys" in out


def test_a_request_is_compared_only_on_the_body_fields_the_book_names(monkeypatch):
    class Token(ListItems):
        calls = (Request(SIGN_IN, "POST", "/token", {"grant": "password"}),)

    class Tokens(Lists):
        carries = Token

    services = FakeServices()
    monkeypatch.setattr(calling, "StandInServices", lambda address: services)
    book = board_book()
    calling.Calling.begin(book, book.environment())

    class Poster(App):
        def perform(self, step: Any) -> Any:
            self.services.hit("POST", "/token", self.body)
            return Done(self.board.rows(), self.board.rows())

    same = attempt(Tokens(by=VI), Board(DAY), Poster(services, body={"grant": "password", "scope": "all"}))
    assert same.ok, same.note
    other = attempt(Tokens(by=VI), Board(DAY), Poster(services, body={"grant": "client"}))
    assert not other.ok
    assert "predicted request did not come: sign-in POST /token grant='password'" in other.note
    assert "received: POST /token {'grant': 'client'}" in other.note


def test_a_call_the_state_refuses_before_its_action_is_not_held_to_its_requests(monkeypatch):
    class Guarded(Board):
        rules = (Rule[Any, Board]("unauthorized", lambda a, s, by: by is None, 401),)

    services = FakeServices()
    monkeypatch.setattr(calling, "StandInServices", lambda address: services)
    book = board_book()
    calling.Calling.begin(book, book.environment())
    result = attempt(Lists(by=None), Guarded(DAY), App(services))
    assert result.ok, result.note
    assert result.called == () and result.requests == ()


def test_a_vendor_binding_skips_a_journey_that_tells_an_answer_and_marks_requests_not_observed(monkeypatch, tmp_path, capsys):
    services = FakeServices()
    book = board_book(Reads, SignInDown, binding=Vendor("https://sign-in.example.com"), app=App(services))
    code, out = run_board(monkeypatch, book, services, tmp_path, capsys)
    assert code == 0, out
    assert "Needs the stand-in" in out
    assert "SignInDown tells sign-in what to answer, and local binds it to the vendor at https://sign-in.example.com, which cannot be told" in out
    assert "service sign-in: proven by 1 steps (not observed)" in out
    assert services.answers == {}
    report = "\n".join(p.read_text() for p in tmp_path.glob("*.md"))
    assert "requests: sign-in GET /jwks not observed" in report
    assert "## Needs the stand-in" in report
