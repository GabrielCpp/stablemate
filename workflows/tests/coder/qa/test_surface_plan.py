from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from workhorse.pyflow.engine import RunEnv

from coder.qa.test_flow import (
    FOOTER,
    _Agent,
    _Book,
    _flow,
    _module_of,
    _Stack,
    affected_report,
    book,
    lane,
    stack,
)
from workhorse_workflows.coder.qa.nodes import _run_argv

__all__ = ["book", "lane", "stack"]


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
    scripted = book(plans={"services.api": report})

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
    scripted = book(plans={"services.api": report})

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
    scripted = book(plans={"services.api": report})

    result = drive_flow(_flow(), env(), _Agent(lane))

    assert result.status == "passed", result
    [argv] = scripted.argv["run"]
    assert "--only" not in argv
