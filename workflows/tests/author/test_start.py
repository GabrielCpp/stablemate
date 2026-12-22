"""The command: a refusal of the request reaches the shell as exit 2."""
from __future__ import annotations

from pathlib import Path

import pytest
from _milestones import write_milestone

from workhorse_workflows.author.start.command import main


def test_no_approved_milestone_exits_2(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        main([])
    assert stopped.value.code == 2
    assert "no milestone is approved" in capsys.readouterr().err


def test_a_milestone_with_no_request_line_exits_2(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = write_milestone(repo)
    path.write_text(path.read_text(encoding="utf-8").replace("- R1.", "R1.").replace("- R2.", "R2."), encoding="utf-8")
    with pytest.raises(SystemExit) as stopped:
        main([])
    assert stopped.value.code == 2
    assert "request" in capsys.readouterr().err


def test_a_dry_run_reaches_the_end(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_milestone(repo, journeys=4)
    with pytest.raises(SystemExit) as stopped:
        main(["run", "--dry-run"])
    assert stopped.value.code == 0
    assert "dry-run ok" in capsys.readouterr().out
