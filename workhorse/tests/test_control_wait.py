"""A wait on the control channel lasts its full length whatever queries it answers."""

from __future__ import annotations

import tempfile
import threading
import time
from pathlib import Path

from _fakes import FakeClock
from workhorse import control
from workhorse.control import Request, SocketChannel, wait_until


def test_a_status_query_during_a_wait_does_not_shorten_it() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        run_dir = Path(tmp)
        channel = SocketChannel.open(run_dir)
        answers: list[dict[str, object]] = []

        def poller() -> None:
            answers.append(control.send(run_dir, Request(action="status")))

        caller = threading.Thread(target=poller)
        started = time.monotonic()
        caller.start()
        try:
            assert wait_until(None, timeout=0.5, clock=FakeClock(), channel=channel, tick=0.5) is None
            waited = time.monotonic() - started
        finally:
            caller.join(timeout=5)
            channel.close()

        assert len(answers) == 1
        assert waited >= 0.5
