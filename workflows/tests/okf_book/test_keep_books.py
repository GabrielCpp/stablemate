"""One owner writes, moves or catches up each book, and only a book that is checked, read, played and committed is kept."""
from __future__ import annotations

from pathlib import Path

import pytest
from workhorse.pyflow import AgentTurnFailed, Await, WorkflowFailed
from workhorse.pyflow.graph import state_graph
from workhorse.worklist import WorkItem
from workhorse_workflows.okf_book.flow import KeepBooks
from workhorse_workflows.okf_book.nodes import commits

from okf_book.flows import OLDER, OWNER, book_says, commit_all, findings, keeper, kept, question_of, repository, walk, write_book, writes
from okf_book.support import dry_run_said, git


def test_a_service_with_no_book_gets_one_written_and_committed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    asked = book_says(monkeypatch)
    flow, runner = keeper(tmp_path, repo, monkeypatch, writes(repo))

    books = kept(walk(flow)).books

    assert [(book.service, book.turns) for book in books] == [("ledger", 1)]
    assert "no book" in str(runner.args_of(OWNER)[0]["red"])
    assert asked[-1] == "run"
    assert git(repo, "log", "-1", "--format=%s").strip() == "docs(ledger): write the ledger book"
    assert git(repo, "status", "--porcelain") == ""


def test_a_finished_book_takes_no_turn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    _ = write_book(repo)
    commit_all(repo)
    asked = book_says(monkeypatch)
    flow, runner = keeper(tmp_path, repo, monkeypatch, writes(repo))

    assert kept(walk(flow)).books[0].turns == 0
    assert (runner.total, asked) == (0, ["check"])


def test_a_book_behind_its_app_is_caught_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    folder = write_book(repo)
    commit_all(repo)
    _ = book_says(monkeypatch, check=[(1, "app.py::pay changed")])
    flow, runner = keeper(tmp_path, repo, monkeypatch, writes(repo))
    _ = (folder / "SOURCES").write_text("service.py  app.py::pay  1234abcd\n", encoding="utf-8")

    _ = kept(walk(flow))

    said = runner.args_of(OWNER)[0]
    assert "app.py::pay changed" in str(said["red"])
    assert said["scope"] != "the whole book"
    assert git(repo, "log", "-1", "--format=%s").strip() == "docs(ledger): catch the ledger book up with the app"


def test_an_older_book_is_set_aside_as_notes_and_its_decisions_and_stack_stay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    folder = write_book(repo, OLDER)
    for name in ("model", "decisions", "ops"):
        (folder / name).mkdir()
    _ = (folder / "model/entry.py").write_text("ENTRY = 1\n", encoding="utf-8")
    _ = (folder / "decisions/why.md").write_text("Because.\n", encoding="utf-8")
    _ = (folder / "ops/stack.yml").write_text("services: {}\n", encoding="utf-8")
    commit_all(repo)
    _ = book_says(monkeypatch)
    seen: list[list[str]] = []

    def _owner(args: dict[str, object]) -> dict[str, object]:
        seen.append(sorted(path.name for path in folder.iterdir()))
        return writes(repo)(args)

    flow, runner = keeper(tmp_path, repo, monkeypatch, _owner)
    _ = kept(walk(flow))

    said = runner.args_of(OWNER)[0]
    notes = Path(str(said["old_book"]))
    assert seen == [["decisions", "ops"]]
    assert (notes / "service.py").read_text(encoding="utf-8") == OLDER
    assert (notes / "model/entry.py").is_file()
    assert said["scope"] == "the whole book"
    assert git(repo, "status", "--porcelain") == ""
    assert "services/ledger/model/entry.py" not in git(repo, "ls-files")


def test_a_book_opened_twice_keeps_its_first_notes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    _ = write_book(repo, OLDER)
    _ = book_says(monkeypatch, check=[(1, "half written")])
    flow, runner = keeper(tmp_path, repo, monkeypatch, writes(repo, status="blocked"))
    _ = walk(flow)
    _ = walk(flow, flow.open([WorkItem(id="ledger")]))

    first, later = runner.args_of(OWNER)
    assert later["old_book"] == first["old_book"]
    assert (Path(str(later["old_book"])) / "service.py").read_text(encoding="utf-8") == OLDER
    assert later["scope"] == "the whole book"
    assert later["red"] == "half written"


def test_a_nested_service_has_its_own_folder_and_the_stack_of_its_repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    _ = book_says(monkeypatch)
    flow, runner = keeper(tmp_path, repo, monkeypatch, writes(repo, status="blocked"))

    _ = walk(flow, flow.open([WorkItem(id="shop.web")]))

    said = runner.args_of(OWNER)[0]
    assert (said["folder"], said["stack"]) == ("services/shop/web", "services/stack")


def test_each_red_goes_back_to_the_same_session_in_order(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    _ = book_says(monkeypatch, check=[(1, "a word is unknown")], run=[(3, "the stack did not start"), (1, "the list is empty")])
    refusals = ["", "", "a private name"]

    def _declared(_root: Path, _message: str, _paths: tuple[str, ...]) -> str:
        return refusals.pop(0) if refusals else ""

    monkeypatch.setattr(commits, "declared_checks_failure", _declared)
    flow, runner = keeper(tmp_path, repo, monkeypatch, writes(repo))

    assert kept(walk(flow)).books[0].turns == 5
    reds = [str(args["red"]) for args in runner.args_of(OWNER)]
    assert [said for said, red in zip(["no book", "a word is unknown", "did not start", "list is empty", "a private name"], reds, strict=True) if said not in red] == []
    assert {chain for _, chain in runner.chains} == {"book:ledger"}
    assert runner.resumed == [False, True, True, True, True]


def test_a_book_no_reader_compared_is_not_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    asked = book_says(monkeypatch)
    flow, runner = keeper(tmp_path, repo, monkeypatch, writes(repo, read=False))

    end = walk(flow)

    assert isinstance(end, Await)
    assert "No reader" in str(runner.args_of(OWNER)[1]["red"])
    assert "run" not in asked


def test_the_same_red_twice_asks_the_operator_and_the_answer_reaches_the_owner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    _ = book_says(monkeypatch, run=[(1, "the payment differs")] * 2)
    flow, runner = keeper(tmp_path, repo, monkeypatch, writes(repo))

    asked = walk(flow)

    question = question_of(asked)
    assert "the payment differs" in question
    _ = (flow.run_dir / "ledger-question.md").write_text(f"{question}\n\nThe app is right.\n", encoding="utf-8")
    _ = kept(walk(flow, flow.heard("ledger", question)))
    assert str(runner.args_of(OWNER)[-1]["red"]).endswith("The app is right.")


def test_a_blocked_owner_asks_the_operator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    _ = book_says(monkeypatch)
    flow, _runner = keeper(tmp_path, repo, monkeypatch, writes(repo, status="blocked"))

    asked = walk(flow)

    assert "what I did" in question_of(asked)


def test_a_turn_with_no_reply_is_judged_and_the_next_one_starts_a_fresh_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    _ = book_says(monkeypatch, check=[(1, "half written")])
    turns: list[int] = []

    def _owner(args: dict[str, object]) -> dict[str, object]:
        turns.append(1)
        reply = writes(repo)(args)
        if len(turns) == 1:
            raise AgentTurnFailed("the turn was cut")
        return reply

    flow, runner = keeper(tmp_path, repo, monkeypatch, _owner)

    assert kept(walk(flow)).books[0].turns == 2
    assert runner.resumed == [False, False]


def test_an_app_that_cannot_run_here_is_kept_unplayed_and_says_why(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    asked = book_says(monkeypatch)
    flow, _runner = keeper(tmp_path, repo, monkeypatch, writes(repo, unplayable="it needs a phone"))

    assert kept(walk(flow)).books[0].unplayed == "it needs a phone"
    assert "run" not in asked


def test_holes_are_read_again_until_the_last_reader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path)
    _ = book_says(monkeypatch)
    turns: list[int] = []

    def _owner(args: dict[str, object]) -> dict[str, object]:
        turns.append(1)
        _ = write_book(repo)
        findings(args, {"kind": "absent", "what": f"hole {len(turns)}", "source": "app.py::pay"}, {"kind": "wrong", "what": "elsewhere", "source": "gone.py::x"})
        return {"status": "done", "said": "", "unplayable": ""}

    flow, runner = keeper(tmp_path, repo, monkeypatch, _owner)
    book = kept(walk(flow)).books[0]

    assert "hole 1" in str(runner.args_of(OWNER)[1]["red"])
    assert "elsewhere" not in str(runner.args_of(OWNER)[1]["red"])
    assert (book.turns, book.holes) == (3, ("absent: hole 3 (app.py::pay)",))


def test_every_listed_service_is_kept_by_its_own_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path, "ledger, web")
    _ = book_says(monkeypatch)
    flow, runner = keeper(tmp_path, repo, monkeypatch, writes(repo))

    assert [book.service for book in kept(walk(flow)).books] == ["ledger", "web"]
    assert [chain for _, chain in runner.chains] == ["book:ledger", "book:web"]


def test_a_repository_that_lists_no_service_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = repository(tmp_path, "")
    flow, _runner = keeper(tmp_path, repo, monkeypatch, writes(repo))

    with pytest.raises(WorkflowFailed, match="no service"):
        _ = flow.start()


def test_every_transition_says_why() -> None:
    silent = [(state.name, edge) for state in state_graph(KeepBooks).states for edge in state.edges if not edge.reason]

    assert silent == []


def test_a_dry_run_walks_to_the_end(tmp_path: Path) -> None:
    said = dry_run_said(tmp_path)

    assert said.returncode == 0, said.stderr[-2000:]
