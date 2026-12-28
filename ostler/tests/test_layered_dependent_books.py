from pathlib import Path
import argparse

from ostler.layered import changes
from ostler.layered.changes import Selection


def _make_layered_book(root: Path, module: str, service_code: str, entry_code: str = "") -> Path:
    folder = root.joinpath(*module.split("."))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "service.py").write_text(service_code, encoding="utf-8")
    if entry_code:
        (folder / "entries.py").write_text(entry_code, encoding="utf-8")
    return folder


def test_dependent_books_finds_sibling_layered_book_referencing_service(tmp_path):
    _make_layered_book(
        tmp_path,
        "services.acme.api",
        "from ostler.words import Service, about\n\nclass Api(Service):\n    entries = []\n",
    )
    _make_layered_book(
        tmp_path,
        "services.acme.web",
        "from ostler.words import Service, about\n\nclass Web(Service):\n    uses = 'services.acme.api'\n    entries = []\n",
        "from ostler.words import Entry, page\n\nclass Home(Entry):\n    on = page\n    uses = 'services.acme.api'\n",
    )

    deps = changes.dependent_books(tmp_path, "services.acme.api", ["GetNote"])
    assert len(deps) == 1
    assert deps[0]["book"] == "services.acme.web"
    assert deps[0]["book_kind"] == "product"
    assert "Home" in deps[0]["only"]


def test_dependent_books_excludes_self_and_unrelated_books(tmp_path):
    _make_layered_book(
        tmp_path,
        "services.acme.api",
        "from ostler.words import Service\n\nclass Api(Service):\n    entries = []\n",
    )
    _make_layered_book(
        tmp_path,
        "services.acme.billing",
        "from ostler.words import Service\n\nclass Billing(Service):\n    entries = []\n",
    )

    deps = changes.dependent_books(tmp_path, "services.acme.api", ["GetNote"])
    assert deps == []


def test_selection_report_includes_dependent_books():
    sel = Selection(
        plan="partial",
        entries={"GetNote": ["changed"]},
        dependent_books=[{"book": "services.acme.web", "book_kind": "product", "only": ["Home"], "elements": ["Home"], "paths": []}],
    )
    report = sel.report()
    assert report["dependent_books"] == sel.dependent_books
