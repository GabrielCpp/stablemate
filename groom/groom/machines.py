"""The machines groom may send runs to: each one's name, the hash of its token, and the workflows it last listed."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from collections.abc import Sequence
from dataclasses import dataclass

from workhorse.catalog import CatalogEntry

from groom.dispatch_refusals import RUN_ID_MAX, RUN_ID_SHAPE
from groom.store import STORE, read_connection, reading, register_table, resilient

_DDL = """
CREATE TABLE IF NOT EXISTS machines (
    name       TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL,
    added_at   REAL NOT NULL,
    last_seen  REAL,
    workflows  TEXT NOT NULL DEFAULT '[]'
);
"""

register_table("machines", _DDL)


class InvalidMachineName(Exception):
    """A machine name that cannot name a folder."""

    def __init__(self, name: str) -> None:
        super().__init__(
            f"machine name '{name}' must be 1-{RUN_ID_MAX} letters, digits, '-', '_' or single inner dots,"
            " starting with a letter or digit"
        )


class MachineTaken(Exception):
    """A machine name already registered."""

    def __init__(self, name: str) -> None:
        super().__init__(f"machine {name} is already registered; remove it first to get a new token")


@dataclass(frozen=True)
class Machine:
    """One registered machine, as groom last saw it."""

    name: str
    last_seen: float | None
    workflows: dict[str, CatalogEntry]


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def add(name: str) -> str:
    """Register a machine and return the token its worker shows. Groom keeps only the token's hash."""
    if len(name) > RUN_ID_MAX or not RUN_ID_SHAPE.fullmatch(name):
        raise InvalidMachineName(name)
    token = secrets.token_urlsafe(32)
    if not _insert(name, _hash(token)):
        raise MachineTaken(name)
    return token


@resilient
def _insert(name: str, token_hash: str) -> bool:
    with STORE.writing() as conn:
        return conn.execute(
            "INSERT OR IGNORE INTO machines (name, token_hash, added_at) VALUES (?, ?, ?)",
            (name, token_hash, time.time()),
        ).rowcount > 0


@resilient
def remove(name: str) -> bool:
    """Forget a machine, so its token opens nothing."""
    with STORE.writing() as conn:
        return conn.execute("DELETE FROM machines WHERE name = ?", (name,)).rowcount > 0


@reading
def token_matches(name: str, token: str) -> bool:
    row = read_connection().execute("SELECT token_hash FROM machines WHERE name = ?", (name,)).fetchone()
    return row is not None and hmac.compare_digest(str(row["token_hash"]), _hash(token))


@resilient
def seen(name: str) -> None:
    """Record that the machine is on the line now."""
    with STORE.writing() as conn:
        conn.execute("UPDATE machines SET last_seen = ? WHERE name = ?", (time.time(), name))


@resilient
def keep_workflows(name: str, workflows: Sequence[CatalogEntry]) -> None:
    """Record what the machine can run, which holds while it is off the line."""
    listed = json.dumps([entry.model_dump(mode="json") for entry in workflows])
    with STORE.writing() as conn:
        conn.execute("UPDATE machines SET workflows = ? WHERE name = ?", (listed, name))


@reading
def registered() -> dict[str, Machine]:
    """Every registered machine by name."""
    rows = read_connection().execute("SELECT name, last_seen, workflows FROM machines ORDER BY name")
    found: dict[str, Machine] = {}
    for row in rows:
        entries = [CatalogEntry.model_validate(raw) for raw in json.loads(row["workflows"])]
        found[row["name"]] = Machine(row["name"], row["last_seen"], {entry.workflow: entry for entry in entries})
    return found
