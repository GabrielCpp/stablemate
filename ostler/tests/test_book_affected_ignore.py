"""`ostler book affected` leaves out a changed symbol that an ignore pattern names as `<path>::<symbol>`."""

from __future__ import annotations

from book_fakes import app_repo, commit_files, sourced_book
from test_book_affected import FILES, affect, edited


def test_a_symbol_the_book_ignores_by_path_is_listed_as_ignored_and_the_rest_of_its_file_stays_uncovered(monkeypatch, tmp_path, capsys):
    where, base = app_repo(tmp_path, FILES)
    commit_files(where, edited("box.go", "return 1", "return 3"))
    book = sourced_book({}, ignore=("*_test.go", "box.go::Fill"))
    _, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert found["ignored"] == ["box.go::Fill"]
    assert found["uncovered"] == []


def test_a_symbol_beside_an_ignored_symbol_is_still_uncovered(monkeypatch, tmp_path, capsys):
    where, base = app_repo(tmp_path, FILES)
    commit_files(where, edited("box.go", "return 2", "return 4"))
    book = sourced_book({}, ignore=("*_test.go", "box.go::Fill"))
    code, found, _ = affect(monkeypatch, tmp_path, book, where, base, capsys)
    assert found["uncovered"] == [{"path": "box.go", "function": "Empty"}]
    assert code == 1
