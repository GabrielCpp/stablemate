"""Portable ``await_update`` queueing, non-blocking reply while awaiting, and clean stop wakeup."""

from __future__ import annotations

import queue
from collections.abc import Iterator
from typing import Any

import pytest
from websockets.exceptions import ConnectionClosedOK

from groom.attention import AttentionEvent, DigestFrame, EventFrame, Standing, Window
from groom.channel import Channel


class ControlledSocket:
    def __init__(self) -> None:
        self.frames: queue.Queue[str | None] = queue.Queue()

    def recv(self) -> str:
        item = self.frames.get()
        if item is None:
            raise ConnectionClosedOK(None, None)
        return item

    def close(self) -> None:
        self.frames.put(None)

    def __enter__(self) -> ControlledSocket:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


class FakeMail:
    def __init__(self) -> None:
        self.left: list[tuple[str, str]] = []

    def inbox(self, run: str) -> list[dict[str, Any]]:
        return []

    def outbox(self, run: str) -> dict[str, Any]:
        return {"found": False}

    def answer(self, run: str, gate_path: str, text: str) -> dict[str, Any]:
        return {"ok": True, "message": "answered"}

    def leave(self, run: str, text: str) -> dict[str, Any]:
        self.left.append((run, text))
        return {"ok": True, "message": {"id": "m1"}}


class Sink:
    def __init__(self) -> None:
        self.replies: queue.Queue[dict[str, Any]] = queue.Queue()
        self.pushes: queue.Queue[dict[str, Any]] = queue.Queue()

    def __call__(self, message: dict[str, Any]) -> None:
        (self.replies if "id" in message else self.pushes).put(message)


def _event(ts: float, run_id: str, event: str, **fields: str) -> str:
    return EventFrame(seq=1, ts=ts, event=AttentionEvent.model_validate({"run_id": run_id, "event": event, **fields})).model_dump_json()


def _digest(ts: float, summary: str) -> str:
    return DigestFrame(
        seq=2, ts=ts, since=ts - 60, until=ts, quiet=True, summary=summary, standing=Standing(), window=Window(),
    ).model_dump_json()


@pytest.fixture
def channels() -> Iterator[list[Channel]]:
    made: list[Channel] = []
    yield made
    for channel in made:
        channel.close()


def _make_channel(
    sock: ControlledSocket, sink: Sink, channels: list[Channel],
) -> tuple[Channel, FakeMail]:
    mail = FakeMail()
    ch = Channel("http://127.0.0.1:8787", sink, connect=lambda _addr: sock, mail=mail, retry_s=0.05)
    channels.append(ch)
    return ch, mail


def test_await_update_errors_without_watch(channels: list[Channel]) -> None:
    sink = Sink()
    ch, _mail = _make_channel(ControlledSocket(), sink, channels)
    ch.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "await_update", "arguments": {}}})
    reply = sink.replies.get(timeout=2)
    assert reply["result"]["isError"] is True
    assert "no runs" in reply["result"]["content"][0]["text"]


def test_await_update_drains_buffered_frames_and_blocks_without_stalling_reply(channels: list[Channel]) -> None:
    sock = ControlledSocket()
    sink = Sink()
    ch, mail = _make_channel(sock, sink, channels)

    ch.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "watch", "arguments": {"run_id": "acme"}}})
    assert sink.replies.get(timeout=2)["result"]["isError"] is False

    sock.frames.put(_digest(100.0, "idle on plan"))
    sink.pushes.get(timeout=2)

    ch.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "await_update", "arguments": {"run_id": "acme"}}})
    first = sink.replies.get(timeout=2)
    assert first["id"] == 2
    assert "idle on plan" in first["result"]["content"][0]["text"]

    ch.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "await_update", "arguments": {"run_id": "acme", "timeout_seconds": 5}}})

    ch.handle({
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {"name": "reply", "arguments": {"run_id": "acme", "text": "keep going"}},
    })
    reply_msg = sink.replies.get(timeout=2)
    assert reply_msg["id"] == 4
    assert reply_msg["result"]["isError"] is False
    assert mail.left == [("acme", "keep going")]

    sock.frames.put(_event(105.0, "acme", "blocked", gate_path="gates/q.md", question="Approve?"))
    woke = sink.replies.get(timeout=2)
    assert woke["id"] == 3
    text = woke["result"]["content"][0]["text"]
    assert "kind=event" in text
    assert "event=blocked" in text
    assert "gate_path=gates/q.md" in text


def test_watch_stop_wakes_blocked_await_update(channels: list[Channel]) -> None:
    sock = ControlledSocket()
    sink = Sink()
    ch, _mail = _make_channel(sock, sink, channels)

    ch.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "watch", "arguments": {"run_id": "acme"}}})
    assert sink.replies.get(timeout=2)["result"]["isError"] is False

    ch.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "await_update", "arguments": {"run_id": "acme", "timeout_seconds": 5}}})
    ch.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "watch", "arguments": {"run_id": "acme", "stop": True}}})

    got = {sink.replies.get(timeout=2)["id"], sink.replies.get(timeout=2)["id"]}
    assert got == {2, 3}
