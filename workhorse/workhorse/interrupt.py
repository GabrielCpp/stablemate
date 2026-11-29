"""What stopped a run: the cause an interrupt records, read from the KeyboardInterrupt that carried it."""

from __future__ import annotations

import signal

CTRL_C = "ctrl-c"
STOP_COMMAND = "stop command"
STOP_REQUESTED = "stop requested"
SIGNAL_PREFIX = "signal "


def cause_of(exc: KeyboardInterrupt) -> str:
    """Name what raised ``exc``: ``ctrl-c``, a signal's name such as ``SIGTERM``, or ``stop command``."""
    if not exc.args:
        return CTRL_C
    message = str(exc.args[0])
    if message == STOP_REQUESTED:
        return STOP_COMMAND
    if message.startswith(SIGNAL_PREFIX):
        try:
            return signal.Signals(int(message.removeprefix(SIGNAL_PREFIX))).name
        except ValueError:
            return message
    return message
