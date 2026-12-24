"""The final play holds every journey the story wrote or edited, also one the story's selection does not reach."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from coder.qa.test_flow import FOOTER, _Agent, _Book, _flow, _Stack, affected_report, book, lane, stack
from workhorse.pyflow.engine import RunEnv

__all__ = ["book", "lane", "stack"]

JOURNEYS = "services/api/proving/journeys.py"
COMMITTED = """
class KeptOne(Journey):
    def steps(self):
        yield Open.by(reader)


class ChangedOne(Journey):
    def steps(self):
        yield Open.by(reader)


class DroppedOne(Journey):
    def steps(self):
        yield Open.by(reader)
"""
AFTER_THE_BUILD = """
class KeptOne(Journey):
    def steps(self):
        yield Open.by(reader)


class ChangedOne(Journey):
    def steps(self):
        yield Shell.by(reader, words="export")


class AddedOne(Journey):
    def steps(self):
        yield Shell.by(reader, words="import")


class AddedPromise(Promise):
    def steps(self):
        yield Shell.by(reader, words="import")


class Helper:
    words = "import"
"""


def _played(argv: list[str]) -> list[str]:
    return [argv[at + 1] for at, word in enumerate(argv) if word == "--journey"]


def test_the_final_play_holds_the_journeys_the_story_wrote_or_edited(
    lane: Path,
    git: Callable[..., subprocess.CompletedProcess[str]],
    write: Callable[[Path, str], Path],
    book: Callable[..., _Book],
    stack: _Stack,
    env: Callable[..., RunEnv],
    drive_flow: Callable[..., Any],
) -> None:
    write(lane / JOURNEYS, COMMITTED)
    git(lane, "add", "-A")
    git(lane, "commit", "-qm", "chore: add the journeys")
    selected = affected_report(only=["ListX"], direct_only=["ListX"], direct_journeys=["AddedOne", "SelectedOne"])
    scripted = book(plans={"services.api": selected})

    agent = _Agent(lane)
    agent.build(JOURNEYS, AFTER_THE_BUILD, footer=FOOTER)

    drive_flow(_flow(), env(), agent)

    assert _played(scripted.argv["run"][0]) == ["AddedOne", "SelectedOne", "ChangedOne", "AddedPromise"], scripted.argv["run"]
