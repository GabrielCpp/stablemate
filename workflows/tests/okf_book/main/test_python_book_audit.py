"""A fresh reader compares a green book with the app's code, and each hole it proves goes back to the owner before the book is stamped."""
from __future__ import annotations

from pathlib import Path
from typing import cast

import pytest
from okf_book.main.flows import book_exits, build_flow, missing_printed, written_book
from okf_book.support import ScriptedRunner, install_book_skill
from workhorse import templates
from workhorse.pyflow import Continue, Done

from workhorse_workflows import okf_book
from workhorse_workflows.okf_book.main import python_book_flow
from workhorse_workflows.okf_book.main.python_book_flow import WritePythonBook

AUDIT = "audit-python-book"
EXPORT = {"kind": "absent", "what": "The reader saves the ledger as a file.", "source": "ledger/export.py::save", "element": ""}
GONE = {"kind": "absent", "what": "The reader prints the ledger.", "source": "ledger/print.py", "element": ""}


def audited(tmp_path: Path, *holes: dict[str, str]) -> tuple[WritePythonBook, ScriptedRunner]:
    flow, runner = build_flow(tmp_path, {AUDIT: lambda _args: {"holes": list(holes)}})
    (flow.code_root / "ledger").mkdir()
    (flow.code_root / "ledger/export.py").write_text("def save(): ...\n", encoding="utf-8")
    return flow, runner


def test_an_audit_with_no_hole_stamps_the_book(tmp_path: Path) -> None:
    flow, runner = audited(tmp_path)

    step = flow.audit(lap=1, unpressed=[])

    assert isinstance(step, Continue) and step.state == "stamp"
    assert runner.turns[AUDIT] == 1


def test_a_hole_goes_back_to_the_owner_with_its_source_and_the_laps_start_again(tmp_path: Path) -> None:
    flow, _runner = audited(tmp_path, EXPORT)

    step = flow.audit(lap=2, unpressed=[])

    assert isinstance(step, Continue) and step.state == "write"
    assert step.params["lap"] == 1
    gate = cast("str", step.params["gate"])
    assert "The reader saves the ledger as a file." in gate
    assert "ledger/export.py::save" in gate


def test_a_hole_whose_source_is_not_in_the_app_is_dropped(tmp_path: Path) -> None:
    flow, _runner = audited(tmp_path, GONE)

    step = flow.audit(lap=1, unpressed=[])

    assert isinstance(step, Continue) and step.state == "stamp"


def test_the_auditor_never_continues_the_owner_s_session_and_reads_what_the_last_audit_found(tmp_path: Path) -> None:
    flow, runner = audited(tmp_path, EXPORT)

    flow.audit(lap=1, unpressed=['Home.export: button "Export"'])
    flow.audit(lap=1, unpressed=[])

    first, second = runner.args_of(AUDIT)
    assert first["unpressed"] == ['Home.export: button "Export"']
    assert first["earlier"] == []
    assert second["earlier"] == ["absent: The reader saves the ledger as a file. (ledger/export.py::save)"]
    assert "pybook:ledger" not in [chain for _node, chain in runner.chains]


def test_the_holes_of_the_last_audit_end_the_run_named_instead_of_blocking_it(tmp_path: Path) -> None:
    flow, runner = audited(tmp_path, EXPORT)

    steps = [flow.audit(lap=1, unpressed=[]) for _ in range(python_book_flow.AUDITS)]
    again = flow.audit(lap=1, unpressed=[])

    assert [step.state for step in steps if isinstance(step, Continue)] == ["write"] * (python_book_flow.AUDITS - 1) + ["stamp"]
    assert isinstance(again, Continue) and again.state == "stamp"
    assert runner.turns[AUDIT] == python_book_flow.AUDITS
    assert flow._holes() == ("absent: The reader saves the ledger as a file. (ledger/export.py::save)",)  # pyright: ignore[reportPrivateUsage]


def test_the_list_of_files_hands_the_auditor_the_controls_nothing_presses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    said = missing_printed([]) + '\n## Interactions no journey takes\n\n## Controls no interaction presses\n- Home.export: button "Export"\n'
    book_exits(monkeypatch, printed=said)
    flow, _runner = build_flow(tmp_path)

    step = flow.account(lap=1)

    assert isinstance(step, Continue) and step.state == "audit"
    assert step.params["unpressed"] == ['Home.export: button "Export"']


def test_an_interaction_no_journey_takes_reaches_the_owner_and_the_controls_do_not(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    said = missing_printed([]) + '\n## Interactions no journey takes\n- Export: Saves the ledger.\n\n## Controls no interaction presses\n- Home.export: button "Export"\n'
    book_exits(monkeypatch, printed=said, missing=1)
    flow, _runner = build_flow(tmp_path)

    step = flow.account(lap=1)

    assert isinstance(step, Continue) and step.state == "write"
    gate = cast("str", step.params["gate"])
    assert "- Export: Saves the ledger." in gate
    assert "Home.export" not in gate


def test_the_audit_prompt_names_the_code_the_book_the_play_and_the_contract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flow, runner = audited(tmp_path)
    flow.audit(lap=1, unpressed=['Home.export: button "Export"'])
    install_book_skill(tmp_path / "home", monkeypatch)

    rendered = templates.render(python_book_flow.AUDIT_PROMPT, runner.args_of(AUDIT)[0], Path(okf_book.__file__).parent)

    assert f"{flow.source_root}/" in rendered
    assert f"{flow.root}/services/ledger/" in rendered
    assert str(flow.run_dir / "book-run") in rendered
    assert 'Home.export: button "Export"' in rendered
    assert '"holes"' in rendered


def test_the_end_of_the_run_tells_its_launcher_each_hole_the_last_audit_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    book_exits(monkeypatch)
    flow, _runner = audited(tmp_path, EXPORT)
    _ = written_book(flow)
    for _ in range(python_book_flow.AUDITS):
        flow.audit(lap=1, unpressed=[])

    with caplog.at_level("WARNING"):
        end = flow.commit(lap=1)

    assert isinstance(end, Done)
    assert "the book has a hole: absent: The reader saves the ledger as a file. (ledger/export.py::save)" in caplog.text
