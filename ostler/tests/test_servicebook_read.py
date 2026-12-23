"""The commands that read a book in the new form with nothing running: check, explain, search, stale and stamp."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from servicebook_desk import APP, BOOK, MODULE, alone, lay

from ostler.book.cli import main
from ostler.servicebook.checking import _curly
from ostler.servicebook.words import Answer


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """An artifacts folder that holds the book, with its code in a repository beside it and the shell in that repository."""
    artifacts, code = tmp_path / "artifacts", tmp_path / "desk"
    lay(artifacts)
    (code / "app").mkdir(parents=True)
    (code / "app" / "notes.py").write_text(APP, encoding="utf-8")
    commit(code, "init", "-q")
    commit(code, "add", ".")
    commit(code, "commit", "-qm", "chore: start")
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(artifacts))
    monkeypatch.chdir(code)
    with alone():
        yield artifacts


def commit(code: Path, *words: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=desk", "-c", "user.email=desk@example.com", *words], cwd=code, check=True, timeout=60)


def rewrite(root: Path, old: str, new: str, file: str = "notes.py") -> None:
    lay(root, {file: BOOK[file].replace(old, new)})


def test_check_passes_a_book_whose_every_name_resolves(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", MODULE, "--app", "."]) == 0
    assert capsys.readouterr().out == f"{MODULE}: 7 elements, 0 broken\n"


def test_before_the_build_a_pointer_to_unbuilt_code_is_a_note(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rewrite(root, "app/notes.py::listed", "app/gone.py::listed")

    assert main(["check", MODULE, "--app", ".", "--before-build"]) == 0
    assert "note: ListNotes points at app/gone.py::listed, which nobody has built yet\n" in capsys.readouterr().out


def test_before_the_build_a_claim_the_format_refuses_still_fails(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rewrite(root, '"""Lists every note."""', "")

    assert main(["check", MODULE, "--app", ".", "--before-build"]) == 1
    assert "ListNotes has no sentence under its name" in capsys.readouterr().out


@pytest.mark.parametrize(("old", "new", "said"), [
    ("app/notes.py::listed", "app/gone.py::listed", "ListNotes points at app/gone.py::listed, which does not exist"),
    ('"""Lists every note."""', "", "ListNotes has no sentence under its name"),
])
def test_check_names_what_is_broken(
    root: Path, capsys: pytest.CaptureFixture[str], old: str, new: str, said: str
) -> None:
    rewrite(root, old, new)

    assert main(["check", MODULE, "--app", "."]) == 1
    assert said in capsys.readouterr().out


def test_check_refuses_a_text_whose_blank_is_written_as_a_control_name_writes_it() -> None:
    curly = _curly(Answer(1, "refused: {line} {cause}\n{line}"))

    assert [fault.split(",")[0] for fault in curly] == ['answers "{line}"', 'answers "{cause}"']
    assert list(_curly(Answer(1, "refused: <line> {} { cause }"))) == []


def test_check_names_a_decision_about_nothing(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rewrite(root, "elements: AddNote", "elements: DropNote", "decisions/a-note-is-short.md")

    assert main(["check", MODULE]) == 1
    assert "explains DropNote, which the book does not hold" in capsys.readouterr().out


@pytest.mark.parametrize(("old", "new", "said"), [
    ("Note.text}", '"text"}', "takes text, and what it names there is no field"),
    ("rules = (NoText,)", "rules = (NoWords,)", "NameError: name 'NoWords' is not defined"),
])
def test_a_book_that_does_not_load_says_why(
    root: Path, capsys: pytest.CaptureFixture[str], old: str, new: str, said: str
) -> None:
    rewrite(root, old, new)

    assert main(["check", MODULE]) == 2
    assert said in capsys.readouterr().err


def test_explain_tells_an_element_with_its_rules_and_its_decision(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["explain", MODULE, "AddNote"]) == 0
    told = capsys.readouterr().out

    assert "Adds a note, and gives it back with its id." in told
    assert "refused    NoText: The note says nothing." in told
    assert "because it is read on a watch" in told


def test_explain_offers_the_nearest_name(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["explain", MODULE, "AddNotes"]) == 2
    assert "did you mean AddNote" in capsys.readouterr().err


def test_search_finds_sentences_and_decisions(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["search", "watch"]) == 0
    assert capsys.readouterr().out == (
        f"{MODULE} decision a-note-is-short: A note has at most twelve letters, because it is read on a watch.\n")
    assert main(["search", "note", "--kind", "rule"]) == 0
    assert capsys.readouterr().out == f"{MODULE} rule NoText: The note says nothing.\n"
    assert main(["search", "invoice"]) == 1


def test_a_change_below_the_function_an_element_names_makes_it_stale(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["stamp", MODULE, "--app", ".", "--audited"]) == 0
    assert main(["stale", MODULE, "--app", "."]) == 0
    code = Path("app/notes.py")
    code.write_text(code.read_text(encoding="utf-8").replace("    return text\n", "    return text.strip()\n"), encoding="utf-8")
    commit(Path.cwd(), "commit", "-qam", "fix: trim a note")
    capsys.readouterr()

    assert main(["stale", MODULE, "--app", "."]) == 1
    told = capsys.readouterr().out
    assert "- AddNote: app/notes.py::add (1 commits: " in told
    assert "ListNotes" not in told


def test_a_stamp_moves_only_the_elements_it_names(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["stamp", MODULE, "ListNotes", "--app", "."]) == 0
    assert (root / "services/desk/notes/STAMPS").read_text(encoding="utf-8").split()[0] == "ListNotes"
    capsys.readouterr()

    assert main(["verified", MODULE, "--app", "."]) == 1
    assert "- AddNote: app/notes.py::add (0 commits: )\n    never read: no stamp" in capsys.readouterr().out


def test_a_verb_the_new_form_lacks_is_refused(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["graph", MODULE]) == 2
    assert "has no `graph` yet" in capsys.readouterr().err


def test_search_reads_a_book_that_declares_a_dependency(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lay(root, {"vendors.py": 'from ostler.book import Dependency\n\nmailer = Dependency("services.acme.mailer")\n'})
    assert main(["search", "mailer"]) == 0
    assert f"{MODULE} dependency mailer" in capsys.readouterr().out


@pytest.mark.parametrize(("argv", "flag"), [
    (["missing", MODULE, "--app", ".", "--files"], "--files"),
    (["check", MODULE, "--env", "prod"], "--env"),
])
def test_a_flag_the_new_form_does_not_read_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], argv: list[str], flag: str
) -> None:
    assert main(argv) == 2
    assert f"takes no {flag}" in capsys.readouterr().err
