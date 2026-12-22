"""A journey whose page lost a file to the machine's network has no verdict, so it is played again."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from servicebook_desk import BOOK, MODULE, Notes, alone, desk_stack, lay, served

from ostler.servicebook import words
from ostler.servicebook.journeying import REPLAYS, journey
from ostler.servicebook.loading import Library
from ostler.servicebook.play import Player
from ostler.servicebook.report import Report

LOST = "GET /assets/menu.js"


@dataclass
class Patchy(Notes):
    """A service that fails its first calls, each time with or without the network moving."""

    fails: int = 0
    drops: bool = True
    losses: list[str] = field(default_factory=list)
    calls: int = 0

    def add(self, sent: dict[str, Any]) -> tuple[int, Any]:
        self.calls += 1
        if self.calls > self.fails:
            return super().add(sent)
        if self.drops:
            self.losses.append(LOST)
        return 500, "broken"


def played(root: Path, notes: Patchy) -> Report:
    lay(root, BOOK)
    with alone(), served(notes) as address:
        library = Library(root)
        book = library.book(MODULE)
        report = Report(book.module, "local", lambda _: None)
        player = Player(library, desk_stack(root, address), report)
        player.losses = notes.losses
        for each in book.of(words.Journey):
            journey(player, each, "journeys")
        return report


def test_a_journey_that_lost_a_file_is_played_again_and_judged_on_that_play(tmp_path: Path) -> None:
    notes = Patchy(fails=1)
    report = played(tmp_path, notes)

    assert report.findings == [], report.text()
    assert report.counts == {"journeys": [1, 1]}
    assert notes.calls == 2
    assert [LOST in each for each in report.notes] == [True]


def test_a_journey_that_keeps_losing_files_is_reported_once_after_the_last_play(tmp_path: Path) -> None:
    notes = Patchy(fails=100)
    report = played(tmp_path, notes)

    assert notes.calls == REPLAYS + 1
    assert len(report.findings) == 1, report.text()
    assert report.counts == {"journeys": [0, 1]}


@pytest.mark.parametrize("earlier", [[], [LOST]])
def test_a_failure_with_no_file_lost_in_that_journey_is_reported_at_once(tmp_path: Path, earlier: list[str]) -> None:
    notes = Patchy(fails=1, drops=False, losses=earlier)
    report = played(tmp_path, notes)

    assert notes.calls == 1
    assert len(report.findings) == 1, report.text()
    assert report.notes == []


def test_a_loss_that_harmed_nothing_plays_the_journey_once(tmp_path: Path) -> None:
    class Harmless(Patchy):
        def add(self, sent: dict[str, Any]) -> tuple[int, Any]:
            self.losses.append(LOST)
            return super().add(sent)

    notes = Harmless()
    report = played(tmp_path, notes)

    assert (notes.calls, report.findings, report.notes) == (1, [], [])
