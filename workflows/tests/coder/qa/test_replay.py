"""The pass after a repair plays again only what the repair can have changed."""
from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from coder.qa.test_flow import lane
from workhorse_workflows.coder.qa import nodes
from workhorse_workflows.coder.qa.replay import replay

__all__ = ["lane"]

TITLES = ["AddOne", "ReadOne", "ShareOne"]
JOURNEYS = """from ..lists import Add, Read


class AddOne(Journey):
    def steps(self):
        yield Add.by()


class ReadOne(Journey):
    def steps(self):
        yield Read.by()


class ShareOne(Journey):
    def steps(self):
        yield Read.by()
"""
LISTS = "class Add(Endpoint):\n    code = 201\n\n\nclass Read(Endpoint):\n    code = 200\n"


class _Player:
    """`ostler book run` at the process edge: it writes the report of each journeys play, less the journeys it is told to fail."""

    def __init__(self) -> None:
        self.failing: set[str] = set()
        self.journeys: list[list[str]] = []
        self.skipped: list[list[str]] = []

    def __call__(self, argv: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        named = [value for flag, value in zip(argv, argv[1:]) if flag == "--journey"]
        if "--only" in argv:
            self.skipped.append([value for flag, value in zip(argv, argv[1:]) if flag == "--skip-journey"])
            return subprocess.CompletedProcess(argv, 0, "", "")
        self.journeys.append(named)
        module = argv[argv.index("run") + 1]
        lines = [f"# {module}", "", "counts", "", "## Passed", "", *(f"- {name}" for name in named if name not in self.failing)]
        lines += [line for name in named if name in self.failing for line in ("", f"## FAIL {name}")]
        out = Path(argv[argv.index("--out") + 1])
        out.mkdir(parents=True, exist_ok=True)
        (out / "api.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return subprocess.CompletedProcess(argv, int(bool(self.failing & set(named))), "", "")


@pytest.fixture
def player(lane: Path, git: Callable[..., Any], write: Callable[[Path, str], Path], monkeypatch: pytest.MonkeyPatch) -> _Player:
    write(lane / "services" / "api" / "lists.py", LISTS)
    write(lane / "services" / "api" / "journeys" / "existing.py", JOURNEYS)
    write(lane / "app.py", "LIMIT = 20\n")
    git(lane, "add", "-A")
    git(lane, "commit", "-qm", "chore: add the lists")
    played = _Player()
    monkeypatch.setattr(nodes, "run_tool", played)
    return played


@pytest.fixture
def play(lane: Path, player: _Player, tmp_path: Path) -> Callable[..., Any]:
    spec = tmp_path / "spec"
    spec.mkdir()

    def run(calls: tuple[str, ...] = ()) -> Any:
        return replay(logging.getLogger("t"), "api", list(calls), "copy", str(spec / "qa" / "book"), TITLES, str(spec), direct=True, repo_dir=str(lane))

    return run


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_a_repaired_journey_plays_again_beside_those_that_failed(lane: Path, player: _Player, play: Callable[..., Any], tmp_path: Path) -> None:
    player.failing = {"ReadOne"}
    assert play().exit_code == 1
    player.failing = set()
    _edit(lane / "services" / "api" / "lists.py", "code = 201", "code = 202")

    assert play().exit_code == 0

    assert player.journeys == [TITLES, ["AddOne", "ReadOne"]]
    kept = (tmp_path / "spec" / "qa" / "book" / "api-kept.md").read_text(encoding="utf-8")
    assert "- ShareOne" in kept and "- AddOne" not in kept and "## FAIL" not in kept


def test_a_shared_part_plays_every_journey_that_uses_it(lane: Path, player: _Player, play: Callable[..., Any]) -> None:
    play()
    _edit(lane / "services" / "api" / "lists.py", "code = 200", "code = 206")
    play()

    assert player.journeys[1] == ["ReadOne", "ShareOne"]


def _changed_code(lane: Path, _: Callable[..., Any]) -> None:
    _edit(lane / "app.py", "20", "50")


def _committed_code(lane: Path, git: Callable[..., Any]) -> None:
    _changed_code(lane, git)
    git(lane, "commit", "-qam", "fix: raise the limit")


def _new_code(lane: Path, _: Callable[..., Any]) -> None:
    (lane / "more.py").write_text("LIMIT = 50\n", encoding="utf-8")


def _hidden_use(lane: Path, _: Callable[..., Any]) -> None:
    _edit(lane / "services" / "api" / "journeys" / "existing.py", "from ..lists import Add, Read", "from services.api.lists import *")


@pytest.mark.parametrize("change", [_changed_code, _committed_code, _new_code, _hidden_use])
def test_changed_code_or_a_reach_nobody_can_tell_plays_every_journey(
    change: Callable[..., None], lane: Path, git: Callable[..., Any], player: _Player, play: Callable[..., Any], tmp_path: Path
) -> None:
    play()
    change(lane, git)
    play()

    assert player.journeys == [TITLES, TITLES]
    assert not (tmp_path / "spec" / "qa" / "book" / "api-kept.md").exists()


def test_a_book_commit_between_two_passes_is_no_change_of_the_code(lane: Path, git: Callable[..., Any], player: _Player, play: Callable[..., Any]) -> None:
    play()
    _edit(lane / "services" / "api" / "lists.py", "code = 201", "code = 202")
    git(lane, "commit", "-qam", "fix: correct the book")
    play()

    assert player.journeys == [TITLES, ["AddOne"]]


def test_the_calls_play_whatever_the_journeys_and_leave_the_kept_ones_out(player: _Player, play: Callable[..., Any]) -> None:
    play(("Add",))
    play(("Add",))

    assert player.journeys == [TITLES]
    assert player.skipped == [TITLES, TITLES]


def test_a_journey_that_failed_in_its_last_play_is_not_kept_on_an_older_pass(lane: Path, player: _Player, play: Callable[..., Any]) -> None:
    lists = lane / "services" / "api" / "lists.py"
    play()
    _edit(lists, "code = 201", "code = 202")
    player.failing = {"AddOne"}
    play()
    _edit(lists, "code = 202", "code = 201")
    play()

    assert player.journeys == [TITLES, ["AddOne"], ["AddOne"]]
