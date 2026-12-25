"""The books that reach a call the story changed: played after the story's own book, at the check and at the base."""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from workhorse.pyflow.engine import RunEnv

from coder.qa.test_base_play import CLAIMED
from coder.qa.test_flow import JUDGED, _Agent, _Book, _flow, _module_of, _spec_dir, _Stack, affected_report, book, lane, stack

__all__ = ["book", "lane", "stack"]

WEB = {"book": "services.web", "book_kind": "product", "only": ["AddTodo"], "elements": ["AddForm"],
       "paths": ["services.api:AddTodo <- http POST /todos <- services.web:AddForm"]}
MAIL = {"book": "services.third_party.mail", "book_kind": "third_party", "only": ["Send"], "elements": ["Send"], "paths": []}
PLANS = {"services.api": affected_report(only=["AddTodo"], direct_only=["AddTodo"], dependent_books=[WEB, MAIL])}


def _out(argv: list[str]) -> str:
    return argv[argv.index("--out") + 1]


def test_a_red_play_of_an_app_that_asks_the_changed_endpoint_goes_back_to_the_developer(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    """A person on the web form that creates a todo loses it when the api's answer changes, though the web code did not."""
    scripted = book(plans=PLANS, run=(0, 1, 0, 0))
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "refix", result
    runs = scripted.argv["run"]
    assert [_module_of(argv) for argv in runs] == ["services.api", "services.web"], runs
    assert _out(runs[1]).endswith("dependents/services.web"), runs[1]
    assert runs[1][runs[1].index("--only") + 1] == "AddTodo", runs[1]
    [report] = result.problems
    assert "`services.web` reaches the change from AddForm" in report and "<- services.web:AddForm" in report, report
    assert "run said exit 1" in report, report
    assert agent.calls == [], agent.calls


@pytest.mark.parametrize("ended", [2, 3, 70], ids=["refused", "not judged", "crashed"])
def test_a_play_of_an_asking_app_without_a_verdict_is_owed_and_does_not_stop_the_story(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], ended: int
) -> None:
    scripted = book(plans=PLANS, run=(0, ended))
    agent = _Agent(lane)

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.counts() == {"qa-check": 1}, agent.counts()
    assert len(scripted.argv["run"]) == 2
    plan = (_spec_dir() / "qa-plan.md").read_text(encoding="utf-8")
    assert "services.web, which reaches the change from AddForm: its play judged nothing: " in plan, plan


def test_an_asking_app_red_before_the_story_is_owed_and_not_sent_to_the_developer(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    red = {"service": "services.web", "journey": "Add a todo", "report": "kept.md"}
    (_spec_dir() / "qa-base.json").write_text(json.dumps({"played": True, "reds": [red], "unjudged": []}), encoding="utf-8")
    book(plans=PLANS, run=(0, 1))
    agent = _Agent(lane, JUDGED | {"base_verdicts": [CLAIMED]})

    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    assert agent.counts() == {"qa-check": 1}, agent.counts()
    plan = (_spec_dir() / "qa-plan.md").read_text(encoding="utf-8")
    assert "services.web, which reaches the change from AddForm: red before the story too" in plan, plan


def test_the_base_play_records_the_red_plays_of_the_apps_that_ask_a_changed_endpoint(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    """A web step that already failed before the story is a behaviour its users had lost, so the checker sees it."""
    scripted = book(plans=PLANS, run=(0, 1, 0, 1), reports={2: "# web\n\n## FAIL Add a todo\n"})
    agent = _Agent(lane, JUDGED | {"base_verdicts": [CLAIMED]})

    (_spec_dir() / "qa-base.json").unlink()
    result = drive_flow(_flow(), env(), agent)

    assert result.status == "passed", result
    base = _spec_dir() / "qa" / "base" / "api" / "dependents" / "services.web"
    assert _out(scripted.argv["run"][1]) == str(base), scripted.argv["run"][1]
    red = {"service": "services.web", "journey": "Add a todo", "report": str(base / "report.md")}
    assert json.loads((_spec_dir() / "qa-base.json").read_text(encoding="utf-8"))["reds"] == [red]
    assert agent.args[0]["base_reds"] == [red], agent.args[0]
    assert agent.counts() == {"qa-check": 1}, agent.counts()


def test_a_dependent_book_no_play_reaches_is_owed_and_a_story_with_no_direct_call_plays_none(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    """A change the selection could not narrow would otherwise play every book that reaches any element of the service."""
    quiet = {**WEB, "only": []}
    scripted = book(plans={"services.api": affected_report(only=["AddTodo"], direct_only=["AddTodo"], dependent_books=[quiet])})

    assert drive_flow(_flow(), env(), _Agent(lane)).status == "passed"
    assert [_module_of(argv) for argv in scripted.argv["run"]] == ["services.api"]
    plan = (_spec_dir() / "qa-plan.md").read_text(encoding="utf-8")
    assert "services.web, which reaches the change from AddForm: no play reaches it" in plan, plan

    scripted = book(plans={"services.api": affected_report(only=["AddTodo"], dependent_books=[WEB])})
    assert drive_flow(_flow(), env(), _Agent(lane, built="")).status == "passed"
    assert [_module_of(argv) for argv in scripted.argv["run"]] == ["services.api"]
