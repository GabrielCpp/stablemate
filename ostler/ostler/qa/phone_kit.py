"""The values and the command seam of the phone module: the phone, the app's spec, the variables a command aimed at
the phone finds, and the tools a bring-up reaches the phone through."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

Platform = Literal["android", "ios"]
PLATFORMS: tuple[Platform, ...] = ("android", "ios")
PHONE_FILE = "phone.json"
PHONE_ENV = "STABLEMATE_PHONE"
PLATFORM_ENV = "STABLEMATE_PHONE_PLATFORM"
KIND_ENV = "STABLEMATE_PHONE_KIND"
HOST_ENV = "STABLEMATE_PHONE_HOST"
BOOT_TIMEOUT_S = 300.0
BUILD_TIMEOUT_S = 900.0
STEP_TIMEOUT_S = 120.0
POLL_S = 2.0


class PhoneError(RuntimeError):
    """A phone could not be picked, booted, given the app or connected. `step` names the stage that failed."""

    def __init__(self, step: str, message: str) -> None:
        super().__init__(message)
        self.step = step


@dataclass(frozen=True)
class PlatformApp:
    """How one platform gets the app: the build command, the artifact it leaves, and the virtual phone to boot."""

    app: str
    build: str = ""
    device_app: str = ""
    working_directory: str = "."
    virtual: str = ""
    timeout: int = 0


@dataclass(frozen=True)
class PhoneSpec:
    """A book's `phone:` block: the app's id, the ports it calls on its host, and each platform it builds for."""

    app_id: str
    ports: tuple[int, ...] = ()
    platforms: dict[str, PlatformApp] = field(default_factory=dict)


@dataclass(frozen=True)
class Phone:
    """One attached phone. `id` is the adb serial or the iOS UDID Maestro's `--device` takes."""

    platform: Platform
    id: str
    physical: bool
    name: str = ""
    host: str = "localhost"

    @property
    def kind(self) -> str:
        return "physical" if self.physical else "virtual"

    def env(self) -> dict[str, str]:
        """What a command aimed at this phone finds in its environment."""
        env = {PHONE_ENV: self.id, PLATFORM_ENV: self.platform, KIND_ENV: self.kind, HOST_ENV: self.host}
        if self.platform == "android":
            env["ANDROID_SERIAL"] = self.id
        return env


Run = Callable[[list[str], float], subprocess.CompletedProcess[str]]
Spawn = Callable[[list[str]], None]


def run_command(argv: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)


def spawn_detached(argv: list[str]) -> None:
    """Start `argv` apart from this process, so an emulator outlives the bring-up that booted it."""
    quiet = subprocess.DEVNULL
    if sys.platform == "win32":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
        subprocess.Popen(argv, stdin=quiet, stdout=quiet, stderr=quiet, creationflags=flags)
    else:
        subprocess.Popen(argv, stdin=quiet, stdout=quiet, stderr=quiet, start_new_session=True)


def lan_address() -> str:
    """This machine's address on the network its default route leaves by, which a phone on that network reaches.
    Connecting a datagram socket sends nothing: it only asks the kernel which address the route uses."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))
        return str(probe.getsockname()[0])


@dataclass
class Tools:
    """The commands the phone is reached through, replaced in a test."""

    run: Run = run_command
    spawn: Spawn = spawn_detached
    which: Callable[[str], str | None] = shutil.which
    lan_address: Callable[[], str] = lan_address
    clock: Callable[[], float] = time.monotonic
    pause: Callable[[float], None] = time.sleep
    is_mac: bool = os.uname().sysname == "Darwin"
