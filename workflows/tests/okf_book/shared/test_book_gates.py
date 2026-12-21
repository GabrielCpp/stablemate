"""The text of a book command that goes to the writer is bounded in lines and in width."""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path

import pytest
from _books import TODO_BOOK
from workhorse_workflows.okf_book.shared import book_gates
from workhorse_workflows.okf_book.shared.book_gates import GATE_LINE_CHARS, GATE_TAIL_LINES, tail


def test_a_short_text_comes_back_unchanged() -> None:
    assert tail("one\ntwo") == "one\ntwo"


def test_a_long_text_keeps_its_last_lines() -> None:
    text = "\n".join(f"line {n}" for n in range(300))
    kept = tail(text).splitlines()
    assert len(kept) == GATE_TAIL_LINES
    assert kept[0] == "line 100"
    assert kept[-1] == "line 299"


def test_a_wide_line_is_cut_and_says_how_much() -> None:
    assert tail("x" * 5000) == "x" * GATE_LINE_CHARS + " … [3000 more characters cut]"


def test_one_huge_line_among_many_stays_small() -> None:
    lines = ["short"] * 199 + ["y" * 1_500_000]
    assert len(tail("\n".join(lines))) < 500_000


def test_a_run_keeps_its_verdict_under_a_long_progress_stream(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    progress = "\n".join(f"[{n}/500] J{n} PASS 1.0s" for n in range(1, 501))
    lists = "\n".join(f"- never seen {n}" for n in range(300))
    report = f"{lists}\nverdict\n499 pass, 1 fail\nFAIL  J7"

    def _run(argv: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, 1, stdout=report, stderr=progress)

    monkeypatch.setattr(book_gates, "run_tool", _run)
    gate = book_gates.python_book_run(logging.getLogger("t"), tmp_path, "services.api", tmp_path)
    lines = gate.output.splitlines()
    assert lines[-1] == "FAIL  J7"
    assert lines[-2] == "499 pass, 1 fail"
    assert "[500/500] J500 PASS 1.0s" in lines
    assert "[480/500] J480 PASS 1.0s" not in lines
    assert len(lines) == 20 + 1 + GATE_TAIL_LINES


def test_every_book_command_runs_with_bytecode_writing_off(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    seen: list[dict[str, str] | None] = []

    def _run(argv: list[str], **kw: dict[str, str] | None) -> subprocess.CompletedProcess[str]:
        seen.append(kw.get("env"))
        return subprocess.CompletedProcess(argv, 0, stdout="[]", stderr="")

    monkeypatch.setattr(book_gates, "run_tool", _run)
    logger = logging.getLogger("t")
    _ = book_gates.python_book_check(logger, tmp_path, "services.api", tmp_path)
    _ = book_gates.python_book_missing(logger, tmp_path, "services.api", tmp_path, "")
    _ = book_gates.python_book_run(logger, tmp_path, "services.api", tmp_path)
    _ = book_gates.python_book_verified(logger, tmp_path, "services.api", tmp_path)
    _ = book_gates.python_book_audited(logger, tmp_path, "services.api", tmp_path)
    _ = book_gates.python_book_calls(logger, tmp_path, "services.api")
    _ = book_gates.run_stale(logger, tmp_path, "services.api", tmp_path)

    assert seen == [{"PYTHONDONTWRITEBYTECODE": "1"}] * 7


def test_a_run_asks_for_a_data_reload_only_when_told_to() -> None:
    assert "--fresh-data" not in book_gates.run_flags("evening", ("Ping",))
    assert book_gates.run_flags(fresh=True) == ("--fresh-data",)


def test_a_run_with_no_calls_leaves_the_only_flag_out() -> None:
    assert "--only" not in book_gates.run_flags("evening", ())
    assert book_gates.run_flags(only=("Ping", "Pong")) == ("--only", "Ping,Pong")


def test_a_run_of_journeys_is_partial_and_names_each_title() -> None:
    assert book_gates.run_flags("evening", journeys=("Open", "Close"), fresh=True) == ("--partial", "--journey", "Open", "--journey", "Close", "--copy", "evening", "--fresh-data")


def test_the_run_play_starts_in_the_folder_it_is_given(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    code = tmp_path / "code"
    seen: list[Path] = []

    def _run(argv: list[str], **kw: Path) -> subprocess.CompletedProcess[str]:
        seen.append(kw["cwd"])
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(book_gates, "run_tool", _run)
    logger = logging.getLogger("t")
    _ = book_gates.python_book_run(logger, code, "services.api", tmp_path)

    assert seen == [code]


def test_the_calls_of_a_book_name_its_router_beside_its_endpoints() -> None:
    held = book_gates.python_book_calls(logging.getLogger("t"), TODO_BOOK, "services.kit")

    assert "Edge" in held
    assert held == sorted(held)


def test_the_calls_of_a_platform_book_name_its_routers_runtimes_and_resources() -> None:
    held = book_gates.python_book_calls(logging.getLogger("t"), TODO_BOOK, "services.infra")

    assert held == ["ApiAccount", "DigestRuntime", "Gateway", "Nightly", "ReportReader", "TodoRuntime", "Uploads"]


def test_the_calls_of_a_three_layer_book_are_its_elements(tmp_path: Path) -> None:
    book = tmp_path / "services" / "desk" / "notes"
    (book / "state").mkdir(parents=True)
    (book / "service.py").write_text(
        'from ostler.book import Entry, Service\n\nservice = Service("notes", about="Keeps notes.", app="app", entries=(Entry("api", "http", address="notes"),))\n',
        encoding="utf-8",
    )
    (book / "state" / "notes.py").write_text(
        'from ostler.book import InMemory, State\n\n\nclass Pad(State):\n    """The pad."""\n    where = InMemory("the keeper")\n    permitted = ("blank", "written")\n',
        encoding="utf-8",
    )

    held = book_gates.python_book_calls(logging.getLogger("t"), tmp_path, "services.desk.notes")

    assert "Pad" in held


BUG = """services.ledger on local: {total} findings
  scenarios 1 of 2, unseen 0
  app bugs: 1 of {total} findings

Bug      LedgerPageU1, step 2
  manual   The newest entry is first.
  app      the newest entry is last
"""


@pytest.mark.parametrize(("exit_code", "total", "passes"), [(1, 1, True), (1, 2, False), (2, 1, False), (3, 1, False)])
def test_a_play_passes_the_book_only_when_every_finding_is_a_bug_of_the_app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, exit_code: int, total: int, passes: bool) -> None:
    other = "\nCase     ListEntries\n  book     200\n  service  500\n" if total > 1 else ""

    def _run(argv: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, exit_code, stdout=BUG.format(total=total) + other, stderr="")

    monkeypatch.setattr(book_gates, "run_tool", _run)

    said = book_gates.python_book_run(logging.getLogger("test"), tmp_path, "services.ledger", tmp_path / "out")

    assert said.passes is passes
    assert ["the newest entry is last" in bug for bug in said.bugs] == [True]


def test_a_red_play_with_no_bug_fails_the_book() -> None:
    assert not book_gates.PlaySaid(exit_code=1, output="one finding").passes
