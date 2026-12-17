"""Wire helpers for reading groom's /feed WebSocket from ``groom channel``."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Protocol
from urllib.parse import urlencode

from groom.attention import AttentionEvent, DigestFrame, EventFrame
from groom.ws_url import ws_url


class Receiver(Protocol):
    def recv(self) -> str | bytes: ...


def endpoint(url: str, run: str, **params: object) -> str:
    query = urlencode({"run": run, **{k: v for k, v in params.items() if v is not None}})
    return ws_url(url, "/feed", query)


def event_line(event: AttentionEvent) -> str:
    return (
        f"{event.run_id}: {event.event}"
        f"{(' at ' + event.node) if event.node else ''}"
        f" — {event.question or event.message or event.terminal}"
    )


def frames(socket: Receiver) -> Iterator[EventFrame | DigestFrame]:
    while True:
        frame = json.loads(socket.recv())
        if not isinstance(frame, dict):
            raise ValueError("expected a groom WebSocket object")
        if frame.get("type") == "event":
            yield EventFrame.model_validate(frame)
        elif frame.get("type") == "digest":
            yield DigestFrame.model_validate(frame)
