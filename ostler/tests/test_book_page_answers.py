"""`PageAnswers`: a todo page's own request comes back failed or empty, whatever the server holds."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, cast

import pytest
from ostler.book.cast import SOLE
from ostler.book.dependencies import Answered, PageAnswers, Told
from ostler.book.errors import BookError
from ostler.book.pageanswers import Fulfilling, Rule, answering
from ostler.book.pagesurface import PageSurface
from ostler.book.wanted import request
from pageserver import serving

sync_api = pytest.importorskip("playwright.sync_api")

_PAGE = b"""<!doctype html><title>t</title><div id="out">loading</div><script>
fetch('/api/todos').then(r => r.ok ? r.json() : Promise.reject(r.status)).then(
  d => { document.getElementById('out').textContent = d.length ? d.join(',') : 'nothing to do'; },
  s => { document.getElementById('out').textContent = 'failed ' + s; });
</script>"""


@pytest.fixture
def address() -> Iterator[str]:
    with serving({"/": ("text/html", _PAGE), "/api/todos": ("application/json", json.dumps(["milk", "eggs"]).encode())}) as url:
        yield f"{url}/"


@dataclass
class Opened:
    page: Any
    url: str


@pytest.fixture
def page(address: str) -> Iterator[Opened]:
    with sync_api.sync_playwright() as pw:
        browser = pw.chromium.launch()
        yield Opened(browser.new_page(), address)
        browser.close()


def _shown(page: Opened, wait: str) -> str:
    page.page.goto(page.url)
    page.page.wait_for_function("document.getElementById('out').textContent !== 'loading'")
    return page.page.text_content("#out") or ""


def test_the_server_answer_shows_when_no_rule_is_set(page):
    assert _shown(page, "") == "milk,eggs"


def test_a_failed_answer_reaches_the_page_in_place_of_the_server_list(page):
    rules = Fulfilling()
    rules.add(page.page, request("GET", "/api/todos"), 500, None)
    assert _shown(page, "") == "failed 500"
    assert rules.release(page.page) == []


def test_an_empty_list_answer_reaches_the_page(page):
    rules = Fulfilling()
    rules.add(page.page, request("GET", "/api/todos"), 200, "[]")
    assert _shown(page, "") == "nothing to do"


def test_a_rule_the_page_never_met_is_named_when_released(page):
    rules = Fulfilling()
    rules.add(page.page, request("GET", "/api/archive"), 500, None)
    assert _shown(page, "") == "milk,eggs"
    assert rules.release(page.page) == ["the page never sent GET /api/archive, so its answer was never given"]


def test_a_released_rule_no_longer_answers(page):
    rules = Fulfilling()
    rules.add(page.page, request("GET", "/api/todos"), 500, None)
    rules.release(page.page)
    assert _shown(page, "") == "milk,eggs"


def test_the_step_tells_the_model_and_the_surface():
    told: list[tuple[object, int, object]] = []
    surface = SimpleNamespace(name="web", answering=lambda *a: told.append(a))
    model = SimpleNamespace(told=Told(), rows=lambda: ())
    step = PageAnswers(request("GET", "/api/todos"), body="[]")
    result = answering(step, model, surface)
    assert result.ok
    assert model.told.page_answer(request("GET", "/api/todos")) == Answered(200, "[]")
    assert told == [(step.request, 200, "[]")]
    assert str(step) == "the page's GET /api/todos comes back with 200"


def test_a_surface_that_is_not_a_page_refuses_the_step():
    model = SimpleNamespace(told=Told(), rows=lambda: ())
    result = answering(PageAnswers(request("GET", "/api/todos")), model, SimpleNamespace(name="device"))
    assert not result.ok
    assert "only a web page can" in result.note


def test_a_surface_reset_raises_for_an_answer_the_page_never_asked_for(monkeypatch):
    surface = PageSurface.__new__(PageSurface)
    surface.fulfilling = Fulfilling()
    surface.browser = SimpleNamespace(page=None, set_offline=lambda off: None, resize=lambda v: None)
    monkeypatch.setattr(PageSurface, "restore", lambda self: None)
    monkeypatch.setattr(PageSurface, "open", lambda self: None)
    surface.fulfilling.rules.append(Rule(request("GET", "/api/todos"), None, "GET /api/todos"))
    with pytest.raises(BookError, match="never sent GET /api/todos"):
        surface.reset()
    assert surface.fulfilling.rules == []
    assert SOLE.handle == "user"


def test_a_scene_reached_by_a_page_answer_tells_the_model():
    from datetime import date

    from ostler.book.state import Scene

    model = SimpleNamespace(told=Told(), today=date(2026, 1, 1))
    step = PageAnswers(request("GET", "/api/todos"), status=500)
    Scene("failed", "the list fails", lambda today: (step,)).arrange(cast(Any, model))
    assert model.told.page_answer(request("GET", "/api/todos")) == Answered(500, None)
