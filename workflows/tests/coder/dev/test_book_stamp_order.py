"""The builder stamps stale book elements after the final code commit on both initial and follow-up turns."""
from __future__ import annotations

from pathlib import Path

from workhorse_workflows import coder

CODER = Path(coder.__file__).parent


def test_dev_build_runs_book_stale_after_happy_path_and_code_commit() -> None:
    text = (CODER / "dev/prompts/dev-build.md").read_text(encoding="utf-8")

    happy_path = text.index("ostler book run")
    commit_section = text.index("## Commit")
    stale_check = text.index("ostler book stale", commit_section)
    book_stamp = text.index("ostler book stamp", commit_section)

    assert happy_path < commit_section < stale_check < book_stamp
    assert "Commit the updated book last." in text


def test_dev_follow_up_stamps_stale_book_elements_after_code_commit() -> None:
    text = " ".join((CODER / "dev/prompts/dev-follow-up.md").read_text(encoding="utf-8").split())

    assert "commit code changes in each code checkout first" in text
    assert "ostler book stale" in text
    assert "ostler book stamp" in text
    assert "commit the updated book last" in text
