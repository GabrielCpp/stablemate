"""Tests for the unified `ostler book` CLI contract on Format 1 books."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from servicebook_desk import APP, BOOK, MODULE, Notes, alone, desk_stack, lay, served

from ostler.book import cli as book_cli
from ostler.book import index as book_index
from ostler.servicebook import commands as sb_commands


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def _init_desk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    lay(tmp_path, BOOK)
    (tmp_path / "app").mkdir(parents=True, exist_ok=True)
    (tmp_path / "app" / "notes.py").write_text(APP, encoding="utf-8")
    (tmp_path / "services" / "desk" / "notes" / "decisions").mkdir(parents=True, exist_ok=True)
    (tmp_path / "services" / "desk" / "notes" / "decisions" / "note-limit.md").write_text(
        "story: ST-7\ndate: 2026-12-18\nelements: AddNote\n\nNotes are capped at twelve characters.\n",
        encoding="utf-8",
    )
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "dev@example.com")
    _git(tmp_path, "config", "user.name", "Dev")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "feat: initial\n\nStory: ST-7")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(tmp_path))
    monkeypatch.setenv("STABLEMATE_CACHE_DIR", str(tmp_path / "cache"))
    return tmp_path


def test_format1_unified_verbs_cells_index_decisions_files_stale_affected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    root = _init_desk(tmp_path, monkeypatch)
    base = _git(root, "rev-parse", "HEAD").strip()

    with alone():
        assert book_cli.main(["stamp", MODULE, "--app", ".", "--audited"]) == 0
        capsys.readouterr()

        assert book_cli.main(["stale", MODULE, "--app", ".", "--since", base, "--story", "ST-7"]) == 0
        assert "current" in capsys.readouterr().out

        assert book_cli.main(["index", MODULE]) == 0
        out = capsys.readouterr().out
        assert "changed" in out
        cached = Path(book_index.cache_path(str(root / "services" / "desk" / "notes")))
        entries = book_index.parse(cached.read_text(encoding="utf-8"))
        assert any(e.kind == "endpoint" and e.name == "AddNote" for e in entries)

        assert book_cli.main(["decisions", MODULE, "--story", "ST-7"]) == 0
        assert "note-limit" in capsys.readouterr().out

        assert book_cli.main(["files", MODULE]) == 0
        assert "services/desk/notes/service.py" in capsys.readouterr().out

        (root / "app" / "notes.py").write_text(
            (root / "app" / "notes.py").read_text(encoding="utf-8") + "\n# changed\n",
            encoding="utf-8",
        )
        _git(root, "add", "app/notes.py")
        _git(root, "commit", "-q", "-m", "fix: touch notes\n\nStory: ST-8")

        assert book_cli.main(["cells", MODULE, "--app", ".", "--since", base, "--story", "ST-8"]) == 0
        cells_out = capsys.readouterr().out
        assert "## Cells to play" in cells_out
        assert "## Combinations no scene reaches" in cells_out

        affected_dir = root / "out-affected"
        assert book_cli.main(["affected", MODULE, "--app", ".", "--since", base, "--story", "ST-8", "--out", str(affected_dir)]) == 0
        capsys.readouterr()
        report = json.loads((affected_dir / "notes-affected.json").read_text(encoding="utf-8"))
        assert "direct_journeys" in report
        assert "direct_only" in report
        assert "dependent_books" in report
        assert report["commits"]


def test_format1_run_writes_markdown_report_and_reuses_leased_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = _init_desk(tmp_path, monkeypatch)
    seen_copy: list[str] = []

    with alone(), served(Notes(refusal=422)) as address:
        def fake_stack_of(library: object, repository: str, *, copy_name: str = "", code: object = None) -> object:
            seen_copy.append(copy_name)
            st = desk_stack(root, address)
            st.ours = False
            return st

        monkeypatch.setattr(sb_commands, "stack_of", fake_stack_of)
        out_dir = root / "play-out"
        code = book_cli.main(["run", MODULE, "--copy", "story-99", "--out", str(out_dir)])
        assert code == 1
        assert seen_copy == ["story-99"]
        md = out_dir / "notes.md"
        assert md.is_file()
        text = md.read_text(encoding="utf-8")
        assert "\n## Passed\n\n- " in text
        assert "## Failures" in text
        assert "AddNote" in text
