"""A bug the play finds in the app is told in the outcome and sends the book back to nobody."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import cast

import pytest
from okf_book.catch_up.flows import UPDATE, advance, stale_book, walk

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
