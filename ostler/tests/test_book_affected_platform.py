"""`ostler book affected` names the routers, runtimes and resources whose code a change touched, and prints the run that plays them."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from book_fakes import affected_report, app_repo, commit_files, shelf_book
from ostler.book import App, Resource, Route, Router, Runtime
from ostler.book.service import Service


class Front(Router):
    host = "front"
    routes = (Route("/api/**", to="shelf"),)
    source = ("front.go",)


class Bucket(Resource):
    kind = "bucket"
    name = "acme-bucket"
    source = ("bucket.go",)


class Where(Runtime):
    host = "shelf"
    name = "acme-shelf"
    source = ("where.go",)


FILES = {name: f"package shelf\n\nfunc {name[:-3].title()}() int {{\n\treturn 1\n}}\n" for name in ("front.go", "bucket.go", "where.go", "idle.go")}


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Path, str]:
    return app_repo(tmp_path, FILES)


def platform_book() -> Service[Any]:
    book = shelf_book(())
    book.routers, book.resources, book.runtimes = (Front,), (Bucket,), (Where,)
    book.app = App(roots=(".",), verified="VERIFIED", ignore=())
    return book


@pytest.mark.parametrize("changed, element", [("front.go", "Front"), ("bucket.go", "Bucket"), ("where.go", "Where")])
def test_a_change_to_the_source_of_a_platform_element_prints_a_run_command_that_names_it(monkeypatch, tmp_path, capsys, repo, changed, element):
    where, base = repo
    commit_files(where, {changed: FILES[changed].replace("return 1", "return 2")})
    code, found, printed = affected_report(monkeypatch, tmp_path, platform_book(), capsys, "--app", str(where), "--since", base)
    assert found["direct_only"] == [element]
    assert f"ostler book run services.shelf --only {element}" in printed


def test_a_change_to_a_file_no_platform_element_names_plays_none_of_them(monkeypatch, tmp_path, capsys, repo):
    where, base = repo
    commit_files(where, {"idle.go": FILES["idle.go"].replace("return 1", "return 2")})
    _, found, printed = affected_report(monkeypatch, tmp_path, platform_book(), capsys, "--app", str(where), "--since", base)
    assert found["direct_only"] == []
    assert "--only" not in printed
