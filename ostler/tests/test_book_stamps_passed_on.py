"""A claim that gives on the answer of another book's call waits on the code that gives the answer."""

from __future__ import annotations

from pathlib import Path

import pytest

from book_fakes import commit_files, committed_book
from ostler.book import cli

LISTING = "app.py::list_todos"
OLD, NEW = '"Unknown status"', '"No such status"'


@pytest.fixture
def audited(root: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    committed_book(root)
    assert cli.main(["stamp", "services.digest", "--app", str(root), "--audited"]) == 0, capsys.readouterr().out
    assert cli.main(["verified", "services.digest", "--app", str(root)]) == 0, capsys.readouterr().out
    capsys.readouterr()
    return root


def change(root: Path, name: str, old: str, new: str) -> None:
    text = (root / name).read_text()
    assert old in text
    commit_files(root, {name: text.replace(old, new)})


def stale(root: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    code = cli.main(["stale", "services.digest", "--app", str(root)])
    return code, capsys.readouterr().out.split("## Stale elements\n", 1)[1].split("\n## ", 1)[0]


def test_a_change_in_the_answering_service_lists_the_claim_that_passes_the_answer_on(audited, capsys):
    change(audited, "app.py", OLD, NEW)
    code, listed = stale(audited, capsys)
    assert code == 1
    assert f"- ReadDigest: {LISTING}" in listed
    assert cli.main(["verified", "services.digest", "--app", str(audited)]) == 1
    capsys.readouterr()
    assert cli.main(["stamp", "services.digest", "ReadDigest", "ReadDigestEntry", "FinishFromDigest", "--app", str(audited)]) == 0
    capsys.readouterr()
    assert stale(audited, capsys) == (0, "")


def test_a_change_no_passed_on_call_reaches_leaves_every_claim_read(audited, capsys):
    change(audited, "web/serve.py", "import json", "import json\n\nUNUSED = 1")
    assert stale(audited, capsys) == (0, "")


def test_a_pointer_the_answering_book_must_fix_is_not_asked_of_the_book_that_passes_the_answer_on(audited, capsys):
    change(audited, "app.py", "list_todos", "every_todo")
    cli.main(["stale", "services.digest", "--app", str(audited)])
    assert LISTING not in capsys.readouterr().out.split("## Pointers to symbols that no longer exist\n", 1)[1]
