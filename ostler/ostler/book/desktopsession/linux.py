"""The desktop session of a Linux machine: an Xvfb display nobody sees, a private D-Bus, the AT-SPI bus and registry with
accessibility switched on, and a keyring of its own."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Mapping

from ostler.book.desktopsession.session import HELPER, Session
from ostler.book.errors import BookError

SIZE = "1920x1080"
ADDRESSES = "addresses"
NO_SECRETS = Path(__file__).parent / "nosecrets.py"
BINDING = "import gi; gi.require_version('Atspi', '2.0'); from gi.repository import Atspi"


def at_spi() -> tuple[str, str]:
    """The AT-SPI bus launcher and registry, where Debian and Ubuntu install them."""
    return "/usr/libexec/at-spi-bus-launcher", "/usr/libexec/at-spi2-registryd"


def system_python() -> str:
    """The Python that carries the GObject binding of AT-SPI, which a virtual environment lacks."""
    return "/usr/bin/python3"


class LinuxSession(Session):
    service = "AT-SPI"
    copies = ("xclip", "-selection", "clipboard")
    pastes = ("xclip", "-selection", "clipboard", "-out")
    reads_disabled_fields = False
    secret_service: subprocess.Popen[bytes] | None = None
    daemons: tuple[subprocess.Popen[bytes], ...] = ()

    def missing(self) -> list[str]:
        missing = [f"{tool} ({package})" for tool, package in (("Xvfb", "xvfb"), ("dbus-daemon", "dbus"), ("gdbus", "libglib2.0-bin"))
                   if shutil.which(tool) is None]
        missing += [f"{path} (at-spi2-core)" for path in at_spi() if not os.access(path, os.X_OK)]
        if self.keyring and shutil.which("gnome-keyring-daemon") is None:
            missing.append("gnome-keyring-daemon (gnome-keyring)")
        if not os.access(system_python(), os.X_OK):
            missing.append(f"{system_python()} (python3)")
        elif subprocess.run([system_python(), "-I", "-c", BINDING], capture_output=True, check=False, timeout=60).returncode:
            missing.append("the AT-SPI binding of the system Python (python3-gi, gir1.2-atspi-2.0)")
        return missing

    def open(self) -> None:
        run = self.root / "run"
        run.mkdir(mode=0o700)
        self.env = {"PATH": f"{self.opener()}:{os.environ.get('PATH', '/usr/bin:/bin')}", "LANG": "C.UTF-8", "XDG_RUNTIME_DIR": str(run),
                    "HOME": str(self.root)}
        read, write = os.pipe()
        self.serve(["Xvfb", "-displayfd", str(write), "-screen", "0", f"{SIZE}x24", "-nolisten", "tcp"], "xvfb", (write,))
        os.close(write)
        self.env["DISPLAY"] = ":" + first_line(read, "Xvfb printed no display number")
        os.close(read)
        bus = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1"], env=self.env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=self.log("dbus"))
        self.daemons += (bus,)
        assert bus.stdout is not None
        self.env["DBUS_SESSION_BUS_ADDRESS"] = first_line(bus.stdout.fileno(), "the private D-Bus printed no address")
        self.serve([at_spi()[0], "--launch-immediately"], "atspi")
        self.until(lambda: self.owned("org.a11y.Bus"), "the accessibility bus did not start")
        self.serve([at_spi()[1]], "atspi-registry")
        self.until(lambda: self.gdbus("--dest", "org.a11y.Bus", "--object-path", "/org/a11y/bus", "--method",
                                      "org.freedesktop.DBus.Properties.Set", "org.a11y.Status", "IsEnabled", "<true>") is not None,
                   "the accessibility bus did not switch on")

    def opener(self) -> Path:
        """A folder whose `xdg-open` keeps the address it is given and starts no browser."""
        tool = self.root / "opener" / "xdg-open"
        tool.parent.mkdir()
        tool.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$1\" >> {shlex.quote(str(tool.parent / ADDRESSES))}\n")
        tool.chmod(0o755)
        return tool.parent

    def opened(self) -> list[str]:
        kept = self.root / "opener" / ADDRESSES
        return kept.read_text().splitlines() if kept.exists() else []

    def forget_opened(self) -> None:
        (self.root / "opener" / ADDRESSES).unlink(missing_ok=True)

    def serve(self, argv: list[str], log: str, kept: tuple[int, ...] = ()) -> None:
        self.daemons += (subprocess.Popen(argv, env=self.env, pass_fds=kept, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                          stderr=self.log(log)),)

    def gdbus(self, *args: str) -> str | None:
        done = subprocess.run(["gdbus", "call", "--session", *args], env=self.env, capture_output=True, text=True, timeout=20, check=False)
        return done.stdout.strip() if done.returncode == 0 else None

    def owned(self, name: str) -> bool:
        return self.gdbus("--dest", "org.freedesktop.DBus", "--object-path", "/org/freedesktop/DBus", "--method",
                          "org.freedesktop.DBus.NameHasOwner", name) == "(true,)"

    def size(self) -> tuple[int, int]:
        width, height = SIZE.split("x")
        return int(width), int(height)

    def folders(self, home: Path) -> Mapping[str, str]:
        return {"HOME": str(home), "XDG_CONFIG_HOME": str(home / "config"), "XDG_DATA_HOME": str(home / "data"),
                "XDG_CACHE_HOME": str(home / "cache")}

    def open_secrets(self, home: Path) -> None:
        if self.secret_service is not None:
            return
        self.secret_service = subprocess.Popen(["gnome-keyring-daemon", "--foreground", "--unlock", "--components=secrets"],
                                               env={**self.env, "HOME": str(home), "XDG_DATA_HOME": str(home / "data")},
                                               stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=self.log("keyring"))
        assert self.secret_service.stdin is not None
        self.secret_service.stdin.write(b"ostler")
        self.secret_service.stdin.close()
        self.until(lambda: self.owned("org.freedesktop.secrets"), "the session's keyring did not start")

    def close_secrets(self) -> None:
        service, self.secret_service = self.secret_service, None
        if service is None:
            return
        if service.poll() is None:
            service.terminate()
            service.wait(timeout=10)
        if self.env:
            self.until(lambda: not self.owned("org.freedesktop.secrets"), "the session's keyring did not stop")

    def lock_secrets(self) -> None:
        self.close_secrets()
        self.secret_service = subprocess.Popen([system_python(), "-I", str(NO_SECRETS)], env=self.env, stdin=subprocess.DEVNULL,
                                               stdout=subprocess.DEVNULL, stderr=self.log("keyring"))
        self.until(lambda: self.owned("org.freedesktop.secrets"), "the session's keyring did not lock")

    def copy(self, text: str) -> None:
        super().copy(text)
        self.until(lambda: self.copied() == text, "the clipboard did not take what was copied")

    pointerless = ("-draw_mouse", "0")

    def filmed(self) -> list[str]:
        return ["-f", "x11grab", "-framerate", "10", "-video_size", SIZE, "-i", self.env["DISPLAY"]]

    def helper(self) -> list[str]:
        return [system_python(), "-I", str(HELPER)]

    def close(self) -> None:
        daemons, self.daemons = self.daemons, ()
        for process in reversed(daemons):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        self.env = {}


def first_line(fd: int, failed: str) -> str:
    """The first line a starting daemon writes to `fd`, read as it arrives."""
    got = b""
    while not got.endswith(b"\n"):
        chunk = os.read(fd, 256)
        if not chunk:
            raise BookError(failed)
        got += chunk
    return got.decode().strip()
