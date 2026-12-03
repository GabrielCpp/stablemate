"""Every catch-up test runs against a book whose repo declares a stack."""
from __future__ import annotations

import pytest
from unittest.mock import Mock

from workhorse_workflows.okf_book.shared import book_stack


@pytest.fixture(autouse=True)
def declared_stack(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(book_stack, "stack_near", Mock(return_value="book"))
