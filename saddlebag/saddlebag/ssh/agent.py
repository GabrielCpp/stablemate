"""The answers of the SSH socket: list the kept keys, sign with one, and say how the store is."""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from importlib.metadata import version

from saddlebag.models import SSH_KEY
from saddlebag.protocol import ProtocolError, Reply, Request
from saddlebag.ssh.key import KeptKey, KeyRefused
from saddlebag.ssh.wire import ASK_SADDLEBAG, CHANGES, EXTENSION, FAILURE, SUCCESS, Reader, WireError, string, u32
from saddlebag.store import SecretStore, StoreUnavailable
from saddlebag.verbs import Verbs

logger = logging.getLogger(__name__)

LIST_KEYS = 11
KEYS_ANSWER = b"\x0c"
SIGN = 13
SIGN_ANSWER = b"\x0e"


@dataclass(frozen=True)
class Held:
    """One kept key as the store gives it now: the key, or why it cannot be read."""

    name: str
    key: KeptKey | None
    reason: str | None = None


class Agent:
    """Answers one SSH agent message at a time from a store. It holds no key between two messages."""

    def __init__(self, store: SecretStore, *, trouble: Callable[[], str | None], changes: bool) -> None:
        self._store = store
        self._trouble = trouble
        self._changes = changes
        self._changing = threading.Lock()

    def answer(self, message: bytes) -> bytes:
        """The reply to ``message``. Whatever goes wrong is a refusal, never an exception."""
        try:
            return self._answer(Reader(message))
        except WireError as exc:
            logger.debug("refused an unreadable message: %s", exc)
        except Exception as exc:
            logger.warning("refused an SSH request: %s", str(exc) if isinstance(exc, StoreUnavailable) else type(exc).__name__)
        return FAILURE

    def _answer(self, message: Reader) -> bytes:
        kind = message.take(1)[0]
        if kind == LIST_KEYS:
            return self._list()
        if kind == SIGN:
            return self._sign(message.string(), message.string(), message.u32())
        if kind == EXTENSION and message.string() == ASK_SADDLEBAG:
            return SUCCESS + string(self._asked(message.string()).to_json().encode())
        return FAILURE

    def _held(self) -> Iterator[Held]:
        for name in self._store.names():
            try:
                text = self._store.value(name, SSH_KEY)
                if text is not None:
                    yield Held(name, KeptKey.parse(text))
            except (StoreUnavailable, KeyRefused) as exc:
                yield Held(name, None, str(exc))
            except Exception as exc:
                yield Held(name, None, f"the store failed: {type(exc).__name__}")

    def _comment(self, name: str) -> str:
        return f"{name}@{self._store.kind}"

    def _list(self) -> bytes:
        entries = [string(held.key.blob()) + string(self._comment(held.name).encode()) for held in self._held() if held.key]
        return KEYS_ANSWER + u32(len(entries)) + b"".join(entries)

    def _sign(self, blob: bytes, data: bytes, flags: int) -> bytes:
        for held in self._held():
            if held.key is not None and held.key.blob() == blob:
                return SIGN_ANSWER + string(held.key.sign(data, flags))
        return FAILURE

    def _asked(self, raw: bytes) -> Reply:
        try:
            request = Request.from_json(raw.decode())
        except (ProtocolError, UnicodeDecodeError) as exc:
            return Reply(False, error=str(exc))
        if request.verb == "status":
            return Reply(True, self._status())
        if request.verb not in CHANGES or request.args.get("field") != SSH_KEY:
            return Reply(False, error="the SSH socket keeps and removes SSH keys, and nothing else")
        if not self._changes:
            return Reply(False, error="this serve reads Vault, so it changes no key on the SSH socket")
        with self._changing:
            return Verbs(self._store, "", "ssh").handle(request)

    def _status(self) -> dict[str, object]:
        trouble = self._trouble()
        return {
            "store": self._store.kind,
            "pid": os.getpid(),
            "version": version("stablemate-saddlebag"),
            "trouble": trouble,
            "keys": []
            if trouble
            else [
                {"name": held.name, "public": held.key.public_line(self._comment(held.name)) if held.key else None, "reason": held.reason}
                for held in self._held()
            ],
        }
