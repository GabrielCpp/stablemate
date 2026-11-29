"""What an interrupt records: the cause read off the KeyboardInterrupt that carried it."""

from __future__ import annotations

import signal

import pytest

from workhorse.interrupt import cause_of


@pytest.mark.parametrize(
    ("exc", "cause"),
    [
        (KeyboardInterrupt(), "ctrl-c"),
        (KeyboardInterrupt(f"signal {int(signal.SIGTERM)}"), "SIGTERM"),
        (KeyboardInterrupt(f"signal {int(signal.SIGHUP)}"), "SIGHUP"),
        (KeyboardInterrupt("signal 9999"), "signal 9999"),
        (KeyboardInterrupt("signal many"), "signal many"),
        (KeyboardInterrupt("stop requested"), "stop command"),
    ],
)
def test_cause_of_names_what_raised_the_interrupt(exc: KeyboardInterrupt, cause: str) -> None:
    assert cause_of(exc) == cause
