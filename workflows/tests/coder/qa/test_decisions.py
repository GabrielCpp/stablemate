"""The decision gates of the book lane: the inputs a changed screen decides on, the cells of its decisions, and the flag differences the checker judges."""
from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv
from workhorse.templates import render

from coder.qa.test_flow import JUDGED, TEST_FILE, TEST_TEXT, _Agent, _Book, _defect, _flow, _review, _spec_dir, _Stack, book, lane, stack, stack_lease
from workhorse_workflows.coder.qa import nodes as book_nodes
from workhorse_workflows.coder.qa.decisions import book_decisions, parse_cells, parse_flag_differences, parse_gaps, read_flag_differences
from workhorse_workflows.coder.review.verdict import flag_findings, missing_flags, review_gaps
from workhorse_workflows.coder.role import role
from workhorse_workflows.coder.qa.value import FlagDifference, FlagVerdict, QaCheckResult

__all__ = ["book", "lane", "stack"]

GAP = "- TodoList: flag:show-done at src/todo.ts:12"
OTHER_GAP = "- Settings: flag:dark-mode at src/settings.ts:3"
MISSING = (
    "## Files no element names\n\n## Inputs a screen decides on that the book does not model\n"
    f"{GAP}\n{OTHER_GAP}\n  state each in a phase condition\n\n3 of 9 files are in no element\n"
)
CELLS = (
    "1 decisions touched, 2 combinations, 1 reached by no scene\n\n## Cells to play\n"
    "- Todo:open <- flag:show-done=on (TodoList src/todo.ts:12)\n\n## Combinations no scene reaches\n"
    "- flag:show-done=off (TodoList src/todo.ts:12)\n  add a scene to the book\n"
)
NO_CELLS = "no decision of a screen overlaps the change\n"
DIFFERENCE = "Todo:open <- done filter: the flag took the completed items from the list (dropped data)"
PARITY = (
    "# api\n\n## Flag differences the book declares\n\nThe app showed these cells differently.\n\n"
    f"- {DIFFERENCE}\n\n## Other\n- not a difference\n"
)
CLAIMED = {"difference": 1, "verdict": "claimed", "evidence": "criterion 1 asks for the filter"}
HARM = {
    "difference": 1,
    "verdict": "harm",
    "evidence": "the person loses the completed items without a warning",
    "target": "acme/todo.ts:12",
}


class _Decided(_Book):
    """`ostler book`, with `cells` and `missing` answering the text a test names."""

    def __init__(self, cells: str = NO_CELLS, missing: tuple[str, ...] = (MISSING,), **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.cells, self.missings = cells, missing

    def __call__(self, argv: list[str], cwd: Any = None, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        verb = argv[argv.index("ostler.book") + 1]
        if verb == "cells":
            self.argv[verb].append(argv)
            return subprocess.CompletedProcess(argv, 0, self.cells, "")
        if verb == "missing":
            self.argv[verb].append(argv)
            text = self.missings[min(len(self.argv[verb]), len(self.missings)) - 1]
            return subprocess.CompletedProcess(argv, 1, text, "")
        return super().__call__(argv, cwd, **kwargs)


@dataclass
class _DecidedLane:
    repo: Path
    git: Callable[..., subprocess.CompletedProcess[str]]
    monkeypatch: pytest.MonkeyPatch
    env: Callable[..., RunEnv]
    drive_flow: Callable[..., Any]

    def book(self, **kwargs: Any) -> _Decided:
        scripted = _Decided(**kwargs)
        self.monkeypatch.setattr(book_nodes, "run_tool", scripted)
        return scripted

    def drive(self, agent: _Agent) -> Any:
        return self.drive_flow(_flow(), self.env(), agent)

    def judge(self, agent: _Agent) -> Any:
        """Play the story, then have it reviewed."""
        assert self.drive(agent).status == "passed"
        return self.drive_flow(_review(), self.env(), agent)


@pytest.fixture
def decided(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    monkeypatch: pytest.MonkeyPatch,
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> _DecidedLane:
    return _DecidedLane(lane, git, monkeypatch, env, drive_flow)


def test_a_gap_on_a_screen_the_change_touched_goes_back_to_the_developer(decided: _DecidedLane) -> None:
    """A screen the story changed that decides on an input no condition reads leaves the next defect unreachable, so it is modelled before any play."""
    scripted = decided.book(cells=CELLS)
    agent = _Agent(decided.repo)
    base = decided.git(decided.repo, "rev-parse", "HEAD").stdout.strip()

    result = decided.drive(agent)

    assert result.status == "refix", result
    assert agent.calls == [], agent.calls
    [report] = result.problems
    assert GAP.removeprefix("- ") in report and "ostler book missing services.api" in report, report
    assert "dark-mode" not in report, report
    cells = scripted.argv["cells"][0]
    assert cells[cells.index("--since") + 1] == base and "--story" not in cells, cells
    assert scripted.argv["missing"][0][scripted.argv["missing"][0].index("services.api") - 1] == "missing"


def test_a_gap_in_a_file_the_story_changed_goes_back_even_with_no_cell_touched(decided: _DecidedLane) -> None:
    """An endpoint has no cells, so the file the story changed is what ties its gap to the story."""
    gap = "- GET /todos: caller:role at services/api/todos.go:7"
    heading = "## Inputs an endpoint decides on that the book does not model"
    decided.book(cells=NO_CELLS, missing=(f"{heading}\n{gap}\n{OTHER_GAP}\n",))
    (decided.repo / "services" / "api" / "todos.go").write_text("package todos\n", encoding="utf-8")
    agent = _Agent(decided.repo)

    result = decided.drive(agent)

    assert result.status == "refix", result
    assert agent.calls == [], agent.calls
    [report] = result.problems
    assert "GET /todos: caller:role" in report and "dark-mode" not in report, report


def test_a_gap_on_a_screen_and_file_the_story_left_alone_holds_nothing(decided: _DecidedLane) -> None:
    scripted = decided.book(cells=NO_CELLS)
    agent = _Agent(decided.repo)

    result = decided.drive(agent)

    assert result.status == "passed", result
    assert len(scripted.argv["missing"]) == 1 and agent.calls == []


def test_the_cells_are_listed_in_the_plan_and_played_with_parity(decided: _DecidedLane) -> None:
    scripted = decided.book(cells=CELLS, missing=("",), run=(0, 0))

    result = decided.drive(_Agent(decided.repo))

    assert result.status == "passed", result
    first, second = scripted.argv["run"]
    assert "--cells" not in first and "--parity" not in first, first
    listing = Path(second[second.index("--cells") + 1])
    assert listing.read_text(encoding="utf-8") == CELLS and "--parity" in second, second
    assert "--only" not in second and "--journey" not in second, second
    assert second[second.index("--copy") + 1] == stack_lease(first)
    assert second[second.index("--out") + 1].endswith("qa/book/cells/services.api"), second
    plan = (_spec_dir() / "qa-plan.md").read_text(encoding="utf-8")
    assert "- cells: Todo:open <- flag:show-done=on" in plan, plan
    assert "- cells no scene reaches: flag:show-done=off" in plan, plan


def test_a_red_parity_play_goes_back_to_the_developer(decided: _DecidedLane) -> None:
    decided.book(cells=CELLS, missing=("",), run=(0, 1))
    agent = _Agent(decided.repo)

    result = decided.drive(agent)

    assert result.status == "refix", result
    assert agent.calls == [], agent.calls
    assert "ostler book run services.api" in result.problems[0], result.problems


def _judged(decided: _DecidedLane, *replies: dict[str, Any], leaves: dict[str, str] | None = None) -> tuple[Any, _Agent]:
    decided.book(cells=CELLS, missing=("",), run=(0, 0), reports={2: PARITY})
    agent = _Agent(decided.repo, *replies, leaves=leaves)
    return decided.judge(agent), agent


def test_the_declared_differences_reach_the_checker_and_a_claimed_one_passes(decided: _DecidedLane) -> None:
    result, agent = _judged(decided, JUDGED | {"flag_verdicts": [CLAIMED]})

    assert result.status == "passed", result
    [difference] = agent.args[0]["flag_differences"]
    assert difference["service"] == "services.api" and difference["line"] == DIFFERENCE, difference
    assert "claimed" in (_spec_dir() / "qa-review.md").read_text(encoding="utf-8")


def test_a_difference_judged_harm_goes_back_to_the_developer(decided: _DecidedLane) -> None:
    defect = _defect(decided.repo, "flag difference", 1, "acme/todo.ts:12")
    result, _ = _judged(decided, JUDGED | {"flag_verdicts": [HARM], "defects": [defect]}, leaves={TEST_FILE: TEST_TEXT})

    assert result.status == "refix", result
    [filed] = result.cases
    assert filed.payload["summary"].startswith("acme/todo.ts:12: "), filed
    assert filed.payload["rule"] == "flag difference 1", filed


def test_a_difference_the_checker_left_unjudged_gets_one_more_turn(decided: _DecidedLane) -> None:
    result, agent = _judged(decided, JUDGED, JUDGED | {"flag_verdicts": [CLAIMED]})

    assert result.status == "passed", result
    assert "no verdict for flag difference 1" in agent.args[1]["report"], agent.args[1]["report"]


def test_a_run_with_no_declared_difference_asks_the_checker_for_none(decided: _DecidedLane) -> None:
    decided.book(cells=CELLS, missing=("",), run=(0, 0))
    agent = _Agent(decided.repo)

    result = decided.judge(agent)

    assert result.status == "passed", result
    assert agent.args[0]["flag_differences"] == []


def test_the_base_play_plays_the_cells_so_an_old_fault_in_one_is_known_before_the_check(decided: _DecidedLane) -> None:
    """The story's play plays these cells, so a fault the unedited book held in one would else be charged to the story."""
    (_spec_dir() / "qa-base.json").unlink()
    scripted = decided.book(cells=CELLS, missing=("",), run=(0, 1, 0), reports={2: "# api\n\n## Failures\n\nWrong    Todo\n"})
    claimed = {"red": 1, "verdict": "book", "evidence": "the book sent no address"}
    agent = _Agent(decided.repo, JUDGED | {"base_verdicts": [claimed]})

    decided.judge(agent)

    second = scripted.argv["run"][1]
    out = _spec_dir() / "qa" / "base" / "api" / "cells" / "services.api"
    assert "--cells" in second and second[second.index("--out") + 1] == str(out), second
    assert agent.args[0]["base_reds"] == [{"service": "api", "journey": "", "report": str(out / "report.md")}], agent.args[0]


def test_a_three_layer_book_does_not_play_its_selected_calls_a_second_time(decided: _DecidedLane) -> None:
    """Its cells are the cases of the calls the selection plays, so a run over them loads the data and plays every journey again."""
    front = decided.repo / "services" / "api" / "service.py"
    front.write_text(front.read_text(encoding="utf-8") + "\nTOLD = dict(about='the api')\n", encoding="utf-8")
    scripted = decided.book(cells=CELLS, missing=("",))

    result = decided.drive(_Agent(decided.repo))

    assert result.status == "passed", result
    assert scripted.argv["run"] and not [argv for argv in scripted.argv["run"] if "--cells" in argv], scripted.argv["run"]
    plan = (_spec_dir() / "qa-plan.md").read_text(encoding="utf-8")
    assert "- cells: Todo:open <- flag:show-done=on" in plan, plan


def test_a_check_with_no_cells_drops_the_reports_of_an_earlier_one(decided: _DecidedLane, logger: logging.Logger) -> None:
    stale = _spec_dir() / "qa" / "book" / "cells" / "services.api"
    stale.mkdir(parents=True)
    (stale / "report.md").write_text(PARITY, encoding="utf-8")
    decided.book(cells=NO_CELLS)

    held = book_decisions(logger, "api", str(_spec_dir()), repo_dir=str(decided.repo))

    assert held.cells == {} and not stale.exists()
    assert read_flag_differences(logger, str(_spec_dir())).differences == []


def test_the_check_prompt_lists_the_differences_and_their_verdicts(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    coder = Path(role.__file__).resolve().parent.parent
    held = [{"service": "services.api", "line": DIFFERENCE, "report": "r.md"}]

    check = render("review/prompts/review.md", {"_node_cwd": str(repo), "services": ["api"], "criteria": ["a"], "flag_differences": held}, coder)
    bare = render("review/prompts/review.md", {"_node_cwd": str(repo), "services": ["api"], "criteria": ["a"]}, coder)

    assert f"1. `services.api`: {DIFFERENCE}" in check
    assert "`flag_verdicts`" in check and "`claimed`" in check and "`harm`" in check
    assert "## Flag differences the book declares" in check and "## Flag differences the book declares" not in bare


def test_the_parsers_read_the_sections_the_book_tool_prints() -> None:
    assert parse_gaps(MISSING) == [
        ("TodoList", "src/todo.ts", GAP.removeprefix("- ")),
        ("Settings", "src/settings.ts", OTHER_GAP.removeprefix("- ")),
    ]
    played, unreached, screens = parse_cells(CELLS)
    assert played == ["Todo:open <- flag:show-done=on"] and unreached == ["flag:show-done=off"], (played, unreached)
    assert screens == frozenset({"TodoList"})
    assert parse_cells(NO_CELLS) == ([], [], frozenset())
    assert parse_flag_differences(PARITY) == [DIFFERENCE]
    assert parse_flag_differences("# api\n") == []


def test_review_gaps_names_the_flag_differences_with_no_verdict() -> None:
    assert missing_flags([FlagVerdict(difference=2, verdict="claimed")], 3) == [1, 3]
    result = QaCheckResult(status="judged", verdicts=[])
    assert "flag difference 1" in review_gaps(result, 0, 0, 1)
    assert review_gaps(result, 0, 0) == ""


def test_only_a_harm_verdict_becomes_a_finding_naming_the_difference() -> None:
    held = [FlagDifference(service="services.api", line=DIFFERENCE, report="r.md")]
    verdicts = [FlagVerdict(difference=1, verdict="harm", evidence="no warning")]
    [finding] = flag_findings(verdicts, held)
    assert finding.id == "review-flag-1" and finding.target == "r.md"
    assert DIFFERENCE in finding.issue
    assert flag_findings([FlagVerdict(difference=1, verdict="claimed")], held) == []
