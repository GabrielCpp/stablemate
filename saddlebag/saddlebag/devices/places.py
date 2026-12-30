"""Where a device keeps saddlebag, written once for each kind of system."""

from __future__ import annotations

from saddlebag.ssh.key import PREFERRED

TOOL = ".saddlebag/tool"
PYTHON = {"unix": f"{TOOL}/stablemate-saddlebag/bin/python", "windows": rf"{TOOL}/stablemate-saddlebag/Scripts/python.exe".replace("/", "\\")}
DIGEST = f"{TOOL}/digest"
SECRET = PREFERRED
SERVICE = "saddlebag-ssh"


class DeviceError(Exception):
    """A step of setting up a device that failed. The text says what to do."""
