"""Where the workflow puts the files it writes into somebody else's checkout."""
from __future__ import annotations

from pathlib import Path

import pytest

from workhorse_workflows.coder.work_item import story_folder as paths
from workhorse_workflows.coder.resolve import resolution


def test_the_operator_dir_files_are_still_excused_from_the_dirty_check(tmp_path: Path) -> None:
    """The naming survived the move, because rung 1 puts one in the docs tree where no gitignore covers it — `is_gate_context` is what keeps that from parking a story twice."""
    for gate in ("dirty-tree-operator", "ci-operator", "merge-operator"):
        assert paths.is_gate_context(tmp_path / ".agents/operator" / f"{gate}-context.e.md")


def test_the_product_pages_sit_in_the_product_folder_of_a_repository_that_keeps_its_book(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(tmp_path / "artifacts"))
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "agents.yml").write_text("book:\n  home: repo\n", encoding="utf-8")
    assert resolution.product_dir(str(repo)) == repo.resolve() / "product"
    assert not hasattr(paths, "decisions_dir")
    assert not hasattr(resolution, "decisions_dir")
