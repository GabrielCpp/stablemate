"""A book root owns the `services` package, even when a regular `services` package of another root is on the import path."""

from __future__ import annotations

import importlib
import inspect
import sys
from pathlib import Path
from typing import Any

import pytest

from ostler.servicebook import words
from ostler.servicebook.loading import BookError, Library, install


def test_a_root_whose_services_has_no_init_still_wins_over_a_regular_package_elsewhere(tmp_path: Path) -> None:
    other = tmp_path / "other"
    (other / "services").mkdir(parents=True)
    (other / "services" / "__init__.py").write_text("")
    root = tmp_path / "root"
    (root / "services" / "acme").mkdir(parents=True)
    (root / "services" / "acme" / "kept.py").write_text("value = 7\n")
    sys.path.insert(0, str(other))
    importlib.invalidate_caches()
    importlib.import_module("services")

    install(root)

    assert importlib.import_module("services.acme.kept").value == 7


def test_a_frame_with_no_file_is_still_read_once_a_root_with_no_init_takes_over(tmp_path: Path) -> None:
    regular, spread = tmp_path / "regular", tmp_path / "spread"
    for root in (regular, spread):
        (root / "services" / "acme").mkdir(parents=True)
    (regular / "services" / "__init__.py").write_text("")
    of_no_file: dict[str, Any] = {"inspect": inspect}
    exec(compile("def read():\n    return inspect.stack()", "<of no file>", "exec"), of_no_file)
    install(regular)
    importlib.import_module("services")
    of_no_file["read"]()

    install(spread)

    assert of_no_file["read"]()[0].filename == "<of no file>"


def test_an_element_that_does_not_load_is_named_with_its_file_and_line(tmp_path: Path) -> None:
    book = tmp_path / "services" / "acme" / "shop"
    book.mkdir(parents=True)
    (book / "service.py").write_text('from services.acme.shop import notes\nabout="a shop"\n')
    (book / "notes.py").write_text('from ostler.servicebook import Field\n\ntext = Field(str, codes="shop.py::text")\n')

    with pytest.raises(BookError, match=r"notes\.py:3: TypeError: .*codes"):
        Library(tmp_path).book("services.acme.shop")


def test_a_fixture_takes_its_values_in_order_or_by_name() -> None:
    @words.fixture(None)
    def a_note(text: str = "", author: str = ""):
        yield text, author

    assert a_note("milk", author="ana").sends == {"text": "milk", "author": "ana"}


def test_a_field_and_a_part_read_as_a_person_names_them() -> None:
    class Note:
        text = words.Field(str)
        title = words.Part("heading", "Notes")

    assert (repr(Note.text), repr(Note.title)) == ("Note.text", 'heading "Notes"')
