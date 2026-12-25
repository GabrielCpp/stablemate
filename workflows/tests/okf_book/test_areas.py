"""A book is kept only when each behaviour its app has is settled in it, area by area."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from workhorse.pyflow import Await, Done

from okf_book.flows import OWNER, book_says, commit_all, findings, keeper, kept, lists, question_of, repository, walk, write_book
from okf_book.support import ScriptedRunner, git

Turn = Callable[[dict[str, object], int], None]
Walk = Callable[[Turn], tuple[Done | Await[...], ScriptedRunner, list[str]]]
HOLE = {"kind": "absent", "what": "a refund", "source": "app.py::pay", "behaviour": "pay"}


@pytest.fixture
def reds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Walk:
    """Walks a run whose readers do what a turn says, over a service with no book."""

    def _walked(readers: Turn) -> tuple[Done | Await[...], ScriptedRunner, list[str]]:
        repo = repository(tmp_path)
        asked = book_says(monkeypatch)
        turns: list[int] = []

        def _owner(args: dict[str, object]) -> dict[str, object]:
            turns.append(1)
            folder = write_book(repo)
            _ = (folder / "SOURCES").write_text("service.py  app.py::pay  1234abcd\n", encoding="utf-8")
            readers(args, len(turns))
            return {"status": "done", "said": "", "unplayable": ""}

        flow, runner = keeper(tmp_path, repo, monkeypatch, _owner)
        return walk(flow), runner, asked

    return _walked


def _nothing(_args: dict[str, object], _turn: int) -> None:
    pass


def _no_shared(args: dict[str, object], _turn: int) -> None:
    lists(args, "money")
    findings(args, area="money")


def _file_nobody_read(args: dict[str, object], _turn: int) -> None:
    lists(args, files=("other.py",))
    findings(args)


def _twice(args: dict[str, object], _turn: int) -> None:
    lists(args, ids=("pay", "pay"))


def _listed_alone(args: dict[str, object], _turn: int) -> None:
    lists(args)


def _passed_over(args: dict[str, object], _turn: int) -> None:
    lists(args, ids=("pay", "refund"))
    findings(args)


def _settled_nowhere(args: dict[str, object], _turn: int) -> None:
    lists(args)
    findings(args, settled={"pay": "core/gone.py"})


def _hole_in_no_file(args: dict[str, object], _turn: int) -> None:
    lists(args)
    findings(args, {**HOLE, "source": "gone.py::x"}, settled={})


def _no_reason(args: dict[str, object], _turn: int) -> None:
    lists(args)
    findings(args, settled={"pay": "left out: old"})


def _other_form(args: dict[str, object], _turn: int) -> None:
    lists(args)
    findings(args)
    _ = (Path(str(args["audits"])) / "shared/1.json").write_text('{"holes": []}', encoding="utf-8")


@pytest.mark.parametrize(("readers", "says"), [
    (_nothing, "No reader has listed"), (_no_shared, "what every entry shares"), (_file_nobody_read, "read these files of the app, which the book names in `SOURCES`: app.py"),
    (_twice, "one id to several behaviours: pay"), (_listed_alone, "No reader has compared the area `shared`"), (_passed_over, "says nothing of these behaviours: refund"),
    (_hole_in_no_file, "says nothing of these behaviours: pay"), (_settled_nowhere, "a file the book does not hold: pay in `core/gone.py`"), (_no_reason, "no reason why the book leaves these out: pay"), (_other_form, "is not in the form"),
])
def test_a_book_with_an_unsettled_behaviour_is_not_kept(reds: Walk, readers: Turn, says: str) -> None:
    end, runner, asked = reds(readers)

    assert isinstance(end, Await)
    assert says in str(runner.args_of(OWNER)[1]["red"])
    assert "run" not in asked


def test_a_hole_is_read_again_until_a_new_reader_finds_none(reds: Walk) -> None:
    def _readers(args: dict[str, object], turn: int) -> None:
        lists(args, ids=("pay", "log"))
        holes = [{**HOLE, "what": f"hole {turn}"}, {"kind": "wrong", "what": "elsewhere", "source": "gone.py::x"}] if turn < 5 else []
        findings(args, *holes, settled={"log": "left out: the owner reads no log"} | ({} if turn < 5 else {"pay": "service.py"}))

    end, runner, _asked = reds(_readers)
    book = kept(end).books[0]

    assert "hole 1" in str(runner.args_of(OWNER)[1]["red"])
    assert "elsewhere" not in str(runner.args_of(OWNER)[1]["red"])
    assert (book.turns, book.areas[0].model_dump()) == (5, {"area": "shared", "listed": 2, "exact_at_first": 1, "readers": 5, "left_out": ("log: the owner reads no log",)})


def test_holes_that_stay_open_are_asked_about_and_never_committed(reds: Walk, tmp_path: Path) -> None:
    def _readers(args: dict[str, object], turn: int) -> None:
        lists(args)
        findings(args, {**HOLE, "what": f"hole {turn}"}, settled={})

    end, runner, _asked = reds(_readers)

    assert "hole 8" in question_of(end)
    assert runner.total == 8
    assert git(tmp_path / "repo", "log", "--format=%s").splitlines() == ["chore: start"]


def test_each_area_owes_its_own_reader(reds: Walk) -> None:
    def _readers(args: dict[str, object], turn: int) -> None:
        for area in ("shared", "money"):
            lists(args, area)
        findings(args)
        if turn > 1:
            findings(args, area="money")

    end, runner, _asked = reds(_readers)

    red = str(runner.args_of(OWNER)[1]["red"])
    assert "`money`" in red and "`shared`" not in red
    assert [area.area for area in kept(end).books[0].areas] == ["money", "shared"]


def test_a_book_that_is_caught_up_owes_only_the_areas_that_changed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    folder = write_book(repo)
    _ = (folder / "SOURCES").write_text("service.py  other.py::x  1234abcd\n", encoding="utf-8")
    commit_all(repo)
    _ = book_says(monkeypatch, check=[(1, "app.py::pay changed")])

    def _owner(args: dict[str, object]) -> dict[str, object]:
        lists(args, "money")
        findings(args, area="money")
        return {"status": "done", "said": "", "unplayable": ""}

    flow, _runner = keeper(tmp_path, repo, monkeypatch, _owner)

    assert [area.area for area in kept(walk(flow)).books[0].areas] == ["money"]


@pytest.mark.parametrize(("unrun", "turns", "areas"), [("app.py: 3-9\n", 2, ["shared", "unrun"]), ("", 1, ["shared"])])
def test_code_no_step_ran_is_an_area_of_its_own(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unrun: str, turns: int, areas: list[str]) -> None:
    repo = repository(tmp_path)
    _ = book_says(monkeypatch, unrun)

    def _owner(args: dict[str, object]) -> dict[str, object]:
        _ = write_book(repo)
        named = ["shared"] if "no step ran" not in str(args["red"]) else ["shared", "unrun"]
        for area in named:
            lists(args, area)
            findings(args, area=area)
        return {"status": "done", "said": "", "unplayable": ""}

    flow, _runner = keeper(tmp_path, repo, monkeypatch, _owner)
    book = kept(walk(flow)).books[0]

    assert (book.turns, [area.area for area in book.areas]) == (turns, areas)
