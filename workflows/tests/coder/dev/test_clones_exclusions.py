"""Waiver refusal and immutable checker test exclusion tests for the clone check."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from coder.dev.test_clones import ADDED, EXISTING, PAIR, code_repo, layer
from workhorse_workflows.coder.dev.copy import check_copies

_ = code_repo


def test_adding_a_clone_coincidence_waiver_is_refused(
    tmp_path: Path, code_repo: Path, git, logger: logging.Logger, commit_story
) -> None:
    git(code_repo, "checkout", "-qb", "story")
    commit_story(
        code_repo,
        {
            ".agent-checks.toml": (
                "[[check-clones.coincidence]]\n"
                'files = ["a.go", "b.go"]\n'
                'reasons = ["one", "two"]\n'
            )
        },
        "acme-1",
    )
    library = layer(tmp_path, "base")

    result = check_copies(logger, [str(code_repo)], story_id="acme-1", library_dirs=(str(library),))

    (finding,) = result.findings
    assert finding.target == "api-service/.agent-checks.toml"
    assert "[[check-clones.coincidence]]" in finding.issue
    assert "return blocked" in finding.repair


def test_immutable_checker_test_pairs_are_excluded(
    tmp_path: Path, code_repo: Path, logger: logging.Logger
) -> None:
    spec_dir = tmp_path / "spec"
    spec_dir.mkdir()
    (spec_dir / "check.json").write_text(
        json.dumps({"tests": {str(code_repo): ["xlsx/checker_test.go"]}}),
        encoding="utf-8",
    )
    checker_pair = {
        "added": {**ADDED, "path": "xlsx/checker_test.go"},
        "existing": EXISTING,
        "lines": 13,
    }
    library = layer(tmp_path, "base", {"pairs": [checker_pair, PAIR], "problems": []}, code=1)

    result = check_copies(
        logger, [str(code_repo)], library_dirs=(str(library),), spec_dir=str(spec_dir)
    )

    (finding,) = result.findings
    assert finding.target == "api-service/xlsx/extra.go:5-17"
