"""The kept set: a file of past changes with a known defect, validated into models."""
from __future__ import annotations

from pathlib import Path

import pytest
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.coder.review.kept import PACKAGED, load_kept

GOOD = """
[[change]]
name = "first"
repo = "."
base = "aaa"
head = "bbb"

[[change.known]]
path = "src/a.py"
line = 10
defect = "it loops"

[[change.known]]
path = "src/b.py"
line = 3
defect = "it leaks"

[[change]]
name = "second"
repo = "/elsewhere"
base = "ccc"
head = "ddd"

[[change.known]]
path = "c.py"
line = 1
defect = "it divides by zero"
"""


def kept_file(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "kept.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_good_file_loads_each_change_with_its_known_defects(tmp_path: Path) -> None:
    loaded = load_kept(kept_file(tmp_path, GOOD), tmp_path)

    assert [c.name for c in loaded.changes] == ["first", "second"]
    assert [(k.path, k.line) for k in loaded.changes[0].known] == [("src/a.py", 10), ("src/b.py", 3)]
    assert loaded.changes[0].repo == str(tmp_path.resolve()), "a relative repo resolves against the root"
    assert loaded.changes[1].repo == "/elsewhere", "an absolute repo stays"


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("not = [valid", "bad toml"),
        ("title = 'x'\n", "no change entry"),
        (GOOD.replace('head = "bbb"\n', ""), "a change without a head"),
        (GOOD.replace('line = 10', 'line = "ten"'), "a line that is not a number"),
        (GOOD.replace('line = 10', 'line = 0'), "a line before the first"),
        (
            '[[change]]\nname = "a"\nrepo = "."\nbase = "x"\nhead = "y"\n',
            "a change with no known defect",
        ),
        (GOOD.replace('name = "second"', 'name = "first"'), "two changes with one name"),
    ],
)
def test_a_bad_file_fails_the_run(tmp_path: Path, text: str, why: str) -> None:
    with pytest.raises(WorkflowFailed, match="kept set"):
        load_kept(kept_file(tmp_path, text), tmp_path)


def test_a_missing_file_fails_the_run(tmp_path: Path) -> None:
    with pytest.raises(WorkflowFailed, match="cannot be read"):
        load_kept(tmp_path / "absent.toml", tmp_path)


def test_the_packaged_set_loads_four_changes_against_the_run_repository(tmp_path: Path) -> None:
    loaded = load_kept(PACKAGED, tmp_path)

    assert [c.name for c in loaded.changes] == [
        "linked-worktree-layout",
        "book-home-worktree",
        "tap-event-schema",
        "calls-play-replay",
    ]
    assert {c.repo for c in loaded.changes} == {str(tmp_path.resolve())}
    assert all(len(c.base) == 40 and len(c.head) == 40 for c in loaded.changes)
