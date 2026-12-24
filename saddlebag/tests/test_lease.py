"""The Vault token of a serve: when Vault ends it, and how it is renewed until then."""

from __future__ import annotations

import threading
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

import pytest

from saddlebag import lease
from saddlebag.vault import VaultError

DEADLINE = 60


class FakeToken(lease.Token):
    """A token with set facts, that counts its renewals."""

    def __init__(self, facts: Mapping[str, object], *, grants: int = 0, failures: int = 0) -> None:
        self.facts = facts
        self.grants = grants
        self.failures = failures
        self.asked: list[str | None] = []
        self.renewed = threading.Event()

    def lifetime(self) -> Mapping[str, object]:
        return self.facts

    def renew(self, increment: str | None = None) -> int:
        self.asked.append(increment)
        if self.failures:
            self.failures -= 1
            raise VaultError("cannot reach Vault")
        self.renewed.set()
        return self.grants


def told(ends: datetime) -> str:
    return f"{ends.astimezone():%Y-%m-%d}"


def test_a_token_with_no_end_is_said_to_last() -> None:
    token = FakeToken({"ttl": 0, "renewable": False})
    with lease.held(token) as sentence:
        assert "as long as serve runs" in sentence
    assert token.asked == []


def test_a_token_vault_does_not_renew_ends_when_its_ttl_does() -> None:
    token = FakeToken({"ttl": 86400 * 3, "renewable": False})
    with lease.held(token) as sentence:
        assert told(datetime.now(UTC) + timedelta(days=3)) in sentence
    assert token.asked == []


def test_a_renewable_token_is_taken_to_its_end_at_once() -> None:
    token = FakeToken({"ttl": 3600, "renewable": True}, grants=86400 * 32)
    with lease.held(token) as sentence:
        assert told(datetime.now(UTC) + timedelta(days=32)) in sentence
    assert token.asked == [lease.AS_LONG_AS_ALLOWED]


@pytest.mark.parametrize("failures", [0, 1])
def test_a_periodic_token_is_renewed_until_the_block_ends(failures: int) -> None:
    token = FakeToken({"ttl": 1, "renewable": True, "period": 1}, grants=1, failures=failures)
    with lease.held(token) as sentence:
        assert "as long as serve runs" in sentence
        assert token.renewed.wait(DEADLINE)
    assert set(token.asked) == {None}


def test_a_periodic_token_is_renewed_before_what_is_left_of_it_ends() -> None:
    token = FakeToken({"ttl": 2, "renewable": True, "period": 86400}, grants=86400)
    with lease.held(token):
        assert token.renewed.wait(DEADLINE)


def test_a_periodic_token_with_a_limit_says_the_limit() -> None:
    made = datetime.now(UTC) - timedelta(days=1)
    token = FakeToken({"ttl": 3600, "renewable": True, "period": 3600, "creation_time": int(made.timestamp()), "explicit_max_ttl": 86400 * 10})
    with lease.held(token) as sentence:
        assert told(made + timedelta(days=10)) in sentence
