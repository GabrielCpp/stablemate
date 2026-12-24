"""Each use case of a manual is a scenario the book plays, and a failed one is a bug of the app."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from textwrap import dedent

import pytest

from servicebook_desk import BOOK, MODULE, Notes, alone, desk_stack, lay, served

from ostler.servicebook.commands import play_on
from ostler.servicebook.invariants import secrets_and_journeys
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.report import Report
from ostler.servicebook.scenarios import faults, read_manual, scenarios, use_cases
from ostler.servicebook.seen import Sight, read_snapshot

MANUAL = """
    # Notes

    ## Use cases

    U1. A writer who forgets things wants a note
    kept.

    1. Add the note "buy milk". ([add](../notes/add.md#add))
    2. List the notes. The note is
       there.

    Result: the note is kept.
    """
SCENARIO = """
    from ostler.book import Journey, step
    from ..model import writer
    from ..notes import AddNote, ListNotes

    class NotesU1(Journey):
        \"\"\"A writer who forgets things wants a note kept.\"\"\"
        manual = "systems/desk/manuals/notes.md#U1"
        def steps(self):
            yield step('Add the note "buy milk".')
            note = yield AddNote.by(writer, text="buy milk")
            assert note.text == "buy milk"
            yield step("List the notes. The note is there.")
            read = yield ListNotes.by(writer)
            assert note.id in [each.id for each in read.notes]
            yield step("Result: the note is kept.")
            again = yield ListNotes.by(writer)
            assert len(again.notes) > 0
    """


def manual(root: Path, text: str = MANUAL) -> Path:
    page = root / "services" / "desk" / "systems" / "desk" / "manuals" / "notes.md"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(dedent(text).lstrip("\n"), encoding="utf-8")
    return page


@pytest.fixture
def root(tmp_path: Path) -> Iterator[Path]:
    manual(tmp_path)
    with alone():
        yield tmp_path


def opened(root: Path, scenario: str = SCENARIO, book: dict[str, str] = BOOK) -> Library:
    lay(root, {**book, **({"proving/scenarios.py": scenario} if scenario else {})})
    return Library(root)


def play(root: Path, notes: Notes, scenario: str = SCENARIO, book: dict[str, str] = BOOK) -> Report:
    library = opened(root, scenario, book)
    with served(notes) as address:
        return play_on(desk_stack(root, address), library, library.book(MODULE), ())


@pytest.mark.parametrize("opening", ["U1. A reader wants news.", "## U1. A reader wants news.", "**K-U1.** A reader wants news."])
def test_a_use_case_is_read_in_each_way_a_manual_writes_it(tmp_path: Path, opening: str) -> None:
    page = manual(tmp_path, f"# News\n\n- [U1. A link](#u1)\n\n{opening}\n\n1. Open **News**.\n\n   It loads.\n2. Read.\n\nResult: they\nknow.\n\n## Rules\n\n1. Not a step.\n")

    (found,) = read_manual(page, "news.md")

    assert found.code in ("U1", "K-U1")
    assert found.wants == "A reader wants news."
    assert found.steps == ("Open **News**. It loads.", "Read.", "Result: they know.")


def test_a_step_broken_into_a_sublist_reads_as_the_same_words(tmp_path: Path) -> None:
    text = "## Use cases\n\n### Read\n\n#### U1. Read news\n\nA reader wants news.\n\n1. Open it.\n   - It loads ([open](a.md#open)).\n   - Sort it.\n     - The newest - by date - is first.\n2. Read.\n\n**Result:** they know.\n- It stays.\n\n### Write\n\nMore.\n"

    (found,) = read_manual(manual(tmp_path, text), "notes.md")

    assert found.steps == ("Open it. It loads. Sort it. The newest - by date - is first.", "Read.", "Result: they know. It stays.")


@pytest.mark.parametrize(("text", "part"), [
    ("## Use cases\n\nA reader opens the page.\n\n1. Open it.\n", "names none"),
    ("## Use cases\n\nU1. A reader opens the page.\n", "U1 has no numbered step"),
    ("U1. One.\n\n1. Go.\n\nU1. Two.\n\n1. Go.\n", "U1 twice"),
])
def test_a_manual_whose_use_cases_cannot_be_read_is_refused(tmp_path: Path, text: str, part: str) -> None:
    with pytest.raises(BookError, match=part):
        read_manual(manual(tmp_path, text), "notes.md")


def test_a_use_case_with_no_scenario_is_named_and_fails(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    library = opened(root, "")

    assert scenarios(library, library.book(MODULE)) == 1

    assert "U1 has no scenario: A writer who forgets things wants a note kept." in capsys.readouterr().out


def test_a_use_case_in_a_part_of_a_manual_needs_its_scenario(root: Path) -> None:
    library = opened(root)
    whole = root / "services" / "desk" / "systems" / "desk" / "manuals" / "notes.md"
    part = whole.with_suffix("") / "writing.md"
    part.parent.mkdir()
    part.write_text(whole.read_text(encoding="utf-8"), encoding="utf-8")
    whole.write_text("# Notes\n\n- [Writing](notes/writing.md)\n", encoding="utf-8")

    found, refused = use_cases(library, "desk")

    assert ([case.page for case in found], refused) == (["systems/desk/manuals/notes/writing.md"], [])


def test_a_use_case_a_scenario_plays_is_covered(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    library = opened(root)

    assert scenarios(library, library.book(MODULE)) == 0
    assert list(faults(library, library.book(MODULE))) == []
    assert "NotesU1" in capsys.readouterr().out


@pytest.mark.parametrize(("manual", "told"), [("systems/desk/manuals/notes.md#U1", 0), ("", 1)])
def test_only_a_scenario_reads_the_text_a_person_does(root: Path, manual: str, told: int) -> None:
    sees = SCENARIO.replace("assert note.id in [each.id for each in read.notes]", 'assert "buy milk" in read.text')
    text = sees.replace('assert note.text == "buy milk"', "").replace("systems/desk/manuals/notes.md#U1", manual)
    library = opened(root, text)

    assert len(list(secrets_and_journeys(library.book(MODULE)))) == told


def test_write_makes_one_scenario_a_use_case_and_none_of_them_passes_yet(root: Path) -> None:
    library = opened(root, "")
    assert scenarios(library, library.book(MODULE), write=True) == 1
    first = (root / "services/desk/notes/proving/scenarios.py").read_text(encoding="utf-8")

    with alone():
        again = Library(root)
        book = again.book(MODULE)
        found = list(faults(again, book))
        assert scenarios(again, book, write=True) == 1

    assert [each.partition(" shows ")[0] for each in found] == [f"NotesU1, step {n}" for n in (1, 2, 3)]
    assert (root / "services/desk/notes/proving/scenarios.py").read_text(encoding="utf-8") == first


@pytest.mark.parametrize(("old", "new", "part"), [
    ('assert note.text == "buy milk"', "pass", "step 1 shows nothing"),
    ('assert note.text == "buy milk"', "assert True", "step 1 shows nothing"),
    ("assert len(again.notes) > 0", "for each in again.notes:\n                assert each.id", "step 3 shows nothing"),
    ("The note is there.", "The note is gone.", "step 2 reads"),
    ('yield step("Result: the note is kept.")', "pass", "leaves out step 3"),
    ("notes.md#U1", "notes.md#U9", "no manual has that use case"),
])
def test_a_scenario_that_does_not_prove_its_manual_is_a_fault(root: Path, old: str, new: str, part: str) -> None:
    assert old in SCENARIO
    library = opened(root, SCENARIO.replace(old, new))

    found = list(faults(library, library.book(MODULE)))

    assert any(part in each for each in found), found


def test_a_count_of_the_calls_shows_a_step(root: Path) -> None:
    counted = SCENARIO.replace('assert note.text == "buy milk"', "yield asked(AddNote)")
    library = opened(root, counted.replace("import Journey, step", "import Journey, step\n    from ostler.servicebook import asked"))

    assert list(faults(library, library.book(MODULE))) == []


def test_an_edited_manual_is_a_fault_of_the_scenario(root: Path) -> None:
    manual(root, MANUAL.replace("The note is\n       there.", "The newest note is\n       first."))
    library = opened(root)

    assert ["step 2 reads" in each for each in faults(library, library.book(MODULE))] == [True]


def test_a_scenario_of_a_sound_app_plays_green(root: Path) -> None:
    report = play(root, Notes())

    assert report.findings == [], report.text()
    assert report.counts["scenarios"] == [1, 1]


ORDERED = """
    from ostler.book import Journey, step
    from ..model import writer
    from ..notes import AddNote, ListNotes

    class NotesU1(Journey):
        \"\"\"A writer wants the latest note at hand.\"\"\"
        manual = "systems/desk/manuals/notes.md#U1"
        def steps(self):
            yield step("Add two notes.")
            old = yield AddNote.by(writer, text="buy milk")
            new = yield AddNote.by(writer, text="buy bread")
            assert new.id != old.id
            yield step("Result: the newest note is first.")
            read = yield ListNotes.by(writer)
            ids = [each.id for each in read.notes]
            assert ids.index(new.id) < ids.index(old.id)
    """


def test_a_scenario_finds_the_bug_its_book_agrees_with(root: Path) -> None:
    manual(root, "U1. A writer wants the latest note at hand.\n\n1. Add two notes.\n\nResult: the newest note is first.\n")
    with alone():
        silent = play(root, Notes(), "")
    assert silent.findings == [], silent.text()

    report = play(root, Notes(), ORDERED)

    (bug,) = report.findings
    assert (bug.kind, bug.element) == ("Bug", "NotesU1")
    assert bug.where == "systems/desk/manuals/notes.md#U1, step 2"
    assert bug.book == "Result: the newest note is first."
    assert "did not hold; " in bug.service
    assert "ids = " in bug.service
    assert "new.id = " in bug.service
    assert "app bugs: 1 of 1 findings" in report.text()


def test_a_step_the_app_has_no_way_to_do_is_a_bug_and_never_green(root: Path) -> None:
    gone = SCENARIO.partition('            yield step("List')[0] + '            yield step("List the notes. The note is there.", missing="the page has no list")\n'

    library = opened(root, gone)
    assert list(faults(library, library.book(MODULE))) == []
    with alone():
        report = play(root, Notes(), gone)

    (bug,) = report.findings
    assert (bug.kind, bug.service) == ("Bug", "the page has no list")


def test_a_play_names_the_use_cases_nothing_plays(root: Path) -> None:
    report = play(root, Notes(), "")

    assert any("notes.md: U1 has no scenario" in note for note in report.notes), report.notes


def test_a_scenario_reads_what_the_page_shows() -> None:
    page = Sight([each for item in read_snapshot(dedent("""
        - heading "Events" [level=1]
        - textbox "Filter": late
        - table "Events":
          - rowgroup:
            - row "Type Source":
              - columnheader "Type"
              - columnheader "Source"
          - rowgroup:
            - row "OrderPlaced orders":
              - cell "OrderPlaced"
              - cell "orders"
        - paragraph: 1 event
        """)) for each in item.all()])

    assert page.rows == [{"Type": "OrderPlaced", "Source": "orders"}]
    assert page.has("heading", "Events") and not page.has("alert")
    assert page.value("textbox", "Filter") == "late"
    assert "1 event" in page.text
    assert page.names("columnheader") == ["Type", "Source"]
    assert page.names("button") == []


def test_a_scenario_reads_what_a_field_with_a_placeholder_holds() -> None:
    page = Sight(read_snapshot(dedent("""
        - textbox "Telephone":
          - /placeholder: xxx-xxx-xxxx
          - text: 418-555-0177
        """)))

    assert page.value("textbox", "Telephone") == "418-555-0177"
    assert page.text == "Telephone\n418-555-0177"


def test_a_flag_a_scenario_turns_on_is_off_again_after_it(root: Path) -> None:
    flagged = SCENARIO.replace("import Journey, step", "import Flag, Journey, step, turned").replace(
        "    class NotesU1", '    loud = Flag("loud", turned_by=lambda key, person, on: AddNote.by(writer, text=f"{key} {on}"))\n\n    class NotesU1'
    ).replace("            note = yield", "            yield turned(loud, writer)\n            note = yield")
    notes = Notes()

    report = play(root, notes, flagged)

    assert report.findings == []
    assert [each["text"] for each in notes.kept if each["text"].startswith("loud")] == ["loud True", "loud False"]


def test_a_scenario_judges_the_app_by_its_manual_where_the_book_disagrees_too(root: Path) -> None:
    manual(root, "U1. A writer wants the latest note at hand.\n\n1. Add two notes.\n\nResult: the newest note is first.\n")

    report = play(root, Notes(extra={"mood": "glad"}), ORDERED)

    assert "AddNote" in {each.element for each in report.findings if each.kind != "Bug"}
    (bug,) = [each for each in report.findings if each.kind == "Bug"]
    assert bug.book == "Result: the newest note is first."
    assert "app bugs: 1 of " in report.text()


def test_a_scenario_whose_manual_holds_is_not_ok_while_the_book_disagrees(root: Path) -> None:
    report = play(root, Notes(extra={"mood": "glad"}))

    assert "Bug" not in {each.kind for each in report.findings}
    assert [each.element for each in report.findings if "NotesU1" in each.where] == ["ListNotes"]
    assert report.counts["scenarios"] == [0, 1]


def test_only_a_scenario_goes_past_an_answer_the_book_does_not_give(root: Path) -> None:
    report = play(root, Notes(extra={"mood": "glad"}), SCENARIO.replace('        manual = "systems/desk/manuals/notes.md#U1"\n', ""))

    assert report.findings
    assert not [each for each in report.findings if each.element == "ListNotes" and "NotesU1" in each.where]


def test_a_step_that_reads_what_the_apps_own_answer_lacks_is_a_bug(root: Path) -> None:
    report = play(root, Notes(extra={"mood": "glad"}), SCENARIO.replace("assert len(again.notes) > 0", "assert again.total > 0"))

    (bug,) = [each for each in report.findings if each.kind == "Bug"]
    assert bug.book == "Result: the note is kept."
    assert "the answer holds no total" in bug.service


@pytest.mark.parametrize(("read", "told"), [('again.notes[0]["mood"] == "sad"', ["did not hold"]),
                                            ('again.notes[0]["owner"] == "Ann"', ["the answer holds no owner"]),
                                            ('again.notes[0].owner == "Ann"', ["the answer holds no owner"]),
                                            ('again.notes[0]["text"] == "buy milk"', [])])
def test_a_step_reads_the_apps_own_answer_by_name_or_by_key(root: Path, read: str, told: list[str]) -> None:
    report = play(root, Notes(extra={"mood": "glad"}), SCENARIO.replace("assert len(again.notes) > 0", f"assert {read}"))

    said = [each.service for each in report.findings if "NotesU1" in each.element and each.kind == "Bug"]
    assert [words in each for words, each in zip(told, said, strict=True)] == [True] * len(told)
    assert not [each for each in report.findings if "subscriptable" in each.service]


def test_a_step_that_reads_what_the_book_never_gives_is_a_fault_of_the_scenario(root: Path) -> None:
    report = play(root, Notes(), SCENARIO.replace("assert len(again.notes) > 0", "assert again.total > 0"))

    (wrong,) = report.findings
    assert (wrong.kind, "the answer holds no total" in wrong.service) == ("Wrong", True)


HELPER = SCENARIO.replace("    class NotesU1", """    def kept():
        return (yield AddNote.by(writer, text="milk"))

    class NotesU1""")


@pytest.mark.parametrize(("given", "told"), [("kept()", "kept(...), a helper with steps of its own: put @fixture(Record) above it"), ("'milk'", "got 'milk'"),
                                            ("writer(text='milk')", "got Request of <ostler.servicebook.surfaces.Actor")])
def test_a_yield_of_something_that_is_no_call_says_what_to_write(root: Path, given: str, told: str) -> None:
    report = play(root, Notes(), HELPER.replace('AddNote.by(writer, text="buy milk")', given))

    assert [each.where for each in report.findings if told in f"{each.book}{each.service}"]


def test_two_fields_together_may_tell_records_apart(root: Path) -> None:
    told = 'read_by = "ListNotes"'
    paired = {name: text.replace(told, f'{told}\n            unique = (("id", "text"),)') for name, text in BOOK.items()}
    assert paired != BOOK

    assert play(root, Notes(), book=paired).findings == []


def test_a_page_tells_the_words_a_named_banner_holds_beside_its_name() -> None:
    page = Sight([each for item in read_snapshot('- status "No copy": No copy Nothing was kept here.') for each in item.all()])

    assert page.has("status", "No copy")
    assert page.has("text", "No copy Nothing was kept here.")
    assert page.text == "No copy\nNo copy Nothing was kept here."
