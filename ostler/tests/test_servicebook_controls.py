"""Every kind of control a page offers, acted on in a real browser, and reported when the book leaves it out."""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any, cast

import pytest
from ostler.servicebook import Accept, Dismiss, Hover, Interaction, Part, Screen, Shows, Upload
from ostler.servicebook.acting import act
from ostler.servicebook.browsing import Open, open_in
from ostler.servicebook.invariants import touched_controls
from ostler.servicebook.loading import BookError
from ostler.servicebook.outcomes import acts
from ostler.servicebook.pages import Pages
from ostler.servicebook.values import Mismatch

PAGE = """<!doctype html><title>Order</title><main>
<fieldset role="radiogroup" aria-label="Side"><label><input type="radio" name="side">Left</label><label><input type="radio" name="side">Right</label></fieldset>
<label><input type="checkbox" id="terms">I agree</label>
<button role="switch" aria-checked="true" aria-label="Alerts" id="alerts"></button>
<label>Size <input type="range" id="size" min="0" max="10" value="1"></label>
<label>Wood <select id="wood" size="3"><option>Oak</option><option>Ash</option></select></label>
<ul role="listbox" aria-label="Finish"><li role="option">Matte</li><li role="option">Gloss</li></ul>
<label>Evidence <input type="file" id="file"></label>
<button id="attach">Attach</button><input type="file" id="hidden" hidden>
<button id="delete">Delete</button><button id="help">Help</button><div role="tooltip" hidden>Ask us</div>
<a href="data:text/csv,a" download="order-12.csv">Export</a>
<button id="terms-page">Terms</button>
<p role="status" id="told"></p></main><script>
const by = id => document.getElementById(id), tell = text => by("told").textContent = text
by("alerts").onclick = () => by("alerts").setAttribute("aria-checked", by("alerts").getAttribute("aria-checked") !== "true")
document.querySelectorAll("li").forEach(each => each.onclick = () => tell(each.textContent))
const read = async event => tell(event.target.files[0].name + " " + await event.target.files[0].text())
by("file").onchange = read; by("hidden").onchange = read
by("attach").onclick = () => by("hidden").click()
by("delete").onclick = () => tell(confirm("Delete order 12?") ? "deleted" : "kept")
by("help").onmouseenter = () => document.querySelector("[role=tooltip]").hidden = false
by("terms-page").onclick = () => { const tab = window.open("about:blank"); tab.document.title = "Terms" }
</script>"""


class Order(Screen):
    """An order."""

    path = "/"
    side = Part("radiogroup", "Side")
    right = Part("radio", "Right")
    terms = Part("checkbox", "I agree")
    alerts = Part("switch", "Alerts")
    size = Part("slider", "Size")
    wood = Part("listbox", "Wood")
    finish = Part("listbox", "Finish")
    evidence = Part("button", "Evidence")
    attach = Part("button", "Attach")
    delete = Part("button", "Delete")
    help = Part("button", "Help")
    tip = Part("tooltip", "Ask us")
    export = Part("link", "Export")
    leave = Part("button", "Terms")
    told = Part("status")


@pytest.fixture
def window(browser: Any) -> Iterator[Open]:
    opened = open_in(browser)
    opened.page.set_default_timeout(3000)
    opened.page.set_content(PAGE)
    yield opened
    opened.context.close()


def doing(*touches: Any) -> type[Interaction]:
    return type("Doing", (Interaction,), {"on": Order, "touches": touches})


def do(window: Open, *touches: Any, **sends: Any) -> None:
    of = doing(*touches)
    window.expect(acts(of), sends)
    act(window.page, of, None, sends)


def told(window: Open, text: str) -> None:
    from playwright.sync_api import expect

    expect(window.page.locator("#told")).to_have_text(text)


def test_a_radio_group_takes_the_choice_it_is_sent(window: Open) -> None:
    do(window, Order.side, side="Right")

    assert window.page.get_by_role("radio", name="Right").is_checked()


@pytest.mark.parametrize("wanted", [True, False])
@pytest.mark.parametrize("part", [Order.terms, Order.alerts], ids=["checkbox", "switch"])
def test_a_box_ends_in_the_state_it_is_sent_however_it_began(window: Open, part: Part, wanted: bool) -> None:
    do(window, part, **{part.name: wanted})
    do(window, part, **{part.name: wanted})

    assert window.page.get_by_role(part.role, name=part.called).is_checked() is wanted


def test_a_slider_and_both_kinds_of_list_box_take_the_value_they_are_sent(window: Open) -> None:
    do(window, Order.size, Order.wood, Order.finish, size=7, wood="Ash", finish="Gloss")

    assert (window.page.locator("#size").input_value(), window.page.locator("#wood").input_value()) == ("7", "Ash")
    told(window, "Gloss")


@pytest.mark.parametrize("part", [Order.evidence, Order.attach], ids=["the browser's own field", "a button that opens it"])
def test_a_file_is_handed_over_with_its_name_and_what_it_holds(window: Open, part: Part) -> None:
    do(window, part, **{part.name: Upload("proof.json", {"ok": True})})

    told(window, 'proof.json {"ok": true}')


@pytest.mark.parametrize(("answer", "after"), [(Accept, "deleted"), (Dismiss, "kept")])
def test_a_box_the_browser_draws_is_answered_as_the_book_says(window: Open, answer: type, after: str) -> None:
    do(window, Order.delete, answer("Delete order {number}?"), number=12)

    told(window, after)
    assert window.box_fault() is None


@pytest.mark.parametrize(("touches", "expected", "got"), [
    ((Order.delete,), "names no box", "Delete order 12?"),
    ((Order.delete, Accept("Leave?")), "asks \"Leave?\"", "Delete order 12?"),
    ((Order.help, Accept("Leave?")), "asks \"Leave?\"", "asked nothing"),
], ids=["not in the book", "asks something else", "never asked"])
def test_a_box_the_book_has_wrong_is_a_finding(window: Open, touches: tuple[Any, ...], expected: str, got: str) -> None:
    do(window, *touches)

    fault = window.box_fault()
    assert fault is not None
    assert expected in fault[0]
    assert got in " ".join(fault)


def test_a_hint_shows_once_the_pointer_rests_on_its_control(window: Open) -> None:
    do(window, Hover(Order.help))

    assert window.page.get_by_role("tooltip").is_visible()


def test_a_saved_file_is_held_to_the_name_the_book_gives_it(window: Open) -> None:
    do(window, Order.export)
    for _ in Pages.tries(window, 5):
        if window.saved:
            break

    assert window.save_fault(Shows(saves="order-{number:number}.csv")) is None
    assert window.save_fault(Shows(saves="invoice.csv")) == ('saves "invoice.csv"', "saved order-12.csv")
    assert window.save_fault(Shows()) is None


def test_the_window_follows_a_new_tab_and_comes_back_when_it_closes(window: Open) -> None:
    first = window.page
    do(window, Order.leave)
    for _ in Pages.tries(window, 5):
        if window.page is not first:
            break

    assert window.page.title() == "Terms"
    window.page.close()
    assert window.page is first


@pytest.mark.parametrize("left_out", ["terms", "alerts", "size", "wood", "side"])
def test_a_control_the_book_leaves_out_is_reported(window: Open, left_out: str) -> None:
    reader = Pages.__new__(Pages)
    seen = [each for item in reader.snapshot(window) for each in item.all()]
    known = [part for name, part in Order.parts().items() if name != "right"]
    reader._nothing_else(Order, seen, known)

    kept = {name: part for name, part in Order.parts().items() if name not in {left_out, "right"}}
    with pytest.raises(Mismatch) as found:
        reader._nothing_else(type("Order", (Screen,), kept), seen, [])

    assert cast(Any, found.value).kind == "Missing"


def test_a_choice_with_no_value_to_choose_is_refused(window: Open) -> None:
    with pytest.raises(BookError, match="side"):
        do(window, Order.side)


def test_the_check_refuses_an_act_on_what_is_no_control() -> None:
    class Reading(Interaction):
        """Clicks what it reads."""

        on = Order
        touches = (Order.told, Hover(Order.told), Order.side)

    found = list(touched_controls(cast(Any, SimpleNamespace(elements={"Reading": Reading, "Order": Order}))))

    assert found == ["Reading touches told, a status, and a person acts on a control: name the control it stands on"]
