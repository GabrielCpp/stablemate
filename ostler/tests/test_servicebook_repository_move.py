"""`migrate --all` moves the books of a repository whose folder no import can name."""

from __future__ import annotations

from pathlib import Path

import pytest

from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.migration import migrate


def _hyphenated(tmp_path: Path) -> Path:
    root = tmp_path / "artifacts"
    books = {
        "services/acme-shop/api/service.py": (
            "from ostler.servicebook import Entry, Service\n"
            "service = Service('api', about='API.', app='api', entries=(Entry('api', 'http', address='api'),))\n"
        ),
        "services/acme-shop/infra/service.py": (
            "from ostler.servicebook import Entry, Service\n"
            "service = Service('infra', about='Holds services.acme-shop.api.', app='infra', entries=(Entry('infra', 'http', address='infra'),))\n"
        ),
        "services/acme-shop/systems/shop/manuals/shop.md": "# Shop\n",
        "services/acme-shop-two/api/notes.md": "services/acme-shop-two/api\n",
    }
    for name, text in books.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def _sources(root: Path) -> dict[Path, bytes]:
    return {path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file() and path.suffix != ".pyc"}


def test_migrate_all_moves_a_hyphenated_repository_folder_to_an_importable_name(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _hyphenated(tmp_path)
    assert migrate(Library(root), None, all_repo=True, repository="acme-shop") == 0
    plan_text = capsys.readouterr().out
    assert "repository\tservices/acme-shop\tservices/acme_shop" in plan_text

    plan = tmp_path / "plan"
    plan.write_text(plan_text, encoding="utf-8")
    assert migrate(Library(root), None, all_repo=True, repository="acme-shop", plan_file=str(plan)) == 0
    assert not (root / "services/acme-shop").exists()
    assert (root / "services/acme_shop/systems/shop/manuals/shop.md").is_file()
    assert "services.acme_shop.api" in (root / "services/acme_shop/infra/service.py").read_text(encoding="utf-8")
    assert (root / "services/acme-shop-two/api/notes.md").read_text(encoding="utf-8") == "services/acme-shop-two/api\n"
    assert Library(root).siblings("acme_shop") == ["services.acme_shop.api", "services.acme_shop.infra"]


def test_a_failed_plan_puts_a_moved_repository_folder_back(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _hyphenated(tmp_path)
    before = _sources(root)
    plan = tmp_path / "plan"
    plan.write_text("repository\tservices/acme-shop\tservices/acme_shop\nremove\tservices/acme_shop/api/service.py\t-\n", encoding="utf-8")
    assert migrate(Library(root), None, all_repo=True, repository="acme-shop", plan_file=str(plan)) == 1
    assert _sources(root) == before
    assert not (root / "services/acme_shop").exists()


def test_one_book_of_a_hyphenated_repository_is_sent_to_all(tmp_path: Path) -> None:
    with pytest.raises(BookError, match="--all"):
        migrate(Library(_hyphenated(tmp_path)), "services.acme-shop.api")


def test_the_format_goes_on_the_service_and_not_on_its_first_entry(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _hyphenated(tmp_path)
    front = root / "services/acme-shop/api/service.py"
    front.write_text(
        "from ostler.servicebook import Entry, Service\n\nservice = Service(\n    'api',\n    about='É.',\n    app='api',\n    entries=(\n"
        "        Entry('api', 'http', address='api'),\n        Entry('cli', 'command', address='api'),\n    ),\n)\n",
        encoding="utf-8",
    )
    assert migrate(Library(root), None, all_repo=True, repository="acme-shop") == 0
    plan = tmp_path / "plan"
    plan.write_text(capsys.readouterr().out, encoding="utf-8")

    assert migrate(Library(root), None, all_repo=True, repository="acme-shop", plan_file=str(plan)) == 0, capsys.readouterr().err
    moved = (root / "services/acme_shop/api/service.py").read_text(encoding="utf-8")
    assert moved.endswith("address='api'),\n    ),\n    format=1,\n)\n")
