"""One process answers several book commands with what separate commands say."""

from __future__ import annotations

import io
import json
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from servicebook_notes import opened

from ostler.book.answer import serve
from ostler.servicebook import loading

MODULE = "services.desk.notes"
QUESTIONS = (["check", MODULE, "--app", "."], ["cases", MODULE], ["cases", MODULE, "NoSuchElement"], ["check", MODULE, "--app", "."])


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    with opened(tmp_path, monkeypatch) as artifacts:
        yield artifacts


def requests(*argvs: list[str]) -> str:
    return "".join(json.dumps({"argv": argv, "cwd": str(Path.cwd())}) + "\n" for argv in argvs)


def answered(*argvs: list[str]) -> list[dict[str, Any]]:
    done = subprocess.run(
        [sys.executable, "-m", "ostler.book.answer"], input=requests(*argvs), capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
    return [json.loads(line) for line in done.stdout.splitlines()]


def test_the_process_gives_each_question_the_answer_of_its_own_command(root: Path) -> None:
    alone = [subprocess.run([sys.executable, "-m", "ostler.book", *argv], capture_output=True, text=True, check=False) for argv in QUESTIONS]

    assert answered(*QUESTIONS) == [{"exit": one.returncode, "out": one.stdout, "err": one.stderr} for one in alone]
    assert alone[1].returncode == 0 and alone[1].stdout


def test_a_command_that_leaves_early_does_not_end_the_process(root: Path) -> None:
    refused, listed = answered(["nonsense"], ["cases", MODULE])

    assert refused["exit"] == 2 and "nonsense" in refused["err"]
    assert listed["exit"] == 0 and listed["out"]


def test_the_books_are_read_once_and_let_go_at_the_end(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    made: list[Path] = []

    class Counted(loading.Library):
        def __init__(self, place: Path) -> None:
            made.append(place)
            super().__init__(place)

    monkeypatch.setattr(loading, "Library", Counted)
    serve(io.StringIO(requests(["cases", MODULE], ["cases", MODULE])), io.StringIO())
    assert len(made) == 1

    serve(io.StringIO(requests(["cases", MODULE])), io.StringIO())
    assert len(made) == 2
