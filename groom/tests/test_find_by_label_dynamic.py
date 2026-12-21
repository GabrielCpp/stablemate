"""The web page finds a run by what it worked on: the run list, History and the command palette, by keyboard."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from _label_support import worked
from test_a11y_dynamic import (
    _UNAVAILABLE,
    _live,
    _open,
    _post_turn,
    _scan,
    teardown_module,  # noqa: F401
)
from test_figures_refresh_dynamic import _isolated_run
from test_history_dynamic import TABLE, _history, _history_page, _row

STORY = "S-77"
DAYS = 24


@contextmanager
def _labelled(*steps: dict) -> Iterator[None]:
    from groom import run_labels

    run_labels.record(list(steps))
    try:
        yield
    finally:
        run_labels.forget([step["run_id"] for step in steps])


def test_the_run_list_finds_a_live_run_by_its_story_and_shows_the_label():
    from playwright.sync_api import expect

    live = _live()
    assert live is not None, _UNAVAILABLE
    with _isolated_run("lab-live", spans=[]) as run, _labelled(worked(run, {"story": STORY})):
        page = _open(live)
        try:
            _post_turn(live, "00000000000000f1", usd=1.0, run=run, node="dev")
            expect(page.locator("#runs-list .row", has_text=run)).to_contain_text("$1.00")
            page.get_by_role("searchbox", name="Filter runs").fill(STORY.lower())
            rows = page.locator("#runs-list .row")
            expect(rows).to_have_count(1)
            expect(rows).to_contain_text(run)
            expect(rows).to_contain_text(f"story {STORY}")
        finally:
            page.close()


def test_history_finds_ended_runs_by_label_and_one_action_shows_the_matches_older_than_the_range():
    from playwright.sync_api import expect

    live = _live()
    assert live is not None, _UNAVAILABLE
    rows = [_row("hist-new", 2), _row("hist-other", 3), _row("hist-aged", 40 * DAYS)]
    with _history(*rows), _labelled(worked("hist-new", {"story": STORY}), worked("hist-aged", {"story": STORY})):
        page = _history_page(live)
        try:
            page.get_by_role("searchbox", name="Filter history").fill(STORY)
            table = page.get_by_role("table", name=TABLE).locator("tbody tr")
            expect(table).to_have_count(1)
            expect(table).to_contain_text("hist-new")
            expect(table).to_contain_text(f"story {STORY}")
            expect(page.locator("#history .h-older")).to_contain_text("1 older run matches.")
            violations = _scan(page)
            page.get_by_role("button", name="Show it").focus()
            page.keyboard.press("Enter")
            expect(table).to_have_count(2)
            expect(table.nth(1)).to_contain_text("hist-aged")
            expect(page.locator("#history .h-older")).to_be_empty()
        finally:
            page.close()
    assert violations == []


def test_the_palette_offers_an_ended_run_older_than_the_range_and_opens_it_in_history():
    from playwright.sync_api import expect

    live = _live()
    assert live is not None, _UNAVAILABLE
    with _history(_row("hist-new", 2), _row("hist-aged", 40 * DAYS)), _labelled(worked("hist-aged", {"story": STORY})):
        page = _open(live)
        try:
            page.keyboard.press("Control+k")
            page.keyboard.type(STORY)
            hits = page.locator("#palette-results .presult")
            expect(hits).to_have_count(1)
            expect(hits).to_contain_text(f"story {STORY}")
            page.keyboard.press("Enter")
            opened = page.locator('#history .row[aria-current="true"]')
            expect(opened).to_have_count(1)
            expect(opened).to_contain_text("hist-aged")
        finally:
            page.close()


def test_a_groom_that_keeps_every_run_still_shows_the_older_run_the_palette_opened(monkeypatch):
    from groom import store
    from playwright.sync_api import expect

    monkeypatch.setattr(store, "RETENTION_DAYS", 36500.0)
    live = _live()
    assert live is not None, _UNAVAILABLE
    with _history(_row("hist-new", 2), _row("hist-aged", 40 * DAYS)), _labelled(worked("hist-aged", {"story": STORY})):
        page = _open(live)
        try:
            page.keyboard.press("Control+k")
            page.keyboard.type(STORY)
            expect(page.locator("#palette-results .presult")).to_have_count(1)
            page.keyboard.press("Enter")
            expect(page.locator('#history .row[aria-current="true"]')).to_contain_text("hist-aged")
        finally:
            page.close()


def test_a_place_is_named_only_when_the_row_does_not_already_show_it():
    from playwright.sync_api import expect

    live = _live()
    assert live is not None, _UNAVAILABLE
    with _history(_row("hist-new", 2)), _labelled(worked("hist-new", {"story": STORY})):
        page = _history_page(live)
        try:
            box = page.get_by_role("searchbox", name="Filter history")
            found = page.locator("#history .found-by")
            box.fill("epic/a-1")
            expect(found).to_have_text("acme@epic/A-1")
            box.fill("hist-new")
            expect(page.get_by_role("table", name=TABLE).locator("tbody tr")).to_have_count(1)
            expect(found).to_have_count(0)
        finally:
            page.close()
