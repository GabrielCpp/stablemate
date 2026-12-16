"""A book's feature folders: `<entry point>/<feature>/` is gathered into the service, with its decisions and questions."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from book_todo import services_from
from conftest import write
from ostler.book import BookError
from ostler.book.cli import main
from ostler.environments import spec

SERVICE = """
from datetime import date
from ostler.book import Environment, Model, Service, Features

class Shop(Model):
    rules = ()


service = Service(name="shop", new_model=Shop, surface=lambda environment: None, features=Features(__package__),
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
    write(book.parent / "__init__.py", "")
    write(book / "__init__.py", "")
    write(book / "service.py", SERVICE)
    write(book / "api" / "buy" / "endpoint.py", CALLS)
    monkeypatch.chdir(tmp_path)
    with services_from(tmp_path):
        yield book


def test_a_call_in_a_feature_folder_is_an_endpoint_and_its_base_is_not(shop: Path, capsys: pytest.CaptureFixture[str]):
    assert main(["endpoints", "services.shop"]) == 0
    said = capsys.readouterr().out
    assert "Buy" in said and "Priced" not in said


def test_a_folder_no_module_can_be_imported_from_is_refused_with_the_name_to_write(shop: Path):
    write(shop / "api" / "send-back" / "endpoint.py", "")
    with pytest.raises(BookError, match="'send_back'"):
        main(["endpoints", "services.shop"])


def test_a_feature_holds_its_own_decisions_and_questions(shop: Path, capsys: pytest.CaptureFixture[str]):
    write(shop / "api" / "buy" / "decisions" / "one-price.md", "story: none\ndate: 2026-12-15\nelements: Buy\n\nOne price is kept.\n")
    write(shop / "api" / "buy" / "QUESTIONS.md", "- Buy: who sets the price?\n")
    assert main(["explain", "services.shop", "Buy"]) == 0
    said = capsys.readouterr().out
    assert "One price is kept." in said and "who sets the price?" in said
    main(["search", "services.shop", "price"])
    found = capsys.readouterr().out
    assert "api/buy/decisions/one-price.md" in found
    assert "api/buy/QUESTIONS.md:1" in found


@pytest.mark.parametrize("folder", ["stack", "ops"])
def test_a_stack_is_read_from_stack_and_from_ops(shop: Path, folder: str):
    write(shop / folder / "stack.yml", "services: {}\n")
    assert spec.load(shop.parents[1]).books["shop"].ops_dir == shop / folder


def test_a_book_with_both_stack_folders_is_refused(shop: Path):
    for folder in ("stack", "ops"):
        write(shop / folder / "stack.yml", "services: {}\n")
    assert spec.load(shop.parents[1]).errors == [
        "services/shop/ops/stack.yml: the book `shop` already has services/shop/stack/stack.yml: delete this one"]


def test_a_folder_that_holds_a_service_of_its_own_is_another_book(shop: Path, capsys: pytest.CaptureFixture[str]):
    write(shop / "web" / "service.py", "raise RuntimeError('read')\n")
    write(shop / "web" / "buy" / "endpoint.py", "raise RuntimeError('read')\n")
    assert main(["endpoints", "services.shop"]) == 0
    assert "Buy" in capsys.readouterr().out


def listing(shop: Path, *names: str) -> None:
    write(shop.parents[1] / "agents.yml", f"book:\n  home: repo\n  services: [{', '.join(names)}]\n")


def test_a_book_of_a_service_nobody_listed_is_refused(shop: Path, capsys: pytest.CaptureFixture[str]):
    listing(shop, "shop")
    main(["check", "services.shop"])
    assert "services:" not in capsys.readouterr().out
    listing(shop, "web")
    assert main(["check", "services.shop"]) == 1
    assert "'shop' is no service agents.yml lists (web)" in capsys.readouterr().out


def test_a_listed_service_with_no_book_is_a_note_for_one_book_and_fails_the_whole(shop: Path, capsys: pytest.CaptureFixture[str]):
    listing(shop, "shop", "web")
    main(["check", "services.shop"])
    assert "NOTE" in next(line for line in capsys.readouterr().out.splitlines() if "'web'" in line)
    assert main(["system", "services.shop", "--check"]) == 1
    assert "write one under services/web/" in capsys.readouterr().out
