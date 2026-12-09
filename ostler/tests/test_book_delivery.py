"""An event delivered before the service's handler: the run places it, reads the watch until it lands, and places it again."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import date
from types import SimpleNamespace
from typing import Any, cast

import pytest

from ostler.book import Again, Arrange, BookError, Bus, Delivery, Environment, Service
from ostler.book.errors import Unhealthy
from ostler.book.check import Finding, event_faults
from ostler.book.domain import State
from ostler.book.http_identities import Identities
from ostler.book.runner import issued, perform
from ostler.book.tapping import Deliveries, Landings

from book_desk import Desk, DeskSurface, Open, TicketChanged, ToQueue
from book_fakes import Counter as Tally
from book_fakes import no_stack

DAY = date(2026, 11, 14)


class Counter(Tally):
    def counts(self, request: object) -> bool:
        return isinstance(request, (Opens, Told))


class Opens(Arrange[str]):
    does = "A customer opens a ticket."
    heard = TicketChanged
    reads = ("ticket_id", "snapshot.priority", "snapshot.team")

    def detail(self, model: Any) -> dict[str, Any]:
        return {"ticket_id": self.of, "by": "customer", "snapshot": {"priority": "high", "team": "a"}}


class Told(Arrange[str]):
    does = "A ticket is opened and the surface is told."
    heard = TicketChanged


class Forgetful(Opens):
    def detail(self, model: Any) -> dict[str, Any]:
        return {"ticket_id": self.of, "by": "customer", "snapshot": {"priority": "high"}}


@pytest.fixture(autouse=True)
def quiet(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Landings, "longest", 0)
    monkeypatch.setattr(Landings, "missed", False)
    monkeypatch.setattr(Deliveries, "role", None)


def _desk(bug: str | None = None) -> tuple[Desk, DeskSurface, ToQueue]:
    desk = Desk(bug)
    delivery = ToQueue(desk)
    Deliveries.begin(delivery)
    return desk, DeskSurface(desk), delivery


def test_a_delivered_hearing_lands_and_its_step_passes_with_no_other_service_called():
    desk, surface, delivery = _desk()
    step = Opens("T-1")
    result = perform(step, step, Counter(DAY), surface)
    assert result.ok, result.note
    assert surface.performed == []
    assert delivery.placed[0]["ticket_id"] == "T-1"
    assert desk.priorities == {"T-1": "high"}


def test_a_hearing_with_no_detail_is_still_performed_by_the_books_surface():
    desk, surface, delivery = _desk()
    step = Told("T-2")
    result = perform(step, step, Counter(DAY), surface)
    assert result.ok, result.note
    assert surface.performed == [step]
    assert delivery.placed == []


def test_a_detail_that_lacks_a_field_the_hearing_reads_fails_the_step_and_names_the_path():
    desk, surface, delivery = _desk()
    step = Forgetful("T-3")
    result = perform(step, step, Counter(DAY), surface)
    assert not result.ok
    assert "detail.snapshot.team" in result.note
    assert delivery.placed == []
    assert desk.count == 0


class Trails(Opens):
    does = "A customer opens a ticket. Each delivery adds a line to the trail."
    repeat = Again("each delivery adds a line to the trail, the trail is a log of deliveries")


def test_a_second_delivery_that_changes_nothing_passes():
    desk, surface, delivery = _desk()
    step = Opens("T-4")
    result = perform(step, step, Counter(DAY), surface)
    assert result.ok, result.note
    assert len(delivery.placed) == 2
    assert delivery.placed[0] == delivery.placed[1]
    assert desk.count == 1


def test_a_second_delivery_the_handler_applies_again_fails_and_says_so():
    desk, surface, delivery = _desk("applies-again")
    step = Opens("T-5")
    result = perform(step, step, Counter(DAY), surface)
    assert not result.ok
    assert "second delivery was applied again" in result.note
    assert desk.count == 2


def test_a_hearing_that_declares_its_second_delivery_applies_again_passes_when_it_does():
    desk, surface, delivery = _desk("applies-again")
    step = Trails("T-6")
    result = perform(step, step, Counter(DAY), surface)
    assert result.ok, result.note
    assert len(delivery.placed) == 2
    assert desk.count == 2


def test_an_again_with_no_reason_is_refused_where_it_is_declared():
    with pytest.raises(BookError, match="Again has no reason"):
        Again("  ")


def test_a_detail_on_an_outside_event_that_hears_no_event_is_refused_where_it_is_declared():
    with pytest.raises(BookError, match="builds a detail but hears no event"):
        type("Deaf", (Arrange,), {"does": "Something happens.", "detail": lambda self, model: {}})


def test_the_run_counts_its_second_deliveries_on_one_line():
    desk, surface, delivery = _desk()
    model = Counter(DAY)
    for ticket in ("T-7", "T-8"):
        step = Opens(ticket)
        perform(step, step, model, surface)
    assert Deliveries.line() == "repeats: 2 delivered, 0 applied again as declared, 0 fail"


def test_a_run_that_delivered_no_hearing_prints_no_repeats_line():
    _desk()
    assert Deliveries.line() == ""


class Stub:
    def __init__(self) -> None:
        self.entries: list[dict[str, Any]] = []

    def put_events(self, Entries: list[dict[str, Any]]) -> dict[str, Any]:
        self.entries += Entries
        return {"FailedEntryCount": 0, "Entries": [{"EventId": f"evt-{len(self.entries)}"} for _ in Entries]}


def test_the_bus_variant_publishes_one_entry_with_the_events_source_name_detail_and_bus():
    client = Stub()
    Bus("zeta-bus", endpoint="http://localhost:4566", region="us-east-1", client=client).place(TicketChanged, {"ticket_id": "T-9", "by": "customer"})
    assert client.entries == [{"Source": "zeta.dynamostream", "DetailType": "ticket.changed",
                               "Detail": '{"ticket_id": "T-9", "by": "customer"}', "EventBusName": "zeta-bus"}]


def test_the_bus_variant_stops_the_run_and_says_how_to_install_boto3_when_the_aws_client_is_missing(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(sys.modules, "boto3", None)
    with pytest.raises(Unhealthy, match=r"`pipx inject ostler boto3`"):
        Bus("zeta-bus").place(TicketChanged, {"ticket_id": "T-9"})


def _book(*, outside: tuple[Any, ...], delivery: Delivery | None) -> Service[Any]:
    environment = Environment("local", {}, delivery=delivery)
    return Service(name="desk", new_model=State, surface=lambda environment: DeskSurface(Desk()), journeys=(),
                   stack=no_stack, outside=outside, environments={"local": environment}, default_environment="local")


def _told(service: Service[Any]) -> list[Finding]:
    return [f for f in event_faults(service, "desk") if "delivery" in f.problem]


def test_the_check_notes_a_hearing_with_a_detail_and_no_delivery_and_does_not_fail():
    [found] = _told(_book(outside=(Opens, Told), delivery=None))
    assert found.told
    assert not found.blocks
    assert found.name == "outside desk.Opens"
    assert "performed by the surface until an environment names a delivery" in found.problem


def test_the_check_notes_a_delivery_in_a_book_with_no_hearing_that_builds_a_detail():
    [found] = _told(_book(outside=(Told,), delivery=Bus("zeta-bus", client=Stub())))
    assert found.told
    assert found.name == "environment local"
    assert "no outside event builds a detail" in found.problem


def test_the_check_says_nothing_of_delivery_when_the_book_uses_one_for_a_hearing_with_a_detail():
    assert _told(_book(outside=(Opens,), delivery=Bus("zeta-bus", client=Stub()))) == []


class Opened(Arrange[str]):
    does = "A ticket is opened."
    carries = Open


def test_the_check_says_nothing_of_a_delivery_that_taps_an_event_an_action_emits():
    assert _told(_book(outside=(Opened,), delivery=Bus("zeta-bus", client=Stub()))) == []


def test_the_bus_variant_returns_the_id_the_bus_gave_the_event():
    assert Bus("zeta-bus", client=Stub()).place(TicketChanged, {"ticket_id": "T-9"}) == "evt-1"


@dataclass(frozen=True)
class Note:
    id: str


class Noted(Arrange[Note]):
    does = "A note arrives on the bus."
    heard = TicketChanged


def test_the_id_the_bus_gave_a_delivered_event_is_learned_as_the_apps_id_of_the_record_it_makes():
    ids = Identities()
    surface = SimpleNamespace(client=SimpleNamespace(ids=ids))
    issued(cast(Any, surface), Noted(Note("model-1")), "evt-1")
    assert ids.model_of(Note, "evt-1") == "model-1"
