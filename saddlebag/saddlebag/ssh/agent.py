"""The answers of the SSH socket: list the kept keys from memory, sign with one, and say how the store is."""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable
from importlib.metadata import version

from saddlebag.models import SSH_KEY
from saddlebag.protocol import ProtocolError, Reply, Request
from saddlebag.ssh.key import KeptKey
from saddlebag.ssh.memory import MemoryVault
from saddlebag.ssh.wire import ASK_SADDLEBAG, CHANGES, EXTENSION, FAILURE, SUCCESS, Reader, WireError, string, u32
from saddlebag.store import SecretStore, StoreUnavailable
from saddlebag.verbs import Verbs

logger = logging.getLogger(__name__)

LIST_KEYS = 11
KEYS_ANSWER = b"\x0c"
SIGN = 13
SIGN_ANSWER = b"\x0e"


class Agent:
    """Answers SSH agent messages from an ephemeral in-memory vault backed by a store."""

    def __init__(self, store: SecretStore, *, trouble: Callable[[], str | None], changes: bool) -> None:
        self._store = store
        self._trouble = trouble
        self._changes = changes
        self._changing = threading.Lock()
        self._vault = MemoryVault(store, trouble=trouble)

    def reload(self) -> None:
        """Refresh the in-memory vault from the backing store."""
        self._vault.load()

    def close(self) -> None:
        """Discard the ephemeral in-memory vault when ``serve`` stops."""
        self._vault.clear()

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

    def _comment(self, name: str) -> str:
        return f"{name}@{self._store.kind}"

    def _list(self) -> bytes:
        self._vault.ensure_loaded()
        entries = [string(held.key.blob()) + string(self._comment(held.name).encode()) for held in self._vault.held() if held.key]
        return KEYS_ANSWER + u32(len(entries)) + b"".join(entries)

    def _sign(self, blob: bytes, data: bytes, flags: int) -> bytes:
        self._vault.ensure_loaded()
        for held in self._vault.held():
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
        if request.verb == "reload":
            self.reload()
            return Reply(True, {"reloaded": True})
        if request.verb not in CHANGES or request.args.get("field") != SSH_KEY:
            return Reply(False, error="the SSH socket keeps and removes SSH keys, and nothing else")
        if not self._changes:
            return Reply(False, error="this serve reads Vault, so it changes no key on the SSH socket")
        with self._changing:
            reply = Verbs(self._store, "", "ssh").handle(request)
            if reply.ok:
                name = str(request.args["name"])
                if request.verb == "set":
                    self._vault.put(name, KeptKey.parse(str(request.args["value"])))
                else:
                    self._vault.drop(name)
            return reply

    def _status(self) -> dict[str, object]:
        trouble = self._trouble()
        if not trouble:
            self._vault.load()
        return {
            "store": self._store.kind,
            "pid": os.getpid(),
            "version": version("stablemate-saddlebag"),
            "trouble": trouble,
            "keys": [
                {"name": held.name, "public": held.key.public_line(self._comment(held.name)) if held.key else None, "reason": held.reason}
                for held in self._vault.held()
            ],
        }
