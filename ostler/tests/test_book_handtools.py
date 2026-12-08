"""The commands a person runs on a book's dependencies by hand, against an in-memory flag service and a recording bus."""

from __future__ import annotations

import json
import threading
import urllib.request
from types import SimpleNamespace
from typing import Any

import pytest

from ostler.book import BookError, Bus, Field, Object, Str
from ostler.book import flags as flags_mod, handtools, sources
from ostler.book.dependencies import EventStream, Flag, HttpService, LaunchDarkly, StandIn, Vendor
from ostler.book.event import Event
from ostler.book.scope import Scope
from ostler.standin import server

from book_flag_fakes import FakeFlags

DETAIL = Flag("show-detail", ("on", "off"), {"api": "LD_BASE_URI"})
BUS = EventStream("company-bus", "com.example.orders", {"api": "AWS_ENDPOINT_URL"})
SIGN_IN = HttpService("sign-in", {"api": "AUTH0_DOMAIN"})


class OrderPlaced(Event):
    """An order was placed."""

    name = "OrderPlaced"
    source = "com.example.orders"
    detail = Object(orderId=Field(Str()))


class Elsewhere(Event):
    """Something happened in another system."""

    name = "Elsewhere"
    source = "com.example.other"
    detail = Object(orderId=Field(Str()))


class Tap:
    """A delivery that records what is placed and hands the tap each batch it was given, then a Ctrl-C."""

    def __init__(self, batches: list[list[dict[str, Any]]] | None = None) -> None:
        self.batches = list(batches or [])
        self.placed: list[tuple[str, dict[str, Any]]] = []
        self.tap_name = ""
        self.closed = False

    def place(self, event: type[Event], detail: dict[str, Any]) -> str:
        self.placed.append((event.name, detail))
        return "evt-1"

    def open_tap(self) -> None:
        self.tap_name = "ostler-tap-abc"

    def received(self, wait: int = 0) -> list[dict[str, Any]]:
        if not self.batches:
            raise KeyboardInterrupt
        return self.batches.pop(0)

    def close_tap(self) -> None:
        self.closed = True


@pytest.fixture(autouse=True)
def fresh_scope(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Scope, "held", [])
    monkeypatch.setattr(Scope, "handlers", {})
    monkeypatch.setattr(sources, "actions", lambda service: ())


class Bound(SimpleNamespace):
    def binding(self, dependency: HttpService) -> Any:
        return self.services.get(dependency)


def book(fake: FakeFlags | None = None, delivery: Any = None, flags: Any = None) -> Any:
    environment = Bound(name="local", flags=flags or StandIn(), delivery=delivery, services={SIGN_IN: StandIn()})
    return SimpleNamespace(name="events", dependencies=(DETAIL, BUS, SIGN_IN), environments={"local": environment},
                           environment=lambda name: environment, delivery=lambda chosen: chosen.delivery, outside=(SimpleNamespace(heard=OrderPlaced),), screens=())


def run(monkeypatch: pytest.MonkeyPatch, service: Any, argv: list[str], fake: FakeFlags | None = None) -> int:
    monkeypatch.setattr(flags_mod, "flag_service", lambda environment: fake)
    args = handtools.build_parser().parse_args(argv)
    return handtools.COMMANDS[args.command](service, args)


def test_get_prints_the_value_a_user_was_never_given_as_the_new_user_value(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    run(monkeypatch, book(), ["get", "events", "show-detail", "a@x"], FakeFlags())
    assert capsys.readouterr().out.splitlines() == ["show-detail for a@x: off (never given one)", "show-detail for a new user: off"]


def test_set_holds_the_value_until_ctrl_c_then_puts_the_old_one_back(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    fake = FakeFlags()
    fake.values[("show-detail", "a@x")] = "off"
    seen: list[str | None] = []

    def ctrl_c() -> None:
        seen.append(fake.values.get(("show-detail", "a@x")))
        raise KeyboardInterrupt

    monkeypatch.setattr(handtools.signal, "pause", ctrl_c)
    assert run(monkeypatch, book(), ["set", "events", "show-detail", "a@x", "on"], fake) == 0
    assert seen == ["on"]
    assert fake.values[("show-detail", "a@x")] == "off"
    assert capsys.readouterr().out.splitlines() == ["show-detail is on for a@x until you press Ctrl-C", "put back show-detail for a@x: off"]


def test_set_refuses_a_value_the_flag_does_not_take(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeFlags()
    with pytest.raises(BookError, match="takes on, off"):
        run(monkeypatch, book(), ["set", "events", "show-detail", "a@x", "maybe"], fake)
    assert fake.values == {}


def test_get_names_the_flags_the_book_has_when_asked_for_another(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(BookError, match="it names show-detail"):
        run(monkeypatch, book(), ["get", "events", "dark-mode", "a@x"], FakeFlags())


def test_get_on_a_deployed_environment_that_names_no_flag_service_says_what_to_name(monkeypatch: pytest.MonkeyPatch) -> None:
    from ostler.book.environment import Environment

    deployed = Environment("prod", hosts={"api": "https://api.example.com"})
    service: Any = SimpleNamespace(name="events", dependencies=(DETAIL,), environment=lambda name: deployed)
    args = handtools.build_parser().parse_args(["get", "events", "show-detail", "a@x", "--env", "prod"])
    with pytest.raises(BookError, match=r"names no flag service: give it flags=LaunchDarkly\(project, environment\)"):
        handtools.COMMANDS[args.command](service, args)


def test_send_places_the_event_and_prints_its_id_source_and_type(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    tap = Tap()
    run(monkeypatch, book(delivery=tap), ["send", "events", "OrderPlaced", "--detail", '{"orderId": "o-1"}'])
    assert tap.placed == [("OrderPlaced", {"orderId": "o-1"})]
    assert capsys.readouterr().out.strip() == "sent OrderPlaced on company-bus: id evt-1, source com.example.orders, type OrderPlaced"


@pytest.mark.parametrize("detail, refusal", [("{not json", "not JSON"), ("[1]", "JSON object")])
def test_send_refuses_a_detail_that_is_not_a_json_object(monkeypatch: pytest.MonkeyPatch, detail: str, refusal: str) -> None:
    tap = Tap()
    with pytest.raises(BookError, match=refusal):
        run(monkeypatch, book(delivery=tap), ["send", "events", "OrderPlaced", "--detail", detail])
    assert tap.placed == []


def test_send_refuses_an_event_whose_source_the_stream_does_not_carry(monkeypatch: pytest.MonkeyPatch) -> None:
    service = book(delivery=Tap())
    service.outside = (SimpleNamespace(heard=OrderPlaced), SimpleNamespace(heard=Elsewhere))
    with pytest.raises(BookError, match="carries source com.example.other, and events declares no event stream with that source"):
        run(monkeypatch, service, ["send", "events", "Elsewhere", "--detail", "{}"])


def test_tail_prints_each_event_then_removes_its_tap(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    passed = {"id": "evt-9", "source": "com.example.orders", "type": "OrderPlaced", "detail": {"orderId": "o-1"}}
    tap = Tap([[passed], []])
    assert run(monkeypatch, book(delivery=tap), ["tail", "events", "company-bus"]) == 0
    assert tap.closed
    assert capsys.readouterr().out.splitlines() == [
        "tailing company-bus; press Ctrl-C to stop",
        f"evt-9 com.example.orders OrderPlaced {json.dumps({'orderId': 'o-1'})}",
        "removed tap ostler-tap-abc"]


def test_tail_prints_each_request_that_reaches_an_http_service_stand_in(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    standin = server.make_server([], services=[{"service": "sign-in", "part": "api", "upstream": "http://127.0.0.1:9"}])
    thread = threading.Thread(target=standin.serve_forever, daemon=True)
    thread.start()
    address = f"http://127.0.0.1:{standin.server_address[1]}"
    standin.services.tell("sign-in", "POST", "/oauth/token", 200, {})
    standin.services.record("sign-in", "api", "GET", "/before-the-tail", b"")
    polls: list[int] = []

    def poll(seconds: float) -> None:
        polls.append(1)
        if len(polls) > 1:
            raise KeyboardInterrupt
        body = json.dumps({"grant_type": "password"}).encode()
        urllib.request.urlopen(urllib.request.Request(f"{address}/services/sign-in/parts/api/oauth/token", data=body, method="POST"))

    monkeypatch.setattr(handtools.time, "sleep", poll)
    service = book()
    service.environments["local"].address = lambda host: address
    try:
        assert run(monkeypatch, service, ["tail", "events", "sign-in"]) == 0
    finally:
        standin.shutdown()
        standin.server_close()
        thread.join()
    assert capsys.readouterr().out.splitlines() == [
        "tailing sign-in; press Ctrl-C to stop", 'api POST /oauth/token {"grant_type": "password"}']


def test_tail_refuses_an_http_service_the_environment_binds_to_the_vendor(monkeypatch: pytest.MonkeyPatch) -> None:
    service = book()
    service.environments["local"].services = {SIGN_IN: Vendor("https://sign-in.example.com")}
    with pytest.raises(BookError, match="reaches sign-in directly, and only the stand-in sees the requests"):
        run(monkeypatch, service, ["tail", "events", "sign-in"])


def test_list_states_settings_values_readers_and_vendor_variables(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(handtools, "readers", lambda service, module, flag: ["ReadEvents"])
    run(monkeypatch, book(delivery=Bus("company-bus"), flags=LaunchDarkly("p", "prod")), ["list", "events"])
    assert capsys.readouterr().out.splitlines() == [
        "show-detail (flag)", "  api reads its address from LD_BASE_URI", "  a vendor binding reads LAUNCHDARKLY_ACCESS_TOKEN",
        "  values: on, off", "  read by: ReadEvents",
        "company-bus (event stream)", "  api reads its address from AWS_ENDPOINT_URL",
        "  a vendor binding reads AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_SESSION_TOKEN",
        "  events carry source com.example.orders",
        "sign-in (HTTP service)", "  api reads its address from AUTH0_DOMAIN"]


class Queues:
    def __init__(self, bodies: list[dict[str, Any]]) -> None:
        self.messages = [{"Body": json.dumps(body), "ReceiptHandle": str(n)} for n, body in enumerate(bodies)]
        self.deleted: list[str] = []

    def receive_message(self, **kwargs: Any) -> dict[str, Any]:
        return {"Messages": self.messages}

    def delete_message(self, QueueUrl: str, ReceiptHandle: str) -> None:
        self.deleted.append(ReceiptHandle)


def test_a_bus_tap_keeps_each_event_id_and_source() -> None:
    queues = Queues([{"id": "e-1", "source": "com.example.orders", "detail-type": "OrderPlaced", "detail": {"orderId": "o-1"}}])
    bus = Bus("company-bus", endpoint="http://localhost:4566", queues=queues)
    assert bus.received() == [{"id": "e-1", "source": "com.example.orders", "type": "OrderPlaced", "detail": {"orderId": "o-1"}}]
    assert queues.deleted == ["0"]
    assert bus.credentials == ()
