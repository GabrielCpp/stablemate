"""What the recording shows a reviewer: the running step, the element about to be acted on, and nothing a check could mistake for the product."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from ostler.qa.harness_host import load_harness_module

sync_api = pytest.importorskip("playwright.sync_api")
viewing_module = load_harness_module("ostler_qa_viewing")

_FIELDS = "".join(f'<p><label>Field {n} <input name="f{n}"></label></p>' for n in range(12))
_PAGE = f"""
<h1>Contact</h1>
<div id="pane" style="height: 200px; overflow-y: scroll; border: 1px solid #888">
  {_FIELDS}
  <p><label>City <input name="city"></label></p>
  <p><label>Password <input name="password" type="password"></label></p>
  <button id="save" onclick="document.getElementById('status').textContent = 'Saved'">Save</button>
</div>
<p id="status"></p>
"""
_HOST = "document.getElementById('ostler-qa-viewing')"
_IN_PANE = """(el) => {
  const pane = document.getElementById('pane').getBoundingClientRect();
  const box = el.getBoundingClientRect();
  return box.top >= pane.top && box.bottom <= pane.bottom;
}"""


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    with sync_api.sync_playwright() as playwright:
        try:
            launched = playwright.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no chromium to drive: {exc}")
        yield launched
        launched.close()


@pytest.fixture
def page(browser: Any) -> Iterator[Any]:
    opened = browser.new_page(viewport={"width": 800, "height": 600})
    opened.set_content(_PAGE)
    yield opened
    opened.close()


@pytest.fixture
def acts() -> list[str]:
    return []


@pytest.fixture
def viewing(page: Any, acts: list[str]) -> Iterator[Any]:
    opened = viewing_module.Viewing(
        page, on_act=acts.append, safe=lambda text: text.replace("tok-SECRET-9", "[REDACTED]"), hold=False)
    opened.open()
    yield opened
    opened.close()


def test_a_field_below_the_fold_of_a_scrolled_form_is_brought_into_view_and_marked(page: Any, viewing: Any, acts: list[str]) -> None:
    city = page.get_by_label("City")
    assert page.evaluate("document.getElementById('pane').scrollTop") == 0
    assert city.evaluate(_IN_PANE) is False
    seen: list[Any] = []

    viewing.act(city, "Click", None, lambda: seen.append((city.evaluate(_IN_PANE), page.evaluate(f"{_HOST}.dataset.marked"))))

    assert seen == [(True, "yes")]
    assert page.evaluate(f"{_HOST}.dataset.marked") == ""


def test_an_act_is_written_down_in_the_words_a_reviewer_reads(page: Any, viewing: Any, acts: list[str]) -> None:
    page.get_by_label("City").fill("Montreal")
    page.locator("#save").click()

    assert acts == ['Type "Montreal" into field "City"', 'Click button "Save"']
    assert page.locator("#status").inner_text() == "Saved"
    assert page.get_by_label("City").input_value() == "Montreal"


def test_the_caption_names_the_running_step_and_the_act(page: Any, viewing: Any) -> None:
    viewing.show_step("fill the contact form")
    assert page.evaluate(f"{_HOST}.dataset.step") == "Step 1: fill the contact form"

    page.get_by_label("City").fill("Montreal")

    assert page.evaluate(f"{_HOST}.dataset.step") == "Step 1: fill the contact form"
    assert page.evaluate(f"{_HOST}.dataset.note") == 'Type "Montreal" into field "City"'


def test_a_password_and_a_secret_never_reach_the_caption_or_the_trail(page: Any, viewing: Any, acts: list[str]) -> None:
    page.get_by_label("Password").fill("hunter2-long")
    page.get_by_label("City").fill("tok-SECRET-9")

    assert acts == ['Type "••••••" into field "Password"', 'Type "[REDACTED]" into field "City"']
    assert "tok-SECRET-9" not in page.evaluate(f"{_HOST}.dataset.note")


def test_a_key_pressed_on_a_password_field_is_named(page: Any, viewing: Any, acts: list[str]) -> None:
    page.get_by_label("Password").press("Enter")

    assert acts == ['Press "Enter" on field "Password"']


def test_emptying_a_field_reads_as_clearing_it(page: Any, viewing: Any, acts: list[str]) -> None:
    page.get_by_label("City").fill("")

    assert acts == ['Clear field "City"']


def test_the_caption_moves_to_the_top_when_the_marked_element_sits_at_the_bottom(page: Any, viewing: Any) -> None:
    page.set_content('<button style="position: fixed; bottom: 4px; left: 40%">Save</button><p><label>City <input></label></p>')
    seen: list[str] = []

    viewing.act(page.get_by_role("button", name="Save"), "Click", None, lambda: seen.append(page.evaluate(f"{_HOST}.dataset.bar")))
    viewing.act(page.get_by_label("City"), "Click", None, lambda: seen.append(page.evaluate(f"{_HOST}.dataset.bar")))

    assert seen == ["top", "bottom"]


def test_the_caption_is_no_part_of_the_page_a_check_reads_or_a_screenshot_shows(page: Any, viewing: Any) -> None:
    plain = page.screenshot()
    viewing.show_step("fill the contact form")
    page.get_by_label("Field 1", exact=True).fill("x")
    page.get_by_label("Field 1", exact=True).fill("")
    page.evaluate("document.activeElement.blur()")

    assert page.get_by_text("fill the contact form").count() == 0
    assert "Step 1" not in page.locator("html").inner_text()
    assert page.get_by_role("button").count() == 1
    assert page.screenshot() == plain


def test_an_act_on_an_element_that_is_not_there_fails_as_it_does_without_the_viewing(page: Any, viewing: Any, acts: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(viewing_module, "FIND_WAIT_MS", 200)

    with pytest.raises(sync_api.TimeoutError):
        page.locator("#absent").click(timeout=200)

    assert len(acts) == 1
    assert acts[0].startswith("Click ")
    assert acts[0].endswith("(did not happen)")


def test_a_page_with_no_viewing_is_left_alone(browser: Any, viewing: Any, acts: list[str]) -> None:
    other = browser.new_page()
    other.set_content(_PAGE)

    other.get_by_label("City").fill("Montreal")

    assert other.evaluate(f"{_HOST} === null") is True
    assert acts == []
    other.close()


def test_a_page_that_reloads_gets_its_step_caption_back(page: Any, viewing: Any) -> None:
    viewing.show_step("save the contact")

    page.goto("data:text/html,<p>next page</p>")
    page.wait_for_function(f"{_HOST} !== null")

    assert page.evaluate(f"{_HOST}.dataset.step") == "Step 1: save the contact"
