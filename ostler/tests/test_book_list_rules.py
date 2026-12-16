"""Entry rules on the list an app answers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator, cast

import pytest

from book_todo import FIXTURE, module, run_book
from ostler.book import BookError, Field, List, Object, Str
from ostler.book.entries import has, no_repeat
from ostler.book.http import breaches


def _server(bug: str | None) -> Iterator:
    server = module("app").TodoServer(bug=bug).start()
    yield server
    server.stop()


@pytest.fixture
def blank_app() -> Iterator:
    yield from _server("blank")


@pytest.fixture
def stranger_app() -> Iterator:
    yield from _server("stranger")


@pytest.fixture
def repeating_app() -> Iterator:
    yield from _server("repeat")


@pytest.fixture
def offshape_app() -> Iterator:
    yield from _server("offshape")


def _run(cwd: Path, port: int, out: Path):
    return run_book(["run", "services.api", "--no-stack", "--out", str(out)], port, cwd)


def test_has_holds_when_every_entry_has_a_value():
    assert has("id")([{"id": "a"}, {"id": 0}, {"id": False}]) == []


@pytest.mark.parametrize("entry", [{}, {"id": None}, {"id": ""}, {"id": []}, {"id": {}}])
def test_has_breaks_on_a_missing_null_or_empty_value(entry):
    assert has("id")([{"id": "a"}, entry]) == [f"entry 1 has no id: {entry!r}"]


def test_has_reads_a_dotted_path():
    rule = has("owner.name")
    assert rule([{"owner": {"name": "ana"}}]) == []
    assert rule([{"owner": {}}, {"owner": None}]) == ["entry 0 has no owner.name: {'owner': {}}", "entry 1 has no owner.name: {'owner': None}"]


def test_has_cuts_the_entry_it_names_at_120_characters():
    said = has("id")([{"note": "x" * 300}])[0]
    assert said.startswith("entry 0 has no id: {'note': 'xxx")
    assert len(said.split(": ", 1)[1]) <= 123


def test_has_says_what_every_entry_has_in_its_first_docstring_line():
    assert (has("id").__doc__ or "").splitlines()[0] == "every entry has id"


def test_a_list_refuses_a_rule_with_no_docstring():
    def bare(entries):
        return []

    with pytest.raises(BookError, match="no docstring"):
        List(Str(), entries=(bare,))


def test_a_list_refuses_one_bare_rule():
    with pytest.raises(BookError, match="takes a tuple of rules"):
        List(Str(), entries=cast(Any, has("id")))


def test_a_list_describes_the_rules_it_states():
    assert List(Str(), entries=(has("id"), no_repeat("id"))).describe() == "[string] (every entry has id, no repeat of id)"


def test_a_list_nested_in_an_object_is_judged_at_its_path():
    row = Object("Row", id=Field(Str()))
    page = Object("Page", rows=Field(List(row, entries=(has("id"),))))
    found = breaches(page, {"rows": [{"id": "a"}, {"id": ""}]})
    assert [(path, said) for path, _, said in found] == [("rows[]", "entry 1 has no id: {'id': ''}")]


def test_a_list_that_keeps_its_rules_is_not_judged_broken():
    row = Object("Row", id=Field(Str()))
    assert breaches(List(row, entries=(has("id"),)), [{"id": "a"}]) == []


def test_a_book_with_no_rules_judges_nothing():
    row = Object("Row", id=Field(Str()))
    assert breaches(List(row), [{"id": ""}]) == []


def test_a_list_that_breaks_a_rule_fails_the_step_and_names_the_endpoint_the_path_and_the_entry(blank_app, tmp_path):
    done = _run(FIXTURE, blank_app.port, tmp_path / "out")
    assert done.returncode == 3, done.stdout
    assert "FindTodos answers a list that breaks every entry has title at []: entry 0 has no title" in done.stdout


def test_a_rule_judges_an_entry_whose_id_the_book_never_learned(stranger_app, tmp_path):
    done = _run(FIXTURE, stranger_app.port, tmp_path / "out")
    assert done.returncode == 3, done.stdout
    assert "FindTodos answers a list that breaks every entry has title at []" in done.stdout


def test_a_list_that_keeps_its_rules_passes_the_run(api_full_run):
    done = api_full_run.done
    assert done.returncode == 0, done.stdout
    assert "5 pass, 0 fail" in done.stdout


def test_a_list_that_repeats_an_entry_fails_the_run(repeating_app, tmp_path):
    done = _run(FIXTURE, repeating_app.port, tmp_path / "out")
    assert done.returncode == 3, done.stdout
    assert "FindTodos answers a list that breaks no repeat of id" in done.stdout


def test_an_entry_off_the_shape_fails_as_off_shape(offshape_app, tmp_path):
    done = _run(FIXTURE, offshape_app.port, tmp_path / "out")
    assert done.returncode == 3, done.stdout
    assert "answered outside the book" in done.stdout
