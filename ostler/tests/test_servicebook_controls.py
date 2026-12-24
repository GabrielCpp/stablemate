"""Every kind of control a page offers, acted on in a real browser, and reported when the book leaves it out."""

from __future__ import annotations

from base64 import b64encode
from collections.abc import Iterator
from pathlib import Path
from shutil import which
from types import SimpleNamespace
from typing import Any, cast
from zipfile import ZipFile

import pytest
from ostler.servicebook import Accept, Dismiss, File, Hover, Interaction, Part, Screen, Shows, Upload
from ostler.servicebook.browsing import Open
from ostler.servicebook.files import lacks
from ostler.servicebook.invariants import touched_controls
from ostler.servicebook.loading import BookError
from ostler.servicebook.pages import Pages
from ostler.servicebook.values import Mismatch
from servicebook_page import play, shown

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
    with shown(browser, PAGE) as opened:
        yield opened


def told(window: Open, text: str) -> None:
    from playwright.sync_api import expect

    expect(window.page.locator("#told")).to_have_text(text)


def test_a_radio_group_takes_the_choice_it_is_sent(window: Open) -> None:
    play(window, Order, Order.side, side="Right")

    assert window.page.get_by_role("radio", name="Right").is_checked()


@pytest.mark.parametrize("wanted", [True, False])
@pytest.mark.parametrize("part", [Order.terms, Order.alerts], ids=["checkbox", "switch"])
def test_a_box_ends_in_the_state_it_is_sent_however_it_began(window: Open, part: Part, wanted: bool) -> None:
    play(window, Order, part, **{part.name: wanted})
    play(window, Order, part, **{part.name: wanted})

    assert window.page.get_by_role(part.role, name=part.called).is_checked() is wanted


def test_a_slider_and_both_kinds_of_list_box_take_the_value_they_are_sent(window: Open) -> None:
    play(window, Order, Order.size, Order.wood, Order.finish, size=7, wood="Ash", finish="Gloss")

    assert (window.page.locator("#size").input_value(), window.page.locator("#wood").input_value()) == ("7", "Ash")
    told(window, "Gloss")


@pytest.mark.parametrize("part", [Order.evidence, Order.attach], ids=["the browser's own field", "a button that opens it"])
def test_a_file_is_handed_over_with_its_name_and_what_it_holds(window: Open, part: Part) -> None:
    play(window, Order, part, **{part.name: Upload("proof.json", {"ok": True})})

    told(window, 'proof.json {"ok": true}')


@pytest.mark.parametrize("part", [Order.evidence, Order.attach], ids=["the browser's own field", "a button that opens it"])
def test_a_file_too_large_to_send_whole_is_handed_over_all_the_same(window: Open, part: Part) -> None:
    window.page.evaluate("() => { by('file').onchange = by('hidden').onchange = event => tell(`${event.target.files[0].name} ${event.target.files[0].size}`) }")
    play(window, Order, part, **{part.name: Upload("long.mp4", bytes(52_000_000))})

    told(window, "long.mp4 52000000")


@pytest.mark.parametrize(("answer", "after"), [(Accept, "deleted"), (Dismiss, "kept")])
def test_a_box_the_browser_draws_is_answered_as_the_book_says(window: Open, answer: type, after: str) -> None:
    play(window, Order, Order.delete, answer("Delete order {number}?"), number=12)

    told(window, after)
    assert window.box_fault() is None


@pytest.mark.parametrize(("touches", "expected", "got"), [
    ((Order.delete,), "names no box", "Delete order 12?"),
    ((Order.delete, Accept("Leave?")), "asks \"Leave?\"", "Delete order 12?"),
    ((Order.help, Accept("Leave?")), "asks \"Leave?\"", "asked nothing"),
], ids=["not in the book", "asks something else", "never asked"])
def test_a_box_the_book_has_wrong_is_a_finding(window: Open, touches: tuple[Any, ...], expected: str, got: str) -> None:
    play(window, Order, *touches)

    fault = window.box_fault()
    assert fault is not None
    assert expected in fault[0]
    assert got in " ".join(fault)


def test_a_hint_shows_once_the_pointer_rests_on_its_control(window: Open) -> None:
    play(window, Order, Hover(Order.help))

    assert window.page.get_by_role("tooltip").is_visible()


def test_a_hint_shows_once_the_pointer_rests_on_a_label(window: Open) -> None:
    window.page.set_content("""<style>label:hover + [role=tooltip] { display: block } [role=tooltip] { display: none }</style>
<label for="size">Roof size</label><div role="tooltip">Count the eaves</div><input id="size">
<fieldset style="visibility: hidden"><legend>Roof size</legend></fieldset>""")

    class Roof(Screen):
        """A form whose label carries a hint."""

        size_label = Part("text", "Roof size")

    play(window, Roof, Hover(Roof.size_label))

    assert window.page.get_by_role("tooltip").is_visible()


def test_a_saved_file_is_held_to_the_name_the_book_gives_it(window: Open) -> None:
    play(window, Order, Order.export)
    for _ in Pages.tries(window, 5):
        if window.saved:
            break

    assert window.save_fault(Shows(saves="order-{number:number}.csv")) is None
    assert window.save_fault(Shows(saves="invoice.csv")) == ('saves "invoice.csv"', "saved order-12.csv")
    assert window.save_fault(Shows()) is None


@pytest.mark.parametrize(("kept", "expected"), [
    (b"Order 12\nTotal  40.00 $", None),
    (b"Order 12\nTotal 41.00 $", 'holds no "Total 40.00 $"'),
    (b"\xff\xfe\x00", "is no text"),
], ids=["same words", "another total", "not text"])
def test_a_saved_file_is_held_to_the_words_the_book_gives_it(window: Open, kept: bytes, expected: str | None) -> None:
    link = f'<a href="data:application/x-note;base64,{b64encode(kept).decode()}" download="order.txt">Export</a>'
    window.page.set_content(link)
    play(window, Order, Order.export)
    for _ in Pages.tries(window, 5):
        if window.saved:
            break

    fault = window.save_fault(Shows(saves=File("order.txt", holds=("Order {number:number}", "Total 40.00 $"))))

    assert (fault is None) if expected is None else (fault is not None and expected in fault[1]), fault


@pytest.mark.skipif(which("pdftotext") is None, reason="the machine has no pdftotext")
def test_a_saved_pdf_is_read_as_a_person_reads_it(tmp_path: Path) -> None:
    drawn = b"BT /F1 12 Tf 20 100 Td (Total 40.00) Tj ET"
    parts = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
             b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
             b"<</Length %d>>stream\n%s\nendstream" % (len(drawn), drawn),
             b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    body, starts = b"%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        starts.append(len(body))
        body += b"%d 0 obj%s endobj\n" % (number, part)
    table = b"".join(b"%010d 00000 n \n" % start for start in starts)
    end = b"xref\n0 6\n0000000000 65535 f \n%strailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (table, len(body))
    file = tmp_path / "order.pdf"
    file.write_bytes(body + end)

    assert lacks(File("order.pdf", holds=("Total 40.00",)), file) is None
    assert lacks(File("order.pdf", holds=("Total 41.00",)), file) == 'holds no "Total 41.00"'


SHEET = '<{0} xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">{1}</{0}>'


@pytest.mark.parametrize(("said", "expected"), [
    (("Total 41.5", "Second page"), None),
    (("Total 42",), 'holds no "Total 42"'),
], ids=["same cells", "another total"])
def test_a_saved_workbook_is_read_cell_by_cell(tmp_path: Path, said: tuple[str, ...], expected: str | None) -> None:
    file = tmp_path / "order.xlsx"
    with ZipFile(file, "w") as packed:
        packed.writestr("xl/workbook.xml", SHEET.format("workbook", ""))
        packed.writestr("xl/sharedStrings.xml", SHEET.format("sst", "<si><r><t>To</t></r><r><t>tal</t></r></si>"))
        packed.writestr("xl/worksheets/sheet1.xml", SHEET.format("worksheet", '<sheetData><row><c t="s"><v>0</v></c><c><v>41.5</v></c></row></sheetData>'))
        packed.writestr("xl/worksheets/sheet2.xml", SHEET.format("worksheet", '<sheetData><row><c t="inlineStr"><is><t>Second page</t></is></c></row></sheetData>'))

    assert lacks(File("order.xlsx", holds=said), file) == expected


def test_the_window_follows_a_new_tab_and_comes_back_when_it_closes(window: Open) -> None:
    first = window.page
    play(window, Order, Order.leave)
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
        play(window, Order, Order.side)


def test_the_check_refuses_an_act_on_what_is_no_control() -> None:
    class Reading(Interaction):
        """Clicks what it reads."""

        on = Order
        touches = (Order.told, Hover(Order.told), Order.side)

    found = list(touched_controls(cast(Any, SimpleNamespace(elements={"Reading": Reading, "Order": Order}))))

    assert found == ["Reading touches told, a status, and a person acts on a control: name the control it stands on"]


def test_the_check_takes_a_heading_that_opens_for_editing() -> None:
    class Note(Screen):
        """A note whose title a person presses to rename it."""

        path = "/"
        shown = Part("heading", "{title}")

    class Rename(Interaction):
        """Presses the title."""

        on = Note
        touches = (Note.shown,)

    assert list(touched_controls(cast(Any, SimpleNamespace(elements={"Rename": Rename, "Note": Note})))) == []
