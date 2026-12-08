"""A flag the app's own flag service holds and the book's arrangements set: the model says which value each call met,
so a play judges each gate on both values without a stand-in, and names a value no journey played."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any, cast

from ostler.book import Action, Actor, AppFlags, Arrange, Become, Done, Environment, Journey, Service, Transaction, cli
from ostler.book.dependencies import Flag, FlagGiven
from ostler.book.depcheck import dependency_faults

from book_fakes import Quiet, no_stack
from test_book_flags import DAY, DETAIL, VI, Board, Lists, Puts, Step, Toggling, clean, run_board

__all__ = ["clean"]


class Switchable(Board):
    detail_on = False

    def flag(self, flag: Any, by: Actor | None) -> str:
        return "on" if self.detail_on else "off"


class SwitchedOn(Switchable):
    detail_on = True


class Switch(Action[str, Switchable]):
    @staticmethod
    def reduce(a: str, s: Switchable, by: Any) -> Transaction:
        return Transaction(Become(SwitchedOn if a == "on" else Switchable), says=())


class Switches(Step):
    carries = Switch


class SwitchingApp(Quiet):
    """An app whose list shows hidden items while the switch the book sets is on."""

    name = "board"

    def __init__(self) -> None:
        self.on = False
        self.board = Switchable(DAY)

    def reset(self) -> None:
        self.board = Switchable(DAY)

    def perform(self, step: Any) -> Any:
        if isinstance(step, Switches):
            self.on = step.of == "on"
            return Done(self.board.rows(), ())
        if not isinstance(step, Lists):
            return self.board.perform(step)
        return Done(self.board.rows(), tuple(i.id for i in self.board.items if self.on or not i.hidden))

    def express(self, request: Any, outcome: Any) -> Any:
        return outcome.view

    def rows(self) -> tuple[object, ...]:
        return self.board.rows()


class Both(Journey):
    """The book switches the flag on, lists, switches it off and lists again."""

    def steps(self, today: date) -> Any:
        yield Puts("a")
        yield Puts("b!")
        yield Switches("on")
        yield Lists(by=VI)
        yield Switches("off")
        yield Lists(by=VI)


class OnOnly(Journey):
    """The book switches the flag on and lists."""

    def steps(self, today: date) -> Any:
        yield Puts("a")
        yield Puts("b!")
        yield Switches("on")
        yield Lists(by=VI)


def book(*journeys: type[Journey]) -> Service[Any]:
    return Service[Any](name="board", new_model=Switchable, surface=lambda environment: cast(Any, SwitchingApp()),
                        journeys=journeys, stack=no_stack, dependencies=(DETAIL,),
                        environments={"local": Environment("local", {}, flags=AppFlags())}, default_environment="local")


def test_an_environment_that_leaves_flags_to_the_app_binds_a_flag_service() -> None:
    assert dependency_faults(book(Both), __name__) == []


def test_each_gate_value_the_model_held_is_judged_without_a_stand_in(monkeypatch, tmp_path, capsys) -> None:
    code, out = run_board(monkeypatch, book(Both), None, tmp_path, capsys)
    assert code == 0, out
    assert "ListItems gated by detail: on passed, off passed (not observed)" in out


def test_a_value_no_journey_played_is_named(monkeypatch, tmp_path, capsys) -> None:
    code, out = run_board(monkeypatch, book(OnOnly), None, tmp_path, capsys)
    assert "ListItems gated by detail: on passed, off never played (not observed)" in out


class SetsDetail(Arrange[FlagGiven]):
    does = "The app's own flag service gives one user a value of the detail flag."


class ArrangingApp(SwitchingApp):
    """An app whose own flag service the book sets through an arrangement, and which logs each one."""

    def __init__(self) -> None:
        super().__init__()
        self.board = Board(DAY)
        self.arranged: list[tuple[str, str]] = []

    def perform(self, step: Any) -> Any:
        if isinstance(step, SetsDetail) and (given := step.of) is not None:
            self.on = given.value == "on"
            self.arranged.append((given.user.partition("+")[0], given.value))
            return Done(self.board.rows(), ())
        return super().perform(step)


def test_a_set_flag_step_runs_the_books_arrangement_and_puts_the_value_back(monkeypatch, tmp_path, capsys) -> None:
    app = ArrangingApp()
    monkeypatch.setattr(cli, "load", lambda name: service)
    monkeypatch.setattr(cli, "broken", lambda found, module: False)
    monkeypatch.setattr(cli, "register_path", lambda module: str(tmp_path / "register.txt"))
    service = Service[Any](name="board", new_model=Board, surface=lambda environment: cast(Any, app), journeys=(Toggling,),
                           stack=no_stack, dependencies=(DETAIL,), default_environment="local",
                           environments={"local": Environment("local", {}, flags=AppFlags(sets=SetsDetail))})
    cli.main(["run", __name__, "--no-stack", "--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert "1 pass, 0 known defects, 0 fail" in out, out
    assert "flag detail: proven (not observed)" in out
    assert "ListItems gated by detail: on passed, off passed (not observed)" in out
    assert app.arranged == [("vi", "on"), ("vi", "off"), ("vi", "on"), ("vi", "off")]


def test_a_local_environment_that_leaves_flags_to_the_app_points_no_part_at_the_stand_in() -> None:
    service = Service[Any](name="board", new_model=Switchable, surface=lambda environment: cast(Any, SwitchingApp()),
                           journeys=(Both,), stack=no_stack, dependencies=(DETAIL,), default_environment="local",
                           environments={"local": Environment("local", {"api": "ostler:"}, flags=AppFlags())})
    assert [f.problem for f in dependency_faults(service, __name__)] == [
        "leaves flags to the app, and flag detail names api, web in its settings, which env up points at the stand-in: "
        "drop the settings"]
    bare = Flag("detail", values=("on", "off"))
    assert dependency_faults(replace(service, dependencies=(bare,)), __name__) == []
