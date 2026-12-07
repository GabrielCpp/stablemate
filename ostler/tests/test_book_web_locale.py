"""A browser opens in the language and locale it is given."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from pageserver import serving

from ostler.book import Browser

PAGE = b"<!doctype html><html><body><h1>Hello</h1></body></html>"
ROUTES = {path: ("text/html", PAGE) for path in ("/", "/?lang=es", "/?lang=fr")}


@pytest.fixture(scope="module")
def page() -> Iterator[str]:
    with serving(ROUTES) as url:
        yield url


def _locale_of(page: str, lang: str = "", locales: dict[str, str] | None = None) -> tuple[str, str, dict]:
    found = Browser(page, lang, locales=locales)
    found.start()
    options: list[dict] = []
    made = found._browser.new_context

    def spy(**given: object) -> object:
        options.append(given)
        return made(**given)

    found._browser.new_context = spy
    try:
        found._make()
        found.open("/")
        return found.page.evaluate("navigator.language"), found.page.url, options[0]
    finally:
        found.stop()


def test_a_browser_opens_in_the_language_it_was_given(page: str):
    language, url, _ = _locale_of(page, lang="es")
    assert language == "es"
    assert url.endswith("/?lang=es")


def test_a_browser_opens_in_the_locale_its_surface_names_for_the_language(page: str):
    language, _, _ = _locale_of(page, lang="fr", locales={"fr": "fr-CA"})
    assert language == "fr-CA"


def test_a_browser_with_no_language_sets_no_locale_and_no_query(page: str):
    _, url, options = _locale_of(page)
    assert "locale" not in options
    assert "?" not in url
