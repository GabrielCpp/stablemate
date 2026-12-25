"""Cutting code that waits on nothing the engine can see: a signal wakes the main thread inside it."""

from __future__ import annotations

import os
import select
import signal
import threading
import time
from collections.abc import Callable, Iterable
from types import FrameType, TracebackType

from workhorse import control, job, reload
from workhorse._vendor.stablemate_core.proc import pid_descendants
from workhorse.control import ControlChannel

END_GRACE_S = 5.0

_KILL = getattr(signal, "SIGKILL", signal.SIGTERM)


class _Cuts:
    """The block the main thread may be cut out of, and whether a signal can reach it there."""

    block: Cuttable | None = None
    signalled = False


class Cuttable:
    """A block a reload ends where it stands, with every process the block started.

    A cut the block swallowed, or replaced with an error of its own, is raised again as the block ends.
    """

    def __init__(self, where: str) -> None:
        self.where = where
        self.raised = False
        self._mine = False
        self._before: frozenset[int] = frozenset()

    def __enter__(self) -> None:
        outer = _Cuts.block
        if threading.current_thread() is not threading.main_thread() or (outer is not None and not outer.raised):
            return
        self._mine = True
        if _Cuts.signalled:
            self._before = frozenset(pid_descendants(os.getpid()))
        _Cuts.block = self
        try:
            self._raise_a_held_cut()
        except BaseException:
            _Cuts.block = None
            raise

    def __exit__(
        self, kind: type[BaseException] | None, exc: BaseException | None, trace: TracebackType | None
    ) -> None:
        if not self._mine:
            return
        _Cuts.block = None
        if kind is None or issubclass(kind, Exception):
            self._raise_a_held_cut()

    def _raise_a_held_cut(self) -> None:
        cut = reload.cut_by(control.armed().cutting())
        if cut is not None:
            raise reload.ReloadRequested.by(cut, self.where)

    def end_children(self) -> None:
        """End every process the block started, leaving the jobs it submitted."""
        below = pid_descendants(os.getpid())
        spared = self._before | job.supervisors()
        kept: set[int] = set()
        for pid in reversed(below):
            if pid in spared and pid not in kept:
                kept.update((pid, *pid_descendants(pid)))
        _end(pid for pid in below if pid not in kept)


def install(channel: ControlChannel, stop: Callable[[KeyboardInterrupt], None]) -> Callable[[], None]:
    """Let a cutting request on `channel` interrupt the main thread, and return what undoes it."""
    urgent = getattr(signal, "SIGURG", None)
    if urgent is None or threading.current_thread() is not threading.main_thread():
        return lambda: None
    main = threading.get_ident()

    def cut(signum: int, frame: FrameType | None) -> None:
        if not channel.heard():
            return
        request = channel.cutting()
        block = _Cuts.block
        if block is not None and block.raised:
            block = None
        if request is None or (block is None and request.action != control.STOP):
            return
        if block is not None:
            block.raised = True
            block.end_children()
        if request.action == control.STOP:
            stop(KeyboardInterrupt("stop requested"))
        elif block is not None:
            raise reload.ReloadRequested.by(request, block.where)

    previous = signal.signal(urgent, cut)
    _Cuts.signalled = True
    channel.on_cut = lambda: signal.pthread_kill(main, urgent)

    def restore() -> None:
        channel.on_cut = None
        _Cuts.signalled = False
        _Cuts.block = None
        signal.signal(urgent, signal.SIG_DFL if previous is None else previous)

    return restore


def _end(pids: Iterable[int]) -> None:
    """Ask each process to end, and kill the ones still there after the grace."""
    watch = getattr(os, "pidfd_open", None)
    if watch is None:
        for pid in pids:
            try:
                os.kill(pid, _KILL)
            except OSError:
                continue
        return
    running: set[int] = set()
    for pid in pids:
        try:
            running.add(watch(pid))
        except OSError:
            continue
    watched = tuple(running)
    try:
        _signal(running, signal.SIGTERM)
        deadline = time.monotonic() + END_GRACE_S
        while running and (left := deadline - time.monotonic()) > 0:
            running -= set(select.select(running, [], [], left)[0])
    finally:
        _signal(running, _KILL)
        for fd in watched:
            os.close(fd)


def _signal(watched: Iterable[int], signum: int) -> None:
    for fd in watched:
        try:
            signal.pidfd_send_signal(fd, signum)
        except OSError:
            continue


__all__ = ["Cuttable", "install"]
