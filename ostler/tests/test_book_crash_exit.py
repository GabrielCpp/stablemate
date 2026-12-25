"""The exit code of a book command that crashed, as a caller that starts `python -m ostler.book` reads it."""

from __future__ import annotations

import runpy
import sys

import pytest

from ostler import cli


def test_a_crashed_book_command_never_exits_as_a_play_that_disagrees(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def crash(argv: list[str] | None) -> int:
        raise KeyError("phone")

    monkeypatch.delenv("OSTLER_DEBUG", raising=False)
    monkeypatch.setattr(cli, "_main", crash)
    monkeypatch.setattr(sys, "argv", ["ostler.book", "run", "services.acme.web"])

    with pytest.raises(SystemExit) as ended:
        runpy.run_module("ostler.book", run_name="__main__")

    assert ended.value.code == cli.INTERNAL_ERROR
    assert "ostler book: internal error at" in capsys.readouterr().err
