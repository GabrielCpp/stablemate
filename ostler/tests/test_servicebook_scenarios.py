"""Each use case of a manual is a scenario the book plays, and a failed one is a bug of the app."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from textwrap import dedent
from types import SimpleNamespace
from typing import Any

import pytest

from servicebook_desk import BOOK, MODULE, Notes, alone, desk_stack, lay, served

from ostler.servicebook import Actor, Part, Screen, pages
from ostler.servicebook.commands import play_on
from ostler.servicebook.invariants import secrets_and_journeys
from ostler.servicebook.judging import Failed, NeverShown
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.pages import Pages
from ostler.servicebook.report import Report
from ostler.servicebook.scenarios import faults, read_manual, scenarios
from ostler.servicebook.seen import Seen, Sight, read_snapshot
from ostler.servicebook.values import View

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


class Newsstand(Screen):
    path = "/"
    news = Part("table", "News")


class Still:
    """A browser's page on which nothing happens while the player waits."""

    def wait_for_timeout(self, _: float) -> None:
        return


class Newspaper(Pages):
    """Pages over what a test says the browser shows, one snapshot a look, the last one staying."""

    def __init__(self, player: Any, shown: list[str]) -> None:
        super().__init__(player)
        self.shown_next, self.looks = shown, 0

    def opened(self, of: Any, actor: Any, sends: Any = None) -> Any:
        return SimpleNamespace(screen=of, page=Still(), email=None, answers=[], used=[])

    def window(self, account: Any) -> Any:
        return SimpleNamespace(screen=Newsstand, page=Still(), email=None, answers=[], used=[])

    def snapshot(self, window: Any) -> list[Seen]:
        self.looks += 1
        return read_snapshot(self.shown_next.pop(0) if len(self.shown_next) > 1 else self.shown_next[0])


def newspaper(shown: list[str], *, scenario: bool) -> tuple[Newspaper, list[Failed]]:
    aside: list[Failed] = []

    def past(error: Failed) -> View:
        if not scenario or error.view is None:
            raise error
        aside.append(error)
        return error.view

    player = SimpleNamespace(account=lambda _: SimpleNamespace(known=dict), asked=lambda *_: None, past=past,
                             judge=SimpleNamespace(outcomes=None), library=None, aside=aside.append if scenario else None)
    return Newspaper(player, shown), aside


OLD, NEW = '- heading "Old"', '- heading "Old"\n- heading "Late"'


def test_a_scenario_waits_on_what_the_page_shows_though_the_book_disagrees(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pages, "SHOWS_SECONDS", 0.2)
    paper, aside = newspaper([OLD, OLD, NEW], scenario=True)

    view = paper.watch(Newsstand, Actor("reader"), lambda page: page.seen.has("heading", "Late"), 5, "5 seconds")

    assert view.seen is not None and view.seen.has("heading", "Late")
    assert [each.mismatch.book for each in aside] == ['shows table "News"']


def test_a_page_that_never_shows_what_the_manual_says_is_told_as_never_shown() -> None:
    paper, aside = newspaper([OLD], scenario=True)

    with pytest.raises(NeverShown):
        paper.watch(Newsstand, Actor("reader"), lambda page: page.seen.has("heading", "Late"), 0.3, "0.3 seconds")
    with pytest.raises(AttributeError):
        paper.watch(Newsstand, Actor("reader"), lambda page: page.events, 0.3, "0.3 seconds")

    assert aside == []


def test_a_journey_with_no_manual_stops_where_the_page_leaves_the_book(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pages, "SHOWS_SECONDS", 0.2)
    paper, _aside = newspaper([NEW], scenario=False)

    with pytest.raises(Failed) as stopped:
        paper.watch(Newsstand, Actor("reader"), lambda page: page.seen.has("heading", "Late"), 5, "5 seconds")

    assert not isinstance(stopped.value, NeverShown)


HELPER = SCENARIO.replace("    class NotesU1", """    def kept():
        return (yield AddNote.by(writer, text="milk"))

    class NotesU1""")


@pytest.mark.parametrize(("given", "told"), [("kept()", "kept(...), a helper with steps of its own: put @fixture(Record) above it"), ("'milk'", "got 'milk'")])
def test_a_yield_of_something_that_is_no_call_says_what_to_write(root: Path, given: str, told: str) -> None:
    report = play(root, Notes(), HELPER.replace('AddNote.by(writer, text="buy milk")', given))

    assert [each.where for each in report.findings if told in f"{each.book}{each.service}"]


def test_two_fields_together_may_tell_records_apart(root: Path) -> None:
    told = 'read_by = "ListNotes"'
    paired = {name: text.replace(told, f'{told}\n            unique = (("id", "text"),)') for name, text in BOOK.items()}
    assert paired != BOOK

    assert play(root, Notes(), book=paired).findings == []
