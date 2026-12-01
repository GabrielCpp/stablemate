"""The review report's top line and markdown, one case per status."""
from __future__ import annotations

import pytest

from workhorse_workflows.coder.review.report import render, top_line
from workhorse_workflows.coder.shared.schemas.review import (
    Candidate,
    RepoRange,
    ReviewReport,
    Verdict,
)

REPO = RepoRange(path="/ws/api", base="main", head="a" * 40, dirty=True)
KEPT = Verdict(
    number=1, outcome="confirmed", evidence="main.go:3 loops", target="api/main.go:3",
    issue="never ends", repair="bound it", category="Bug",
)
DROPPED = Verdict(number=2, outcome="dropped", evidence="the caller bounds it")
OPEN = Candidate(target="api/x.go:1", issue="unchecked", repair="check", category="Bug", source="brief")


def report(status: str, **fields: object) -> ReviewReport:
    return ReviewReport.model_validate(
        {"status": status, "cli": "codex", "reviewer": "stablemate-brief", "power": "high", **fields}
    )


@pytest.mark.parametrize(
    ("made", "expected"),
    [
        (report("nothing"), "Nothing to review against main."),
        (
            report("clean"),
            "Read by stablemate-brief on codex (high): 0 confirmed, 0 dropped, 0 unverified.",
        ),
        (
            report("findings", confirmed=[KEPT], dropped=[DROPPED]),
            "Read by stablemate-brief on codex (high): 1 confirmed, 1 dropped, 0 unverified.",
        ),
        (
            report("unverified", unverified=[OPEN], shortfalls=["verify failed twice"]),
            "Read by stablemate-brief on codex (high): 0 confirmed, 0 dropped, 1 unverified. "
            "Weaker than ranked: verify failed twice.",
        ),
        (
            report("unread", reviewer="", shortfalls=["no rank left"]),
            "Read by nobody on codex (high): 0 confirmed, 0 dropped, 0 unverified. Unread: no rank left.",
        ),
    ],
)
def test_the_top_line_says_who_read_what_held_and_what_was_weaker(made: ReviewReport, expected: str) -> None:
    """Each status has its own sentence, and a shortfall changes it."""
    assert top_line(made, "main") == expected


def test_the_markdown_lists_the_repos_findings_unverified_and_dropped() -> None:
    """Every section a reader acts on is present, with its evidence."""
    made = report(
        "findings", confirmed=[KEPT], dropped=[DROPPED], unverified=[OPEN], reviewed=[REPO], summary="top"
    )

    text = render(made)

    assert text.startswith("top\n"), text
    assert "`/ws/api`: `main` to `" in text and "plus uncommitted changes" in text, text
    assert "### api/main.go:3" in text and "Repair: bound it" in text, text
    assert "`api/x.go:1` (Bug, from brief): unchecked" in text, text
    assert "Candidate 2: the caller bounds it" in text, text
