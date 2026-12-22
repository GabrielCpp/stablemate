"""What a page's calls answered is read from the browser, which keeps no body for an answer that has none."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from playwright.sync_api import Error

from ostler.servicebook.calls import Calls
from ostler.servicebook.values import Mismatch


class Buy:
    """Buys one thing."""


def answered(status: int, headers: dict[str, str] | None = None) -> Any:
    def gone() -> str:
        raise Error("No data found for resource with given identifier")

    return SimpleNamespace(status=status, headers=headers or {}, text=gone)


@pytest.mark.parametrize("status", [204, 205, 304])
def test_an_answer_that_never_has_a_body_reads_as_empty(status: int) -> None:
    assert Calls._text(Buy, answered(status)) == ""


def test_an_answer_sent_with_no_body_reads_as_empty() -> None:
    assert Calls._text(Buy, answered(201, {"content-length": "0"})) == ""


def test_an_answer_whose_body_the_browser_dropped_is_told() -> None:
    with pytest.raises(Mismatch, match="its answer was not kept"):
        Calls._text(Buy, answered(200, {"content-length": "12"}))
