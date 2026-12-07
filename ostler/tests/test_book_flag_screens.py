"""A screen that reads a flag: the part that shows it is compared, the API it calls is listed, and a page that shows the
value from before the change is opened again until it shows the new one."""

from __future__ import annotations

from datetime import date
from typing import Any, cast

from ostler.book import Done, Environment, Interaction, Journey, Service
from ostler.book.dependencies import SetFlag, StandIn
from ostler.book.phases import Condition, Phase
from ostler.book.screen import Screen, Text
from ostler.book.tapping import Landings

from ostler.book import cli, gating

from book_fakes import no_stack
from book_flag_fakes import FakeFlags
from test_book_flags import DETAIL, VI, App, Board, ListItems, Puts, clean, run_board

__all__ = ["clean"]

HIDDEN = Text("#hidden", "the hidden item", does="the item only a reader with the flag on sees")


class Items(Screen):
    route = "/"
    name = "Items"
    host = "web"
    reads = (DETAIL,)
    hidden = HIDDEN
    phases = (
        Phase("detail on", shows=(HIDDEN,), because="the reader has the flag on",
              when=Condition("the flag is on for the reader", holds=lambda model, by: model.flag(DETAIL, by) == "on")),
        Phase("detail off", hides=(HIDDEN,), because="the reader has the flag off",
              when=Condition("the flag is off for the reader", holds=lambda model, by: model.flag(DETAIL, by) == "off")),
    )


class OpenItems(Interaction[str]):
    screen = Items
    does = "opens the list"
    carries = ListItems


class Page(App):
    """The list as a page: each opening reads the flag in the browser, and the page calls the API, which reads it too.
    `stale` openings after a flag change still show the value from before it."""

    def __init__(self, flags: FakeFlags, stale: int = 0, wrong: bool = False) -> None:
        super().__init__(flags)
        self.stale = stale
        self.wrong = wrong
        self.showing = "off"
        self.opened = 0

    def perform(self, step: Any) -> Any:
        if not isinstance(step, OpenItems):
            return super().perform(step)
        self.opened += 1
        reader = step.by.identity if step.by is not None else ""
        value = self.flags.read(DETAIL, reader, "web")
        self.flags.read(DETAIL, reader, "api")
        if self.stale and value != self.showing:
            self.stale -= 1
        else:
            self.showing = ("off" if value == "on" else "on") if self.wrong else value
        return Done(self.board.rows(), tuple(i.id for i in self.board.items if value == "on" or not i.hidden))

    def phase_faults(self, screen: type[Screen], phase: Phase, states: Any) -> list[str]:
        if phase.name == "detail on" and self.showing != "on":
            return ["the hidden item is not shown"]
        if phase.name == "detail off" and self.showing != "off":
            return ["the hidden item is shown"]
        return []


class Browsing(Journey):
    """Vi opens the list with the flag on, then with it off."""

    def steps(self, today: date) -> Any:
        yield Puts("a")
        yield Puts("b!")
        yield SetFlag(DETAIL, "on", for_=VI)
        yield OpenItems(by=VI)
        yield SetFlag(DETAIL, "off", for_=VI)
        yield OpenItems(by=VI)


def page_book(page: Page) -> Service[Board]:
    return Service[Board](name="board", new_model=Board, surface=lambda environment: cast(Any, page), journeys=(Browsing,),
                          stack=no_stack, dependencies=(DETAIL,), screens=(Items,), interactions=(OpenItems,),
                          environments={"local": Environment("local", {}, flags=StandIn())}, default_environment="local")


def test_a_gated_screen_is_proven_on_the_part_that_shows_it_and_the_api_read_is_listed_not_compared(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    code, out = run_board(monkeypatch, page_book(Page(flags)), flags, tmp_path, capsys)
    assert code == 0, out
    assert "Items gated by detail: on passed, off passed" in out
    assert "ListItems gated by detail" not in out
    report = (tmp_path / "board.md").read_text()
    assert "flag reads: web on; api on (not compared)" in report
    assert "flag reads: web off; api off (not compared)" in report


def test_a_page_that_shows_the_value_from_before_the_change_is_opened_again_until_it_shows_the_new_one(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    page = Page(flags, stale=1)
    code, out = run_board(monkeypatch, page_book(page), flags, tmp_path, capsys)
    assert code == 0, out
    assert "Items gated by detail: on passed, off passed" in out
    assert page.opened == 3
    assert Landings.longest == 2


def test_a_page_that_shows_the_other_value_fails_on_its_phase(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    code, out = run_board(monkeypatch, page_book(Page(flags, wrong=True)), flags, tmp_path, capsys)
    assert code == 1
    assert "Items detail on: the hidden item is not shown" in out
    assert "Items gated by detail: on failed, off never played" in out


class OnlyOn(Journey):
    """Vi opens the list with the flag on and never with it off."""

    def steps(self, today: date) -> Any:
        yield Puts("a")
        yield SetFlag(DETAIL, "on", for_=VI)
        yield OpenItems(by=VI)


def run_only(monkeypatch: Any, service: Service[Board], flags: FakeFlags, out: Any, capsys: Any, *extra: str) -> tuple[int, str]:
    monkeypatch.setattr(cli, "load", lambda name: service)
    monkeypatch.setattr(cli, "broken", lambda found, module: False)
    monkeypatch.setattr(cli, "register_path", lambda module: str(out / "register.txt"))
    monkeypatch.setattr(gating, "flag_service", lambda environment: flags)
    code = cli.main(["run", __name__, "--no-stack", "--out", str(out), "--only", "OpenItems", *extra])
    seen = capsys.readouterr()
    return code, seen.out + seen.err


def test_a_run_of_named_calls_fails_when_a_flag_value_they_read_was_never_played(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    book = page_book(Page(flags))
    book.journeys = (OnlyOn,)
    code, out = run_only(monkeypatch, book, flags, tmp_path, capsys)
    assert code == 1, out
    assert "gate Items detail=off" in out
    assert "flag values never played" in out


def test_a_run_of_named_calls_that_plays_every_flag_value_passes(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    code, out = run_only(monkeypatch, page_book(Page(flags)), flags, tmp_path, capsys)
    assert code == 0, out
    assert "flag values never played" not in out


def test_a_run_that_skips_the_journeys_already_played_does_not_demand_the_flag_values_they_play(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    book = page_book(Page(flags))
    book.journeys = (OnlyOn,)
    code, out = run_only(monkeypatch, book, flags, tmp_path, capsys, "--skip-journey", "OnlyOn")
    assert "flag values never played" not in out
