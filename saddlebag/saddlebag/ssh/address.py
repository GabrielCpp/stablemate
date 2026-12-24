"""Where the SSH socket is on each system."""

from __future__ import annotations

import sys
from pathlib import Path

WINDOWS_PIPE = "//./pipe/saddlebag-ssh"


def home() -> Path:
    """The folder ``serve`` closes to other accounts."""
    return Path.home() / ".saddlebag"


def address() -> str:
    """What the SSH config and ``SSH_AUTH_SOCK`` name."""
    return WINDOWS_PIPE if sys.platform == "win32" else str(home() / "ssh" / "agent.sock")


def config() -> Path:
    """The SSH config of the devices. A machine that has it is a device."""
    return home() / "ssh" / "config"
