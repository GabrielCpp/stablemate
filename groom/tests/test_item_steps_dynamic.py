"""A work item unfolded into its steps, on the page the operator gets."""
from __future__ import annotations

from collections.abc import Iterator

import pytest
from test_breakdown_dynamic import (
    _UNAVAILABLE,
    RUN,
    _live,
    _open,
    _pick_run,
    _rows,
    _scan,
    _seeded,
    _view,
    teardown_module,  # noqa: F401
)

TABLE = "Time and cost per work item"


@pytest.fixture
def page() -> Iterator:
    live = _live()
    assert live is not None, _UNAVAILABLE
    with _seeded(running=30.0):
        page = _open(live)
        try:
            _pick_run(page, RUN)
            _view(page, "By work item").click()
            yield page
        finally:
            page.close()


def _button(page, name: str):
    return page.get_by_role("table", name=TABLE).get_by_role("button", name=name, exact=True)


def _unfold(page, *names: str) -> None:
    for name in names:
        _button(page, f"Expand {name}").first.click()


def _read(page) -> list[list[str]]:
    return [[row[0].lstrip("▸▾ \n"), *row[1:]] for row in _rows(page, TABLE)]


def test_an_item_unfolds_into_the_time_and_cost_of_its_own_steps(page):
    _unfold(page, "alpha", "builder", "work")
    assert page.get_by_text("a step's share is of its item", exact=True).is_visible()
    rows = _read(page)
    names = [row[0] for row in rows]
    assert names == ["alpha", "builder", "work", "build", "review", "beta", "outside any work item", "Total"]
    assert rows[3][1:7] == ["1", "2m 30s", "75.0%", "$0.10", "2.0%", "0"], rows[3]
    assert rows[4][1:7] == ["1", "50s", "25.0%", "$5.00", "98.0%", "0"], rows[4]
    assert rows[0][2:6] == ["3m 20s", "50.0%", "$5.10", "50.0%"], rows[0]


def test_unfolding_one_item_leaves_the_other_shut_and_folds_back_from_the_keyboard(page):
    from playwright.sync_api import expect

    _unfold(page, "alpha")
    expect(_button(page, "Collapse alpha")).to_have_attribute("aria-expanded", "true")
    expect(_button(page, "Expand beta")).to_have_attribute("aria-expanded", "false")
    _button(page, "Collapse alpha").focus()
    page.keyboard.press("Enter")
    expect(_button(page, "Expand alpha")).to_be_focused()
    assert [row[0] for row in _read(page)][:2] == ["alpha", "beta"]


def test_an_unfolded_item_passes_an_axe_scan(page):
    _unfold(page, "alpha", "builder", "work")
    assert _scan(page) == []
