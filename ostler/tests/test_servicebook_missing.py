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


def test_stale_names_a_new_file_no_element_reaches_since_the_book_was_stamped(
    root: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["stamp", "services.desk.notes", "--app", ".", "--audited"]) == 0
    Path("app/stray.py").write_text("def stray():\n    return 1\n", encoding="utf-8")
    git(Path.cwd(), "add", "app/stray.py")
    git(Path.cwd(), "commit", "-qm", "feat: stray")
    capsys.readouterr()

    assert main(["stale", "services.desk.notes", "--app", "."]) == 1

    said = told(capsys)
    assert said.startswith("verified at ")
    assert "## Changed files no element names\n- app/stray.py (1 commits: " in said


def test_a_flutter_file_is_listed_unless_it_only_passes_others_on(
    root: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    Path("app/home.dart").write_text("class Home {}\n", encoding="utf-8")
    Path("app/all.dart").write_text("export 'home.dart';\n", encoding="utf-8")
    git(Path.cwd(), "add", "app")
    git(Path.cwd(), "commit", "-qm", "feat: phone")

    assert main(["missing", "services.desk.notes", "--app", "."]) == 1

    said = told(capsys)
    assert "- app/home.dart" in said
    assert "- app/all.dart" not in said
