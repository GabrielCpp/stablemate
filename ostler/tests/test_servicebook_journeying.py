"""A journey whose page lost a file to the machine's network has no verdict, so it is played again."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from servicebook_desk import BOOK, MODULE, Notes, alone, desk_stack, lay, served

from ostler.servicebook import words
from ostler.servicebook.browsing import Open
from ostler.servicebook.calls import NotThere
from ostler.servicebook.framing import misfit
from ostler.servicebook.journeying import REPLAYS, journey
from ostler.servicebook.judging import Failed
from ostler.servicebook.loading import Library
from ostler.servicebook.pages import Pages
from ostler.servicebook.play import Player
from ostler.servicebook.report import Report
from ostler.servicebook.seen import Sight
from ostler.servicebook.values import Mismatch, View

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


def played(root: Path, notes: Patchy, pages: Any = None, book_files: Mapping[str, str] = BOOK) -> Report:
    lay(root, book_files)
    with alone(), served(notes) as address:
        library = Library(root)
        book = library.book(MODULE)
        report = Report(book.module, "local", lambda _: None)
        player = Player(library, desk_stack(root, address), report)
        player.losses, player.pages = notes.losses, pages
        if pages is not None:
            pages.player = player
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


def test_a_replay_starts_with_nobody_signed_in(tmp_path: Path) -> None:
    notes = Patchy(fails=1)
    closed_after: list[int] = []
    report = played(tmp_path, notes, SimpleNamespace(clear=lambda: closed_after.append(notes.calls)))

    assert report.findings == [], report.text()
    assert closed_after == [1]


def test_a_journey_that_passes_keeps_its_windows(tmp_path: Path) -> None:
    closed: list[bool] = []
    played(tmp_path, Patchy(), SimpleNamespace(clear=lambda: closed.append(True)))

    assert closed == []


def test_a_closed_window_still_tells_the_calls_it_made() -> None:
    pages = Pages(cast(Any, None))
    left: list[str] = []
    asked = [("GET", "/notes")]
    pages.open_for[1] = Open(SimpleNamespace(close=lambda: left.append("closed")), None, asked=asked)
    heard: list[Any] = []
    pages.calls = cast(Any, SimpleNamespace(unstated=[], settle=lambda windows: heard.extend(each.asked for each in windows)))
    pages.clear()

    assert left == ["closed"]
    assert pages.open_for == {}
    assert list(pages.undeclared(cast(Any, None))) == []
    assert heard == [asked]


DESK = BOOK | {"notes.py": """
    from ostler.book import Interaction, Journey, Part, Screen, Shows
    from .model import writer

    class Desk(Screen):
        \"\"\"Where a writer keeps notes.\"\"\"
        path = "/"
        save = Part("button", "Save")
        source = "app/notes.py::listed"

    class PressSave(Interaction):
        \"\"\"A writer presses Save.\"\"\"
        on = Desk
        touches = Desk.save
        source = "app/notes.py::add"
        def result(self):
            return Shows(Desk.save)

    class SavesTwice(Journey):
        \"\"\"A writer saves twice.\"\"\"
        def steps(self):
            yield PressSave.by(writer)
            yield PressSave.by(writer)
    """}


class Strayed:
    """Pages where every press ends on what the test says the app did instead."""

    def __init__(self, fault: Mismatch) -> None:
        self.player: Any = None
        self.fault, self.presses = fault, 0

    def perform(self, of: Any, actor: Any, sends: Any) -> View:
        self.presses += 1
        failed = Failed(of.__name__, "as writer", self.fault, str(of.source))
        failed.view = View(None, "")
        failed.view.seen = Sight([])
        return self.player.past(failed)


@pytest.mark.parametrize(("fault", "presses"), [(Mismatch("shows a list", "showed none"), 2), (NotThere("goes on", "stayed"), 1)])
def test_a_journey_goes_on_past_a_page_that_reads_otherwise_and_stops_where_the_app_went_elsewhere(
    tmp_path: Path, fault: Mismatch, presses: int
) -> None:
    pages = Strayed(fault)
    report = played(tmp_path, Patchy(), pages, DESK)

    assert pages.presses == presses
    assert len(report.findings) == 1, report.text()
    assert report.counts == {"journeys": [0, 1]}


def test_everything_a_page_shows_otherwise_is_told_at_once() -> None:
    due, extra = [words.Part("button", "Save"), words.Part("link", "Help")], words.Part("heading", "Old")
    wrong = misfit([extra], due, [], "a page", ['button "New"'])

    assert wrong is not None
    assert wrong.book == 'shows button "Save", link "Help", and leaves out heading "Old" here, and names no button "New"'
