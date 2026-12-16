"""A call a book passes on is sent to the owner as the person who took the step, with what they typed, and an event an owner
hears travels on the owner's own bus."""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, cast

import pytest

from ostler.book import Actor, Answer, Bearer, Client, Command, Delivery, Endpoint, Exit, Fixture, Passes
from ostler.book.command import Flag
from ostler.book.command_output import Lines
from ostler.book.gating import Gating
from ostler.book.http import Field, Object, Str
from ostler.book.owners import Owners
from ostler.book.runner import take
from ostler.book.tapping import Deliveries

VI = Actor("vi")


class ReadNames(Endpoint):
    path = "/names"
    auth = (Bearer(),)
    answers = (Answer(200, Object("Names"), "the names"), Answer(401, Object("No"), "no credential"))
    does = "Lists the names."


@dataclass
class NameArgs(Fixture):
    name: str | None = None


def only(body: list[str], step: Any) -> list[str]:
    """the names equal to the one given, all of them when none is"""
    return [n for n in body if step.given().name in (None, n)]


class Names(Command):
    program = "names"
    argv = (Flag("--name", "name"),)
    args = Object("NameArgs", name=Field(Str(), required=False))
    answers = (Exit(0, Lines(), "the names"),)
    carries = None
    passes = Passes(asks=lambda step: ReadNames(by=step.by), derived=only)


@pytest.fixture
def owner(monkeypatch: pytest.MonkeyPatch) -> Any:
    client = Client("http://owner.test")
    asked: list[Any] = []

    def send(call: Any) -> Any:
        asked.append((call.by, client.held.get((call.by, Bearer()))))
        return SimpleNamespace(refusal=None, body=["ada", "bo"], status=200)

    surface = SimpleNamespace(client=client, send=send, asked=asked)
    monkeypatch.setattr(Owners, "asked", classmethod(lambda cls, call: ("services.owner", None, surface)))
    return surface


@pytest.mark.parametrize(("given", "printed"), [(NameArgs(), ["ada", "bo"]), (NameArgs("bo"), ["bo"]), ({"name": "bo"}, ["bo"]), ({}, ["ada", "bo"])])
def test_a_derivation_reads_the_arguments_a_command_was_typed_with(owner, given, printed):
    step = Names(given, by=VI)
    step.reply = cast(Any, SimpleNamespace(body=printed))

    assert Owners.judge(step, cast(Any, SimpleNamespace())) == ""


def test_the_owner_is_asked_with_the_credential_this_runs_surface_holds_for_the_person(owner):
    mine = Client("http://mine.test")
    mine.hold(VI, Bearer(), "token-of-vi")

    Owners.put(ReadNames(), VI, cast(Any, SimpleNamespace(client=mine)), "a read")

    assert owner.asked == [(VI, "token-of-vi")]


def test_a_credential_the_owners_surface_already_holds_is_kept(owner):
    owner.client.hold(VI, Bearer(), "the owner's own")
    mine = Client("http://mine.test")
    mine.hold(VI, Bearer(), "another")

    Owners.put(ReadNames(), VI, cast(Any, SimpleNamespace(client=mine)), "a read")

    assert owner.asked == [(VI, "the owner's own")]


def test_a_read_the_model_does_not_carry_is_taken_as_the_fresh_account_of_its_person(owner, monkeypatch):
    fresh = Actor("vi+1")
    monkeypatch.setattr(Gating, "fresh", {"vi": fresh})
    step = Names(NameArgs(), by=VI)
    taken: list[Any] = []

    def perform(request: Any) -> Any:
        taken.append(request.by)
        raise RuntimeError("far enough")

    with pytest.raises(RuntimeError):
        take(step, cast(Any, SimpleNamespace()), cast(Any, SimpleNamespace(perform=perform)), (), {})

    assert taken == [fresh]


def test_an_owners_step_places_its_events_on_the_owners_bus_and_the_run_keeps_its_own(monkeypatch):
    mine, theirs = Delivery(), Delivery()
    monkeypatch.setattr(Deliveries, "role", mine)
    monkeypatch.setattr(Deliveries, "cannot", False)

    assert Deliveries.carried(theirs, lambda: (Deliveries.role, Deliveries.cannot)) == (theirs, True)
    assert (Deliveries.role, Deliveries.cannot) == (mine, False)
    assert Deliveries.carried(None, lambda: Deliveries.role) is mine
