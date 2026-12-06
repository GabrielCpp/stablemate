"""`run --parity`: a cell of a todo board is played with a flag off and on, and what the flag changed is judged against what
the book says it changes."""

from __future__ import annotations

import json
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, cast

import pytest

from ostler.book import Axes, Scene, gating
from ostler.book.gating import Gating
from ostler.book.parity import Parity, declared_section, parity_lines, play, wanted_flags
from ostler.book.phases import Condition, Phase
from ostler.book.screen import Component
from ostler.book.wanted import request

from book_flag_fakes import FakeFlags
from test_book_flag_screens import HIDDEN, Items, OpenItems, Page
from test_book_flags import DAY, DETAIL, VI, Board, Lists, App, Puts, clean

__all__ = ["clean"]

WARN = Component("#warn", "alert", does="warns that a shared item will be removed")
EVERYTHING = lambda axes, scene, name: True  # noqa: E731


class Browser:
    def __init__(self) -> None:
        self.showing: set[str | None] = set()
        self.seen: list[Any] = []

    def visible(self, component: Component, within: Any = None) -> bool:
        return component.id in self.showing

    def taken(self) -> list[Any]:
        seen, self.seen = self.seen, []
        return seen


@dataclass
class Sent:
    method: str
    url: str
    post_data: str


class Looking(Page):
    """A page whose components and request the flag decides: `hides_warning` and `sends` are what the app does with the flag on."""

    def __init__(self, flags: FakeFlags, hides_warning: bool = False, sends: tuple[str, str] | None = None) -> None:
        super().__init__(flags)
        self.browser = Browser()
        self.lang = ""
        self.hides_warning = hides_warning
        self.sends = sends

    def perform(self, step: Any) -> Any:
        done = super().perform(step)
        if isinstance(step, OpenItems):
            on = self.showing == "on"
            self.browser.showing = ({HIDDEN.id} if on else set()) | (set() if on and self.hides_warning else {WARN.id})
            if self.sends is not None:
                self.browser.seen.append(Sent("POST", "http://app/api/items", self.sends[1 if on else 0]))
        return done

    def strays(self) -> list[str]:
        self.browser.taken()
        return []


def wanted(*names: str) -> dict[str, frozenset[str]]:
    return {"board:two items": frozenset({"detail"})} if not names else {name: frozenset({"detail"}) for name in names}


def book(screens: tuple[Any, ...], interaction: Any, flags: FakeFlags, surface: Any) -> tuple[Any, Any]:
    scene = Scene("two items", "two items are listed", lambda today: (Puts("a", by=VI), Puts("b!", by=VI)))
    axes = Axes[Board]("board", DAY, (scene,), {"open": lambda model: interaction(by=VI)}, lambda model: str(model.rows()))
    service = SimpleNamespace(matrices=(axes,), dependencies=(DETAIL,), screens=screens)

    def fresh() -> Board:
        surface.reset()
        return Board(DAY)

    return service, fresh


@pytest.fixture
def flags(monkeypatch: pytest.MonkeyPatch) -> FakeFlags:
    given = FakeFlags()
    monkeypatch.setattr(gating, "flag_service", lambda environment: given)
    monkeypatch.setattr(gating.Gating, "patience", 0.3)
    monkeypatch.setattr(gating.Gating, "pause", 0.01)
    Gating.begin(cast("Any", SimpleNamespace(dependencies=(DETAIL,), endpoints=(), interactions=(), screens=())), SimpleNamespace(name="local"))
    return given


def played(flags: FakeFlags, surface: Any, screens: tuple[Any, ...] = (Items,), interaction: Any = OpenItems) -> Parity:
    if screens:
        interaction = type("Open", (OpenItems,), {"screen": screens[0]})
    service, fresh = book(screens, interaction, flags, surface)
    return play(service, surface, fresh, wanted(), EVERYTHING)


class Quiet(Items):
    phases = ()


class Warning(Items):
    phases = (*Items.phases, Phase("never", shows=(WARN,), because="nothing holds this yet",
                                   when=Condition("never", holds=lambda model, by: False)))


class Posting(Quiet):
    sends = (request("POST", "/api/items"),)
    phases = (Phase("detail on", shows=(), because="the flag is on", when=Condition("on", holds=lambda model, by: model.flag(DETAIL, by) == "on")),)


def test_a_difference_a_phase_declares_is_listed_and_is_not_red(flags):
    result = played(flags, Looking(flags))
    assert result.red == []
    assert "shown #hidden" in [d.what for d in result.declared]
    assert result.declared[0].declared == "phase detail off, detail on"
    assert result.played == 1


def test_a_component_no_holding_phase_speaks_of_that_the_flag_hides_is_red_and_loses_a_warning(flags):
    result = played(flags, Looking(flags, hides_warning=True), screens=(Warning,))
    lost = [d for d in result.differences if d.what == "shown #warn"]
    assert [d.declared for d in lost] == [""]
    assert lost[0].marks and lost[0].marks[0].startswith("LOST WARNING")
    assert any("no phase or rule that reads detail declares it" in line for line in result.red)


def test_a_request_body_that_drops_data_with_the_flag_on_is_red_when_no_phase_differs(flags):
    off, on = json.dumps({"roles": ["mobile"], "name": "a"}), json.dumps({"name": "a"})
    result = played(flags, Looking(flags, sends=(off, on)), screens=(Quiet,))
    dropped = [d for d in result.differences if d.what == "body POST /api/items"]
    assert dropped and dropped[0].declared == ""
    assert dropped[0].marks[0].startswith("DROPPED DATA: .roles[0]=mobile")
    assert result.red


def test_a_dropped_request_body_the_book_declares_is_listed_with_its_mark(flags):
    off, on = json.dumps({"roles": ["mobile"]}), json.dumps({})
    result = played(flags, Looking(flags, sends=(off, on)), screens=(Posting,))
    assert result.red == []
    lines = declared_section(result)
    assert lines[0] == "## Flag differences the book declares"
    assert any("DROPPED DATA: .roles[0]=mobile" in line for line in lines)


def test_an_endpoint_answer_the_model_predicts_to_differ_is_declared(flags):
    surface = App(flags)
    result = played(flags, surface, screens=(), interaction=Lists)
    assert result.red == []
    assert [d.what for d in result.declared] == ["view"]


def test_an_app_that_ignores_the_flag_the_model_reads_fails_the_play_and_is_red(flags):
    result = played(flags, App(flags, reads=False), screens=(), interaction=Lists)
    assert result.failed and "with detail off" in result.failed[0]
    assert parity_lines(result)[0].startswith("FAIL  parity ")


def test_the_flag_is_put_back_after_each_play(flags):
    played(flags, Looking(flags))
    assert all(value == "off" for value in flags.values.values()) or flags.values == {}
    assert Gating.holds == []


def test_a_cell_the_flag_does_not_name_is_not_played(flags):
    surface = Looking(flags)
    service, fresh = book((Items,), OpenItems, flags, surface)
    result = play(service, surface, fresh, {}, EVERYTHING)
    assert result.played == 0 and surface.opened == 0


def test_a_flag_the_book_does_not_declare_is_skipped_with_its_name(flags):
    surface = Looking(flags)
    service, fresh = book((Items,), OpenItems, flags, surface)
    result = play(service, surface, fresh, {"board:two items": frozenset({"other"})}, EVERYTHING)
    assert result.skipped == ["board:two items x open: the book declares no flag other"]


def test_the_flags_of_each_scene_are_read_from_the_cells_a_listing_names(tmp_path):
    path = tmp_path / "cells.md"
    path.write_text("## Cells to play\n- board:two items <- answer:GET /api/items=ok, flag:detail=on (Items ui/List.svelte:3)\n"
                    "- board:empty <- field:item.done=set (Items ui/List.svelte:4)\n\n## Combinations no scene reaches\n")
    assert wanted_flags(str(path)) == {"board:two items": frozenset({"detail"})}


def test_nothing_is_declared_when_no_difference_is_declared():
    assert declared_section(Parity()) == []
    assert parity_lines(None) == []
