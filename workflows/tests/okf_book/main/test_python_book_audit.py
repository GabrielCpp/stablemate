"""The owner has a subagent compare the book with the app's code, and the flow holds it to what each reader wrote before the book is played."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import cast

import pytest
from okf_book.main.flows import book_exits, build_flow, missing_printed, written_book
from okf_book.support import install_book_skill
from workhorse import templates
from workhorse.pyflow import Await, Continue, Done

from workhorse_workflows import okf_book
from workhorse_workflows.okf_book.main import python_book_flow
from workhorse_workflows.okf_book.main.book_audits import AUDITS
from workhorse_workflows.okf_book.main.models import Findings
from workhorse_workflows.okf_book.main.python_book_flow import WritePythonBook

WRITE = "write-python-book"
SKILL = Path(__file__).parents[4] / "base-library/library/skills/ostler/ostler-book-audit/SKILL.md"
EXPORT = {"kind": "absent", "what": "The reader saves the ledger as a file.", "source": "ledger/export.py::save", "element": ""}
GONE = {"kind": "absent", "what": "The reader prints the ledger.", "source": "ledger/print.py", "element": ""}


def read_by(tmp_path: Path, *readers: list[dict[str, str]]) -> WritePythonBook:
    flow, _runner = build_flow(tmp_path)
    (flow.code_root / "ledger").mkdir()
    (flow.code_root / "ledger/export.py").write_text("def save(): ...\n", encoding="utf-8")
    folder = flow.run_dir / "audits"
    folder.mkdir(parents=True)
    for number, holes in enumerate(readers, start=1):
        (folder / f"{number}.json").write_text(json.dumps({"holes": holes}), encoding="utf-8")
    return flow


def test_a_book_nobody_read_goes_back_to_its_owner(tmp_path: Path) -> None:
    step = read_by(tmp_path).audit(lap=1)

    assert isinstance(step, Continue) and (step.state, step.params["lap"]) == ("write", 2)
    assert "No reader has compared the book" in cast("str", step.params["gate"])


def test_a_book_its_owner_never_has_read_waits_for_the_operator(tmp_path: Path) -> None:
    step = read_by(tmp_path).audit(lap=python_book_flow.MAX_LAPS)

    assert isinstance(step, Await) and step.path.name == python_book_flow.RED_GATE


def test_a_reader_who_found_nothing_sends_the_book_on(tmp_path: Path) -> None:
    step = read_by(tmp_path, [EXPORT], []).audit(lap=1)

    assert isinstance(step, Continue) and step.state == "checks"


def test_a_hole_nobody_looked_at_again_goes_back_to_the_owner_with_its_source(tmp_path: Path) -> None:
    step = read_by(tmp_path, [], [EXPORT]).audit(lap=1)

    assert isinstance(step, Continue) and step.state == "write"
    assert "absent: The reader saves the ledger as a file. (ledger/export.py::save)" in cast("str", step.params["gate"])


def test_a_hole_whose_source_is_not_in_the_app_is_dropped(tmp_path: Path) -> None:
    step = read_by(tmp_path, [GONE]).audit(lap=1)

    assert isinstance(step, Continue) and step.state == "checks"


@pytest.mark.parametrize("said", ["", "[]", "{}", '{"holes": [{"kind": "odd", "what": "x", "source": "y"}]}'])
def test_findings_in_another_form_go_back_to_the_owner(tmp_path: Path, said: str) -> None:
    flow = read_by(tmp_path, [EXPORT])
    (flow.run_dir / "audits/2.json").write_text(said, encoding="utf-8")

    step = flow.audit(lap=1)

    assert isinstance(step, Continue) and step.state == "write"
    assert "audits/2.json" in cast("str", step.params["gate"])


def test_the_tenth_reader_is_later_than_the_ninth(tmp_path: Path) -> None:
    step = read_by(tmp_path, *[[EXPORT]] * 9, []).audit(lap=1)

    assert isinstance(step, Continue) and step.state == "checks"


def test_the_holes_of_the_last_reader_end_the_run_named_instead_of_blocking_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    book_exits(monkeypatch)
    flow = read_by(tmp_path, *[[EXPORT]] * AUDITS)
    _ = written_book(flow)

    step = flow.audit(lap=1)
    with caplog.at_level("WARNING"):
        end = flow.commit(lap=1)

    assert isinstance(step, Continue) and step.state == "checks"
    assert isinstance(end, Done)
    assert "no reader looked again: absent: The reader saves the ledger as a file. (ledger/export.py::save)" in caplog.text


def test_an_interaction_no_journey_takes_reaches_the_owner_and_the_controls_do_not(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    said = missing_printed([]) + '\n## Interactions no journey takes\n- Export: Saves the ledger.\n\n## Controls no interaction presses\n- Home.export: button "Export"\n'
    book_exits(monkeypatch, printed=said, missing=1)
    flow, _runner = build_flow(tmp_path)

    step = flow.account(lap=1)

    assert isinstance(step, Continue) and step.state == "write"
    gate = cast("str", step.params["gate"])
    assert "- Export: Saves the ledger." in gate
    assert "Home.export" not in gate


def test_the_owner_is_told_whom_to_send_and_where_the_findings_go(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flow, runner = build_flow(tmp_path, {WRITE: lambda _args: {"done": "the ledger book", "blocked": ""}})
    flow.write(gate="", lap=1)
    install_book_skill(tmp_path / "home", monkeypatch)

    rendered = templates.render(python_book_flow.WRITE_PROMPT, runner.args_of(WRITE)[0], Path(okf_book.__file__).parent)

    assert "ostler-book-audit" in rendered
    assert f"`{flow.code_root}/`" in rendered
    assert f"`{flow.run_dir}/audits/<n>.json`" in rendered
    assert f"when {AUDITS} have read the book" in rendered


def test_the_skill_shows_findings_the_flow_can_read() -> None:
    shown = re.search(r"```json\n(.*?)\n```", SKILL.read_text(encoding="utf-8"), re.DOTALL)

    assert shown is not None
    [hole] = Findings.model_validate_json(shown[1]).holes
    assert hole.file == "viewer/export.go"
