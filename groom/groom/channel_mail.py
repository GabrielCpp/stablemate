"""Outbox and inbox HTTP client and unseen-message delivery for ``groom channel``."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, Protocol
from urllib.parse import quote

HTTP_TIMEOUT_S = 10.0
MAIL_ERRORS = (OSError, ValueError, urllib.error.URLError)
Notify = Callable[[str, dict[str, str]], None]


class RunMail(Protocol):
    def inbox(self, run: str) -> list[dict[str, Any]]: ...

    def outbox(self, run: str) -> dict[str, Any]: ...

    def answer(self, run: str, gate_path: str, text: str) -> dict[str, Any]: ...

    def leave(self, run: str, text: str) -> dict[str, Any]: ...


class GroomMail:
    """A run's outbox and inbox over groom's HTTP API, the same routes ``control questions/answer`` and ``inbox`` name."""

    def __init__(self, url: str) -> None:
        self._url = url.rstrip("/")

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            f"{self._url}{path}", data=data, method=method, headers={"content-type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S) as response:
            return json.loads(response.read())

    def _run(self, run: str) -> str:
        return f"/api/run/{quote(run, safe='')}"

    def inbox(self, run: str) -> list[dict[str, Any]]:
        return list(self._call("GET", f"{self._run(run)}/inbox?include_all=true").get("messages") or [])

    def outbox(self, run: str) -> dict[str, Any]:
        return self._call("GET", f"{self._run(run)}/outbox")

    def answer(self, run: str, gate_path: str, text: str) -> dict[str, Any]:
        return self._call("POST", f"{self._run(run)}/outbox", {"file_path": gate_path, "answer": text})

    def leave(self, run: str, text: str) -> dict[str, Any]:
        return self._call("POST", f"{self._run(run)}/inbox", {"body": text})


class Inbox:
    """What a run's inbox holds that the session has not been told: a message the run left, or the run's reply to one."""

    def __init__(self, run: str, mail: RunMail, notify: Notify) -> None:
        self._run = run
        self._mail = mail
        self._notify = notify
        self._seen: set[str] | None = None

    def deliver(self) -> None:
        try:
            messages = self._mail.inbox(self._run)
        except MAIL_ERRORS:
            return
        first = self._seen is None
        seen = self._seen if self._seen is not None else set()
        for message in messages:
            message_id = str(message.get("id", ""))
            kind = str(message.get("kind") or "")
            reply = str(message.get("reply") or "")
            if kind and message_id not in seen:
                seen.add(message_id)
                if not (first and reply):
                    self._notify(str(message.get("body", "")), {
                        "run_id": self._run, "kind": "inbox", "inbox_kind": kind, "message_id": message_id,
                    })
            elif not kind and reply and f"{message_id}:reply" not in seen:
                seen.add(f"{message_id}:reply")
                if not first:
                    self._notify(f"{reply}\n\n(your message: {message.get('body', '')})", {
                        "run_id": self._run, "kind": "inbox", "in_reply_to": message_id,
                    })
        self._seen = seen
