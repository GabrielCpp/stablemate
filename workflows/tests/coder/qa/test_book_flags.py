"""A book in the new form gets only the flags its commands read: no story to stale, verified or affected, and no commit to stale."""

from __future__ import annotations

from pathlib import Path

import pytest

from workhorse_workflows.coder.qa.nodes import _affected_argv, _stale_argv, _verified_argv


def lay(root: Path, front: str) -> Path:
    folder = root / "services" / "acme" / "api"
    folder.mkdir(parents=True)
    (folder / "service.py").write_text(front, encoding="utf-8")
    return root


@pytest.mark.parametrize(("front", "kept"), [('service = Service("api", about="notes")\n', False), ('service = Service("api")\n', True)])
def test_the_story_and_the_base_reach_only_a_book_in_the_old_form(tmp_path: Path, front: str, kept: bool) -> None:
    root = lay(tmp_path, front)
    argvs = [
        _stale_argv(root, "services.acme.api", ".", "abc", "S-1"),
        _verified_argv(root, "services.acme.api", ".", "S-1"),
        _affected_argv(root, "services.acme.api", ".", "abc", "out", "S-1"),
    ]
    assert [("--story" in argv) for argv in argvs] == [kept] * 3
    assert ("--since" in argvs[0]) is kept
    assert "--since" in argvs[2]
