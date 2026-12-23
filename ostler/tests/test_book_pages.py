"""The company, team and product books: rules above any one service, searched beside the service books."""

from __future__ import annotations

import contextlib
import io
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Iterator

import pytest

from book_fakes import isolated_services
from conftest import keep_book_in_repo
from ostler._vendor.stablemate_core import book_branch
from ostler._vendor.stablemate_core import config as core_config
from ostler.book.pages import cmd_pages
from ostler import index, textanswers
from ostler.book import index as book_index
from ostler.book.index import cmd_search_book
from ostler.cli import main
from ostler.model import load as load_graph

SHOP = '''
from ostler.book import Action, Arrange, Service, Stack
from ostler.book.domain import State


class Order(Action):
    """Opens a ceramic order."""


class Opens(Arrange[int]):
    does = "A customer opens a ceramic order."
    carries = Order


service = Service(name="shop", new_model=State, surface=lambda environment: None, journeys=(),
                  stack=lambda directory: Stack((), directory), outside=(Opens,))
'''

GLAZE = "date: 2026-11-21\nsources: operator, 2026-11-21\n\nA glaze is a ceramic coating fired onto a piece.\nIt is never a paint.\n"
KILN = "date: 2026-11-20\n\nA kiln fires the ceramic piece twice.\n"
SLIP = "date: 2026-11-19\nstatus: superseded by kiln\n\nA slip is a ceramic clay in water.\n"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _shop(root: Path) -> None:
    _write(root / "services" / "__init__.py", "")
    _write(root / "services" / "shop" / "__init__.py", "")
    _write(root / "services" / "shop" / "service.py", SHOP)


def _product(root: Path, slug: str, text: str) -> None:
    _write(root / "product" / f"{slug}.md", text)


def _team(artifacts: Path, team: str, slug: str, text: str) -> None:
    _write(artifacts / "teams" / team / f"{slug}.md", text)


def _company(artifacts: Path, slug: str, text: str) -> None:
    _write(artifacts / "company" / f"{slug}.md", text)


def _on_team(root: Path, team: str) -> None:
    _write(root / "agents.yml", f"book:\n  home: repo\n  team: {team}\n")


@pytest.fixture
def artifacts(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path_factory.mktemp("artifacts")
    monkeypatch.setenv(core_config.ARTIFACTS_DIR_ENV, str(folder))
    return folder.resolve()


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, artifacts: Path) -> Iterator[Path]:
    keep_book_in_repo(tmp_path)
    for tmp in isolated_services(tmp_path, monkeypatch):
        _shop(tmp)
        yield tmp


def _search(term: str, service: str | None = None, kind: str | None = None) -> int:
    return cmd_search_book(SimpleNamespace(service=service, term=term, kind=kind))


def _found(out: str) -> list[str]:
    """Each hit as `<root>/<type> <where>`, read from the first of its two lines."""
    return [" ".join(line.split("  ")[1:3]).split(" — ")[0] for line in out.splitlines() if line[:1].isdigit()]


def _all_levels(root: Path, artifacts: Path) -> None:
    _on_team(root, "glaze-lab")
    _company(artifacts, "words", "date: 2026-11-01\n\nA ceramic is named in the singular.\n")
    _team(artifacts, "glaze-lab", "firing", "date: 2026-11-02\nstatus: accepted\n\nA ceramic is fired twice.\n")
    _product(root, "glaze", GLAZE)


def test_search_finds_a_product_page_with_no_service(root: Path, capsys: pytest.CaptureFixture[str]):
    _product(root, "glaze", GLAZE)
    assert _search("fired onto") == 0
    out = capsys.readouterr().out
    assert _found(out) == ["pages/product product/glaze"]
    assert "A glaze is a ceramic coating [fired] [onto] a piece." in out


def test_search_finds_every_level_with_no_service(root: Path, artifacts: Path, capsys: pytest.CaptureFixture[str]):
    _all_levels(root, artifacts)
    assert _search("ceramic") == 0
    found = _found(capsys.readouterr().out)
    assert {"pages/company company/words", "pages/team teams/glaze-lab/firing", "pages/product product/glaze"} <= set(found)


def test_search_finds_every_level_when_a_service_is_given(root: Path, artifacts: Path, capsys: pytest.CaptureFixture[str]):
    _all_levels(root, artifacts)
    assert _search("ceramic", service="services.shop") == 0
    roots = {hit.split("/")[0] for hit in _found(capsys.readouterr().out)}
    assert roots == {"pages", "books"}


def test_a_service_narrows_the_books_and_keeps_every_level(root: Path, artifacts: Path, capsys: pytest.CaptureFixture[str]):
    _all_levels(root, artifacts)
    assert _search("ceramic", service="services.shop") == 0
    assert all("services.shop" in hit for hit in _found(capsys.readouterr().out) if hit.startswith("books/"))


def test_no_team_in_agents_yml_leaves_the_team_folder_unread(root: Path, artifacts: Path, capsys: pytest.CaptureFixture[str]):
    _team(artifacts, "glaze-lab", "firing", "date: 2026-11-02\n\nA ceramic is fired twice.\n")
    assert _search("fired twice") == 1
    assert "teams/" not in capsys.readouterr().out


def test_another_teams_folder_is_never_read(root: Path, artifacts: Path, capsys: pytest.CaptureFixture[str]):
    _on_team(root, "glaze-lab")
    _team(artifacts, "kiln-crew", "firing", "date: 2026-11-02\n\nA ceramic is fired twice.\n")
    assert _search("fired twice") == 1
    assert "kiln-crew" not in capsys.readouterr().out


def test_missing_folders_change_nothing(root: Path, capsys: pytest.CaptureFixture[str]):
    _on_team(root, "glaze-lab")
    assert _search("ceramic") == 0
    assert {hit.split("/")[0] for hit in _found(capsys.readouterr().out)} == {"books"}


@pytest.mark.parametrize("level,where", [
    ("company", "pages/company company/words"),
    ("team", "pages/team teams/glaze-lab/firing"),
    ("product", "pages/product product/glaze"),
])
def test_each_level_kind_shows_only_that_level(root: Path, artifacts: Path, capsys: pytest.CaptureFixture[str], level: str, where: str):
    _all_levels(root, artifacts)
    assert _search("ceramic", kind=level) == 0
    assert _found(capsys.readouterr().out) == [where]


def test_the_decision_kind_excludes_every_level(root: Path, artifacts: Path, capsys: pytest.CaptureFixture[str]):
    _all_levels(root, artifacts)
    assert _search("ceramic", kind="decision") == 1
    assert capsys.readouterr().out == "nothing in the book says 'ceramic' as a decision\n"


def test_a_superseded_page_is_found_and_marked(root: Path, capsys: pytest.CaptureFixture[str]):
    _product(root, "slip", SLIP)
    assert _search("clay in water") == 0
    assert "pages/product  product/slip — slip (superseded)\n" in capsys.readouterr().out


def test_no_wider_folder_leaves_the_output_unchanged(root: Path, capsys: pytest.CaptureFixture[str]):
    assert _search("ceramic") == 0
    assert {hit.split("/")[0] for hit in _found(capsys.readouterr().out)} == {"books"}


def test_check_is_red_on_a_page_without_a_date(root: Path, capsys: pytest.CaptureFixture[str]):
    _product(root, "glaze", GLAZE)
    _product(root, "kiln", "sources: operator\n\nA kiln fires the piece.\n")
    assert cmd_pages(SimpleNamespace(check=True, level=None), str(root)) == 1
    out = capsys.readouterr().out
    assert "product/kiln.md has no date: line" in out
    assert "glaze" not in out


def test_check_is_red_on_an_empty_body_in_a_company_page(root: Path, artifacts: Path, capsys: pytest.CaptureFixture[str]):
    _company(artifacts, "kiln", "date: 2026-11-21\n\n")
    assert cmd_pages(SimpleNamespace(check=True, level=None), str(root)) == 1
    assert "company/kiln.md has an empty body" in capsys.readouterr().out


def test_check_is_green_on_complete_pages(root: Path, artifacts: Path, capsys: pytest.CaptureFixture[str]):
    _all_levels(root, artifacts)
    assert cmd_pages(SimpleNamespace(check=True, level=None), str(root)) == 0
    assert capsys.readouterr().out == ""


def test_the_list_names_each_page_in_level_order(root: Path, artifacts: Path, capsys: pytest.CaptureFixture[str]):
    _all_levels(root, artifacts)
    _product(root, "slip", SLIP)
    assert cmd_pages(SimpleNamespace(check=False, level=None), str(root)) == 0
    assert capsys.readouterr().out.splitlines() == [
        "company  words  2026-11-01  A ceramic is named in the singular.",
        "team  firing  2026-11-02  accepted  A ceramic is fired twice.",
        "product  glaze  2026-11-21  A glaze is a ceramic coating fired onto a piece.",
        "product  slip  2026-11-19  superseded by kiln  A slip is a ceramic clay in water.",
    ]


def test_a_page_under_features_is_listed_checked_and_found_by_its_place_in_the_tree(root: Path, capsys: pytest.CaptureFixture[str]):
    _product(root, "glaze", GLAZE)
    _product(root, "features/firing/kiln", "date: 2026-11-22\n\nA kiln fires a ceramic piece twice.\n")
    _product(root, "features/firing/cooling/rack", "sources: operator\n\nA rack cools the ceramic.\n")
    _product(root, "designs/draft", "A ceramic draft nobody filed.\n")
    assert cmd_pages(SimpleNamespace(check=False, level=None), str(root)) == 0
    assert capsys.readouterr().out.splitlines() == [
        "product  glaze  2026-11-21  A glaze is a ceramic coating fired onto a piece.",
        "product  features/firing/cooling/rack    A rack cools the ceramic.",
        "product  features/firing/kiln  2026-11-22  A kiln fires a ceramic piece twice.",
    ]
    assert cmd_pages(SimpleNamespace(check=True, level=None), str(root)) == 1
    assert capsys.readouterr().out.splitlines() == ["product/features/firing/cooling/rack.md has no date: line"]
    assert _search("kiln", kind="product") == 0
    assert _found(capsys.readouterr().out) == ["pages/product product/features/firing/kiln"]


def test_the_list_takes_one_level(root: Path, artifacts: Path, capsys: pytest.CaptureFixture[str]):
    _all_levels(root, artifacts)
    assert cmd_pages(SimpleNamespace(check=False, level="team"), str(root)) == 0
    assert capsys.readouterr().out.splitlines() == ["team  firing  2026-11-02  accepted  A ceramic is fired twice."]


def _code_repo(parent: Path, name: str, manifest: str = "") -> Path:
    folder = parent / name
    folder.mkdir()
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    if manifest:
        _write(folder / "agents.yml", manifest)
    return folder


def _in_products(artifacts: Path, product: str, slug: str, text: str) -> None:
    _write(artifacts / "products" / product / f"{slug}.md", text)


def _listed(level: str | None = None) -> list[str]:
    return [line for line in _pages_out(level)]


def _pages_out(level: str | None) -> list[str]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        assert cmd_pages(SimpleNamespace(check=False, level=level)) == 0
    return buffer.getvalue().splitlines()


def test_pages_from_a_lone_repository_list_its_product_folder_only(tmp_path: Path, artifacts: Path, monkeypatch: pytest.MonkeyPatch):
    repo = _code_repo(tmp_path, "acme")
    _in_products(artifacts, "acme", "glaze", GLAZE)
    _in_products(artifacts, "globex", "kiln", KILN)
    monkeypatch.chdir(repo)
    assert _listed() == ["product  glaze  2026-11-21  A glaze is a ceramic coating fired onto a piece."]


def test_pages_from_the_artifacts_folder_list_every_product(artifacts: Path, monkeypatch: pytest.MonkeyPatch):
    _in_products(artifacts, "acme", "glaze", GLAZE)
    _in_products(artifacts, "globex", "kiln", KILN)
    monkeypatch.chdir(artifacts)
    assert _listed("product") == [
        "product  glaze  2026-11-21  A glaze is a ceramic coating fired onto a piece.",
        "product  kiln  2026-11-20  A kiln fires the ceramic piece twice.",
    ]


def test_book_product_overrides_the_repository_name(tmp_path: Path, artifacts: Path, monkeypatch: pytest.MonkeyPatch):
    repo = _code_repo(tmp_path, "acme", "book:\n  product: globex\n")
    _in_products(artifacts, "acme", "glaze", GLAZE)
    _in_products(artifacts, "globex", "kiln", KILN)
    monkeypatch.chdir(repo)
    assert _listed() == ["product  kiln  2026-11-20  A kiln fires the ceramic piece twice."]


def test_team_is_read_from_the_code_repository_manifest(tmp_path: Path, artifacts: Path, monkeypatch: pytest.MonkeyPatch):
    repo = _code_repo(tmp_path, "acme", "book:\n  team: glaze-lab\n")
    _team(artifacts, "glaze-lab", "firing", "date: 2026-11-02\nstatus: accepted\n\nA ceramic is fired twice.\n")
    monkeypatch.chdir(repo)
    assert _listed("team") == ["team  firing  2026-11-02  accepted  A ceramic is fired twice."]


def test_search_heading_names_the_product(tmp_path: Path, artifacts: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):
    repo = _code_repo(tmp_path, "acme")
    _in_products(artifacts, "acme", "glaze", GLAZE)
    (artifacts / "services").mkdir()
    monkeypatch.chdir(repo)
    assert _search("fired onto") == 0
    out = capsys.readouterr().out
    assert _found(out) == ["pages/product products/acme/glaze"]


def _git(folder: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True)


def _committed_repo(folder: Path) -> Path:
    folder.mkdir(parents=True)
    _git(folder, "init", "--quiet", "-b", "main")
    _git(folder, "commit", "--quiet", "--allow-empty", "-m", "x")
    return folder.resolve()


@pytest.fixture
def branched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    config_file = tmp_path / "config.toml"
    config_file.write_text(f'worktree_dir = "{tmp_path / "trees"}"\n')
    monkeypatch.setenv(core_config.CONFIG_PATH_ENV, str(config_file))
    artifacts = _committed_repo(tmp_path / "artifacts-repo")
    monkeypatch.setenv(core_config.ARTIFACTS_DIR_ENV, str(artifacts))
    code = _committed_repo(tmp_path / "acme")
    _git(code, "worktree", "add", "--quiet", "-b", "feat/x", str(tmp_path / "acme-x"))
    on_branch = (tmp_path / "acme-x").resolve()
    book = book_branch.open_book_branch(on_branch)
    _in_products(book, "acme", "glaze", GLAZE)
    _git(book, "add", "products")
    _git(book, "commit", "--quiet", "-m", "add a product page")
    (book / "services").mkdir()
    return {"base": code, "branch": on_branch, "book": book}


def test_pages_from_a_checkout_on_a_book_branch_list_the_page_committed_there(branched: dict[str, Path], monkeypatch: pytest.MonkeyPatch):
    monkeypatch.chdir(branched["branch"])
    assert _listed() == ["product  glaze  2026-11-21  A glaze is a ceramic coating fired onto a piece."]


def test_search_from_a_checkout_on_a_book_branch_names_the_product(branched: dict[str, Path], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):
    monkeypatch.chdir(branched["branch"])
    assert _search("fired onto") == 0
    out = capsys.readouterr().out
    assert _found(out) == ["pages/product products/acme/glaze"]


def test_pages_from_a_checkout_on_the_base_branch_leave_out_the_branch_page(branched: dict[str, Path], monkeypatch: pytest.MonkeyPatch):
    monkeypatch.chdir(branched["base"])
    assert _listed() == []


def test_pages_from_an_artifacts_worktree_list_that_checkouts_products(branched: dict[str, Path], monkeypatch: pytest.MonkeyPatch):
    _in_products(branched["book"], "globex", "kiln", KILN)
    monkeypatch.chdir(branched["book"])
    assert _listed("product") == [
        "product  glaze  2026-11-21  A glaze is a ceramic coating fired onto a piece.",
        "product  kiln  2026-11-20  A kiln fires the ceramic piece twice.",
    ]


def test_pages_from_the_artifacts_folder_list_every_team(artifacts: Path, monkeypatch: pytest.MonkeyPatch):
    _team(artifacts, "glaze-lab", "firing", "date: 2026-11-02\n\nA ceramic is fired twice.\n")
    _team(artifacts, "kiln-crew", "cooling", "date: 2026-11-03\n\nA kiln cools overnight.\n")
    monkeypatch.chdir(artifacts)
    assert _listed("team") == [
        "team  firing  2026-11-02  A ceramic is fired twice.",
        "team  cooling  2026-11-03  A kiln cools overnight.",
    ]


def test_ostler_search_finds_a_book_element_by_kind_and_service(root: Path, artifacts: Path, capsys: pytest.CaptureFixture[str]):
    _all_levels(root, artifacts)
    assert main(["search", "ceramic order", "--kind", "action", "--service", "services.shop"]) == 0
    assert _found(capsys.readouterr().out) == ["books/action services.shop.service:Order"]


def test_ostler_search_reads_the_artifacts_docs(root: Path, artifacts: Path, capsys: pytest.CaptureFixture[str]):
    _write(artifacts / "docs" / "adr" / "glazing.md", "# Glazing\n\nWe glaze every piece twice.\n")
    assert main(["search", "glaze twice", "--root", "docs"]) == 0
    assert _found(capsys.readouterr().out) == ["docs/ docs/adr/glazing#glazing"]


def test_a_search_of_named_roots_reads_only_those_and_loads_no_book_it_leaves_out(root: Path, artifacts: Path, monkeypatch: pytest.MonkeyPatch):
    _all_levels(root, artifacts)
    graph = load_graph(root)
    with index.session(root, enabled=False):
        assert {hit["root"] for hit in textanswers.search(graph, "ceramic", root="books,pages")} == {"books", "pages"}
        monkeypatch.setattr(book_index, "text_of", lambda *_: pytest.fail("a book was loaded"))
        assert {hit["root"] for hit in textanswers.search(graph, "ceramic", root="pages")} == {"pages"}
