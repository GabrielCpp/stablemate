"""A bug the play finds in the app is told in the outcome and sends the book back to nobody."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import cast

import pytest
from okf_book.catch_up.flows import UPDATE, advance, book_exits, build_flow, make_app, manual_scenarios, stale_book, stale_printed, summarized, walk

from workhorse_workflows.okf_book.catch_up.models import CatchUpOutcome
from workhorse_workflows.okf_book.shared import book_gates

BUG = "Bug      LedgerPageU1, step 2\n  manual   The newest entry is first.\n  app      the newest entry is last"


def test_a_bug_of_the_app_leaves_the_book_caught_up_and_ends_the_summary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flow, runner, _seen = stale_book(tmp_path, monkeypatch, {UPDATE: lambda _args: {"done": "the ledger book", "blocked": "", "added": []}})
    answered = book_gates.run_tool

    def _run(argv: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        if argv[1] != "-c" and argv[3] == "run":
            return subprocess.CompletedProcess(argv, 1, stdout=f"ledger: 1 finding\n  app bugs: 1 of 1 findings\n\n{BUG}\n", stderr="")
        return answered(argv)

    monkeypatch.setattr(book_gates, "run_tool", _run)

    step = advance(flow, walk(flow, flow.books(), "write"))
    step = walk(flow, step, "books")
    done = cast("CatchUpOutcome", flow.summarize().result)

    assert len(runner.args_of(UPDATE)) == 1
    assert done.app_bugs == (BUG,)
    assert done.summary.endswith(BUG)


def test_a_changed_app_is_played_through_the_scenarios_of_every_book(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flow, _runner, _env = build_flow(tmp_path, {UPDATE: lambda _args: {"done": "the ledger book", "blocked": "", "added": []}}, books=("ledger", "pages"))
    first = make_app(flow.root)
    seen = book_exits(
        monkeypatch,
        stale={"services.ledger": (1, stale_printed(first, {"Ping": "ledger/ping.py"}, []))},
        calls={"services.ledger": ["Ping", "Pong"]},
    )
    manual_scenarios(monkeypatch, {"services.ledger": ["LedgerU1"], "services.pages": ["PagesU1", "PagesU2"]})
    answered = book_gates.run_tool

    def _run(argv: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        said = answered(argv)
        if argv[3:5] == ["run", "services.pages"]:
            return subprocess.CompletedProcess(argv, 1, stdout=f"pages: 1 finding\n  app bugs: 1 of 1 findings\n\n{BUG}\n", stderr="")
        return said

    monkeypatch.setattr(book_gates, "run_tool", _run)
    flow.fill()

    last = walk(flow, flow.books(), "summarize")
    done = summarized(flow, last.params.get("red"))

    played = {argv[4]: argv[argv.index("--only") + 1] for argv in seen if argv[3] == "run"}
    assert played == {"services.ledger": "LedgerU1,Ping", "services.pages": "PagesU1,PagesU2"}
    assert done.app_bugs == (BUG,)


def test_a_scenario_red_for_the_book_of_a_page_the_app_left_alone_is_told(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flow, _runner, _env = build_flow(tmp_path, {UPDATE: lambda _args: {"done": "the ledger book", "blocked": "", "added": []}}, books=("ledger", "pages"))
    first = make_app(flow.root)
    book_exits(monkeypatch, stale={"services.ledger": (1, stale_printed(first, {"Ping": "ledger/ping.py"}, []))}, run=1)
    manual_scenarios(monkeypatch, {"services.pages": ["PagesU1"]})
    flow.fill()

    last = walk(flow, flow.books(), "summarize")
    done = summarized(flow, last.params.get("red"))

    assert "services.pages: its scenarios differ from the app" in done.summary
    assert "cell 7 differs" in done.summary
