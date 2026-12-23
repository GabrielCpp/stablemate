"""The proof of who is asking that a request carries, in the scheme its entry says the service reads."""

from __future__ import annotations

import json
import time
from base64 import b64encode, urlsafe_b64decode

from ostler.servicebook import words
from ostler.servicebook.judging import Account
from ostler.servicebook.loading import BookError

WRONG_PROOF = "not-a-proof"
LAST_SECONDS = 600


def nearly_over(proof: str | None) -> bool:
    """Whether a signed token says it ends before a long journey could. A proof that says no end is never over."""
    held = (proof or "").split(".")
    if len(held) != 3:
        return False
    try:
        told = json.loads(urlsafe_b64decode(held[1] + "=" * (-len(held[1]) % 4)))
    except ValueError:
        return False
    end = told.get("exp") if isinstance(told, dict) else None
    return isinstance(end, (int, float)) and end < time.time() + LAST_SECONDS


def proof_sent(entry: words.Entry, account: Account | None) -> str | None:
    """What an actor sends to say who it is, or nothing for an actor that holds no proof this entry reads."""
    if account is None:
        return None
    if entry.proof is None or account.proof == WRONG_PROOF:
        scheme = "Bearer" if entry.proof is None else "Basic"
        held = account.proof if entry.proof is None else encoded(WRONG_PROOF, WRONG_PROOF)
        return f"{scheme} {held}" if held else None
    names = (entry.proof.user, entry.proof.password)
    missing = [name for name in names if name not in account.told]
    if len(missing) == len(names):
        return None
    if missing:
        raise BookError(f"{account.actor.role} is told no {missing[0]}, and the entry {entry.name} reads it as proof")
    return f"Basic {encoded(*(str(account.told[name]) for name in names))}"


def encoded(user: str, password: str) -> str:
    return b64encode(f"{user}:{password}".encode()).decode()
