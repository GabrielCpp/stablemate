"""A book's feature folders: `systems/<entry point>/<feature>/` is gathered into the service, with its decisions and questions."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from book_todo import import_state_kept
from conftest import write
from ostler.book import BookError
from ostler.book.cli import main
from ostler.environments import spec

SERVICE = """
from datetime import date
from ostler.book import Environment, Model, Service, Systems

class Shop(Model):
    rules = ()


service = Service(name="shop", new_model=Shop, surface=lambda environment: None, systems=Systems(__package__),
                  environments={"local": Environment("local", {})}, default_environment="local")
"""
CALLS = """
from ostler.book import Answer, Endpoint

class Priced(Endpoint):
    answers = (Answer(200, None, "done"),)

class Buy(Priced):
    method = "POST"
    path = "/orders"
    does = "Buys."
    source = ("shop.py::buy",)
"""


@pytest.fixture
def shop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    write(tmp_path / "agents.yml", "book:\n  home: repo\n")
    book = tmp_path / "services" / "shop"
    write(book / "__init__.py", "")
    write(book / "service.py", SERVICE)
    write(book / "systems" / "api" / "buy" / "endpoint.py", CALLS)
    monkeypatch.chdir(tmp_path)
    with import_state_kept():
        sys.path.insert(0, str(tmp_path))
        yield book


def test_a_call_in_a_feature_folder_is_an_endpoint_and_its_base_is_not(shop: Path, capsys: pytest.CaptureFixture[str]):
    assert main(["endpoints", "services.shop"]) == 0
    said = capsys.readouterr().out
    assert "Buy" in said and "Priced" not in said


def test_a_folder_no_module_can_be_imported_from_is_refused_with_the_name_to_write(shop: Path):
    write(shop / "systems" / "api" / "send-back" / "endpoint.py", "")
    with pytest.raises(BookError, match="'send_back'"):
        main(["endpoints", "services.shop"])


def test_a_feature_holds_its_own_decisions_and_questions(shop: Path, capsys: pytest.CaptureFixture[str]):
    write(shop / "systems" / "api" / "buy" / "decisions" / "one-price.md", "story: none\ndate: 2026-12-15\nelements: Buy\n\nOne price is kept.\n")
    write(shop / "systems" / "api" / "buy" / "QUESTIONS.md", "- Buy: who sets the price?\n")
    assert main(["explain", "services.shop", "Buy"]) == 0
    said = capsys.readouterr().out
    assert "One price is kept." in said and "who sets the price?" in said
    main(["search", "services.shop", "price"])
    found = capsys.readouterr().out
    assert "systems/api/buy/decisions/one-price.md" in found
    assert "systems/api/buy/QUESTIONS.md:1" in found


@pytest.mark.parametrize("folder", ["stack", "ops"])
def test_a_stack_is_read_from_stack_and_from_ops(shop: Path, folder: str):
    write(shop / folder / "stack.yml", "services: {}\n")
    assert spec.load(shop.parents[1]).books["shop"].ops_dir == shop / folder


def test_a_book_with_both_stack_folders_is_refused(shop: Path):
    for folder in ("stack", "ops"):
        write(shop / folder / "stack.yml", "services: {}\n")
    assert spec.load(shop.parents[1]).errors == [
        "services/shop/ops/stack.yml: the book `shop` already has services/shop/stack/stack.yml: delete this one"]
