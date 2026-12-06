"""A file a rule's source names counts as changed although it sits outside the app roots."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from book_fakes import TAKEN, app_repo, commit_files, sourced_book
from ostler.book import sources
from test_book_affected import affect

GUARD = "pkg/guard/check.go"
FILES = {
    "src/put.go": "package shelf\n\nfunc Put() int {\n\treturn 1\n}\n",
    GUARD: "package guard\n\nfunc Check() int {\n\treturn 1\n}\n",
    "pkg/other/free.go": "package other\n\nfunc Free() int {\n\treturn 1\n}\n",
}


def rooted_book(source: tuple[str, ...]) -> Any:
    book = sourced_book({})
    assert book.app is not None
    book.app = replace(book.app, roots=("src",))
    rule = replace(TAKEN, source=source)
    for action in sources.actions(book):
        if action.__name__ in ("Put", "Restock"):
            setattr(action, "rules", (rule,))
    return book


def change(where: Path, name: str) -> None:
    commit_files(where, {name: FILES[name].replace("return 1", "return 2")})


def test_a_change_to_a_file_a_rule_names_outside_the_roots_is_seen_as_changed(tmp_path: Path):
    where, base = app_repo(tmp_path, FILES)
    change(where, GUARD)
    found = sources.changed_since(rooted_book((f"{GUARD}::Check",)), str(where), base)
    assert list(found) == [GUARD]


def test_a_change_to_a_file_no_rule_names_outside_the_roots_stays_unseen(tmp_path: Path):
    where, base = app_repo(tmp_path, FILES)
    change(where, "pkg/other/free.go")
    assert sources.changed_since(rooted_book((f"{GUARD}::Check",)), str(where), base) == {}


def test_a_changed_rule_file_outside_the_roots_is_stale_for_every_action_that_checks_it(tmp_path: Path):
    where, base = app_repo(tmp_path, FILES)
    change(where, GUARD)
    report = sources.stale(rooted_book((f"{GUARD}::Check",)), str(where), str(tmp_path), since=base)
    assert list(report.stale["Put"]) == [f"{GUARD}::Check"]
    assert list(report.stale["Restock"]) == [f"{GUARD}::Check"]
    assert "Remove" not in report.stale


def test_a_changed_rule_file_outside_the_roots_affects_the_calls_of_the_actions_that_check_it(monkeypatch, tmp_path, capsys):
    where, base = app_repo(tmp_path, FILES)
    change(where, GUARD)
    _, found, _ = affect(monkeypatch, tmp_path, rooted_book((f"{GUARD}::Check",)), where, base, capsys)
    assert found["only"] == ["Arrives", "PutItem", "RestockItem"]
