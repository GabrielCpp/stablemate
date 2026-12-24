"""A search gives each use case of a manual as a hit of its own, with whether the app keeps it."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from conftest import keep_book_in_repo, repository
from test_servicebook_due import LATER, milestone
from test_servicebook_scenarios import SCENARIO, manual, opened, root as book_root

from ostler.cli import main

__all__ = ["book_root"]

LACKING = SCENARIO.partition('            yield step("List')[0] + '            yield step("List the notes. The note is there.", missing="a list of notes")\n'
OTHER_WORDS = SCENARIO.replace("The note is there.", "The note shows.")


@pytest.fixture
def desk(book_root: Path) -> Iterator[Path]:
    keep_book_in_repo(repository(book_root))
    yield book_root


def found(root: Path, capsys: pytest.CaptureFixture[str], *asked: str) -> list[dict]:
    capsys.readouterr()
    assert main(["-C", str(root), "search", *asked, "--json"]) == 0
    return json.loads(capsys.readouterr().out)


def test_a_use_case_is_the_first_hit_of_its_own_words(desk: Path, capsys: pytest.CaptureFixture[str]) -> None:
    opened(desk)

    hit = found(desk, capsys, "writer who forgets things")[0]

    assert (hit["root"], hit["type"], hit["anchor"]) == ("manuals", "use-case", "U1")
    assert hit["path"] == "services/desk/systems/desk/manuals/notes.md"


def test_a_use_case_in_a_part_of_a_manual_is_a_hit_too(desk: Path, capsys: pytest.CaptureFixture[str]) -> None:
    opened(desk)
    whole = desk / "services" / "desk" / "systems" / "desk" / "manuals" / "notes.md"
    whole.with_suffix("").mkdir()
    whole.rename(whole.with_suffix("") / "writing.md")

    hit = found(desk, capsys, "writer who forgets things")[0]

    assert (hit["root"], hit["type"], hit["path"]) == ("manuals", "use-case", "services/desk/systems/desk/manuals/notes/writing.md")


@pytest.mark.parametrize(("scenario", "status"), [
    ("", "status: no test plays this use case"),
    (SCENARIO, "status: a test plays every step ("),
    (LACKING, "status: the app does not do step 2 yet, it lacks a list of notes; a test plays the steps before 2"),
    (LATER, "status: promised, not built: step 2 and on wait for products/desk/milestones/0002-lists"),
    (OTHER_WORDS, "status: unknown, because its test quotes other steps than the manual"),
])
def test_a_use_case_says_whether_the_app_keeps_it(
    desk: Path, capsys: pytest.CaptureFixture[str], scenario: str, status: str,
) -> None:
    milestone(desk, "authored")
    opened(desk, scenario)

    (hit,) = found(desk, capsys, "forgets things", "--kind", "use-case")

    assert hit["status"].startswith(status)


def test_a_step_that_waits_on_a_finished_milestone_is_not_called_promised(desk: Path, capsys: pytest.CaptureFixture[str]) -> None:
    milestone(desk, "delivered")
    opened(desk, LATER)

    (hit,) = found(desk, capsys, "forgets things", "--kind", "use-case")

    assert hit["status"].startswith("status: unknown from step 2")


def test_the_status_follows_an_edit_of_the_manual(desk: Path, capsys: pytest.CaptureFixture[str]) -> None:
    opened(desk)
    assert "plays every step" in found(desk, capsys, "forgets", "--kind", "use-case")[0]["status"]

    page = manual(desk)
    page.write_text(page.read_text().replace('Add the note "buy milk"', 'Add the note "buy bread"'))

    assert "quotes other steps" in found(desk, capsys, "forgets", "--kind", "use-case")[0]["status"]


def test_a_part_of_a_manual_with_no_use_case_is_still_found(desk: Path, capsys: pytest.CaptureFixture[str]) -> None:
    page = manual(desk)
    page.write_text(page.read_text() + "\n## Limits\n\nThe archive empties at midnight.\n")
    opened(desk)

    assert found(desk, capsys, "archive midnight")[0]["heading"] == "Notes > Limits"
