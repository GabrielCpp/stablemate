"""A rule names the code it enforces, and the actions that check it carry that pointer."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from book_fakes import TAKEN, app_repo, commit_files, sourced_book
from ostler.book import sources
from test_book_affected import FILES, affect, edited

CHECK = ("drawer.go::Open",)


def with_a_sourced_rule(book: Any) -> Any:
    sourced_rule = replace(TAKEN, source=CHECK)
    for action in sources.actions(book):
        if action.__name__ in ("Put", "Restock"):
            setattr(action, "rules", (sourced_rule,))
    return book


def test_a_rule_without_a_source_adds_no_pointer_to_its_actions():
    assert TAKEN.source == ()
    assert sources.raw(sourced_book({}))["Put"] == ()


def test_the_actions_checking_a_rule_carry_its_source_pointer():
    held = sources.raw(with_a_sourced_rule(sourced_book({"Put": ("put.go::Put",)})))
    assert held["Put"] == ("put.go::Put", *CHECK)
    assert held["Restock"] == CHECK
    assert held["Remove"] == ()


def test_a_change_to_the_code_of_a_shared_rule_is_stale_for_every_action_that_checks_it(tmp_path: Path):
    where, base = app_repo(tmp_path, FILES)
    commit_files(where, edited("drawer.go", "return 1", "return 2"))
    report = sources.stale(with_a_sourced_rule(sourced_book({})), str(where), str(tmp_path), since=base)
    assert "drawer.go" not in report.unnamed
    assert list(report.stale["Put"]) == ["drawer.go::Open"]
    assert list(report.stale["Restock"]) == ["drawer.go::Open"]
    assert "Remove" not in report.stale


def test_a_change_to_the_code_of_a_shared_rule_affects_the_calls_of_the_actions_that_check_it(monkeypatch, tmp_path, capsys):
    where, base = app_repo(tmp_path, FILES)
    commit_files(where, edited("drawer.go", "return 1", "return 2"))
    _, found, _ = affect(monkeypatch, tmp_path, with_a_sourced_rule(sourced_book({})), where, base, capsys)
    assert found["only"] == ["Arrives", "PutItem", "RestockItem"]
