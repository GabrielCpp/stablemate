"""One book whose service answers HTTP calls and ships a command that prints the same records."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator, cast

import pytest

from ostler.book import (Action, Actor, Answer, Arrange, Client, Collection, Columns, Command, CommandsBeside, CommandSurface, Create, Done,
                         Endpoint, Environment, Exit, Field, Id, List, Object, OffShape, Outside, Sandbox, Seed, Select, State, Str, Unique)
from ostler.book.dependencies import EventStream
from ostler.book.runner import attempt
from ostler.book.runstandin import RunStandIn

DAY = date(2026, 12, 15)
BUS = EventStream("company-bus", "com.example.orders", {sys.executable: "AWS_ENDPOINT_URL"})


@dataclass(frozen=True)
class Parcel:
    id: str
    title: str


class Desk(State):
    parcels = Collection(Parcel, Unique("id"))

    def rows(self) -> tuple[Parcel, ...]:
        return ()


class Listing(Action[object, Desk]):
    @staticmethod
    def reduce(a: object, s: Desk, by: Actor | None) -> Select[Parcel]:
        return Select(s.parcels, order=lambda p: p.id)


class Leave(Action[Parcel, Desk]):
    accept = Parcel

    @staticmethod
    def reduce(a: Parcel, s: Desk, by: Actor | None) -> Create:
        return Create(Desk.parcels, a)


class LeaveParcel(Arrange[Parcel]):
    does = "someone leaves a parcel at the desk"
    carries = Leave


PARCEL = Object("Parcel", id=Field(Id(Parcel, of=Str())), title=Field(Str()))


class ReadParcels(Endpoint):
    method = "GET"
    path = "/parcels"
    answers = (Answer(200, List(PARCEL), "every parcel"),)
    carries = Listing


class PrintParcels(Command):
    does = "Print every parcel, one line each."
    program = sys.executable
    argv = ("-c", "print('x-9 somebody else'); print('x-1 a red box')")
    answers = (Exit(0, Columns(PARCEL), "one line per parcel"),)
    carries = Listing


class PrintOtherTitle(PrintParcels):
    argv = ("-c", "print('x-1 a blue box')")


class PrintHalfALine(PrintParcels):
    argv = ("-c", "print('x-1')")


class DropANote(Outside):
    does = "a person leaves a note"

    def happen(self, sandbox: Sandbox) -> None:
        (Path(sandbox.root) / "note.txt").write_text("hi")


class Wire(Client):
    def transport(self, method: str, url: str, headers: dict[str, str], data: bytes | None) -> Any:
        return 200, b'[{"id": "x-1", "title": "a red box"}]'


class DeskSurface(CommandsBeside):
    def restore(self) -> None:
        return None


class Local(Environment):
    def address(self, host: str) -> str:
        return "http://localhost:14566"


@pytest.fixture
def surface() -> Iterator[DeskSurface]:
    made = DeskSurface(Wire("http://desk.test"), CommandSurface(Seed()))
    made.reset()
    made.client.ids.learn(Parcel, "p1", "x-1")
    yield made
    made.stop()


@pytest.fixture
def desk() -> Desk:
    model = Desk(DAY)
    model.perform(LeaveParcel(Parcel("p1", "a red box")))
    return model


def test_a_request_and_a_command_list_the_record_under_the_one_id(surface: DeskSurface, desk: Desk) -> None:
    for step in (ReadParcels(), PrintParcels()):
        taken = attempt(step, desk, surface)
        assert taken.ok, taken.note
        assert isinstance(taken.app, Done)
        assert [(row["id"], row["title"]) for row in cast(Any, taken.app.view)] == [("p1", "a red box")]


def test_a_printed_record_that_differs_from_the_models_is_red(surface: DeskSurface, desk: Desk) -> None:
    taken = attempt(PrintOtherTitle(), desk, surface)
    assert not taken.ok and "a blue box" in taken.note


def test_a_line_that_lacks_a_column_is_off_its_shape(surface: DeskSurface) -> None:
    with pytest.raises(OffShape, match="title"):
        surface.perform(PrintHalfALine())


def test_each_world_gets_a_sandbox_and_stop_leaves_none(surface: DeskSurface) -> None:
    first = Path(surface.commands.command_client.sandboxed().root)
    surface.perform(DropANote())
    assert (first / "note.txt").exists()
    surface.reset()
    second = Path(surface.commands.command_client.sandboxed().root)
    assert second != first and not first.exists()
    surface.stop()
    assert not second.exists()


def test_the_run_points_the_settings_of_a_command_held_beside_http_calls(surface: DeskSurface) -> None:
    environment = Local("local", {"aws": "ostler:"})
    book = cast(Any, SimpleNamespace(name="desk", endpoints=(ReadParcels, PrintParcels), dependencies=(BUS,)))
    assert RunStandIn.point(book, environment, surface) is surface
    assert surface.commands.environment == {"AWS_ENDPOINT_URL": "http://localhost:14566"}
