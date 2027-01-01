from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from workhorse.pyflow.engine import RunEnv

from coder.qa.test_flow import (
    FOOTER,
    JOURNEY,
    _Agent,
    _Book,
    _flow,
    _module_of,
    _spec_dir,
    _Stack,
    affected_report,
    book,
    lane,
    stack,
)
from workhorse_workflows.coder.qa.nodes import _run_argv

__all__ = ["book", "lane", "stack"]


def _seed_proof() -> None:
    spec = _spec_dir()
    qa = spec / "qa"
    traces = qa / "traces"
    traces.mkdir(parents=True, exist_ok=True)
    trace = traces / "call.http.json"
    trace.write_text("{}\n", encoding="utf-8")
    (qa / "qa-run.ndjson").write_text(
        "\n".join([
            json.dumps({"kind": "scenario_start", "scenario": "services.api:AddTodo", "target": "call"}),
            json.dumps({"kind": "http-trace", "scenario": "services.api:AddTodo", "path": "qa/traces/call.http.json"}),
        ]) + "\n",
        encoding="utf-8",
    )
    (spec / "qa-evidence.json").write_text(
        json.dumps({"overall": "Pass", "criteria": [{"id": "services.api:AddTodo"}]}),
        encoding="utf-8",
    )


def test_run_argv_includes_append_qa_when_requested() -> None:
    assert "--append-qa" in _run_argv("services.api", ["A"], "copy", "out", append_qa=True)
    assert "--append-qa" not in _run_argv("services.api", ["A"], "copy", "out", append_qa=False)


def test_layered_qa_plays_all_written_and_direct_entries_not_just_first(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    held = _Agent(lane, built="")
    held.build("services/api/service.py", "from ostler.words import about\n")
    entry = "class {name}(Entry):\n    on = call\n    address = '{addr}'\n"
    agent = _Agent(lane, built="")
    agent.build("services/api/records.py", "# changed\n", footer=FOOTER)
    agent.build("services/api/entries/share.py", entry.format(name="ShareTodo", addr="POST /share"), footer=FOOTER)
    agent.build("services/api/entries/pin.py", entry.format(name="PinTodo", addr="POST /pin"), footer=FOOTER)
    report = affected_report(
        plan="partial",
        only=["AddTodo", "ReadTodo", "ShareTodo", "PinTodo"],
        by_journey=[],
        direct_only=["AddTodo", "ReadTodo"],
        direct_journeys=[],
    )
    scripted = book(plans={"services.api": report}, on_run=_seed_proof)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    [argv] = scripted.argv["run"]
    played = argv[argv.index("--only") + 1].split(",")
    assert set(played) == {"ShareTodo", "PinTodo", "AddTodo", "ReadTodo"}
    assert "--append-qa" not in argv


def test_layered_qa_plays_dependent_book_with_append_qa(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    held = _Agent(lane, built="")
    held.build("services/api/service.py", "from ostler.words import about\n")
    held.build("services/web/service.py", "from ostler.words import about\n")
    dep = {"book": "services.web", "book_kind": "product", "only": ["ShowHome"], "elements": ["ShowHome"], "paths": []}
    report = affected_report(
        plan="partial",
        only=["AddTodo"],
        by_journey=[],
        direct_only=["AddTodo"],
        direct_journeys=[],
        dependent_books=[dep],
    )
    scripted = book(plans={"services.api": report}, on_run=_seed_proof)

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "passed", result
    runs = scripted.argv["run"]
    assert [_module_of(argv) for argv in runs] == ["services.api", "services.web"]
    assert "--append-qa" not in runs[0]
    assert "--append-qa" in runs[1]
    assert runs[1][runs[1].index("--only") + 1] == "ShowHome"


def test_layered_qa_plays_whole_book_when_plan_is_whole(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    held = _Agent(lane, built="")
    held.build("services/api/service.py", "from ostler.words import about\n")
    report = affected_report(plan="whole", only=[], by_journey=[], direct_only=[], direct_journeys=[])
    scripted = book(plans={"services.api": report}, on_run=_seed_proof)

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "passed", result
    [argv] = scripted.argv["run"]
    assert "--only" not in argv


def test_journey_qa_plays_all_affected_journeys_and_checks_proof(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    held = _Agent(lane, built="")
    held.build("services/api/service.py", "# journey book\n")
    report = affected_report(
        plan="partial",
        only=["CreateReport"],
        by_journey=[JOURNEY],
        direct_only=["CreateReport"],
        direct_journeys=[],
    )
    scripted = book(plans={"services.api": report}, on_run=_seed_proof)

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "passed", result
    [argv] = scripted.argv["run"]
    played = [argv[i + 1] for i, token in enumerate(argv) if token == "--journey"]
    assert played == [JOURNEY]
    out = argv[argv.index("--out") + 1]
    assert out == str(_spec_dir())


def test_journey_qa_fails_to_refix_when_proof_is_missing(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    held = _Agent(lane, built="")
    held.build("services/api/service.py", "# journey book\n")
    report = affected_report(
        plan="partial",
        only=["CreateReport"],
        by_journey=[JOURNEY],
        direct_only=[],
        direct_journeys=[],
    )
    book(plans={"services.api": report}, emit_proof=False)

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "refix", result
    assert any("qa proof" in item for item in result.problems), result.problems


def test_multi_module_whole_play_skips_covered_dependent_and_appends_into_spec_dir(
    lane: Path, git: Callable[..., Any], write: Callable[[Path, str], Path], book: Callable[..., _Book],
    stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any],
) -> None:
    from coder.qa.test_flow import _two_surfaces

    _two_surfaces(lane, git, write)
    dep = {"book": "services.api.web", "book_kind": "product", "only": ["AnswerTheGate"], "elements": ["Runs"], "paths": []}
    report = affected_report(plan="whole", only=["ReadFleet"], by_journey=[], direct_only=["ReadFleet"], direct_journeys=[], dependent_books=[dep])
    scripted = book(plans={"services.api.http": report, "services.api.web": affected_report(plan="whole")}, on_run=_seed_proof)

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "passed", result
    runs = scripted.argv["run"]
    assert [_module_of(argv) for argv in runs] == ["services.api.http", "services.api.web"]
    assert [argv[argv.index("--out") + 1] for argv in runs] == [str(_spec_dir()), str(_spec_dir())]
    assert "--append-qa" not in runs[0]
    assert "--append-qa" in runs[1]
    assert all("--journey" not in argv for argv in runs)


def test_non_layered_uncovered_dependent_book_plays_with_only_not_journey(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    held = _Agent(lane, built="")
    held.build("services/api/service.py", "# journey book\n")
    held.build("services/web/service.py", "# journey book\n")
    dep = {"book": "services.web", "book_kind": "product", "only": ["ShowHome"], "elements": ["Home"], "paths": []}
    report = affected_report(
        plan="partial",
        only=["CreateReport"],
        by_journey=[JOURNEY],
        direct_only=["CreateReport"],
        direct_journeys=[JOURNEY],
        dependent_books=[dep],
    )
    scripted = book(plans={"services.api": report}, on_run=_seed_proof)

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "passed", result
    runs = scripted.argv["run"]
    assert [_module_of(argv) for argv in runs] == ["services.api", "services.web"]
    assert "--journey" not in runs[1]
    assert runs[1][runs[1].index("--only") + 1] == "ShowHome"
    assert "--append-qa" in runs[1]

