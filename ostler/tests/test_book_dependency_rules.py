"""What a book of a service with dependencies gets outside a play: the check of what it lists and binds, the values the model is
told, the undo scope a play holds, and the flag service each environment picks."""

from __future__ import annotations

import os
import signal
import sys
from dataclasses import dataclass
from datetime import date
from types import ModuleType
from typing import Any, cast

import pytest

from ostler.book import Action, Actor, Arrange, Collection, Environment, Event, Field, Object, Select, Service, State, Str, Unique
from ostler.book.dependencies import EventStream, Flag, HttpService, LaunchDarkly, StandIn, Told
from ostler.book.depcheck import dependency_faults
from ostler.book.flags import LaunchDarklyFlags, StandInFlags, UnknownFlag, flag_service
from ostler.book.scope import Scope

from book_fakes import no_stack
from book_flag_fakes import AdminServer, FakeFlags

DETAIL = Flag("detail", values=("on", "off"), settings={"api": "LD_BASE_URI", "web": "VITE_LD_BASE_URI"})
VI = Actor("vi")


@dataclass
class Item:
    id: str


class Board(State):
    items = Collection(Item, Unique("id"))


class ListItems(Action[str, Board]):
    reads = (DETAIL,)

    @staticmethod
    def reduce(a: str, s: Board, by: Any) -> Select[Item]:
        return Select(Board.items)


def board_book(dependencies: tuple[Any, ...] = (DETAIL,), flags: Any = StandIn()) -> Service[Board]:
    return Service[Board](name="board", new_model=Board, surface=lambda environment: cast(Any, None), journeys=(), stack=no_stack,
                          dependencies=dependencies, environments={"local": Environment("local", {}, flags=flags)}, default_environment="local")


@pytest.fixture(autouse=True)
def clean():
    yield
    Scope.close()


def test_the_model_reads_the_value_seeded_for_a_new_user_then_the_value_set():
    told = Told()
    assert told.flag(DETAIL, VI) == "off"
    told.seed(DETAIL, "on")
    assert told.flag(DETAIL, VI) == "on"
    told.give(DETAIL, VI.handle, "off")
    twin = told.copy()
    told.give(DETAIL, VI.handle, "on")
    assert twin.flag(DETAIL, VI) == "off" and told.flag(DETAIL, VI) == "on"
    assert twin.flag(DETAIL, Actor("other")) == "on"


def test_a_state_copy_keeps_its_own_flag_values():
    board = Board(date(2026, 11, 19))
    board.told.give(DETAIL, VI.handle, "on")
    twin = board.copy()
    board.told.give(DETAIL, VI.handle, "off")
    assert twin.flag(DETAIL, VI) == "on" and board.flag(DETAIL, VI) == "off"


def test_the_check_names_a_deployed_environment_with_no_flag_service_or_delivery_and_lets_it_reach_http_directly():
    stream, hook = EventStream("bus", source="com.example"), HttpService("sign-in")
    service = board_book(dependencies=(DETAIL, stream, hook), flags=None)
    found = [str(f) for f in dependency_faults(service, __name__)]
    assert any("local" in f and "detail" in f and "flags=LaunchDarkly(project, environment)" in f for f in found)
    assert any("local" in f and "no bus for event stream bus: give it delivery=Bus(name, region=...)" in f for f in found)
    assert not any("sign-in" in f for f in found)


def test_the_check_names_a_gate_on_a_flag_the_service_does_not_list():
    found = [str(f) for f in dependency_faults(board_book(dependencies=()), __name__)]
    assert any("ListItems" in f and "detail" in f for f in found)


class Elsewhere(Event):
    """Something happened at a source the service does not list."""

    name = "thing.happened"
    source = "com.other"
    detail = Object(id=Field(Str()))


class HearsElsewhere(Arrange[str]):
    does = "a thing happens elsewhere"
    heard = Elsewhere


def test_the_check_names_a_hearing_of_a_source_no_event_stream_lists():
    stream = EventStream("bus", source="com.example")
    service = board_book(dependencies=(DETAIL, stream))
    service.outside = (HearsElsewhere,)
    found = [str(f) for f in dependency_faults(service, __name__)]
    assert any("HearsElsewhere" in f and "com.other" in f for f in found)
    service.dependencies = (DETAIL, EventStream("other", source="com.other"))
    assert not any("HearsElsewhere" in str(f) for f in dependency_faults(service, __name__))


def test_the_check_passes_a_bound_and_listed_flag():
    assert dependency_faults(board_book(), __name__) == []


class ListsSomewhere:
    carries = ListItems
    host = ""


def test_the_check_names_a_gated_endpoint_whose_serving_part_it_cannot_tell():
    service = board_book()
    service.endpoints = cast(Any, (ListsSomewhere,))
    found = [str(f) for f in dependency_faults(service, __name__)]
    assert any("ListsSomewhere" in f and "part" in f for f in found)
    ListsSomewhere.host = "api"
    try:
        assert dependency_faults(service, __name__) == []
    finally:
        ListsSomewhere.host = ""


class ShowsDetail:
    host = "web"
    reads = (DETAIL,)


class OpensOnAScreenThatShowsTheFlag:
    carries = ListItems
    screen = ShowsDetail


def test_the_check_asks_no_part_of_an_action_whose_flags_the_screen_it_opens_on_shows():
    service = board_book()
    service.interactions = cast(Any, (OpensOnAScreenThatShowsTheFlag,))
    assert dependency_faults(service, __name__) == []


def test_a_user_with_a_scope_undo_that_fails_does_not_stop_the_others(capsys):
    ran: list[str] = []

    def broken() -> None:
        raise RuntimeError("down")

    Scope.hold(lambda: ran.append("first"), "first")
    Scope.hold(broken, "second")
    Scope.hold(lambda: ran.append("third"), "third")
    Scope.close()
    seen = capsys.readouterr()
    assert ran == ["third", "first"]
    assert "could not undo second: down" in seen.err


def test_sigint_runs_the_held_undos_then_interrupts(capsys):
    ran: list[str] = []
    Scope.hold(lambda: ran.append("undone"), "undo")
    with pytest.raises(KeyboardInterrupt):
        os.kill(os.getpid(), signal.SIGINT)
    assert ran == ["undone"]
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler


def test_sigterm_runs_the_held_undos_then_exits(capsys):
    ran: list[str] = []
    Scope.hold(lambda: ran.append("undone"), "undo")
    with pytest.raises(SystemExit) as stopped:
        os.kill(os.getpid(), signal.SIGTERM)
    assert stopped.value.code == 128 + signal.SIGTERM
    assert ran == ["undone"]


def test_a_second_ctrl_c_while_the_undos_run_stops_them():
    during: list[Any] = []
    Scope.hold(lambda: during.append(signal.getsignal(signal.SIGINT)), "undo")
    Scope.close()
    assert during and during[0] is not Scope.interrupted


def test_the_stand_in_client_speaks_the_admin_api():
    fake = FakeFlags(new="off", known={"detail"})
    server = AdminServer(fake).start()
    try:
        client = StandInFlags(server.address)
        user = "vi+ab12@example.com"
        assert client.new_user(DETAIL) == "off"
        assert client.value(DETAIL, user) is None
        mark = client.mark()
        undo = client.give(DETAIL, user, "on")
        assert client.value(DETAIL, user) == "on"
        assert any("vi%2Bab12%40example.com" in path for _, path in server.requests)
        fake.read(DETAIL, user, "api")
        assert [(r.user, r.part, r.value) for r in client.reads(mark)] == [(user, "api", "on")]
        assert undo() == "off"
        assert client.value(DETAIL, user) is None
        with pytest.raises(UnknownFlag):
            client.give(Flag("nothing", ("on", "off")), user, "on")
    finally:
        server.stop()


def test_the_environment_picks_the_variant_of_the_flag_service():
    assert flag_service(Environment("local", {})) is None
    assert isinstance(flag_service(Environment("local", {"flags": "http://127.0.0.1:1"}, flags=StandIn())), StandInFlags)
    prod = flag_service(Environment("prod", {}, flags=LaunchDarkly("p", "production")))
    assert isinstance(prod, LaunchDarklyFlags)
    assert not prod.observed


def test_the_package_keeps_the_dependencies_in_their_own_module():
    import ostler.book

    assert not hasattr(ostler.book, "FeatureFlag")


@pytest.mark.parametrize("kept", [False, True])
def test_the_check_names_a_setting_kept_outside_the_file_env_up_reads(monkeypatch, kept):
    monkeypatch.setitem(sys.modules, "services.board.service", ModuleType("services.board.service"))
    model = ModuleType("services.board.model.dependencies")
    if kept:
        setattr(model, "DETAIL", DETAIL)
    monkeypatch.setitem(sys.modules, "services.board.model.dependencies", model)

    found = [str(f) for f in dependency_faults(board_book(), "services.board") if "env up reads" in str(f)]

    assert found == [] if kept else "names api, web in its settings" in found[0]
