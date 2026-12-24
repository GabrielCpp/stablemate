"""A book commit the repo refuses gets a fix turn for each new refusal, and the operator once a refusal repeats or the turns run out."""
from __future__ import annotations

from pathlib import Path

import pytest
from okf_book.main.flows import fixing_flow
from okf_book.support import FIX_COMMIT_NODE, refused_with
from workhorse.pyflow import Await

from workhorse_workflows.okf_book.main.python_book_flow import WritePythonBook
from workhorse_workflows.okf_book.shared import book_flow
from workhorse_workflows.okf_book.shared.book_commits import BookCommit


def _commit(flow: WritePythonBook) -> object:
    return flow._commit_or_await(BookCommit("docs(ledger): write the book", ("services/ledger",), "pybook:ledger"), lambda: None, flow.commit, lap=1)  # pyright: ignore[reportPrivateUsage]


def test_a_different_refusal_after_a_fix_turn_gets_its_own_turn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    left = refused_with(monkeypatch, ["ruff said F401", "ty said bad type", ""])
    flow, runner = fixing_flow(tmp_path)

    waiting = _commit(flow)

    assert (waiting, left, runner.turns[FIX_COMMIT_NODE]) == (None, [], 2)
    assert [str(sent["refusal"]) for sent in runner.args_of(FIX_COMMIT_NODE)] == ["ruff said F401", "ty said bad type"]
    assert {chain for node, chain in runner.chains if node == FIX_COMMIT_NODE} == {"pybook:ledger"}


def test_the_same_refusal_twice_gets_one_turn_then_the_operator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = refused_with(monkeypatch, ["ruff said F401", "ruff said F401"])
    flow, runner = fixing_flow(tmp_path)

    waiting = _commit(flow)

    assert isinstance(waiting, Await) and waiting.path == flow.run_dir / book_flow.COMMIT_GATE
    assert runner.turns[FIX_COMMIT_NODE] == 1


def test_four_different_refusals_then_a_fifth_go_to_the_operator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = refused_with(monkeypatch, [f"check {n} said no" for n in range(1, 6)])
    flow, runner = fixing_flow(tmp_path)

    waiting = _commit(flow)

    assert isinstance(waiting, Await) and waiting.path == flow.run_dir / book_flow.COMMIT_GATE
    assert runner.turns[FIX_COMMIT_NODE] == book_flow.FIX_COMMIT_TURNS == 4
    assert "check 5 said no" in waiting.questions
