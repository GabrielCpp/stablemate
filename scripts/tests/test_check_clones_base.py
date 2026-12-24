"""Which commit the copy check compares with when nobody names one."""

from __future__ import annotations

import runpy
from pathlib import Path

import pytest
from conftest import git

SCRIPT = "base-library/library/skills/architecture/code-structure/scripts/check_clones.py"


def test_the_base_comes_from_the_environment_unless_the_whole_tree_is_asked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    main = runpy.run_path(str(Path(__file__).parents[2] / SCRIPT))["main"]
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "start")
    base = git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "sheet.go").write_text("package xlsx\n", encoding="utf-8")
    git(tmp_path, "add", "sheet.go")
    git(tmp_path, "commit", "-q", "-m", "sheet")
    bases: list[str | None] = []

    def runner(root: Path, limits: object, ref: str | None) -> dict:
        bases.append(ref)
        return {"duplicates": []}

    monkeypatch.setenv("AGENT_CHECKS_BASE", base)

    assert main(["--root", str(tmp_path)], runner) == 0
    assert main(["--root", str(tmp_path), "--all"], runner) == 0
    assert bases == [base, None]
