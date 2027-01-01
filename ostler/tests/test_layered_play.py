import pytest

from layered_breaks import BOOKS
from layered_crud_app import CrudApp
from layered_lender_app import LenderApp
from layered_stack import CRUD, MODULE
from ostler.book.cli import main
from ostler import words
from ostler.layered import checking
from ostler.layered.play import report
from ostler.layered.play.session import Session


def played(broken=""):
    return Session(checking.opened(CRUD), CRUD, CrudApp(broken)).play()


def test_an_app_that_does_what_its_book_says_is_green():
    came = played()

    assert came.findings == []
    assert came.steps["call"] > 50 and came.steps["command"] > 5
    assert came.never == []


@pytest.mark.parametrize(("broken", "entry"), [
    ("limit", "PostNote"), ("spaces", "PostNote"), ("order", "GetNotes"),
    ("forgets", "GetNote"), ("keeps", "GetNote"), ("extra", "GetNote"),
])
def test_one_thing_done_otherwise_is_found_where_a_caller_meets_it(broken, entry):
    assert entry in {each.entry for each in played(broken).findings}


def test_a_play_of_one_entry_only_fills_the_app_with_the_others():
    whole, one = played(), Session(checking.opened(CRUD), CRUD, CrudApp("")).play(only=["GetNote"])

    assert one.findings == []
    assert one.steps["call"] * 2 < whole.steps["call"]


def test_a_play_of_one_entry_skips_unrelated_adding_entries_and_keeps_screen_fillers():
    book = checking.opened(CRUD)
    tag = type("Tag", (words.Record,), {"id": words.Field(str)})
    tags_table = type("TagsTable", (words.Place,), {"at": words.At(words.store), "holds": tag})
    add_tag_row = type(
        "AddTagRow",
        (words.Move,),
        {
            "to": tags_table,
            "does": "add",
            "within": "5 seconds",
            "changes": tag,
            "gives": {"rows": tag},
            "answers": {"added": words.ours, None: "refused"},
        },
    )
    added = type("TagAdded", (words.Result,), {})

    class AddTag(words.Core):
        results = (added,)

        def run(self):
            yield add_tag_row()
            return added()

    post_tag = type(
        "PostTag",
        (words.Entry,),
        {
            "on": words.call,
            "address": "POST /tags",
            "open_to": "everyone",
            "runs": AddTag,
            "answers": {added: words.Shows(words.call, status=201)},
        },
    )
    notes_page = type(
        "NotesPage",
        (words.Screen,),
        {
            "address": "/notes",
            "open_to": "everyone",
            "items": words.Loads(book["GetNotes"].runs, overlap="newest"),
            "layout": words.Column(),
        },
    )
    book["Tag"] = tag
    book["TagsTable"] = tags_table
    book["AddTagRow"] = add_tag_row
    book["TagAdded"] = added
    book["AddTag"] = AddTag
    book["PostTag"] = post_tag
    book["NotesPage"] = notes_page
    book["CrudService"].entries = (*book["CrudService"].entries, post_tag, notes_page)

    session = Session(book, CRUD, CrudApp(""))
    session.only = ["GetNote"]
    seen_for_get = {asked.entry.__name__ for asked in session.steps()}
    assert "PostNote" in seen_for_get
    assert "PostTag" not in seen_for_get

    page_session = Session(book, CRUD, CrudApp(""))
    page_session.only = ["NotesPage"]
    seen_for_page = {asked.entry.__name__ for asked in page_session.steps()}
    assert "PostNote" in seen_for_page
    assert "PostTag" not in seen_for_page


def lent(broken=""):
    return Session(checking.opened(BOOKS / "lender"), BOOKS / "lender", LenderApp(broken)).play()


def test_a_command_that_takes_a_held_id_is_played_on_what_the_app_holds():
    came = lent()

    assert came.findings == []
    assert came.unsaid == {}
    assert came.never == []


@pytest.mark.parametrize(("broken", "entry"), [("twice", "LendCommand"), ("late", "LendCommand"), ("bare", "ListCommand")])
def test_an_app_that_lends_otherwise_is_found(broken, entry):
    assert entry in {each.entry for each in lent(broken).findings}


def test_run_plays_on_an_empty_copy_and_takes_it_down(on_a_stack, capsys):
    came = on_a_stack(CrudApp())

    assert main(["run", MODULE]) == 0
    assert came == ["down", "up", "down"]
    assert f"{MODULE} on local: green, 0 wrong, 0 gaps" in capsys.readouterr().out


def test_run_tells_what_the_book_says_and_what_came(on_a_stack, capsys):
    on_a_stack(CrudApp("extra"))

    assert main(["run", MODULE, "--only", "GetNote"]) == 1
    said = capsys.readouterr().out
    assert "not green, 0 wrong, 1 gaps" in said
    assert "Gap  GetNote" in said and "extra" in said


def test_run_cannot_judge_a_book_no_service_of_the_stack_serves(on_a_stack, capsys):
    on_a_stack(CrudApp(), serves=())

    assert main(["run", MODULE]) == 3
    assert f"add `serves: [{MODULE}]`" in capsys.readouterr().err


def test_run_refuses_an_entry_the_book_does_not_have(on_a_stack, capsys):
    on_a_stack(CrudApp())

    assert main(["run", MODULE, "--only", "GetNotez"]) == 2
    assert "has no entry GetNotez" in capsys.readouterr().err


def test_an_entry_answered_only_by_what_it_shares_is_tried_once_it_is_played():
    came = Session(checking.opened(CRUD), CRUD, CrudApp(""))
    entry = came.entries[0]
    entry.answers = {}
    came.played.reached.add((entry.__name__, "Shared"))

    assert not [each for each in came.missed([entry.__name__])]


def test_an_end_nobody_met_keeps_a_play_of_the_whole_book_from_green():
    came = played()
    came.never = ["GetNote, NoteGone"]

    assert not came.green
    assert report.text(MODULE, "local", came).startswith(f"{MODULE} on local: not green, 0 wrong, 0 gaps, 1 never tried\n")
    came.whole = False
    assert came.green


def test_an_end_that_says_why_no_play_meets_it_is_told_and_leaves_the_play_green():
    session = Session(checking.opened(CRUD), CRUD, CrudApp())
    entry = next(each for each in session.entries if each.__name__ == "GetNote")
    gone = type("CardStolen", (words.Result,), {})
    entry.answers = {**entry.answers, gone: entry.answers[next(iter(entry.answers))]}
    entry.unplayed = {gone: "only the bank refuses a card so"}
    came = session.play()

    assert came.green and came.never == []
    assert "GetNote, CardStolen: only the bank refuses a card so" in report.text(MODULE, "local", came)


def test_a_reason_for_an_end_that_a_play_meets_is_out_of_date():
    session = Session(checking.opened(CRUD), CRUD, CrudApp())
    entry = next(each for each in session.entries if each.__name__ == "GetNote")
    entry.unplayed = {next(iter(entry.answers)): "nobody can have a note here"}

    assert "no longer holds" in str(session.play().findings)


def test_words_no_command_takes_reach_the_entry_that_answers_them():
    book = checking.opened(BOOKS / "lender")
    other = book["AnythingElse"]
    other.takes = {"typed": words.From("argument", name="WORDS", of=str, starts="")}
    session = Session(book, BOOKS / "lender", LenderApp(""))

    uses = {each.other: each.sends for each in session.elsewhere(other)}
    assert uses["add"] == {"typed": "add"}
    assert uses["back ID one-word-too-many"] == {"typed": "back ID one-word-too-many"}
    for entry in session.entries:
        entry.address = f"lender {entry.address}" if entry is not other else entry.address
    uses = {each.other: each.sends for each in session.elsewhere(other)}
    assert uses["lender"] == {}
    assert uses["lender back ID one-word-too-many"] == {"typed": "back ID one-word-too-many"}


def freeing(broken, entry, free, **answers):
    book = checking.opened(CRUD)
    book[entry].free = free
    book[entry].answers = {**book[entry].answers, **{book[end]: shows for end, shows in answers.items()}}
    return Session(book, CRUD, CrudApp(broken)).play()


def test_a_field_the_book_lets_differ_may_differ_and_is_still_there():
    free = {"title": "nobody reads the title again there"}

    assert "GetNote" in {each.entry for each in played("retitles").findings}
    assert freeing("retitles", "GetNote", free).findings == []
    assert "GetNote" in {each.entry for each in freeing("untitled", "GetNote", free).findings}


@pytest.mark.parametrize(("says", "wrong"), [("title must be {least} to 80 characters", False), ("title must be {least} to 90 characters", True)])
def test_a_blank_the_book_lets_differ_may_hold_any_text(says, wrong):
    shows = words.Shows(words.command, err=words.Exact(says), exit=2)
    came = freeing("", "AddByCommand", {"least": "it is counted anew at each start"}, BadTitle=shows)

    assert ("AddByCommand" in {each.entry for each in came.findings}, came.unsaid) == (wrong, {})


def test_a_check_that_refuses_an_address_with_no_wrong_end_is_told_and_does_not_stop_the_play():
    book = checking.opened(CRUD)
    book["GetNote"].takes = {"id": words.From("path", of=book["Note"].id, check=lambda text: None if text == "nope" else text)}
    came = Session(book, CRUD, CrudApp("")).play()

    assert any("does not fit its field" in str(told) for told in came.unsaid.items())
    assert came.findings == []
