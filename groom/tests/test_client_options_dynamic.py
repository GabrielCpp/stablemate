"""Every option of the shared list, chosen in the browser's command palette."""
from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from test_a11y_dynamic import _UNAVAILABLE, _live, _open, _scan, teardown_module  # noqa: F401
from test_activity_step_gate_dynamic import _stepped
from test_checkout_selector_dynamic import _connect
from test_diff_tab_dynamic import _pick, _tab
from test_gate_strip_dynamic import _open_gate

from groom import attend_ledger
from groom.options import OPTIONS

PALETTE = "Jump to a run or run a command"


def _box_of(run: str) -> str:
    return f"{run}-box"[:12].ljust(12, "x")


@contextmanager
def _page(tmp_path: Path, run: str, *, gated: bool = False, pick: bool = True) -> Iterator:
    live = _live()
    assert live is not None, _UNAVAILABLE
    with _stepped(run, tmp_path) as name:
        sidecar = _connect(live, _box_of(name))
        page = _open(live)
        try:
            if gated:
                _open_gate(live, str(tmp_path / "gate.md"), "Keep the old header order?", _box_of(name))
            if pick:
                _pick(page, _box_of(name))
                page.wait_for_selector('#detail-panel .ov', timeout=30000)
            yield page
        finally:
            page.close()
            sidecar.drop()


def _choose(page, name: str) -> None:
    from playwright.sync_api import expect

    page.keyboard.press("Control+k")
    field = page.get_by_role("combobox", name=PALETTE)
    expect(field).to_be_focused()
    field.fill(name)
    found = page.get_by_role("option").filter(has=page.get_by_text(name, exact=True))
    expect(found).to_have_count(1)
    found.click()
    expect(field).to_be_hidden()


def _pressed(page, selector: str) -> None:
    from playwright.sync_api import expect

    expect(page.locator(selector)).to_have_attribute("aria-pressed", "true")


def _chip(key: str):
    return lambda page: _pressed(page, f'#detail-panel .feedbar [data-filter="{key}"]')


def _focused(page, role: str, name: str) -> None:
    from playwright.sync_api import expect

    expect(page.get_by_role(role, name=name)).to_be_focused()


def _at_the_newest(page) -> None:
    page.wait_for_selector("#detail-panel .tl .ev.sel", timeout=30000)


def _answering(page) -> None:
    page.wait_for_function("() => document.activeElement.matches('#detail .gate-blocks textarea')", timeout=30000)


def _folded(page) -> None:
    from playwright.sync_api import expect

    expect(page.locator("#detail .gate-blocks textarea")).to_be_hidden()


def _cleared(page) -> None:
    from playwright.sync_api import expect

    expect(page.locator("#detail-panel .act-search")).to_have_value("")
    expect(page.locator('#detail-panel [data-filter="problems"]').first).to_have_attribute("aria-pressed", "false")


def _since_branch(page) -> None:
    from playwright.sync_api import expect

    expect(page.get_by_role("button", name="Since branch start")).to_have_attribute("aria-pressed", "true")


def _next_problem(page) -> None:
    page.wait_for_selector("#detail-panel .tl .ev.bad.sel", timeout=30000)


REQUESTS = {"rescan": "/refresh", "read-again": "/overview"}
EFFECTS = {
    "answer": _answering, "fold-gates": _folded,
    "problems": _chip("problems"), "next-problem": _next_problem,
    "search": lambda page: _focused(page, "searchbox", "Search activity"),
    "work-item": lambda page: _focused(page, "combobox", "Work item"),
    "steps": _chip("steps"), "logs": _chip("logs"), "clear-filters": _cleared, "live": _at_the_newest, "raw": _chip("raw"),
    "diff-view": _since_branch, "checkout": lambda page: _focused(page, "combobox", "Checkout"),
}


def test_every_action_of_the_shared_list_has_a_browser_effect_to_check():
    assert {*EFFECTS, *REQUESTS} == {one.id for one in OPTIONS.actions}


@pytest.mark.parametrize("screen", OPTIONS.screens, ids=lambda one: one.id)
def test_a_screen_command_opens_the_screen_the_rail_names(tmp_path, screen):
    from playwright.sync_api import expect

    with _page(tmp_path, f"scr-{screen.id[:4]}", pick=False) as page:
        away = "settings" if screen.id == "runs" else "runs"
        page.locator(f'.act-btn[data-mode="{away}"]').click()
        _choose(page, f"Open {screen.label}")
        rail = page.locator(f'.act-btn[data-mode="{screen.id}"]')
        expect(rail).to_have_attribute("aria-pressed", "true")
        expect(rail).to_have_accessible_name(re.compile(screen.label))


@pytest.mark.parametrize("tab", OPTIONS.tabs, ids=lambda one: one.id)
def test_a_tab_command_shows_the_tab_of_the_open_run(tmp_path, tab):
    from playwright.sync_api import expect

    with _page(tmp_path, f"tab-{tab.id[:4]}") as page:
        expect(page.locator("#detail .dtabs").get_by_role("tab")).to_have_count(len(OPTIONS.tabs))
        _tab(page, "Activity" if tab.id != "activity" else "Overview").click()
        _choose(page, f"Show {tab.label} tab")
        expect(_tab(page, tab.label)).to_have_attribute("aria-selected", "true")


@pytest.mark.parametrize("action", OPTIONS.actions, ids=lambda one: one.id)
def test_an_action_command_works_from_the_overview_before_any_other_tab_was_read(tmp_path, action):
    with _page(tmp_path, f"a{OPTIONS.actions.index(action)}-{action.id[:4]}", gated=action.id in ("answer", "fold-gates")) as page:
        if action.id in ("answer", "fold-gates"):
            page.wait_for_selector("#detail .gate-blocks textarea", timeout=30000)
        if action.id in REQUESTS:
            with page.expect_request(lambda request: REQUESTS[action.id] in request.url, timeout=30000):
                _choose(page, action.label)
            return
        _choose(page, action.label)
        EFFECTS[action.id](page)


def test_the_arrows_keep_the_marked_command_in_sight_and_enter_chooses_it(tmp_path):
    from playwright.sync_api import expect

    with _page(tmp_path, "opt-none", pick=False) as page:
        page.keyboard.press("Control+k")
        page.get_by_role("combobox", name=PALETTE).fill("show")
        for _ in range(8):
            page.keyboard.press("ArrowDown")
        marked = page.locator(".presult.active")
        expect(marked).to_have_count(1)
        expect(marked).to_be_in_viewport()
        assert not _scan(page)
        page.get_by_role("combobox", name=PALETTE).fill("Open Settings")
        page.keyboard.press("Enter")
        expect(page.locator('.act-btn[data-mode="settings"]')).to_have_attribute("aria-pressed", "true")


def test_on_a_screen_with_no_run_a_run_command_says_to_open_one(tmp_path):
    from playwright.sync_api import expect

    live = _live()
    assert live is not None, _UNAVAILABLE
    with _stepped("opt-bare", tmp_path):
        page = _open(live)
        try:
            _choose(page, "Open Settings")
            _choose(page, "Show the problems")
            expect(page.get_by_text("Open a run first.")).to_be_visible()
            expect(page.locator('.act-btn[data-mode="runs"]')).to_have_attribute("aria-pressed", "true")
        finally:
            page.close()


def test_an_attendant_is_stopped_only_after_the_operator_confirms(tmp_path):
    from playwright.sync_api import expect

    with _page(tmp_path, "opt-stop", pick=False) as page:
        attend_ledger.attend_start("job-opt-1", run_id="opt-stop", workflow="coder", kind="gate", reason="open gate", session_id="sess-opt-1")
        stops: list[str] = []
        page.on("request", lambda request: stops.append(request.url) if request.url.endswith("/stop") else None)
        _choose(page, "Open Attendant")
        stop = page.get_by_role("button", name="Stop", exact=True)
        stop.click()
        asked = page.get_by_role("dialog").filter(has_text="Stop the attendant on coder?")
        expect(asked).to_be_visible()
        asked.get_by_role("button", name="Cancel").click()
        expect(asked).to_be_hidden()
        assert stops == []
        stop.click()
        with page.expect_request(lambda request: request.url.endswith("/stop"), timeout=30000):
            asked.get_by_role("button", name="Stop it").click()
