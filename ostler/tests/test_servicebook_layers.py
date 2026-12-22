"""A book's surface, business and state: what passes between them, and what a check refuses."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from servicebook_desk import MODULE, lay
from servicebook_notes import CASES, NEXT_DOOR, POST_BOX, TASKS, changed_in, opened, rows, told

from ostler.book.cli import main
from ostler.servicebook.cases import APART
from ostler.servicebook.routes import UNTESTED


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    with opened(tmp_path, monkeypatch) as artifacts:
        yield artifacts


def test_what_shared_code_did_shows_in_every_surface_whose_action_looked_at_it(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", MODULE]) == 0

    assert rows(told(capsys), "WriteNote") == [
        ["paper", "door", "key", "note", "what comes out"],
        ["at hand", "open", "at hand", "absent", "201; writes StoredNotes, kept"],
        ["at hand", "open", "at hand", "kept", "201"],
        ["at hand", "open", "put away", "absent", "201; writes Key, at hand; writes StoredNotes, kept"],
        ["at hand", "open", "put away", "kept", "201; writes Key, at hand"],
        ["at hand", "shut", "any", "any", "403, shut"],
        ["used up", "any", "any", "any", "507, no paper"],
    ]


def test_what_a_surface_did_inside_stays_out_of_the_one_that_asks_it(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lay(root, NEXT_DOOR)

    assert main(["cases", "services.desk.shelf"]) == 0
    assert "writes" not in capsys.readouterr().out


@pytest.mark.parametrize(("changed", "reached"), [
    ("StoredNotes", {"ListNotes", "WriteNote", "Copy"}),
    ("Drawer", {"ListNotes", "WriteNote", "Copy"}),
    ("Note", {"ListNotes", "WriteNote", "Copy"}),
])
def test_a_change_under_a_state_reaches_every_surface_above_it(
    root: Path, capsys: pytest.CaptureFixture[str], changed: str, reached: set[str]) -> None:
    assert main(["cases", "--changed", changed, "--app", "."]) == 0

    text = told(capsys)
    assert {part.split("  ")[0] for part in text.split("how each state")[0].strip().split("\n\n")} == reached


def test_the_cases_say_which_entry_point_of_any_book_brings_each_state_about(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lay(root, POST_BOX)

    assert main(["cases", MODULE]) == 0

    said = told(capsys).split("how each state gets there\n")[1].split("\n\n")[0].splitlines()
    assert said == [
        "  Key at hand: ListNotes of notes; or WriteNote of notes; or PostNote of tool, then WriteNote of notes",
        "  Key put away: where it starts",
        "  StoredNotes absent: where it starts",
        "  StoredNotes kept: WriteNote of notes; or PostNote of tool, then WriteNote of notes",
    ]


@pytest.mark.parametrize(("added", "way"), [
    ("Answer(201, id=Task.id)", "AddTask of tasks"),
    ("Answer(201)", "AddTask of tasks, then ListTasks of tasks"),
])
def test_a_call_gets_the_id_it_takes_from_the_answer_that_gives_one_of_the_same_record(
    root: Path, capsys: pytest.CaptureFixture[str], added: str, way: str) -> None:
    tasks = "../tasks/surface/api/tasks.py"
    lay(root, TASKS | {tasks: TASKS[tasks].replace("Answer(201, id=Task.id)", added)})

    assert main(["cases", "services.desk.tasks"]) == 0

    giver = way.split()[-3]
    text = told(capsys)
    assert text.split("how each state gets there\n")[1].split("\n\n")[0].splitlines() == [
        "  StoredTasks absent: where it starts",
        "  StoredTasks open: AddTask of tasks",
        f"  StoredTasks done: {way}, then EndTask of tasks with the Task.id of {giver}",
        "  StoredRemarks absent: where it starts",
        f"  StoredRemarks kept: {way}, then AddRemark of tasks with the Task.id of {giver}",
    ]
    assert "  Remark.id, taken by ReadRemark: given by AddRemark of tasks" in text


def test_check_refuses_the_id_of_another_record(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tasks = "../tasks/surface/api/tasks.py"
    lay(root, TASKS | {tasks: TASKS[tasks].replace('{"task": Task.id}', '{"task": Remark.id}', 1)})

    assert main(["check", "services.desk.tasks", "--app", "."]) == 1
    assert "EndTask takes Remark.id, and no state below it keeps a Remark" in capsys.readouterr().out


def test_explain_lists_every_surface_that_meets_a_state(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["explain", MODULE, "StoredNotes"]) == 0

    text = capsys.readouterr().out
    assert [line.split()[2] for line in text.splitlines() if line.startswith("  read by")] == ["ListNotes", "WriteNote", "Copy"]
    assert [line.split()[2] for line in text.splitlines() if line.startswith("  written by")] == ["WriteNote"]


@pytest.mark.parametrize(("file", "old", "new", "why"), [
    ("surface/api/notes.py", "added = From(AddNote)", "from ...state.notes import StoredNotes; added = From(StoredNotes)", "a surface takes an action"),
    ("surface/api/notes.py", 'takes = {"door": OpenDoor.door}', 'takes = {"paper": AddNote.paper}', "nothing below it declares"),
    ("state/notes.py", "where = Drawer", "where = None", "does not say where it is"),
    ("state/notes.py", 'permitted = ("absent", "kept")', "permitted = ()", "permits nothing"),
    ("business/notes.py", 'return Gives("no notes")', 'from ostler.book import Answer; return Answer(502, "no notes")', "an action gives a name"),
    ("business/notes.py", 'Writes(StoredNotes, "kept")', 'Writes(StoredNotes, "lost")', "does not permit"),
    ("business/notes.py", 'note == "kept"', 'note == "stored"', "stored"),
    ("surface/api/notes.py", 'read == "no notes"', 'read == "nothing"', "nothing"),
])
def test_check_refuses_a_layer_that_does_not_hold(
    root: Path, capsys: pytest.CaptureFixture[str], file: str, old: str, new: str, why: str) -> None:
    changed_in(root, file, old, new)

    assert main(["check", MODULE, "--app", "."]) == 1
    assert why in capsys.readouterr().out


def listed(capsys: pytest.CaptureFixture[str], surface: str) -> tuple[list[str], list[str]]:
    """The rows of one surface, those to test and those only described, without their gaps."""
    block = next(each for each in told(capsys).split("\n\n") if each.startswith(f"{surface}  "))
    tested, _, described = block.partition(APART)
    return [" ".join(line.split()) for line in tested.rstrip().splitlines()[2:]], [" ".join(line.split()) for line in described.splitlines()[1:]]


def test_a_case_only_a_failure_outside_brings_about_is_described_and_not_tested(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cases", MODULE]) == 0

    tested, described = listed(capsys, "ListNotes")
    assert described == ["open at hand unreachable 502, no notes", "open put away unreachable 502, no notes; writes Key, at hand"]
    assert len(tested) == 9


def test_what_a_place_outside_the_books_layers_gives_is_an_answer_or_a_failure(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    actions = CASES["business/notes.py"].replace("from ..state.notes", "from ..model import Drawer\n        from ..state.notes")
    lay(root, {"business/notes.py": actions.replace('OneOf("at hand", "used up", alone="what the desk has"', 'From(Drawer, "used up"')})

    assert main(["cases", MODULE]) == 0

    tested, described = listed(capsys, "WriteNote")
    assert described == ["used up any any any 507, no paper"]
    assert tested[0] == "answered open at hand absent 201; writes StoredNotes, kept"


@pytest.mark.parametrize(("starts", "away", "lost"), [
    ("", UNTESTED, UNTESTED),
    ('starts = "put away"', "where it starts", UNTESTED),
])
def test_a_condition_nothing_brings_about_is_described_unless_the_state_starts_there(
    root: Path, capsys: pytest.CaptureFixture[str], starts: str, away: str, lost: str) -> None:
    changed_in(root, "state/notes.py", 'permitted = ("at hand", "put away")', f'permitted = ("at hand", "put away", "lost")\n            {starts}')

    assert main(["cases", MODULE]) == 0

    text = told(capsys)
    assert f"  Key put away: {away}\n" in text
    assert f"  Key lost: {lost}\n" in text


def test_check_refuses_a_start_the_state_does_not_permit(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    changed_in(root, "state/notes.py", 'permitted = ("at hand", "put away")', 'permitted = ("at hand", "put away")\n            starts = "lost"')

    assert main(["check", MODULE, "--app", "."]) == 1
    assert "Key starts as 'lost', which it does not permit" in capsys.readouterr().out


def test_an_element_given_in_the_place_of_a_book_is_told_which_option_takes_it(
    root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lay(root, POST_BOX)

    assert main(["cases", "ListNotes"]) == 2

    said = capsys.readouterr()
    assert "not ListNotes: `--changed ListNotes` keeps the cases of one element" in said.out + said.err
