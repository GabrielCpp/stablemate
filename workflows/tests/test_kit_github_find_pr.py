"""`find_pr` reads the newest pull request of a branch whatever its state."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from github import GithubException

from workhorse_workflows.kit.github import find_pr


class _Repo:
    def __init__(self, pulls: list[str], refuse: bool = False) -> None:
        self.owner = SimpleNamespace(login="o")
        self.pulls = pulls
        self.refuse = refuse
        self.asked: dict[str, str] = {}

    def get_pulls(self, **kwargs: str) -> list[str]:
        if self.refuse:
            raise GithubException(403, {}, {})
        self.asked = kwargs
        return self.pulls


def test_the_newest_pull_request_of_any_state_comes_back() -> None:
    repo = _Repo(["newest", "older"])

    assert find_pr(repo, "story/A") == "newest"
    assert repo.asked == {"state": "all", "head": "o:story/A", "sort": "created", "direction": "desc"}


def test_a_branch_with_no_pull_request_gives_none() -> None:
    assert find_pr(_Repo([]), "story/A") is None


def test_a_refused_read_raises_so_the_caller_can_call_the_delivery_unread() -> None:
    with pytest.raises(GithubException):
        find_pr(_Repo([], refuse=True), "story/A")
