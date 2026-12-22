"""A stack starts its services in the order their needs give, the ones that run once included."""

from __future__ import annotations

from pathlib import Path

import pytest

from ostler.servicebook.stack import Stack, read_stack

STACK = """
services:
  tables:
    about: creates the tables
    once: true
    outputs: [TABLE]
  notes:
    about: keeps the notes
    needs: [tables]
    address: notes
  first-notes:
    about: loads the first notes through the service, because the desk starts with some
    once: true
    needs: [tables, notes]
"""


def test_a_service_that_runs_once_runs_after_the_service_it_needs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "stack.yml").write_text(STACK, encoding="utf-8")
    stack = read_stack(tmp_path / "stack.yml", {}, tmp_path, copy_dir=tmp_path / "copy")
    told: list[str] = []

    def compose(self: Stack, *words: str, timeout: float) -> None:
        told.append(" ".join(word for word in words if word in self.parts))

    monkeypatch.setattr(Stack, "_prepare", lambda self: None)
    monkeypatch.setattr(Stack, "_render", lambda self: None)
    monkeypatch.setattr(Stack, "_compose", compose)
    monkeypatch.setattr(Stack, "output", lambda self: {"TABLE": "notes"})
    monkeypatch.setattr(Stack, "wait", lambda self, part, *, wait_seconds: told.append(f"{part.name} answers"))

    stack.up()

    ran = [each for each in told if each]
    assert ran[0] == "tables"
    assert ran[-1] == "first-notes"
    assert ran.index("notes answers") < ran.index("first-notes")
