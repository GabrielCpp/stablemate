"""The places a story delivers: read, refused when they lead nowhere, and held against the pages a milestone links."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from ostler import deliveries, doctor
from ostler.cli import main
from ostler.model import load

from conftest import keep_book_in_repo, milestones_root, present, write

MANUAL = "services/systems/desk/manuals/notes.md"
PAGE = "services/systems/desk/note.md"
CASE = "services/systems/desk/manuals/notes#U1"
ITEM = "services/systems/desk/note#archivenote"
MANUAL_TEXT = """# Notes

## Use cases

### U1. A writer keeps a note

1. Add the note.
2. List the notes.
3. Archive the note.

Result: the note is kept.
"""
PAGE_TEXT = """# Note

A note is one line a writer keeps.

## Feature

The writer sees each note once.

## Contract

### `archive(note)`

Hides the note.

#### Failure modes

- When the note is gone: nothing changes.

### `share(note)`

Shows the note to another writer.

## Never knows

The writer's mail.
"""


@pytest.fixture
def desk(repo: Path) -> Path:
    keep_book_in_repo(repo)
    write(repo / MANUAL, MANUAL_TEXT)
    write(repo / PAGE, PAGE_TEXT)
    return repo


def say(repo: Path, slug: str, *entries: str, status: str = "Not started") -> None:
    story_md = present(present(load(repo).story_by_slug(slug))[1].story_md)
    head, body = story_md.read_text(encoding="utf-8").removeprefix("---\n").split("\n---\n", 1)
    kept = [line for line in head.splitlines() if not line.startswith(("delivers:", "status:"))]
    story_md.write_text("\n".join(
        ["---", *kept, f"status: {status}", f"delivers: {json.dumps(list(entries))}", "---", body]), encoding="utf-8")


def refused(repo: Path) -> list[tuple[str, str]]:
    found = doctor.run(load(repo)).findings
    return [(each.code, each.message) for each in found if each.code in ("unknown-delivery", "step-delivered-twice")]


def milestone(repo: Path) -> deliveries.Milestone:
    folder = milestones_root(repo) / "0001-notes"
    up = os.path.relpath(repo, folder)
    write(folder / "milestone.md", f"---\ntype: milestone\nid: t-m1\nstatus: approved\n---\n# Notes\n\n[Notes]({up}/{MANUAL}) [Note]({up}/{PAGE})\n")
    return present(load(repo).milestone_by_name("0001-notes"))


def left(repo: Path) -> list[str]:
    found = milestone(repo)
    return [str(place) for place in deliveries.gaps(load(repo), found)]


def test_entries_that_lead_somewhere_pass(desk: Path) -> None:
    say(desk, "01-foo", f"{CASE} steps 1-2", ITEM, "services/systems/desk/note.md#feature")

    assert refused(desk) == []


@pytest.mark.parametrize(("entry", "why"), [
    ("services/systems/desk/manuals/gone#U1", "names no page"),
    ("services/systems/desk/manuals/notes#U9", "names no use case or section"),
    ("services/systems/desk/manuals/notes#u1-a-writer-keeps-a-note", "names no use case or section"),
    (f"{CASE} steps 2-4", "names a step its use case lacks, which has steps 1-3"),
    (f"{CASE} steps 3-2", "names a step its use case lacks"),
    (f"{ITEM} step 1", "only a use case has steps"),
    ("the note page", "is not written as"),
])
def test_an_entry_that_leads_nowhere_is_refused_by_name(desk: Path, entry: str, why: str) -> None:
    say(desk, "01-foo", entry)

    ((code, message),) = refused(desk)

    assert code == "unknown-delivery"
    assert f"`{entry}`" in message and why in message


def test_a_done_story_may_name_a_place_that_has_since_gone(desk: Path) -> None:
    say(desk, "01-foo", "services/systems/desk/manuals/gone#U1", status="QA passed")

    assert refused(desk) == []


def test_two_open_stories_never_deliver_one_step(desk: Path) -> None:
    say(desk, "01-foo", f"{CASE} steps 1-2")
    say(desk, "01-bar", f"{CASE} steps 2-3")

    ((code, message),) = refused(desk)

    assert code == "step-delivered-twice"
    assert message.endswith(f"both deliver {CASE} step 2")


def test_two_open_stories_may_share_a_section(desk: Path) -> None:
    say(desk, "01-foo", ITEM)
    say(desk, "01-bar", ITEM)

    assert refused(desk) == []


def test_silence_is_a_fault_and_an_empty_list_is_not(desk: Path) -> None:
    assert "`delivers:` list" in deliveries.faults({"lines": ["R1"]}, desk)[0]
    assert deliveries.faults({"delivers": []}, desk) == []
    assert "names no page" in deliveries.faults({"delivers": ["services/systems/desk/gone#U1"]}, desk)[0]


def test_code_with_no_design_page_owes_no_list(repo: Path) -> None:
    keep_book_in_repo(repo)

    assert deliveries.faults({"lines": ["R1"]}, repo) == []


def test_every_promise_of_a_linked_page_is_a_gap_until_a_story_delivers_it(desk: Path) -> None:
    assert left(desk) == [
        f"{CASE} steps 1-3", "services/systems/desk/note#feature", ITEM, "services/systems/desk/note#sharenote"]

    say(desk, "01-foo", f"{CASE} step 2", ITEM, status="QA passed")
    say(desk, "01-bar", "services/systems/desk/note#feature")

    assert left(desk) == [f"{CASE} step 1", f"{CASE} step 3", "services/systems/desk/note#sharenote"]


def test_a_section_delivers_every_section_under_it(desk: Path) -> None:
    say(desk, "01-foo", "services/systems/desk/note#contract")

    assert left(desk) == [f"{CASE} steps 1-3", "services/systems/desk/note#feature"]


def test_the_command_lists_a_gap_with_no_story(desk: Path, capsys: pytest.CaptureFixture[str]) -> None:
    say(desk, "01-foo", f"{CASE} steps 1-3", ITEM)
    milestone(desk)

    assert main(["-C", str(desk), "system-design", "gaps", "0001-notes"]) == 0

    assert "services/systems/desk/note#sharenote: no story delivers it" in capsys.readouterr().out.splitlines()


def status(repo: Path, capsys: pytest.CaptureFixture[str], words: str, anchor: str) -> str:
    capsys.readouterr()
    assert main(["-C", str(repo), "search", words, "--root", "manuals,systems", "--json"]) == 0
    return next(hit.get("status", "") for hit in json.loads(capsys.readouterr().out) if hit["anchor"] == anchor)


def test_a_search_says_planned_while_an_open_story_names_the_place(desk: Path, capsys: pytest.CaptureFixture[str]) -> None:
    say(desk, "01-foo", f"{CASE} steps 2-3", ITEM)

    assert status(desk, capsys, "writer keeps a note", "U1").startswith("status: planned, steps 2-3 by story t-01foo")
    assert status(desk, capsys, "archive hides the note", "archivenote").startswith("status: planned, by story t-01foo")


def test_a_search_says_today_once_the_stories_that_name_every_step_are_done(desk: Path, capsys: pytest.CaptureFixture[str]) -> None:
    say(desk, "01-foo", f"{CASE} steps 1-2", status="QA passed")
    assert "no test plays" in status(desk, capsys, "writer keeps a note", "U1")

    say(desk, "01-bar", f"{CASE} step 3", ITEM, status="QA passed")

    assert status(desk, capsys, "writer keeps a note", "U1").startswith("status: today, delivered by story t-01foo")
    assert status(desk, capsys, "archive hides the note", "archivenote").startswith("status: today, delivered by story t-01bar")


def test_a_design_place_no_story_names_carries_no_status(desk: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert status(desk, capsys, "archive hides the note", "archivenote") == ""


def test_a_story_is_told_what_other_open_stories_deliver_on_its_pages(desk: Path) -> None:
    say(desk, "01-foo", f"{CASE} steps 1-2")
    say(desk, "01-bar", f"{CASE} step 3", ITEM)
    graph = load(desk)
    mine, other = (present(graph.story_by_slug(slug))[1] for slug in ("01-foo", "01-bar"))

    assert deliveries.beside(graph, mine.eid) == [f"{CASE} step 3: story {other.eid} ({other.title})"]


def test_a_done_story_is_no_longer_waited_for(desk: Path) -> None:
    say(desk, "01-foo", f"{CASE} steps 1-2")
    say(desk, "01-bar", f"{CASE} step 3", status="QA passed")
    graph = load(desk)

    assert deliveries.beside(graph, present(graph.story_by_slug("01-foo"))[1].eid) == []
