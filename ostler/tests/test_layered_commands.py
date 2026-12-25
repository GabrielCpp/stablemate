import shutil

import pytest

from layered_breaks import BOOKS, CASES, folder
from ostler.book.cli import main


@pytest.fixture
def shelf(tmp_path, monkeypatch):
    (tmp_path / "services" / "acme").mkdir(parents=True)
    monkeypatch.setattr("ostler.book.cli.book_root", lambda _: str(tmp_path))
    return tmp_path / "services" / "acme"


def test_check_passes_a_layered_book(shelf, capsys):
    shutil.copytree(BOOKS / "small", shelf / "small")
    (shelf / "small" / "captures").mkdir()
    for name in ("guests.txt", "none.txt"):
        (shelf / "small" / "captures" / name).write_text("")

    assert main(["check", "services.acme.small"]) == 0
    assert "services.acme.small: clean" in capsys.readouterr().out


def test_check_refuses_a_broken_layered_book_and_says_where(shelf, capsys):
    folder(CASES["rule with no example"], shelf / "small")

    assert main(["check", "services.acme.small"]) == 1
    assert "entries/sign.py line 5: Refused: trimmed has no example" in capsys.readouterr().out


def test_check_names_the_capture_the_book_does_not_hold(shelf, capsys):
    shutil.copytree(BOOKS / "notes", shelf / "notes")
    (shelf / "notes" / "captures" / "flags.json").unlink()

    assert main(["check", "services.acme.notes"]) == 1
    assert "places/flags.py names captures/flags.json, and the book holds no such file" in capsys.readouterr().out


def test_a_stack_with_a_key_nothing_reads_is_refused_before_a_play(shelf, capsys):
    shutil.copytree(BOOKS / "crud", shelf / "crud")
    (shelf / "stack").mkdir()
    (shelf / "stack" / "stack.yml").write_text(
        "services:\n  crud:\n    about: the app\n    environment: {COLUMNS: '80'}\n    serves: [services.acme.crud]\n")

    assert main(["run", "services.acme.crud"]) != 0
    told = capsys.readouterr()
    assert "`environment` is not a service key" in told.out + told.err
