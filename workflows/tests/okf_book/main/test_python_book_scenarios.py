"""Each use case of a manual reaches the owner as a drafted scenario, and a step the app does not do ends in the run's outcome."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import cast

import pytest
from okf_book.main.flows import book_exits, build_flow, written_book
from okf_book.support import install_book_skill
from workhorse import templates
from workhorse.pyflow import Continue, Done
from workhorse_workflows import okf_book
from workhorse_workflows.okf_book.main import python_book_flow
from workhorse_workflows.okf_book.main.python_book_flow import PythonBookOutcome
from workhorse_workflows.okf_book.shared import book_gates

BUG = "Bug      LedgerPageU1, step 2\n  manual   The newest entry is first.\n  app      the newest entry is last"


def play_prints(monkeypatch: pytest.MonkeyPatch, *findings: str) -> None:
    bugs = sum(each.startswith("Bug") for each in findings)
    report = "\n\n".join([f"services.ledger on local: {len(findings)} findings\n  app bugs: {bugs} of {len(findings)} findings", *findings])

    def _run(argv: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, 1 if findings else 0, stdout=report, stderr="")

    monkeypatch.setattr(book_gates, "run_tool", _run)


def test_a_use_case_with_no_scenario_sends_the_owner_another_lap_before_the_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen = book_exits(monkeypatch, scenarios=1)
    flow, _runner = build_flow(tmp_path)

    step = flow.check(lap=1)

    assert isinstance(step, Continue) and step.state == "write"
    assert "scenarios said cell 7 differs" in cast("str", step.params["gate"])
    assert [each[3:] for each in seen] == [["scenarios", "services.ledger", "--write"]]


def test_a_play_that_finds_only_bugs_of_the_app_goes_on_and_the_outcome_names_them(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flow, _runner = build_flow(tmp_path)
    _ = written_book(flow)
    play_prints(monkeypatch, BUG)

    step = flow.play(lap=1)
    done = flow.commit(lap=1)

    assert isinstance(step, Continue) and step.state == "account"
    assert isinstance(done, Done)
    assert done.result == PythonBookOutcome(service="ledger", laps=1, app_bugs=(BUG,))


def test_a_play_that_also_finds_a_fault_of_the_book_goes_back_to_the_owner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flow, _runner = build_flow(tmp_path)
    play_prints(monkeypatch, BUG, "Wrong    ListEntries\n  book     200\n  service  500")

    step = flow.play(lap=1)

    assert isinstance(step, Continue) and step.state == "write"


def test_a_bug_the_last_play_no_longer_finds_leaves_the_outcome(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flow, _runner = build_flow(tmp_path)
    _ = written_book(flow)
    play_prints(monkeypatch, BUG)
    _ = flow.play(lap=1)
    play_prints(monkeypatch)
    _ = flow.play(lap=2)

    done = flow.commit(lap=2)

    assert isinstance(done, Done)
    assert done.result == PythonBookOutcome(service="ledger", laps=2)


def test_the_prompt_holds_a_scenario_to_the_manual_and_not_to_the_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install_book_skill(tmp_path / "home", monkeypatch)
    flow, _runner = build_flow(tmp_path)

    said = templates.render(python_book_flow.WRITE_PROMPT, flow._prompt_args(""), Path(okf_book.__file__).parent)  # pyright: ignore[reportPrivateUsage]

    assert "python -m ostler.book scenarios services.ledger --write" in said
    assert "The manual is the source of truth of a scenario" in said
