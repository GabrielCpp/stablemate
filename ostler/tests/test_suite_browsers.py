"""What the suite gives a test that drives a browser: a bound a loaded machine does not reach, and no shared browser."""

from __future__ import annotations

import os

import pytest

from ostler.book import Browser


@pytest.fixture(scope="session")
def sharing_seen_before_any_test() -> str | None:
    return os.environ.get("OSTLER_SHARED_BROWSER")


def test_a_fixture_that_outlives_its_test_is_kept_off_the_shared_browser(sharing_seen_before_any_test: str | None):
    assert sharing_seen_before_any_test == "0"


def test_a_browser_a_test_builds_waits_past_what_a_loaded_machine_takes():
    assert Browser("http://127.0.0.1:1", "en").timeout >= 60_000


def test_a_browser_keeps_the_bound_its_test_states():
    assert Browser("http://127.0.0.1:1", "en", timeout=300).timeout == 300
