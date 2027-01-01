"""One pass hands the builder everything that is red, so a story with three defects takes one repair and not three."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from workhorse.pyflow.engine import RunEnv

from coder.qa.test_flow import WEB_CHANGED, _add_web_book, _Agent, _Book, _flow, affected_report, book, lane, stack

__all__ = ["book", "lane", "stack"]

Drive = Callable[..., Any]
pytestmark = pytest.mark.usefixtures("stack")


@pytest.fixture
def two_services(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    env: Callable[..., RunEnv],
    drive_flow: Drive,
) -> Drive:
    """A story whose diff touches the books of `api` and `web`, driven through one pass."""
    _add_web_book(lane, git, write)

    def drive(**scripted: Any) -> tuple[Any, _Book]:
        held = book(changed={"services.web": WEB_CHANGED}, **scripted)
        return drive_flow(_flow(), env(), _Agent(lane)), held

    return drive


def test_code_no_book_names_does_not_hide_a_red_happy_path(two_services: Drive) -> None:
    uncovered = affected_report(only=["AddTodo"], uncovered=[{"path": "src/api.py", "function": "build"}])

    result, scripted = two_services(plans={"services.api": uncovered}, run=(1,))

    assert result.status == "refix", result
    named, *played = result.problems
    assert "ostler book affected services.api" in named and "`src/api.py::build`" in named, named
    assert len(played) == 2 and all("ostler book run" in item for item in played), played
    assert len(scripted.argv["run"]) == 2, scripted.argv["run"]


def test_a_book_that_does_not_build_does_not_hide_what_the_other_book_lacks(two_services: Drive) -> None:
    uncovered = affected_report(uncovered=[{"path": "web/page.tsx", "function": "Home"}])

    result, scripted = two_services(check=(2, 0), plans={"services.web": uncovered})

    assert result.status == "refix", result
    broken, lacking = result.problems
    assert "ostler book check services.api" in broken and "`web/page.tsx::Home`" in lacking, result.problems
    assert scripted.argv["run"] == [], scripted.argv["run"]
