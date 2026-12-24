"""How long the Vault token lasts, and the thread that renews it."""

from __future__ import annotations

import contextlib
import logging
import threading
from collections.abc import Generator, Mapping
from datetime import UTC, datetime, timedelta
from typing import Protocol

from saddlebag.vault import VaultError

logger = logging.getLogger(__name__)

AS_LONG_AS_ALLOWED = "87600h"
RETRY_S = 30.0


class Token(Protocol):
    """The token of a Vault store, as far as its lifetime goes."""

    def lifetime(self) -> Mapping[str, object]: ...

    def renew(self, increment: str | None = None) -> int: ...


def _seconds(facts: Mapping[str, object], key: str) -> int:
    value = facts.get(key) or 0
    return int(str(value))


def _describe(facts: Mapping[str, object], token: Token, now: datetime) -> tuple[datetime | None, int | None]:
    """When Vault ends the token, and how long it lasts from now if it needs renewing. None means never, for either."""
    ttl = _seconds(facts, "ttl")
    if ttl == 0:
        return None, None
    if not facts.get("renewable"):
        return now + timedelta(seconds=ttl), None
    if period := _seconds(facts, "period"):
        limit = _seconds(facts, "explicit_max_ttl")
        ends = datetime.fromtimestamp(_seconds(facts, "creation_time") + limit, UTC) if limit else None
        return ends, min(ttl, period)
    return now + timedelta(seconds=token.renew(AS_LONG_AS_ALLOWED)), None


def _keep_renewing(token: Token, left: int, stop: threading.Event) -> None:
    wait = left / 2
    while not stop.wait(wait):
        try:
            wait = max(token.renew() / 2, 1.0)
        except VaultError as exc:
            logger.warning("Vault did not renew the token, trying again: %s", exc)
            wait = min(RETRY_S, left / 10)


@contextlib.contextmanager
def held(token: Token) -> Generator[str]:
    """Renew the token until the block ends. Yields what the operator should know of its end."""
    ends, left = _describe(token.lifetime(), token, datetime.now(UTC))
    stop = threading.Event()
    renewing = threading.Thread(target=_keep_renewing, args=(token, left, stop), name="vault-token") if left else None
    if renewing is not None:
        renewing.start()
    try:
        if ends is None:
            yield "Vault keeps this token for as long as serve runs"
        else:
            yield f"Vault ends this token on {ends.astimezone():%Y-%m-%d at %H:%M}. Start serve again with a new one before then"
    finally:
        stop.set()
        if renewing is not None:
            renewing.join()
