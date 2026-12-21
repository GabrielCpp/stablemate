"""A step of a manual that a milestone still has to deliver is told apart from a bug of the app."""

from __future__ import annotations

from pathlib import Path

import pytest
from servicebook_desk import MODULE, Notes, alone
from test_servicebook_scenarios import SCENARIO, opened, play, root

from ostler.servicebook.scenarios import faults

__all__ = ["root"]

MILESTONE = "products/desk/milestones/0002-lists"
LATER = SCENARIO.partition('            yield step("List')[0] + f'            yield step("List the notes. The note is there.", due="{MILESTONE}")\n'


def milestone(root: Path, status: str) -> None:
    page = root / MILESTONE / "milestone.md"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(f"---\nid: DESK-1\nstatus: {status}\n---\n\n# Lists\n", encoding="utf-8")


def test_a_step_a_milestone_will_deliver_is_told_apart_from_a_bug(root: Path) -> None:
    milestone(root, "authored")
    library = opened(root, LATER)
    assert list(faults(library, library.book(MODULE))) == []
    with alone():
        report = play(root, Notes(), LATER)

    assert report.findings == [], report.text()
    assert "scenarios" not in report.counts
    assert f"due later: 1 scenario\n    NotesU1, step 2 waits on {MILESTONE}" in report.text()


def test_a_bug_before_a_step_that_is_due_is_still_found(root: Path) -> None:
    milestone(root, "authored")

    report = play(root, Notes(), LATER.replace('note.text == "buy milk"', 'note.text == "buy bread"'))

    assert [each.kind for each in report.findings] == ["Bug"]
    assert "due later" not in report.text()


@pytest.mark.parametrize(("status", "part"), [
    ("", "no milestone is there"), ("delivered", "is delivered"), ("superseded", "is superseded"),
])
def test_a_step_waits_on_no_milestone_that_is_over(root: Path, status: str, part: str) -> None:
    if status:
        milestone(root, status)
    library = opened(root, LATER)

    (fault,) = faults(library, library.book(MODULE))

    assert fault.startswith(f"NotesU1, step 2 waits on {MILESTONE}")
    assert part in fault


def test_a_step_that_is_due_may_name_its_milestone_once_for_the_file(root: Path) -> None:
    milestone(root, "delivered")
    named = LATER.replace(f'due="{MILESTONE}"', "due=LISTS").replace("    class NotesU1", f'    LISTS = "{MILESTONE}"\n\n    class NotesU1')
    library = opened(root, named)

    (fault,) = faults(library, library.book(MODULE))

    assert "is delivered" in fault
