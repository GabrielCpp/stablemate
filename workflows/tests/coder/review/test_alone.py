"""A review a person starts: it asks nothing, says whether it finished, and keeps every comment in a file."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from workhorse.pyflow import WorkflowFailed
from workhorse.pyflow.engine import RunEnv
from workhorse_workflows.coder.qa.check import CHECK_FILE
from workhorse_workflows.coder.review.comments import COMMENTS_FILE
from workhorse_workflows.coder.review.review import Review
from workhorse_workflows.kit.paths import artifacts_root

from coder.qa.test_flow import (
    API_CHANGED, FOOTER, JUDGED, TEST_FILE, TEST_TEXT, _Agent, _Book, _defect, _review, _spec_dir, _Stack, _unmet, book, lane, stack,
)

__all__ = ["book", "lane", "stack"]

Git = Callable[..., subprocess.CompletedProcess[str]]
READ = {"status": "judged"}


class _BranchAgent(_Agent):
    """The checker of a branch: the same script, on the prompt that names no story."""

    def __call__(self, node: Any, ctx: Any, *args: Any, **kwargs: Any) -> Any:
        assert Path(node.prompt).stem == "review-branch", node.prompt
        node.prompt = "review/prompts/review.md"
        return super().__call__(node, ctx, *args, **kwargs)


@pytest.fixture
def topic(lane: Path, git: Git, book: Callable[..., _Book]) -> Path:
    """A branch past main, whose change reaches the book of `api`."""
    book(changed={"services.api": API_CHANGED})
    git(lane, "switch", "-q", "-c", "topic/links")
    return lane


def _branch_comments(repo: Path) -> str:
    (found,) = (artifacts_root() / "reviews").rglob(COMMENTS_FILE)
    assert found.parent.parent.parts[-2:] == ("topic", "links"), found
    return found.read_text(encoding="utf-8")


def _last(text: str) -> str:
    return text.strip().splitlines()[-1]


def test_a_branch_with_no_story_is_read_and_its_comments_are_kept_in_a_file(
    topic: Path, git: Git, stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO")
    defect = _defect(topic, breaks="rule", number=0) | {"rule": "The product page: an export holds every link."}
    remark = {"target": "acme/cli.py", "issue": "the name is vague", "category": "Style", "cause": "one letter"}
    agent = _BranchAgent(topic, READ | {"defects": [defect], "remarks": [remark]}, leaves={TEST_FILE: TEST_TEXT})

    result = drive_flow(Review(), env(), agent)

    text = _branch_comments(topic)
    assert [case.payload["summary"] for case in result.cases] == ["acme/cli.py:10: the rule 0 fails"], result
    assert "by a person." in next(line for line in text.splitlines() if "started" in line)
    assert text.index("the rule 0 fails") < text.index("the name is vague")
    assert "no criterion was judged" in text
    assert "finished. A failing test shows each defect: the rule 0 fails" in _last(text)
    assert TEST_FILE in git(topic, "show", "--stat", "--format=", "HEAD").stdout
    assert "Story:" not in git(topic, "log", "-1", "--format=%b").stdout
    assert stack.released == 1
    assert any("the rule 0 fails" in line and "review.md" in line for line in caplog.messages)


def test_a_story_reviewed_alone_leaves_the_record_of_its_own_review_as_it_was(
    topic: Path, stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    agent = _Agent(topic, built="")
    agent.build("services/api/journeys/added.py", footer=FOOTER)

    result = drive_flow(_review(delivery=False), env(), agent)

    assert result.status == "passed", result
    assert _last((_spec_dir() / COMMENTS_FILE).read_text()).endswith("finished, with no defect.")
    assert not (_spec_dir() / CHECK_FILE).exists()
    assert (_spec_dir() / "alone" / CHECK_FILE).is_file()


def test_an_app_that_does_not_come_up_is_said_and_the_change_is_read_anyway(
    topic: Path, stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    stack.ready = "no"
    agent = _BranchAgent(topic, READ)

    with pytest.raises(WorkflowFailed, match="not finished.*did not come up"):
        drive_flow(Review(), env(), agent)

    assert agent.args[0]["copies"] == []
    assert "not finished. The app did not come up" in _last(_branch_comments(topic))


def test_a_criterion_that_fails_with_no_test_ends_the_review_as_not_finished(
    topic: Path, stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    verdict = {"criterion": 1, "verdict": "unmet", "evidence": "no such option", "target": "acme/cli.py:10"}
    agent = _Agent(topic, JUDGED | {"verdicts": [verdict, JUDGED["verdicts"][1]]}, built="")
    agent.build("services/api/journeys/added.py", footer=FOOTER)

    with pytest.raises(WorkflowFailed, match="not finished"):
        drive_flow(_review(delivery=False), env(), agent)

    text = (_spec_dir() / COMMENTS_FILE).read_text()
    assert "Criteria not met or not observed" in text
    assert "the thing exists It is unmet: no such option" in text
    assert "ended: not finished" in _last(text)
    assert stack.released == 1


def test_a_product_file_that_changes_while_the_review_runs_ends_it(
    topic: Path, stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    agent = _BranchAgent(topic, READ, leaves={"src/app.py": "changed\n"})

    with pytest.raises(WorkflowFailed, match="src/app.py"):
        drive_flow(Review(), env(), agent)

    assert len(agent.calls) == 1


def test_a_start_no_branch_holds_is_refused_by_name(
    topic: Path, stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    agent = _BranchAgent(topic, READ)

    with pytest.raises(WorkflowFailed, match="feedface"):
        drive_flow(Review(since="feedface"), env(), agent)

    assert not agent.calls
    assert "not finished" in _last(_branch_comments(topic))


def test_a_branch_with_nothing_past_its_start_asks_for_one(
    topic: Path, stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    agent = _BranchAgent(topic, READ, built="")

    with pytest.raises(WorkflowFailed, match="since"):
        drive_flow(Review(), env(), agent)

    assert not agent.calls


def test_a_named_start_leaves_out_what_came_before_it(
    topic: Path, git: Git, stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    agent = _BranchAgent(topic, READ)
    start = git(topic, "rev-parse", "HEAD").stdout.strip()
    agent.build("src/later.py")

    drive_flow(Review(since=start), env(), agent)

    assert [repo["base"] for repo in agent.args[0]["repos"]] == [start]


def test_a_change_with_no_service_is_read_with_no_app(
    topic: Path, git: Git, stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    agent = _BranchAgent(topic, READ, built="")
    agent.build("notes/plan.txt")
    git(topic, "rm", "-rq", "services")
    git(topic, "commit", "-qm", "chore: drop the book")

    assert drive_flow(Review(), env(), agent).status == "passed"
    assert stack.targets == 0
    assert agent.args[0]["copies"] == []


def test_a_delivery_still_sends_a_defect_back(
    lane: Path, book: Callable[..., _Book], stack: _Stack, env: Callable[..., RunEnv], drive_flow: Callable[..., Any]
) -> None:
    book()
    result = drive_flow(_review(), env(), _unmet(lane))

    assert result.status == "refix", result
    assert "by the delivery of the story" in (_spec_dir() / COMMENTS_FILE).read_text()
