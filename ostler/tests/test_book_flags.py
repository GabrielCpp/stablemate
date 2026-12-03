"""A play of a book that gates behaviour on a flag: the cast made new for a play, the comparison of the app's answers and flag reads,
the report of gate coverage, and the undo of what a play set."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest

from ostler.book import Action, Actor, Collection, Create, Done, Environment, Journey, Refusal, Rule, Select, Service, State, Unique, cli
from ostler.book import gating
from ostler.book.dependencies import Flag, SetFlag, StandIn
from ostler.book.flags import FlagRead
from ostler.book.runner import attempt
from ostler.book.scope import Scope
from ostler.book.tapping import Landings

from book_fakes import Quiet, no_stack
from book_flag_fakes import FakeFlags

DAY = date(2026, 11, 19)
DETAIL = Flag("detail", values=("on", "off"), settings={"api": "LD_BASE_URI", "web": "VITE_LD_BASE_URI"})
VI = Actor("vi")


@dataclass
class Item:
    id: str
    hidden: bool = False


class Board(State):
    items = Collection(Item, Unique("id"))

    def rows(self) -> tuple[object, ...]:
        return tuple(i.id for i in self.items)

    def row(self, entity: object) -> object:
        return entity.id if isinstance(entity, Item) else entity


class Put(Action[str, Board]):
    @staticmethod
    def reduce(a: str, s: Board, by: Any) -> Create:
        return Create(Board.items, Item(a.rstrip("!"), a.endswith("!")))


class ListItems(Action[str, Board]):
    reads = (DETAIL,)

    @staticmethod
    def reduce(a: str, s: Board, by: Any) -> Select[Item]:
        on = s.flag(DETAIL, by) == "on"
        return Select(Board.items, where=lambda e: on or not e.hidden)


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


class App(Quiet):
    """An app whose list shows hidden items only to a user the flag service says is on, and which logs each read of the flag."""

    name = "board"

    def __init__(self, flags: FakeFlags, reads: bool = True, part: str = "api", faulty: tuple[int, ...] = (),
                 then: str = "") -> None:
        self.flags = flags
        self.reads = reads
        self.part = part
        self.board = Board(DAY)
        self.calls = 0
        self.stop_at = 0
        self.faulty = set(faulty)
        self.then = then

    def reset(self) -> None:
        self.board = Board(DAY)

    def perform(self, step: Any) -> Any:
        if not isinstance(step, Lists):
            return self.board.perform(step)
        self.calls += 1
        if step.by is None:
            return Refusal("unauthorized", 401)
        if self.stop_at and self.calls == self.stop_at:
            raise KeyboardInterrupt
        value = self.flags.read(DETAIL, step.by.identity, self.part) if self.reads else self.flags.new
        if self.then:
            self.flags.seq += 1
            self.flags.log.append((self.flags.seq, FlagRead(DETAIL.key, step.by.identity, self.part, self.then)))
        shown = tuple(i.id for i in self.board.items if value == "on" or not i.hidden)
        return Done(self.board.rows(), shown)

    def list_faults(self) -> list[str]:
        if self.calls in self.faulty:
            self.faulty.discard(self.calls)
            return ["the list showed a stranger"]
        return []

    def express(self, request: Any, outcome: Any) -> Any:
        return outcome.view

    def rows(self) -> tuple[object, ...]:
        return self.board.rows()


class Toggling(Journey):
    """Vi turns the flag on, lists, turns it off and lists again."""

    def steps(self, today: date) -> Any:
        yield Puts("a")
        yield Puts("b!")
        yield SetFlag(DETAIL, "on", for_=VI)
        yield Lists(by=VI)
        yield SetFlag(DETAIL, "off", for_=VI)
        yield Lists(by=VI)


class OnlyOn(Journey):
    """Vi turns the flag on and lists."""

    def steps(self, today: date) -> Any:
        yield Puts("a")
        yield Puts("b!")
        yield SetFlag(DETAIL, "on", for_=VI)
        yield Lists(by=VI)


def board_book(*journeys: type[Journey], dependencies: tuple[Any, ...] = (DETAIL,), flags: Any = StandIn(),
               app: App | None = None) -> Service[Board]:
    return Service[Board](name="board", new_model=Board, surface=lambda environment: cast(Any, app), journeys=journeys or (Toggling,), stack=no_stack,
                   dependencies=dependencies, environments={"local": Environment("local", {}, flags=flags)}, default_environment="local")


def run_board(monkeypatch: pytest.MonkeyPatch, service: Service[Any], flags: FakeFlags | None, out: Path, capsys: Any) -> tuple[int, str]:
    monkeypatch.setattr(cli, "load", lambda name: service)
    monkeypatch.setattr(cli, "broken", lambda found, module: False)
    monkeypatch.setattr(cli, "register_path", lambda module: str(out / "register.txt"))
    monkeypatch.setattr(gating, "flag_service", lambda environment: flags)
    code = cli.main(["run", __name__, "--no-stack", "--out", str(out)])
    seen = capsys.readouterr()
    return code, seen.out + seen.err


@pytest.fixture(autouse=True)
def clean(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(Landings, "longest", 0)
    monkeypatch.setattr(Landings, "missed", False)
    monkeypatch.setattr(gating.Gating, "patience", 0.3)
    monkeypatch.setattr(gating.Gating, "pause", 0.01)
    yield
    Scope.close()
    gating.Gating.end()


def test_a_gated_action_is_proven_for_on_and_off_and_the_cast_is_printed(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    code, out = run_board(monkeypatch, board_book(app=App(flags)), flags, tmp_path, capsys)
    assert code == 0, out
    assert "ListItems gated by detail: on passed, off passed" in out
    assert "cast vi: vi+" in out
    assert "flag detail: proven" in out


def test_a_gate_value_no_call_reached_is_listed_as_never_played(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    code, out = run_board(monkeypatch, board_book(OnlyOn, app=App(flags)), flags, tmp_path, capsys)
    assert "ListItems gated by detail: on passed, off never played" in out
    assert "Stated and never played" in out and "gate ListItems detail=off" in out


def test_a_call_the_model_refuses_before_the_action_reaches_no_gate_value(monkeypatch):
    class ListSignedIn(ListItems):
        rules = (Rule[str, Board]("unauthorized", lambda a, s, by: by is None, 401),)

    class ListsSignedIn(Lists):
        carries = ListSignedIn

    flags = FakeFlags()
    monkeypatch.setattr(gating, "flag_service", lambda environment: flags)
    gating.Gating.begin(board_book(app=App(flags)), board_book().environment())
    result = attempt(ListsSignedIn(by=None), Board(DAY), App(flags))
    assert result.ok, result.note
    assert result.gated == ()
    assert gating.Gating.passed == set() and gating.Gating.failed == set()


def test_the_report_file_has_a_dependencies_section_with_the_cast(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    run_board(monkeypatch, board_book(app=App(flags)), flags, tmp_path, capsys)
    text = (tmp_path / "board.md").read_text()
    assert "## Dependencies" in text
    assert "ListItems gated by detail: on passed, off passed" in text
    assert "vi: vi+" in text


def test_a_set_flag_for_a_member_the_journey_did_not_make_fresh_fails(monkeypatch):
    flags = FakeFlags()
    monkeypatch.setattr(gating, "flag_service", lambda environment: flags)
    gating.Gating.begin(board_book(app=App(flags)), board_book().environment())
    result = attempt(SetFlag(DETAIL, "on", for_=VI), Board(DAY), App(flags))
    assert not result.ok
    assert "vi is not a fresh member of this journey" in result.note
    assert flags.values == {}


def test_a_flag_the_service_does_not_hold_fails_the_step_and_names_it(monkeypatch, tmp_path, capsys):
    flags = FakeFlags(known={"other"})
    code, out = run_board(monkeypatch, board_book(app=App(flags)), flags, tmp_path, capsys)
    assert code == 1
    assert "flag detail does not exist in local" in out


def test_what_a_play_set_is_put_back_when_it_ends(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    code, out = run_board(monkeypatch, board_book(app=App(flags)), flags, tmp_path, capsys)
    assert code == 0, out
    assert flags.values == {}
    assert "put back detail for vi+" in out


def test_what_a_play_set_is_put_back_when_ctrl_c_stops_it_mid_journey(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    app = App(flags)
    app.stop_at = 2
    with pytest.raises(KeyboardInterrupt):
        run_board(monkeypatch, board_book(app=app), flags, tmp_path, capsys)
    assert flags.values == {}
    assert "put back detail for vi+" in capsys.readouterr().out


def test_a_value_the_app_has_not_picked_up_yet_is_asked_for_again_after_a_set_flag(monkeypatch, tmp_path, capsys):
    flags = FakeFlags(lag=3)
    code, out = run_board(monkeypatch, board_book(app=App(flags)), flags, tmp_path, capsys)
    assert code == 0, out
    assert "ListItems gated by detail: on passed, off passed" in out


def test_an_app_that_never_reads_the_flag_fails_the_call_and_says_no_read_came(monkeypatch, tmp_path, capsys):
    flags = FakeFlags(new="on")
    code, out = run_board(monkeypatch, board_book(OnlyOn, app=App(flags, reads=False)), flags, tmp_path, capsys)
    assert code == 1
    assert "no read of detail by vi+" in out and "api" in out
    assert not Landings.missed


def test_a_read_by_another_part_is_listed_and_does_not_count(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    code, out = run_board(monkeypatch, board_book(OnlyOn, app=App(flags, part="web")), flags, tmp_path, capsys)
    assert code == 1
    assert "no read of detail by vi+" in out
    assert "web on (not compared)" in (tmp_path / "board.md").read_text()


def test_a_gated_call_that_a_later_check_of_its_step_fails_is_not_counted_as_passed(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    code, out = run_board(monkeypatch, board_book(OnlyOn, app=App(flags, faulty=(1,))), flags, tmp_path, capsys)
    assert code == 1
    assert "ListItems gated by detail: on failed, off never played" in out


class OnlyOnElsewhere(Journey):
    """Vi turns the flag on and lists other items."""

    def steps(self, today: date) -> Any:
        yield Puts("c")
        yield SetFlag(DETAIL, "on", for_=VI)
        yield Lists(by=VI)


def test_a_flag_one_call_failed_on_is_not_proven_though_another_passed_every_value(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    code, out = run_board(monkeypatch, board_book(Toggling, OnlyOnElsewhere, app=App(flags, faulty=(3,))), flags, tmp_path, capsys)
    assert code == 1, out
    assert "flag detail: proven" not in out, out
    assert "flag detail: failed in 1 of 2 gate values" in out


class TogglingAgain(Journey):
    """Vi turns the flag on and off a second time, in a journey of its own."""

    def steps(self, today: date) -> Any:
        yield Puts("c")
        yield SetFlag(DETAIL, "on", for_=VI)
        yield Lists(by=VI)
        yield SetFlag(DETAIL, "off", for_=VI)
        yield Lists(by=VI)


def test_each_journey_that_sets_a_flag_plays_new_accounts_and_puts_back_its_values_when_it_ends(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    code, out = run_board(monkeypatch, board_book(Toggling, TogglingAgain, app=App(flags)), flags, tmp_path, capsys)
    assert code == 0, out
    cast_lines = [line for line in out.splitlines() if line.startswith("cast vi: ")]
    assert len(cast_lines) == 2 and cast_lines[0] != cast_lines[1]
    first = cast_lines[0].removeprefix("cast vi: ")
    assert out.index(f"put back detail for {first}") < out.index(cast_lines[1])


class Late(FakeFlags):
    """A flag service whose reads reach its log only some time after the app made them, as an SDK that flushes on a timer."""

    def __init__(self, delay: float) -> None:
        super().__init__()
        self.delay = delay
        self.when: dict[int, float] = {}

    def read(self, flag, user, part):
        got = super().read(flag, user, part)
        self.when[self.seq] = time.monotonic()
        return got

    def reads(self, since):
        now = time.monotonic()
        return [read for seq, read in self.log if seq > since and now - self.when[seq] >= self.delay]


def test_a_flag_read_the_service_logs_late_is_waited_for_in_time_not_in_reads(monkeypatch, tmp_path, capsys):
    flags = Late(delay=0.1)
    code, out = run_board(monkeypatch, board_book(app=App(flags)), flags, tmp_path, capsys)
    assert code == 0, out
    assert "flag detail: proven" in out


def test_a_call_is_judged_on_the_latest_read_of_its_part_not_on_any_read_in_the_window(monkeypatch, tmp_path, capsys):
    flags = FakeFlags()
    code, out = run_board(monkeypatch, board_book(OnlyOn, app=App(flags, then="off")), flags, tmp_path, capsys)
    assert code == 1
    assert "api read detail as off for vi+" in out


class Unseen(FakeFlags):
    observed = False


def test_a_flag_service_that_hides_its_reads_marks_every_flag_line_not_observed(monkeypatch, tmp_path, capsys):
    flags = Unseen()
    code, out = run_board(monkeypatch, board_book(app=App(flags)), flags, tmp_path, capsys)
    assert code == 0, out
    assert "ListItems gated by detail: on passed, off passed (not observed)" in out
    assert "flag detail: proven (not observed)" in out
    assert "(not observed)" in next(line for line in (tmp_path / "board.md").read_text().splitlines()
                                    if line.startswith("- ") and "detail" in line and "gated" not in line and "flag detail:" not in line)


class Interrupting(FakeFlags):
    """A flag service the play is stopped on after it took the value and before it answered."""

    def give(self, flag, user, value):
        super().give(flag, user, value)
        raise KeyboardInterrupt


def test_a_value_set_as_the_play_is_stopped_mid_set_is_put_back(monkeypatch, tmp_path, capsys):
    flags = Interrupting()
    with pytest.raises(KeyboardInterrupt):
        run_board(monkeypatch, board_book(app=App(flags)), flags, tmp_path, capsys)
    Scope.close()
    assert flags.values == {}
