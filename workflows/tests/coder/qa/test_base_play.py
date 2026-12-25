"""The play of everything a branch affects, which Join asks for when the branch moves."""
from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path

import pytest

from coder.qa.test_flow import JOURNEY, _Book, _module_of, _spec_dir, affected_report, book, lane, played_journeys
from workhorse_workflows.coder.qa.base import play_base
from workhorse_workflows.coder.qa.reports import why_refused
from workhorse_workflows.coder.qa.value import BasePlay, StackCopy, StackTarget

__all__ = ["book", "lane"]

RED = "# api\n\n## FAIL Onboard staff\n\n- the site admin changes a role: 403\n"
WEB = {"book": "services.web", "book_kind": "product", "only": ["AddTodo"], "elements": ["AddForm"],
       "paths": ["services.api:AddTodo <- http POST /todos <- services.web:AddForm"]}
PLANS = {"services.api": affected_report(by_journey=[], only=["AddTodo"], direct_only=["AddTodo"], dependent_books=[WEB])}


@pytest.fixture
def play(lane: Path) -> Callable[[], BasePlay]:
    stack = StackTarget(copies=[StackCopy(near="api", lease="copy-1", services=["api"])])
    return lambda: play_base(logging.getLogger("test"), ["api"], stack, str(_spec_dir()), repo_dir=str(lane))


def _out(argv: list[str]) -> str:
    return argv[argv.index("--out") + 1]


def test_a_failed_step_is_kept_as_a_red_play_with_its_report(play: Callable[[], BasePlay], book: Callable[..., _Book]) -> None:
    scripted = book(plans={"services.api": affected_report(only=["ListX"], by_journey=[])}, run=(1,), reports={1: RED})

    held = play()

    base = _spec_dir() / "qa" / "base" / "api"
    assert _out(scripted.argv["run"][0]) == str(base), scripted.argv["run"]
    red = {"service": "api", "journey": "Onboard staff", "report": str(base / "report.md")}
    assert [each.model_dump() for each in held.reds] == [red]
    assert json.loads((_spec_dir() / "qa-base.json").read_text(encoding="utf-8"))["reds"] == [red]


def test_a_branch_plays_its_calls_and_its_journeys_and_only_the_first_play_reloads_the_data(
    play: Callable[[], BasePlay], book: Callable[..., _Book]
) -> None:
    """`--only` and `--journey` combine as AND in one run, so they cannot share it."""
    scripted = book(plans={"services.api": affected_report(only=["ListX"], by_journey=[JOURNEY])})

    assert play().reds == []

    first, second = scripted.argv["run"]
    assert first[first.index("--only") + 1] == "ListX" and played_journeys(first) == [], first
    assert played_journeys(second) == [JOURNEY] and "--only" not in second, second
    assert ["--fresh-data" in argv for argv in (first, second)] == [True, False]


def test_a_play_the_book_refused_to_start_is_stopped_and_never_red(play: Callable[[], BasePlay], book: Callable[..., _Book]) -> None:
    """A refused command says nothing of the app, so a red entry would blame the branch for a play nobody made."""
    book(run=(2,))

    held = play()

    assert (held.reds, held.stopped) == ([], ["api: run said exit 2"]), held


def test_a_journey_stopped_at_its_own_limit_is_stopped_and_not_red(play: Callable[[], BasePlay], book: Callable[..., _Book]) -> None:
    book(plans=PLANS, stops={1: ("Export a year",), 2: ("Add a todo",)})

    held = play()

    assert held.reds == [], held
    assert held.stopped == ["api: Export a year outlived its own limit", "services.web: Add a todo outlived its own limit"], held


def test_the_red_play_of_an_app_that_asks_a_changed_endpoint_is_kept(play: Callable[[], BasePlay], book: Callable[..., _Book]) -> None:
    scripted = book(plans=PLANS, run=(0, 1), reports={2: "# web\n\n## FAIL Add a todo\n"})

    held = play()

    out = _spec_dir() / "qa" / "base" / "api" / "dependents" / "services.web"
    assert [_module_of(argv) for argv in scripted.argv["run"]] == ["services.api", "services.web"]
    assert _out(scripted.argv["run"][1]) == str(out)
    assert [each.model_dump() for each in held.reds] == [{"service": "services.web", "journey": "Add a todo", "report": str(out / "report.md")}]


def test_a_kept_play_is_read_back_and_not_played_again(play: Callable[[], BasePlay], book: Callable[..., _Book]) -> None:
    scripted = book(run=(1,), reports={1: RED})
    first = play()
    runs = len(scripted.argv["run"])

    assert play() == first and first.reds
    assert len(scripted.argv["run"]) == runs


def test_a_play_the_book_stopped_halfway_keeps_the_reason_and_not_the_calls_that_passed() -> None:
    output = "services.acme.api:\nok  ListStaff\nok  AddStaff\nerror: nothing in the stack gives staff_id\n"

    assert why_refused(output) == "error: nothing in the stack gives staff_id"
    assert why_refused("run said exit 2\n") == "run said exit 2"
