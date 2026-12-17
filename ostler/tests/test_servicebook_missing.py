from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from servicebook_notes import git, opened, told

from ostler.book.cli import main


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    with opened(tmp_path, monkeypatch) as artifacts:
        yield artifacts


def test_a_file_no_element_reaches_is_listed_and_a_reached_one_is_not(
    root: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    Path("app/stray.py").write_text("def stray():\n    return 1\n", encoding="utf-8")
    git(Path.cwd(), "add", "app/stray.py")
    git(Path.cwd(), "commit", "-qm", "feat: stray")

    assert main(["missing", "services.desk.notes", "--app", "."]) == 1

    said = told(capsys)
    assert "- app/stray.py" in said
    assert "- app/notes.py" not in said
