"""A view is a page that names the book elements it rests on, and it is listed as stale when one of them says something else."""

from __future__ import annotations

import gc
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Iterator

import pytest

from book_fakes import isolated_services
from conftest import keep_book_in_repo
from ostler._vendor.stablemate_core import config as core_config
from ostler.book.index import cmd_search_book
from ostler.book.pages import cmd_pages
from test_book_pages import SHOP as ONE_ORDER

SHOP = ONE_ORDER.replace(
    'class Order(Action):\n    """Opens a ceramic order."""\n',
    'class Bowl:\n    pass\n\n\nclass Plate:\n    pass\n\n\nclass Order(Action):\n    accept = Bowl\n\n\n'
    'class Refund(Action):\n    """Returns the price of an order."""\n',
)

ORDERS = "date: 2026-11-30\npins: services.shop:Order, services.shop:Refund\n\nAn order is opened, then refunded.\n"
PLAIN = "date: 2026-11-30\n\nA glaze is a ceramic coating.\n"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _shop(root: Path, text: str = SHOP) -> None:
    _write(root / "services" / "__init__.py", "")
    _write(root / "services" / "shop" / "__init__.py", "")
    _write(root / "services" / "shop" / "service.py", text)
    for name in [n for n in sys.modules if n == "services" or n.startswith("services.")]:
        del sys.modules[name]
    importlib.invalidate_caches()
    _ = gc.collect()


def _pages(root: Path, **asked: object) -> int:
    return cmd_pages(SimpleNamespace(check=False, level=None, **asked), str(root))


@pytest.fixture
def root(tmp_path: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv(core_config.ARTIFACTS_DIR_ENV, str(tmp_path_factory.mktemp("artifacts")))
    keep_book_in_repo(tmp_path)
    for tmp in isolated_services(tmp_path, monkeypatch):
        _shop(tmp)
        _write(tmp / "product" / "orders.md", ORDERS)
        _write(tmp / "product" / "glaze.md", PLAIN)
        yield tmp


def test_a_stamp_keeps_what_each_pinned_element_says(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _pages(root, stamp="orders") == 0

    assert capsys.readouterr().out == "stamped product/orders.md: 2 pins\n"
    kept = (root / "product" / "orders.pins").read_text(encoding="utf-8")
    assert "== services.shop:Order\n" in kept
    assert "Order: accepts Bowl" in kept
    assert "Refund: accepts nothing" in kept


def test_a_stamped_view_is_not_stale_while_its_elements_say_the_same(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _pages(root, stamp="orders") == 0
    _ = capsys.readouterr()

    assert _pages(root, stale=True) == 0
    assert capsys.readouterr().out == "1 views, 0 stale\n"


def test_a_view_is_stale_when_a_pinned_element_says_something_else(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _pages(root, stamp="orders") == 0
    _ = capsys.readouterr()
    _shop(root, SHOP.replace("accept = Bowl", "accept = Plate"))

    assert _pages(root, stale=True) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "STALE product/orders.md"
    assert out[1] == "  services.shop:Order says something else:"
    assert "    -Order: accepts Bowl" in out
    assert "    +Order: accepts Plate" in out
    assert not any("Refund" in line for line in out)
    assert out[-1] == "1 views, 1 stale"


def test_a_view_is_stale_when_a_pinned_element_is_gone(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _pages(root, stamp="orders") == 0
    _ = capsys.readouterr()
    _shop(root, SHOP.replace("class Refund(Action):", "class Repay(Action):"))

    assert _pages(root, stale=True) == 1
    assert "  services.shop:Refund is gone" in capsys.readouterr().out.splitlines()


def test_a_view_names_the_fault_of_a_pinned_book_that_does_not_load(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _pages(root, stamp="orders") == 0
    _ = capsys.readouterr()
    _shop(root, SHOP + "\nraise RuntimeError('the kiln is cold')\n")

    assert _pages(root, stale=True) == 1
    assert "  services.shop:Order is in a book that does not load: RuntimeError: the kiln is cold" in capsys.readouterr().out.splitlines()


def test_a_view_never_stamped_is_stale(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _pages(root, stale=True) == 1
    out = capsys.readouterr().out.splitlines()
    assert "  services.shop:Order was never stamped" in out
    assert "  services.shop:Refund was never stamped" in out


def test_a_pin_added_after_the_stamp_is_stale_until_the_next_stamp(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(root / "product" / "orders.md", ORDERS.replace(", services.shop:Refund", ""))
    assert _pages(root, stamp="orders") == 0
    _write(root / "product" / "orders.md", ORDERS)
    _ = capsys.readouterr()

    assert _pages(root, stale=True) == 1
    assert capsys.readouterr().out.splitlines() == ["STALE product/orders.md", "  services.shop:Refund was never stamped", "1 views, 1 stale"]


def test_a_stamp_refuses_a_pin_no_book_has_and_keeps_nothing(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(root / "product" / "orders.md", ORDERS.replace("services.shop:Refund", "services.shop:Ship"))

    assert _pages(root, stamp="orders") == 1
    assert capsys.readouterr().out == "product/orders.md: no book has services.shop:Ship\n"
    assert not (root / "product" / "orders.pins").exists()


def test_a_stamp_refuses_a_page_with_no_pins(root: Path) -> None:
    with pytest.raises(SystemExit, match="product/glaze.md has no pins: line"):
        _ = _pages(root, stamp="glaze")


def test_a_stamp_refuses_a_name_no_page_has(root: Path) -> None:
    with pytest.raises(SystemExit, match="'kiln' names none"):
        _ = _pages(root, stamp="kiln")


def test_a_page_without_pins_is_no_view(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (root / "product" / "orders.md").unlink()

    assert _pages(root, stale=True) == 0
    assert capsys.readouterr().out == "0 views, 0 stale\n"


def test_the_kept_file_is_no_page(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _pages(root, stamp="orders") == 0
    _ = capsys.readouterr()

    assert _pages(root) == 0
    assert [line.split("  ")[1] for line in capsys.readouterr().out.splitlines()] == ["glaze", "orders"]


def test_search_finds_the_view_that_pins_an_element(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cmd_search_book(SimpleNamespace(service=None, term="Refund", kind="product")) == 0
    assert "orders" in capsys.readouterr().out
