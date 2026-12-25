"""A story runs only when each service it names has a book."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from _epics import epics_root
from _milestones import write_design_page
from workhorse.pyflow.engine import RunEnv
from workhorse.pyflow.errors import WorkflowFailed

from coder.dev.fake_agent import FakeAgent
from coder.dev.story import make_dev


def test_a_story_naming_a_service_without_a_book_fails_before_any_turn(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    (docs / "services/web/service.py").unlink()
    agent = FakeAgent(workspace)

    with pytest.raises(WorkflowFailed) as refused:
        drive_flow(make_dev(docs), env(), agent)

    assert "`web` has no book" in str(refused.value) and "`api`" not in str(refused.value), refused.value
    assert agent.turns == [], agent.turns


def test_a_surface_book_under_a_service_is_a_book(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
    write: Callable[[Path, str], Path],
) -> None:
    (docs / "services/web/service.py").unlink()
    write(docs / "services/web/http/service.py", "SERVICE = 1\n")

    assert drive_flow(make_dev(docs), env(), FakeAgent(workspace)).status == "passed"


def test_a_service_named_with_a_hyphen_is_held_by_the_book_folder_an_import_can_name(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    (docs / "services/web").rename(docs / "services/web_app")
    story = next(epics_root().rglob("story.md"))
    lines = story.read_text(encoding="utf-8").splitlines(keepends=True)
    story.write_text(
        "".join("services: [api, web-app]\n" if line.startswith("services:") else line for line in lines), encoding="utf-8"
    )

    assert drive_flow(make_dev(docs), env(), FakeAgent(workspace)).status == "passed"


def test_a_story_that_never_said_its_services_fails_before_any_turn(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    story = next(epics_root().rglob("story.md"))
    kept = [line for line in story.read_text(encoding="utf-8").splitlines(keepends=True) if not line.startswith("services:")]
    story.write_text("".join(kept), encoding="utf-8")
    agent = FakeAgent(workspace)
    refused = env()

    with pytest.raises(WorkflowFailed, match="no `services:` list"):
        drive_flow(make_dev(docs), refused, agent)

    assert agent.turns == [], agent.turns
    assert not (refused.writer.run_dir / "checkpoint.json").exists(), "a resume would keep the refused story's old front matter"


def _deliver(entries: str) -> None:
    story = next(epics_root().rglob("story.md"))
    story.write_text(story.read_text(encoding="utf-8").replace("type: story\n", f"type: story\n{entries}\n", 1), encoding="utf-8")


def test_a_story_that_never_said_what_it_delivers_fails_before_any_turn(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    write_design_page(docs)
    agent = FakeAgent(workspace)

    with pytest.raises(WorkflowFailed, match="no `delivers:` list"):
        drive_flow(make_dev(docs), env(), agent)

    assert agent.turns == [], agent.turns


def test_the_builder_is_told_the_places_its_story_delivers(
    docs: Path,
    workspace: dict[str, Path],
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    place = f"{write_design_page(docs)}#signinemail"
    _deliver(f"delivers: ['{place}']")
    agent = FakeAgent(workspace)

    assert drive_flow(make_dev(docs), env(), agent).status == "passed"

    assert agent.args[0]["delivers"] == [place], agent.args[0]
