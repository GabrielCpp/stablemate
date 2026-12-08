"""The undo scope of a command: the changes it made outside the process, put back newest first when the command ends,
fails or is stopped by Ctrl-C or SIGTERM."""

from __future__ import annotations

import atexit
import signal
import sys
from typing import Any, Callable


class Held:
    """One change to undo, and the words that say what undoing it does."""

    def __init__(self, undo: Callable[[], Any], what: str) -> None:
        self.undo = undo
        self.what = what


class Scope:
    """A stack of undos for the one process. Class state, like a run: the process is the scope."""

    held: list[Held] = []
    hooked = False
    handlers: dict[int, Any] = {}

    @classmethod
    def hold(cls, undo: Callable[[], Any], what: str = "") -> Held:
        entry = Held(undo, what)
        cls.held.append(entry)
        if not cls.hooked:
            atexit.register(cls.close)
            cls.hooked = True
        cls.install()
        return entry

    @classmethod
    def install(cls) -> None:
        if cls.handlers:
            return
        for number, handler in ((signal.SIGINT, cls.interrupted), (signal.SIGTERM, cls.terminated)):
            try:
                cls.handlers[number] = signal.signal(number, handler)
            except ValueError:
                cls.handlers = {}
                return

    @classmethod
    def restore(cls) -> None:
        for number, handler in cls.handlers.items():
            signal.signal(number, handler)
        cls.handlers = {}

    @staticmethod
    def interrupted(signum: int, frame: object) -> None:
        """Ctrl-C can land inside the greenlet a library runs its event loop in, such as Playwright's. Raised there,
        it ends that loop, and every later call into the library waits on it forever. It is raised in the root
        greenlet instead, and the loop's greenlet resumes where it was on the next call."""
        Scope.close()
        root = _root_greenlet()
        if root is None:
            raise KeyboardInterrupt
        root.throw(KeyboardInterrupt)

    @staticmethod
    def terminated(signum: int, frame: object) -> None:
        Scope.close()
        raise SystemExit(128 + signum)

    @classmethod
    def release(cls, entry: Held) -> None:
        """Runs one held undo now and takes it off the stack, when it is still there."""
        if entry in cls.held:
            cls.held.remove(entry)
            cls.run(entry)
        if not cls.held:
            cls.restore()

    @classmethod
    def drop(cls, entry: Held) -> None:
        """Takes one held undo off the stack without running it."""
        if entry in cls.held:
            cls.held.remove(entry)
        if not cls.held:
            cls.restore()

    @classmethod
    def close(cls) -> None:
        """Runs every held undo, newest first, with the signal handlers from before the scope back in place, so a
        second Ctrl-C stops it. One that fails is reported on stderr and does not stop the rest."""
        cls.restore()
        while cls.held:
            cls.run(cls.held.pop())

    @staticmethod
    def run(entry: Held) -> None:
        try:
            done = entry.undo()
        except BaseException as failure:
            print(f"could not undo {entry.what or 'a change'}: {failure}", file=sys.stderr, flush=True)
            return
        if entry.what:
            print(f"{entry.what}: {done}" if isinstance(done, str) and done else entry.what, flush=True)


def _root_greenlet() -> Any:
    """The root greenlet when this code runs in another one, or None."""
    try:
        import greenlet
    except ImportError:
        return None
    current = greenlet.getcurrent()
    root = current
    while root.parent is not None:
        root = root.parent
    return None if root is current else root
