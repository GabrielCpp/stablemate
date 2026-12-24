"""A search tells found, nothing found and could not search apart, and says which pages it cannot reach."""

from __future__ import annotations

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from conftest import ostler_process, write
from test_textindex import notes

from ostler import textstore
from ostler.cli import main
from ostler.textanswers import NEAREST

QUESTIONS = """
[[question]]
ask = "when does a parcel come back"
finds = ["notes/returns"]

[[question]]
ask = "teleport a parcel"
finds = []
"""


@pytest.fixture
def shop(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("STABLEMATE_CONFIG", str(tmp_path / "config/config.toml"))
    write(notes(repo) / "returns.md", "# Returns\n\nA parcel comes back inside thirty days.\n")
    return repo


def asked(repo: Path, capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    capsys.readouterr()
    code = main(["-C", str(repo), *argv])
    said = capsys.readouterr()
    return code, said.out, said.err


def test_a_question_no_page_answers_says_so_and_succeeds(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = asked(shop, capsys, "search", "zeppelin")

    assert code == 0
    assert out.startswith("nothing found: no page of ")
    assert err == ""
    assert asked(shop, capsys, "search", "zeppelin", "--json")[1].strip() == "[]"


def test_a_search_that_cannot_run_is_never_read_as_nothing_found(
    shop: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*_: object, **__: object) -> None:
        raise sqlite3.OperationalError("unable to open database file")

    monkeypatch.setattr(textstore, "refresh", broken)

    code, out, err = asked(shop, capsys, "search", "parcel", "--json")

    assert (code, out) == (2, "")
    assert err.startswith("error: could not search: ")


def test_an_index_that_cannot_be_brought_up_to_date_still_answers_and_says_so(
    shop: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked(shop, capsys, "search", "parcel")

    def locked(*_: object, **__: object) -> None:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(textstore, "refresh", locked)

    code, out, err = asked(shop, capsys, "search", "parcel", "--json")

    assert code == 0
    assert json.loads(out)[0]["node"].endswith("notes/returns")
    assert "the last edits may be missing" in err


def test_hits_that_miss_a_word_of_the_question_are_called_the_nearest(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = asked(shop, capsys, "search", "parcel zeppelin", "--json")

    assert code == 0
    assert json.loads(out)
    assert err == f"ostler search: {NEAREST}\n"


def test_the_small_words_of_a_question_are_not_asked_of_a_page(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _, out, err = asked(shop, capsys, "search", "when does the parcel come back", "--json")

    assert json.loads(out)[0]["node"].endswith("notes/returns")
    assert err == ""


def told_in_the_manifest(repo: Path, line: str) -> None:
    manifest = repo / "agents.yml"
    held = manifest.read_text() if manifest.is_file() else ""
    assert "book:\n" not in held or held.endswith("home: repo\n")
    manifest.write_text((held if "book:\n" in held else f"{held}book:\n") + line)


def test_a_project_names_the_words_that_mean_the_same(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert asked(shop, capsys, "search", "shipping box", "--json")[1].strip() == "[]"

    told_in_the_manifest(shop, "  same_words:\n    - [parcel, shipping box]\n")

    _, out, err = asked(shop, capsys, "search", "shipping boxes", "--json")
    assert json.loads(out)[0]["node"].endswith("notes/returns")
    assert err == ""


def test_a_page_the_project_names_is_read_wherever_it_lies(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(shop / "look/colours.md", "# Colours\n\nA late parcel is shown in crimson.\n")
    assert asked(shop, capsys, "search", "crimson", "--json")[1].strip() == "[]"

    told_in_the_manifest(shop, "  pages: [look/colours.md]\n")

    assert json.loads(asked(shop, capsys, "search", "crimson", "--json")[1])[0]["path"].endswith("look/colours.md")


def test_searches_answer_at_once_while_the_pages_change(shop: Path) -> None:
    def search(at: int) -> tuple[int, str, str]:
        write(notes(shop) / f"note-{at}.md", f"# Note {at}\n\nThe shelf number {at} holds a lamp.\n")
        done = ostler_process(shop, "search", "parcel thirty days", "--json")
        assert done.returncode == 0, f"exit {done.returncode}: {done.stderr or done.stdout}"
        return done.returncode, json.loads(done.stdout)[0]["node"], done.stderr

    with ThreadPoolExecutor(8) as pool:
        said = list(pool.map(search, range(8)))

    assert [(code, node.rpartition("/")[2], err) for code, node, err in said] == [(0, "returns", "")] * 8


def test_the_check_names_a_page_no_search_reads_until_one_does(
    shop: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    from ostler import textcoverage

    assert asked(shop, capsys, "index", "check")[0] == 0
    planted = shop / "docs" / "planted.md"
    monkeypatch.setattr(textcoverage, "_folders", lambda graph, notice: [shop / "docs"])
    write(planted, "# Planted\n\nNo search reads this.\n")
    everything = textcoverage.documents
    monkeypatch.setattr(textcoverage, "documents", lambda *a: [doc for doc in everything(*a) if doc.path != planted])

    code, out, _ = asked(shop, capsys, "index", "check")
    assert code == 1
    assert str(planted) in out

    planted.unlink()
    assert asked(shop, capsys, "index", "check")[0] == 0


def test_a_question_whose_page_comes_late_fails_the_check(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    questions = shop / "questions.toml"
    write(questions, QUESTIONS)
    assert asked(shop, capsys, "index", "ask", str(questions))[0] == 0

    write(questions, QUESTIONS.replace("notes/returns", "notes/lamps"))

    code, out, _ = asked(shop, capsys, "index", "ask", str(questions))
    assert code == 1
    assert "'when does a parcel come back' wants notes/lamps, and gives " in out


def test_a_damaged_index_is_made_again(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from ostler import index
    from ostler.model import load

    asked(shop, capsys, "search", "parcel")
    with index.session(shop):
        store = index.active()
        assert store is not None
        path = textstore.path_of(store, load(shop))
    path.write_bytes(b"not a database, " * 512)

    assert json.loads(asked(shop, capsys, "search", "parcel", "--json")[1])
