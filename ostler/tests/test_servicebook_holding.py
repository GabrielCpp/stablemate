"""A held call let go while its service is stopped reaches nobody, whatever a gateway says in the service's name."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from servicebook_desk import DeskStack, Notes
from test_servicebook_web import PAGE, WEB, play, told

FAILS = """
        class ComposeRefused(Compose):
            \"\"\"The form once the note was not kept.\"\"\"
            def result(self):
                return Shows(Compose.title, Compose.text, Compose.keep, Compose.refused)
"""
STOPPED = {
    "proving/stopped.py": """
        from ostler.book import Journey
        from ostler.servicebook import hold, release, start, stop, until
        from ..model import writer
        from ..surface.api.notes import AddNote
        from ..surface.web.notes import Compose, ComposeRefused, KeepItWhileTheApiIsSlow

        class KeepOneWhileTheApiStops(Journey):
            \"\"\"A writer keeps a note, and the API stops before it answers.\"\"\"
            def steps(self):
                yield Compose.by(writer)
                yield hold(AddNote)
                yield KeepItWhileTheApiIsSlow.by(writer, text="{text}")
                STOP
                yield release(AddNote)
                yield until(ComposeRefused.by(writer), lambda page: page.seen.has("alert", "Not kept"), within="5 seconds")
                START
        """,
}


class Gateway(Notes):
    """The notes behind a gateway, which answers 502 while they are stopped."""

    stopped = True

    def add(self, sent: dict[str, Any]) -> Any:
        return (502, "<h1>Bad gateway</h1>") if self.stopped else super().add(sent)


@pytest.mark.parametrize(("stops", "expected"), [(True, []), (False, ["AddNote"])], ids=["stopped", "answers 502 while it runs"])
def test_a_call_let_go_to_a_stopped_service_is_lost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stops: bool, expected: list[str]
) -> None:
    ends = ('yield stop("api")', 'yield start("api")') if stops else ("pass", "pass")
    journey = STOPPED["proving/stopped.py"].replace("STOP\n", f"{ends[0]}\n").replace("START\n", f"{ends[1]}\n")
    monkeypatch.setitem(WEB, "proving/stopped.py", journey)
    monkeypatch.setitem(WEB, "surface/web/notes.py", WEB["surface/web/notes.py"].rstrip() + "\n" + FAILS)
    monkeypatch.setattr(DeskStack, "stop", lambda *_: None)
    monkeypatch.setattr(DeskStack, "start", lambda *_: None)

    report = play(tmp_path, monkeypatch, Gateway(), journeys=("KeepOneWhileTheApiStops",))

    assert [element for element, _ in told(report)] == expected, report.text()


def test_a_call_a_page_makes_after_a_pause_is_waited_for_before_it_is_let_go(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asks = "const said = await fetch("
    assert asks in PAGE
    pauses = PAGE.replace(asks, "await new Promise(go => setTimeout(go, 1500))\n    " + asks)
    monkeypatch.setattr("test_servicebook_web.PAGE", pauses)
    notes = Notes()

    report = play(tmp_path, monkeypatch, notes, journeys=("KeepOneSlowly",))

    assert told(report) == [], report.text()
    assert len(notes.kept) == 1
