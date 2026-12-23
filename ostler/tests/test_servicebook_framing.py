"""A page is held to its frame as well as its screen, and to whichever documented reply its own call got."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from servicebook_frames import ASKED, LEAVE, NOT_PICKED, PICKED, SKIP, Controls, Held, answered, judged, lay_shell
from ostler.servicebook import words
from ostler.servicebook.judging import Account
from ostler.servicebook.loading import Library
from ostler.servicebook.pages import Open
from ostler.servicebook.seen import Seen, placed
from ostler.servicebook.values import Mismatch

@pytest.fixture
def library(tmp_path: Path) -> Library:
    return lay_shell(tmp_path)


@pytest.mark.parametrize(("reply", "heading"), [(PICKED, "Your plan"), (NOT_PICKED, "Pick a plan")])
@pytest.mark.parametrize("frame", [SKIP, SKIP + LEAVE, SKIP + "- paragraph\n"])
def test_a_page_fits_its_frame_and_the_reply_it_got(
    library: Library, reply: dict[str, Any], heading: str, frame: str
) -> None:
    assert judged(library, reply, f'{frame}- heading "{heading}"\n').picked is reply["picked"]


@pytest.mark.parametrize(("reply", "look", "fault"), [
    (NOT_PICKED, SKIP + '- heading "Your plan"\n', 'leaves out heading "Your plan" here'),
    (PICKED, LEAVE + '- heading "Your plan"\n', 'shows link "Skip"'),
    (PICKED, SKIP + '- heading "Your plan"\n- button "Log out - bob@example.com"\n', "names no button"),
    (PICKED, SKIP + '- heading "Your plan"\n- paragraph: Due today.\n', "names no paragraph"),
])
def test_a_page_that_strays_from_its_frame_or_its_reply_is_refused(
    library: Library, reply: dict[str, Any], look: str, fault: str
) -> None:
    with pytest.raises(Mismatch) as refused:
        judged(library, reply, look)
    assert fault in str(refused.value)


def kept_for(email: str) -> str:
    return f'- list "Kept for":\n  - listitem: "Account: {email}"\n'


def test_a_part_inside_a_list_names_the_person_who_reads_the_page(library: Library) -> None:
    judged(library, PICKED, kept_for("ann@example.com"), at="Kept")


def test_a_page_that_names_somebody_else_as_its_reader_is_refused(library: Library) -> None:
    with pytest.raises(Mismatch) as refused:
        judged(library, PICKED, kept_for("bob@example.com"), at="Kept")
    assert 'shows listitem "Account: {actor.email}"' in str(refused.value)


ASK = '- checkbox "Ann (ann@example.com)"\n'
ALLOWED = '- checkbox "Ann"\n'


@pytest.mark.parametrize(("reply", "look"), [(NOT_PICKED, ASK), (PICKED, ASK + ALLOWED)])
def test_a_name_two_parts_fit_is_the_narrower_ones(library: Library, reply: dict[str, Any], look: str) -> None:
    judged(library, reply, look, at="People")


@pytest.mark.parametrize(("reply", "look", "fault"), [
    (PICKED, ASK, 'shows checkbox "{person}"'),
    (PICKED, ALLOWED, 'shows checkbox "{person} ({mail})"'),
    (NOT_PICKED, ASK + ALLOWED, 'leaves out checkbox "{person}" here'),
])
def test_a_narrower_part_neither_hides_nor_stands_in_for_the_other(
    library: Library, reply: dict[str, Any], look: str, fault: str
) -> None:
    with pytest.raises(Mismatch) as refused:
        judged(library, reply, look, at="People")
    assert fault in str(refused.value)


BOX, NOBODY = '- group "Sharing":\n', "  - paragraph: Nobody to ask.\n"


@pytest.mark.parametrize(("reply", "look"), [(PICKED, BOX), (NOT_PICKED, BOX + NOBODY)])
def test_a_part_inside_a_shown_one_is_due_unless_the_case_hides_it(library: Library, reply: dict[str, Any], look: str) -> None:
    judged(library, reply, look, at="Sharing")


SHEET, MERGE, OTHER = '- combobox "Sheet"\n', '- group "Merge":\n', "  - combobox\n"


@pytest.mark.parametrize(("reply", "look"), [(PICKED, SHEET + MERGE + OTHER), (NOT_PICKED, SHEET)])
def test_a_control_outside_a_group_is_not_the_nameless_one_inside_it(library: Library, reply: dict[str, Any], look: str) -> None:
    judged(library, reply, look, at="Merging")


@pytest.mark.parametrize(("reply", "look", "fault"), [
    (PICKED, SHEET + MERGE, 'shows combobox inside group "Merge"'),
    (NOT_PICKED, SHEET + MERGE + OTHER, 'leaves out group "Merge", combobox inside group "Merge" here'),
    (PICKED, SHEET + MERGE + OTHER + '- combobox "Unit"\n', 'names no combobox "Unit"'),
])
def test_a_control_in_the_wrong_place_is_refused(library: Library, reply: dict[str, Any], look: str, fault: str) -> None:
    with pytest.raises(Mismatch) as refused:
        judged(library, reply, look, at="Merging")
    assert fault in str(refused.value)


def test_a_flat_window_tells_what_a_group_holds_by_its_place() -> None:
    box = words.Part("group", "Merge")
    inner, outer = Seen("combobox", "Sheet", box=(10, 10, 20, 20)), Seen("combobox", "Sheet", box=(10, 60, 20, 70))
    seen = [Seen("group", "Merge", box=(0, 0, 50, 50)), inner, outer]
    held, free = words.Part("combobox", "Sheet", inside=box), words.Part("combobox", "Sheet")
    assert [id(each) for each in placed(held, seen)] == [id(inner)]
    assert [id(each) for each in placed(free, seen, [held])] == [id(outer)]


@pytest.mark.parametrize(("reply", "look", "fault"), [
    (PICKED, BOX + NOBODY, 'leaves out paragraph "Nobody to ask." inside group "Sharing" here'),
    (NOT_PICKED, BOX, 'shows paragraph "Nobody to ask."'),
])
def test_a_hidden_part_that_shows_and_a_due_one_that_does_not_are_refused(
    library: Library, reply: dict[str, Any], look: str, fault: str
) -> None:
    with pytest.raises(Mismatch) as refused:
        judged(library, reply, look, at="Sharing")
    assert fault in str(refused.value)


def test_the_frame_names_whoever_signed_in_through_that_browser(library: Library) -> None:
    look = SKIP + '- button "Log out - bob@example.com"\n- heading "Your plan"\n'
    judged(library, PICKED, look, ("Enter", "bob@example.com"))
    with pytest.raises(Mismatch):
        judged(library, PICKED, look, ("Invite", "bob@example.com"))


def test_a_frame_button_is_pressed_under_the_name_the_person_sees(library: Library) -> None:
    acts = {each.__name__: each for each in library.book("services.acme.web").of(words.Interaction)}
    controls, pages = Controls(), Held(library, "")
    window = Open(None, controls)
    pages.touch(window, acts["Leave"], {"email": "ann@example.com"})
    pages.touch(window, acts["Enter"], {"email": "bob@example.com"})
    pages.touch(window, acts["Leave"], {"email": "ann@example.com"})
    assert controls.pressed == ["Log out - ann@example.com", "Enter", "Log out - bob@example.com"]


def left_on(library: Library, screen: str, look: str, *came: Any) -> None:
    """Judges an open page after what came back for its calls, in order. A bare request is one nothing answered."""
    shown = next(each for each in library.book("services.acme.web").of(words.Screen) if each.__name__ == screen)
    pages, window = Held(library, look), Open(None, None)
    for each in came:
        window.answers.append(each) if hasattr(each, "status") else window.lose(each)
    pages.judge(window, shown, Account(words.Actor("member"), None))


WELL, DOWN = '- heading "All is well"\n', '- alert: Can\'t reach the server\n'
GAVE_UP = SimpleNamespace(method="GET", url="http://api.test/plan", failure="net::ERR_ABORTED")


@pytest.mark.parametrize(("screen", "look", "came"), [
    ("Status", DOWN, [answered(PICKED), ASKED]),
    ("Status", WELL, [ASKED, answered(PICKED)]),
    ("Status", WELL, [answered(PICKED), GAVE_UP]),
    ("Glance", '- heading "Glance"\n- alert: Try later\n', [answered(PICKED), ASKED]),
    ("Home", SKIP + '- heading "Your plan"\n', [answered(PICKED), ASKED]),
])
def test_an_open_page_is_held_to_the_newest_call_whether_or_not_it_was_answered(
    library: Library, screen: str, look: str, came: list[Any]
) -> None:
    left_on(library, screen, look, *came)


def test_a_page_that_hides_a_lost_call_is_refused(library: Library) -> None:
    with pytest.raises(Mismatch) as refused:
        left_on(library, "Status", WELL, answered(PICKED), ASKED)
    assert 'leaves out heading "All is well"' in str(refused.value)


def test_a_page_the_book_leaves_says_where_to_and_which_value_sends_it_there(library: Library) -> None:
    with pytest.raises(Mismatch) as refused:
        judged(library, NOT_PICKED, '- heading "Your desk"\n', at="Desk")
    assert str(refused.value) == 'opens Door, because LoadPlan.plan is waiting / showed heading "Your desk"'


@pytest.mark.parametrize(("asked", "fault"), [(True, None), (False, "asks GetPlan / never asked it")])
def test_a_call_the_journey_keeps_waiting_counts_as_asked_once_the_page_made_it(
    library: Library, asked: bool, fault: str | None
) -> None:
    pages = Held(library, SKIP + '- heading "Your plan"\n')
    stands = list[Any]()
    window = Open(SimpleNamespace(route=lambda _, meet: stands.append(meet)), None)
    pages.open_for[0] = window
    pages.player.entries.holding.hold(library.book("services.acme.api").elements["GetPlan"])
    if asked:
        stands[0](SimpleNamespace(request=ASKED))
    home = library.book("services.acme.web").elements["Home"]
    said = None
    try:
        pages.judge(window, home, Account(words.Actor("member"), None))
    except Mismatch as refused:
        said = str(refused)
    assert said == fault
