"""A migrated book still imports the modules the migration moved."""

from __future__ import annotations

from pathlib import Path

import pytest

from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.migration import migrate
from ostler.servicebook.moved_imports import follow_moves


def _service(name: str) -> str:
    return (
        "from ostler.servicebook import Entry, Service\n"
        f"service = Service('{name}', about='It.', app='{name}', entries=(Entry('api', 'http', address='{name}'),))\n"
    )


def test_a_migrated_repository_loads_every_book_that_reads_a_moved_state(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "artifacts"
    files = {
        "services/acme/api/service.py": _service("api"),
        "services/acme/api/state/orders.py": "class Order:\n    pass\n",
        "services/acme/api/surface/http/list_orders.py": "from ...state.orders import Order\n\nRead = Order\n",
        "services/acme/web/service.py": _service("web"),
        "services/acme/web/business/show.py": (
            "from ...api.state.orders import (\n    Order,\n)\nfrom ...api.surface.http.list_orders import Read\n\nShown = (Order, Read)\n"
        ),
    }
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    assert migrate(Library(root), None, all_repo=True, repository="acme") == 0
    plan = tmp_path / "plan"
    plan.write_text(capsys.readouterr().out, encoding="utf-8")

    assert migrate(Library(root), None, all_repo=True, repository="acme", plan_file=str(plan)) == 0, capsys.readouterr().err

    assert Library(root).book("services.acme.web").service.format == 1
    assert (root / "services/acme/api/list_orders.py").read_text(encoding="utf-8").startswith("from .model.orders import Order\n")


def test_an_import_of_two_modules_that_part_ways_is_refused() -> None:
    moves = {"services/acme/api/surface/http/a.py": "services/acme/api/a.py"}
    with pytest.raises(BookError, match="split that import first"):
        follow_moves("from .http import a, b\n", "services/acme/api/surface/read.py", moves)


def test_a_target_that_names_no_book_is_refused_in_words(tmp_path: Path) -> None:
    with pytest.raises(BookError, match="'acme' names no book"):
        migrate(Library(tmp_path), "acme", all_repo=True)
