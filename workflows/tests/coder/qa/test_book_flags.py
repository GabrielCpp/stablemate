"""Every book gets the same unified CLI flags regardless of internal book format."""

from __future__ import annotations

from workhorse_workflows.coder.qa.nodes import _affected_argv, _stale_argv, _verified_argv


def test_the_story_and_the_base_reach_every_book_uniformly() -> None:
    argvs = [
        _stale_argv("services.acme.api", ".", "abc", "S-1"),
        _verified_argv("services.acme.api", ".", "S-1"),
        _affected_argv("services.acme.api", ".", "abc", "out", "S-1"),
    ]
    assert all("--story" in argv for argv in argvs)
    assert "--since" in argvs[0]
    assert "--since" in argvs[2]
