"""What a change of the code reaches, written for a play to select from."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from textwrap import dedent

import pytest

from servicebook_notes import CODE, git, opened, told

from ostler.book.cli import main

JOURNEYS = """
    from ostler.book import Journey
    from ..surface.api.notes import ListNotes

    class ReadThemBack(Journey):
        \"\"\"A writer reads back what they wrote.\"\"\"
        def steps(self):
            yield ListNotes.by()

    class LookAway(Journey):
        \"\"\"A writer reads nothing.\"\"\"
        def steps(self):
            yield from ()
    """


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    with opened(tmp_path, monkeypatch) as artifacts:
        journeys = artifacts / "services" / "desk" / "notes" / "proving" / "journeys.py"
        journeys.parent.mkdir(parents=True)
        journeys.write_text(dedent(JOURNEYS).lstrip("\n"), encoding="utf-8")
        yield artifacts


def changed(old: str, new: str) -> None:
    Path("app/notes.py").write_text(CODE.replace(old, new), encoding="utf-8")
    git(Path.cwd(), "commit", "-qam", "feat: change")


def written(out: Path) -> dict[str, object]:
    return json.loads((out / "notes-affected.json").read_text(encoding="utf-8"))


def test_a_change_selects_the_journeys_that_walk_over_what_it_reaches(
    root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    changed("return newest(2)", "return newest(3)")

    assert main(["affected", "services.desk.notes", "--app", ".", "--since", "HEAD~1", "--out", str(tmp_path / "out")]) == 0

    report = written(tmp_path / "out")
    assert (report["plan"], report["by_journey"]) == ("partial", ["ReadThemBack"])
    assert f"written: {tmp_path / 'out' / 'notes-affected.json'}" in told(capsys)


def test_a_change_no_declaration_names_asks_for_the_whole_book(root: Path, tmp_path: Path) -> None:
    changed("def fetch", "def lonely():\n    return 1\n\n\ndef fetch")

    assert main(["affected", "services.desk.notes", "--app", ".", "--since", "HEAD~1", "--out", str(tmp_path / "out")]) == 0

    report = written(tmp_path / "out")
    assert (report["plan"], report["owed"]) == ("whole", ["no declaration names app/notes.py::lonely"])
