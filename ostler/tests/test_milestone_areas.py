from __future__ import annotations

from pathlib import Path

import pytest

from ostler import doctor, milestone_areas
from ostler.model import load

from conftest import keep_book_in_repo, milestones_root, write

MILESTONE = """---
type: milestone
title: Sign in
status: approved
---
# Sign in

## Epics

## Outcome

> R1. Let a person sign in.

## Release Boundary

One gate.

## Areas

- [Access](areas/access/area.md) lets a person in.

## Non-Goals

- No single sign-on.
"""
AREA = """# Access

## User Journeys

- [Sign in with a code](journeys/sign-in-with-a-code.md) lets a person in.

## Acceptance

- A person signs in.
"""
JOURNEY = """---
services: [area]
---
# Sign in with a code

A person types a code. They are in.
"""


def put(repo: Path, **changed: str | None) -> Path:
    folder = milestones_root(repo) / "0001-sign-in"
    pages = {
        "milestone": ("milestone.md", MILESTONE),
        "area": ("areas/access/area.md", AREA),
        "journey": ("areas/access/journeys/sign-in-with-a-code.md", JOURNEY),
    }
    for name, (path, text) in pages.items():
        held = changed.get(name, text)
        if held is not None:
            write(folder / path, held)
    keep_book_in_repo(repo)
    write(repo / "services/area/service.py", "")
    return folder


def findings(repo: Path) -> list:
    return [f for f in doctor.run(load(repo)).findings if f.code.startswith("milestone-") and f.code != "milestone-epics-section"]


def test_a_milestone_by_area_with_every_page_linked_has_no_finding(repo: Path):
    put(repo)

    assert findings(repo) == []


def test_each_journey_page_is_one_journey(repo: Path):
    [journey] = milestone_areas.journeys(put(repo))

    assert (journey.slug, journey.title, journey.services) == ("sign-in-with-a-code", "Sign in with a code", ("area",))
    assert journey.text == "A person types a code. They are in."


def test_a_milestone_with_no_area_keeps_its_journeys_under_one_heading(repo: Path):
    folder = milestones_root(repo) / "0001-old"
    write(folder / "milestone.md", "# Old\n\n## User Journeys\n\n### Pay a bill\n\n- services: `area`, web\n\nThey pay.\n")

    [journey] = milestone_areas.journeys(folder)

    assert (journey.slug, journey.text, journey.services) == ("pay-a-bill", "They pay.", ("area", "web"))


@pytest.mark.parametrize(("changed", "code", "page"), [
    ({"area": None, "journey": None}, "milestone-area-page", "milestone.md"),
    ({"area": None}, "milestone-area-page", "milestone.md"),
    ({"journey": None}, "milestone-area-page", "area.md"),
    ({"milestone": MILESTONE.replace("[Access](areas/access/area.md)", "Access")}, "milestone-page-unlinked", "milestone.md"),
    ({"area": AREA.replace("[Sign in with a code](journeys/sign-in-with-a-code.md)", "One")}, "milestone-page-unlinked", "area.md"),
    ({"area": AREA.split("## Acceptance")[0]}, "milestone-missing-section", "area.md"),
    ({"area": AREA + "\n## Open Decisions\n\n- which\n"}, "milestone-open-decisions", "area.md"),
    ({"journey": JOURNEY + "\n[gone](gone.md)\n"}, "milestone-dangling-link", "sign-in-with-a-code.md"),
    ({"journey": JOURNEY.replace("[area]", "[]")}, "milestone-journey-services", "sign-in-with-a-code.md"),
    ({"journey": JOURNEY.replace("[area]", "[nowhere]")}, "milestone-journey-services", "sign-in-with-a-code.md"),
])
def test_a_fault_of_one_page_is_found_on_that_page(repo: Path, changed: dict[str, str | None], code: str, page: str):
    put(repo, **changed)

    found = [f for f in findings(repo) if f.code == code]

    assert found and all(f.severity == "error" and f.path.endswith(page) for f in found)
