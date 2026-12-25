"""The two questions every coder node's return can now be asked, and their edges."""
from __future__ import annotations

from workhorse_workflows.coder.role.result import BLOCKED_STATUSES, CoderResult


class _Stated(CoderResult):
    """A result with a status, which is what `blocked` reads."""

    status: str = ""


def test_every_spelling_of_giving_up_reads_as_blocked() -> None:
    """Four schemas grew four words for one thing; the router only ever needed one."""
    for status in BLOCKED_STATUSES:
        assert _Stated(status=status).blocked, status


def test_an_unanswered_node_is_not_blocked() -> None:
    """The load-bearing edge."""
    assert not _Stated().blocked
    assert not _Stated.model_validate({"status": None}).blocked
    assert not CoderResult().blocked


def test_blocked_ignores_case_and_surrounding_space() -> None:
    """An agent writes prose; the vocabulary is matched, not the typography."""
    assert _Stated(status="  Blocked \n").blocked
    assert _Stated(status="NOT_PASSED").blocked


def test_a_passing_status_is_not_blocked() -> None:
    assert not _Stated(status="passed").blocked
    assert not _Stated(status="approved").blocked
