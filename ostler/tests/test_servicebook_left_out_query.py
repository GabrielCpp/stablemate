"""A query field the caller leaves out is not sent, and the fields it gives still are."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from ostler.servicebook import wire

ROUTE = "/notes/{noteId}?partId={partId}&formId={formId}"


@pytest.mark.parametrize("method", ["GET", "PUT"])
@pytest.mark.parametrize(
    ("sends", "asked"),
    [
        ({"noteId": "7", "partId": "a b", "formId": "f"}, "/notes/7?partId=a%20b&formId=f"),
        ({"noteId": "7", "partId": "p", "formId": None}, "/notes/7?partId=p"),
        ({"noteId": "7", "partId": None, "formId": None}, "/notes/7"),
        ({"noteId": "7", "partId": "", "formId": "f"}, "/notes/7?partId=&formId=f"),
    ],
)
def test_a_left_out_query_field_is_not_sent(
    monkeypatch: pytest.MonkeyPatch, method: str, sends: Mapping[str, Any], asked: str
) -> None:
    paths = list[str]()

    def call(address: str, method: str, path: str, headers: Mapping[str, str], body: bytes | None) -> wire.Said:
        paths.append(path)
        return wire.Said(200, "{}")

    monkeypatch.setattr(wire, "call", call)
    wire.http_ask("http://desk.test", f"{method} {ROUTE}", sends, {})
    assert paths == [asked]
