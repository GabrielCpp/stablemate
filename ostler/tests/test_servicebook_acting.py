"""What a person does to a page, and the names and states it is then held to, in a real browser and as a desktop app is asked."""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any, cast

import pytest
from ostler.servicebook import Interaction, Part, Press, Screen, Shows
from ostler.servicebook.acting import act
from ostler.servicebook.browsing import Open
from ostler.servicebook.invariants import retired_declarations
from ostler.servicebook.naming import goes_by
from ostler.servicebook.pages import Pages
from ostler.servicebook.seen import Seen, hold_claims, part_shown
from ostler.servicebook.values import Mismatch

PAGE = """<!doctype html><title>Desk</title><main>
<label>Find <input id="find"></label>
<label>State <select><option>To do</option><option value="7">Done</option></select></label>
<button role="combobox" aria-label="Owner" aria-expanded="false" id="owner">Nobody</button><ul role="listbox" hidden><li role="option">Ana</li></ul>
<button>Open ACME-1 Fix the door</button><button>Open ACME-2 Paint it</button>
<button aria-pressed="false" id="bold">Bold</button>
<button id="add-desk">Add</button><fieldset><legend>Kitchen notes</legend><button id="add-note">Add</button></fieldset>
<fieldset><legend>Garden notes</legend><button id="add-plant">Add</button></fieldset>
<p role="status">12 notes in Kitchen</p></main><script>
const by = id => document.getElementById(id)
by("find").onkeydown = event => {
  if (event.key === "Enter") by("find").setAttribute("aria-invalid", "true")
  if (event.key === "k" && event.ctrlKey) { event.preventDefault(); document.querySelector("ul").setAttribute("aria-busy", "true") }
}
by("owner").onclick = () => document.querySelector("ul").hidden = false
document.querySelector("li").onclick = event => by("owner").textContent = event.target.textContent
by("bold").onclick = () => by("bold").setAttribute("aria-pressed", "true")
document.querySelectorAll("button").forEach(each => each.addEventListener("click", () => document.title = each.id || each.textContent))
</script>"""


class Desk(Screen):
    """A desk of notes."""

    path = "/"
    find = Part("textbox", "Find")
    state = Part("combobox", "State")
    owner = Part("combobox", "Owner")
    opened = Part("button", "Open {key} {title}")
    bold = Part("button", "Bold")
    count = Part("status", "{count:number} notes in {place}")
    add_desk = Part("button", "Add")
    kitchen = Part("group", "Kitchen notes")
    add_note = Part("button", "Add", inside=kitchen)
    room = Part("group", "{room} notes")
    add_to = Part("button", "Add", inside=room)


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        opened = driver.chromium.launch()
        yield opened
        opened.close()


@pytest.fixture
def page(browser: Any) -> Iterator[Any]:
    context = browser.new_context()
    page = context.new_page()
    page.set_content(PAGE)
    yield page
    context.close()


def doing(*touches: Part | Press) -> type[Interaction]:
    return type("Doing", (Interaction,), {"on": Desk, "touches": touches})


def look(page: Any) -> list[Seen]:
    reader = Pages.__new__(Pages)
    return [each for item in reader.snapshot(Open(cast(Any, None), page)) for each in item.all()]


def test_a_value_sent_to_a_list_is_picked_whether_the_browser_or_the_app_draws_it(page: Any) -> None:
    act(page, doing(Desk.state, Desk.owner), None, {"state": "Done", "owner": "Ana"})

    assert page.locator("select").input_value() == "7"
    assert page.locator("#owner").text_content() == "Ana"


@pytest.mark.parametrize(("part", "sends", "pressed"), [
    (Desk.add_desk, {}, "add-desk"),
    (Desk.add_note, {}, "add-note"),
    (Desk.add_to, {"room": "Garden"}, "add-plant"),
], ids=["outside every group", "in the group it names", "in the group the step names"])
def test_a_control_is_told_from_others_of_its_name_by_where_it_sits(page: Any, part: Part, sends: dict[str, Any], pressed: str) -> None:
    act(page, doing(part), None, sends)

    assert page.title() == pressed


def test_a_control_is_picked_by_what_its_row_holds(page: Any) -> None:
    act(page, doing(Desk.opened), None, {"key": "ACME-2"})

    assert page.title() == "Open ACME-2 Paint it"


@pytest.mark.parametrize(("touches", "claim"), [
    ((Desk.find, Press("Enter")), {"invalid": Desk.find}),
    ((Desk.bold,), {"pressed": Desk.bold}),
], ids=["a key on the field it typed in", "a toggle"])
def test_what_follows_an_act_is_held_to_the_state_it_claims(page: Any, touches: tuple[Any, ...], claim: dict[str, Any]) -> None:
    due, case = [Desk.find, Desk.bold], Shows(Desk.find, Desk.bold, **claim)
    with pytest.raises(Mismatch):
        hold_claims(case, due, look(page))

    act(page, doing(*touches), None, {"find": "door"})

    hold_claims(case, due, look(page))


def test_a_list_that_loads_reads_busy_after_a_chord(page: Any) -> None:
    act(page, doing(Desk.owner, Desk.find, Press("ctrl+k")), None, {"find": ""})

    assert [each.name for each in look(page) if "busy" in each.states] == [""]
    assert next(each.role for each in look(page) if "busy" in each.states) == "listbox"


@pytest.mark.parametrize(("called", "shown", "fits"), [
    ("{count:number} notes in {place}", "12 notes in Kitchen", True),
    ("{count:number} notes in {place}", "1,204 notes in Back room", True),
    ("{count:number} notes in {place}", "undefined notes in Kitchen", False),
    ("{count:number} notes in {place}", "12 notes in", False),
    ("Total (net) {sum:number}", "Total (net) -3.50", True),
    ("Log out - {actor.email}", "Log out - ana@example.com", False),
    ("Notes", "Notes 2", False),
])
def test_a_name_with_a_blank_is_whatever_fills_it_and_nothing_else(called: str, shown: str, fits: bool) -> None:
    assert goes_by(called, shown) is fits
    assert part_shown(Part("status", called), Seen("status", shown)) is fits


def test_a_key_no_keyboard_has_is_refused_and_a_known_one_is_spelled_for_each_player() -> None:
    with pytest.raises(ValueError, match="Return"):
        Press("Return")

    assert (Press("meta+ArrowDown").in_browser, Press("meta+ArrowDown").on_desktop) == ("Meta+ArrowDown", "super+Down")


def test_a_blank_of_no_known_kind_is_a_finding_of_the_check() -> None:
    class Shelf(Screen):
        """A shelf."""

        count = Part("status", "{count:amount} notes")

    found = list(retired_declarations(cast(Any, SimpleNamespace(elements={"Desk": Desk, "Shelf": Shelf}))))

    assert found == ["Shelf.count leaves a blank {count:amount} of no known kind: write one of text, number"]
