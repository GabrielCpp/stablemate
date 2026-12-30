"""An ephemeral in-memory vault of SSH keys loaded from a backing store."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass

from saddlebag.models import SSH_KEY
from saddlebag.ssh.key import PREFERRED, KeptKey, KeyRefused
from saddlebag.store import SecretStore, StoreUnavailable


@dataclass(frozen=True)
class Held:
    """One kept key in memory: the key, or why it could not be read."""

    name: str
    key: KeptKey | None
    reason: str | None = None


class MemoryVault:
    """Keeps SSH keys in memory for the lifetime of ``serve``, with saddlebag's key first."""

    def __init__(self, store: SecretStore, *, trouble: Callable[[], str | None]) -> None:
        self._store = store
        self._trouble = trouble
        self._lock = threading.RLock()
        self._held: dict[str, Held] = {}
        self._complete = False
        self.load()

    def load(self) -> None:
        """Read SSH keys from the backing store into memory without wiping held keys when locked."""
        if self._trouble():
            return
        try:
            names = list(self._store.names())
        except StoreUnavailable:
            return
        fresh: dict[str, Held] = {}
        locked = False
        for name in names:
            try:
                text = self._store.value(name, SSH_KEY)
            except StoreUnavailable as exc:
                locked = True
                with self._lock:
                    existing = self._held.get(name)
                fresh[name] = existing if existing is not None and existing.key is not None else Held(name, None, str(exc))
            except Exception as exc:
                fresh[name] = Held(name, None, f"the store failed: {type(exc).__name__}")
            else:
                if text is None:
                    continue
                try:
                    fresh[name] = Held(name, KeptKey.parse(text))
                except KeyRefused as exc:
                    fresh[name] = Held(name, None, str(exc))
        with self._lock:
            self._held = fresh
            self._complete = not locked

    def ensure_loaded(self) -> None:
        """Retry reading from the backing store if an earlier load could not read everything."""
        with self._lock:
            complete = self._complete
        if not complete:
            self.load()

    def held(self) -> list[Held]:
        """All keys held in memory, ordered with saddlebag's managed key first."""
        with self._lock:
            entries = list(self._held.values())
        return sorted(entries, key=lambda item: (item.name != PREFERRED, item.name))

    def put(self, name: str, key: KeptKey) -> None:
        """Store ``key`` in memory immediately after the backing store keeps it."""
        with self._lock:
            self._held[name] = Held(name, key)

    def drop(self, name: str) -> None:
        """Drop ``name`` from memory immediately after the backing store clears it."""
        with self._lock:
            self._held.pop(name, None)

    def clear(self) -> None:
        """Discard every key from memory when ``serve`` stops."""
        with self._lock:
            self._held.clear()
            self._complete = False
