"""The one channel an operator says something to a live run over."""

from __future__ import annotations

import json
import logging
import os
import select
import threading
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

from workhorse._vendor.stablemate_core.clock import Clock
from workhorse.control_request import (
    ANSWER,
    QUESTIONS,
    RELOAD,
    STATUS,
    STOP,
    SWITCH_PROFILE,
    ControlProtocolError,
    Request,
    Unanswered,
)
from workhorse.control_socket import (
    BACKLOG,
    POINTER_FILE,
    REPLY_LIMIT,
    REQUEST_LIMIT,
    SOCKET_FILE,
    ControlListener,
    Reply,
    bound,
    listening,
    send,
)

HELD_FILE = "control.held.json"

NOT_BLOCKED: Reply = {
    "ok": False,
    "error": "this run is not blocked on an operator gate right now",
}

logger = logging.getLogger(__name__)


class ControlChannel:
    """The requests this run took and has not acted on yet, and the answer each one gets as it arrives.

    `held` is replaced and never changed in place, so a signal handler reads it without the lock.
    """

    def __init__(self, held: Iterable[Request] = ()) -> None:
        self._lock = threading.RLock()
        self._gate: Callable[[Request], Reply] | None = None
        self.held: tuple[Request, ...] = tuple(held)
        self.on_cut: Callable[[], None] | None = None

    def fileno(self) -> int | None:
        """What a `select` waits on: readable while a cutting request is held, or once a gate is answered."""
        return None

    def poll(self) -> None:
        """Take note of what arrived since the last look."""

    def close(self) -> None:
        """Take no more requests."""

    def heard(self) -> bool:
        """Whether a cut was waiting to be heard, which it no longer is."""
        return True

    def arrive(self, request: Request) -> Reply:
        """Answer `request`, holding it when it takes effect later."""
        if request.action == STATUS:
            return _described()
        if request.action == QUESTIONS:
            return _pending_questions()
        with self._lock:
            if request.action == ANSWER:
                return self._gate(request) if self._gate is not None else NOT_BLOCKED
            if request.action == STOP:
                reply = Reply(ok=True, action=STOP)
            elif request.action == RELOAD:
                reply = Reply(ok=True, cut=request.cuts)
            elif request.action == SWITCH_PROFILE:
                reply = Reply(ok=True, queued=True, profile=request.profile, cut=False)
            else:
                logger.warning("ignoring an unknown control action: %s", request.action)
                return {"error": f"this run does not know the action {request.action!r}"}
            self.held = (*self.held, request)
            return reply

    def cutting(self) -> Request | None:
        """The held request that ends what the run is doing, a stop before any reload."""
        held = self.held
        return next((r for r in held if r.action == STOP), None) or next((r for r in held if r.cuts), None)

    def acted(self, request: Request | None) -> None:
        """Let go of `request`, now that it took effect."""
        with self._lock:
            self.held = tuple(r for r in self.held if r is not request)

    @contextmanager
    def answering(self, gate: Callable[[Request], Reply]) -> Iterator[None]:
        """Give every `answer` to `gate` for as long as the block runs."""
        with self._lock:
            self._gate = gate
        try:
            yield
        finally:
            with self._lock:
                self._gate = None


class NullChannel(ControlChannel):
    """No channel at all: the default, and what every unit test gets."""


NULL_CHANNEL = NullChannel()


class SocketChannel(ControlChannel):
    """The channel on a socket in the run dir, answered from a thread of its own."""

    def __init__(self, run_dir: Path) -> None:
        super().__init__(_taken_over(run_dir))
        self._awake, self._wake = os.pipe()
        os.set_blocking(self._awake, False)
        self._answered = False
        self._unheard = False
        self._show()
        try:
            self.path, listener = bound(run_dir)
        except OSError:
            os.close(self._awake)
            os.close(self._wake)
            raise
        self._run_dir = run_dir
        self._listener = ControlListener(self.path, listener, self.arrive, self._came, self._signal)

    @classmethod
    def open(cls, run_dir: str | Path) -> "SocketChannel":
        """Listen for `run_dir`, replacing a socket no one is listening on."""
        return cls(Path(run_dir))

    def fileno(self) -> int | None:
        return self._awake

    def poll(self) -> None:
        with self._lock:
            self._answered = False
            self._show()

    def acted(self, request: Request | None) -> None:
        with self._lock:
            super().acted(request)
            self._show()

    def close(self) -> None:
        self._listener.close()
        (self._run_dir / POINTER_FILE).unlink(missing_ok=True)
        os.close(self._awake)
        os.close(self._wake)

    def _came(self, request: Request) -> None:
        """Wake the run for `request`, once its sender has the reply."""
        with self._lock:
            self._answered = self._answered or request.action == ANSWER
            self._show()
        cut = self.cutting()
        if self.on_cut is not None and request.cuts and cut is not None:
            if request.action == STOP or cut.action != STOP:
                self._unheard = True

    def _signal(self) -> bool:
        """Signal a cut nobody heard yet: a signal that lands just before a system call does not end it."""
        on_cut = self.on_cut
        if not self._unheard or on_cut is None:
            return False
        on_cut()
        return True

    def heard(self) -> bool:
        unheard, self._unheard = self._unheard, False
        return unheard

    def _show(self) -> None:
        """Make the descriptor readable exactly while there is something to wake for."""
        wanted = self._answered or self.cutting() is not None
        woken = bool(select.select([self._awake], [], [], 0)[0])
        if wanted and not woken:
            os.write(self._wake, b"x")
        elif woken and not wanted:
            os.read(self._awake, 1)


class FakeChannel(ControlChannel):
    """Scripted requests, for a test that wants the behaviour and not the socket."""

    def __init__(self, *requests: Request) -> None:
        super().__init__()
        self.pending: list[Request] = list(requests)
        self.replies: list[Reply] = []
        self.closed = False

    def poll(self) -> None:
        """Deliver scripted requests until the run has one to act on."""
        held = self.held
        while self.pending and self.held is held:
            request = self.pending.pop(0)
            self.replies.append(self.arrive(request))
            if request.action == ANSWER:
                return

    def close(self) -> None:
        self.closed = True


def hand_over(run_dir: Path, channel: ControlChannel) -> None:
    """Leave what `channel` still holds for the process that replaces this one."""
    if channel.held:
        (run_dir / HELD_FILE).write_text(
            json.dumps([json.loads(request.to_json()) for request in channel.held]), encoding="utf-8"
        )


def _taken_over(run_dir: Path) -> list[Request]:
    """What the process this one replaced still held, read once."""
    path = run_dir / HELD_FILE
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        logger.warning("ignoring the held requests in %s: %s", path, exc)
        raw = []
    path.unlink(missing_ok=True)
    found = [Request.from_raw(item) for item in raw] if isinstance(raw, list) else []
    return [request for request in found if request is not None]


class _Watch:
    """The channel this process's run is reachable on, set once when the run starts."""

    channel: ControlChannel = NULL_CHANNEL
    report: Callable[[], Reply] | None = None
    asked: Callable[[], list[dict[str, object]]] | None = None


_watch = _Watch()


def arm(channel: ControlChannel | None) -> None:
    """Make `channel` the one this process answers on."""
    _watch.channel = channel or NULL_CHANNEL
    if channel is None:
        _watch.report = None
        _watch.asked = None


def report_with(describe: Callable[[], Reply] | None) -> None:
    """Say how this process answers `status`."""
    _watch.report = describe


def questions_with(pending: Callable[[], list[dict[str, object]]] | None) -> None:
    """Say what this run is blocked asking an operator."""
    _watch.asked = pending


def armed() -> ControlChannel:
    """The installed channel, `NULL_CHANNEL` when no run is attached."""
    return _watch.channel


def _described() -> dict[str, object]:
    """What the run says about itself, with the describe callable's failures contained."""
    report = _watch.report
    if report is None:
        return {"attached": False}
    try:
        return report()
    except Exception as exc:  # noqa: BLE001 - a query may not be able to end the run
        logger.warning("control: describing this run failed: %s", exc)
        return {"attached": True, "error": f"{exc.__class__.__name__}: {exc}"}


def _pending_questions() -> dict[str, object]:
    """What this run is blocked asking, with the registered callable's failures contained."""
    asked = _watch.asked
    if asked is None:
        return {"ok": True, "questions": []}
    try:
        return {"ok": True, "questions": asked()}
    except Exception as exc:  # noqa: BLE001 - a query may not be able to end the run
        logger.warning("control: listing this run's questions failed: %s", exc)
        return {"ok": False, "error": f"{exc.__class__.__name__}: {exc}"}


def wait_until(
    predicate: Callable[[], bool] | None,
    *,
    timeout: float,
    clock: Clock,
    channel: ControlChannel = NULL_CHANNEL,
    tick: float = 1.0,
) -> Request | None:
    """Wait up to `timeout`, ended early by `predicate` or by a request that cuts, which is returned."""
    remaining = timeout
    while True:
        channel.poll()
        if predicate is not None and predicate():
            return None
        cut = channel.cutting()
        if cut is not None or remaining <= 0:
            return cut
        slice_s = min(tick, remaining)
        fd = channel.fileno()
        if fd is None:
            clock.sleep(slice_s)
        elif select.select([fd], [], [], slice_s)[0]:
            continue
        remaining -= slice_s


__all__ = [
    "ANSWER",
    "BACKLOG",
    "HELD_FILE",
    "NOT_BLOCKED",
    "NULL_CHANNEL",
    "POINTER_FILE",
    "QUESTIONS",
    "RELOAD",
    "REPLY_LIMIT",
    "REQUEST_LIMIT",
    "SOCKET_FILE",
    "STATUS",
    "STOP",
    "SWITCH_PROFILE",
    "ControlChannel",
    "ControlProtocolError",
    "FakeChannel",
    "NullChannel",
    "Request",
    "SocketChannel",
    "Unanswered",
    "arm",
    "armed",
    "hand_over",
    "listening",
    "questions_with",
    "report_with",
    "send",
    "wait_until",
]
