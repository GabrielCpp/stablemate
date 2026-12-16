"""A desktop app's window for the surfaces that are desktop screens, on Linux with X11. The driver owns a session of its
own: an Xvfb display, a private D-Bus, the AT-SPI bus and registry with accessibility switched on, and a keyring when the
app keeps a secret. It reads the window's accessibility tree and acts on it through one resident helper on the system
Python, which holds the AT-SPI binding, so a book never imports either.

Every wait is on a condition read from the session or the tree. No wait is on a clock."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any, Callable, Mapping, TypeVar

from ostler.book.announcements import Announcements, Hearing
from ostler.book.desktopsize import Sizing
from ostler.book.desktopvideo import SIZE, Filming
from ostler.book.errors import BookError, Unhealthy
from ostler.book.listjudge import ListJudge
from ostler.book.nodedriver import NodeDriver
from ostler.book.nodes import Node
from ostler.book.proxy import Recording
from ostler.book.screen import ROLES, Component

HELPER = Path(__file__).with_name("desktop_helper.py")
SCREEN = f"{SIZE}x24"
KINDS = {
    "textbox": {"entry", "password text", "text", "editbar", "terminal"},
    "button": {"push button", "toggle button", "button"},
    "combobox": {"combo box"},
    "checkbox": {"check box"},
    "menuitem": {"menu item", "check menu item", "radio menu item"},
    "link": {"link"},
    "option": {"list item", "table row", "tree item"},
    "heading": {"heading"},
    "alert": {"alert", "notification"},
    "progressbar": {"progress bar"},
    "tab": {"page tab"},
    "img": {"image", "icon"},
    "form": {"form"},
}
SECRET_ROLES = {"password text"}
STANDING_LISTS = {"list box", "list", "tree", "table"}

Got = TypeVar("Got")


@dataclass(frozen=True)
class Accessible(Node):
    """A node of the window's accessibility tree: where it sits in the tree, its role, its states and its actions."""

    path: tuple[int, ...] = ()
    role: str = ""
    states: frozenset[str] = field(default_factory=frozenset)
    actions: tuple[str, ...] = ()


def accessible(raw: Mapping[str, Any]) -> Accessible:
    """The node the helper describes as `raw`."""
    text = str(raw.get("text") or "")
    names = tuple(dict.fromkeys(name for name in (str(raw.get("name") or "").strip(), str(raw.get("description") or "").strip(),
                                                   text.strip()) if name))
    states = frozenset(raw.get("states") or ())
    box = raw.get("box") or (0, 0, 0, 0)
    role = str(raw.get("role") or "")
    return Accessible(str(raw.get("id") or ""), names, role, (int(box[0]), int(box[1]), int(box[2]), int(box[3])),
                      "enabled" in states or "sensitive" in states, text, tuple(raw.get("path") or ()), role, states,
                      tuple(raw.get("actions") or ()))


@dataclass(frozen=True)
class Linux:
    """Where a Debian or Ubuntu machine keeps the system Python with the gi binding and the AT-SPI daemons."""

    python: str
    bus_launcher: str
    registry: str


def linux() -> Linux:
    return Linux("/usr/bin/python3", "/usr/libexec/at-spi-bus-launcher", "/usr/libexec/at-spi2-registryd")


def missing_tools(keyring: bool) -> list[str]:
    """The tools the session needs that this machine lacks, each named with the package that installs it."""
    missing = [f"{tool} ({package})" for tool, package in (("Xvfb", "xvfb"), ("dbus-daemon", "dbus"), ("gdbus", "libglib2.0-bin"))
               if shutil.which(tool) is None]
    missing += [f"{path} (at-spi2-core)" for path in (linux().bus_launcher, linux().registry) if not os.access(path, os.X_OK)]
    if keyring and shutil.which("gnome-keyring-daemon") is None:
        missing.append("gnome-keyring-daemon (gnome-keyring)")
    if not os.access(linux().python, os.X_OK):
        missing.append(f"{linux().python} (python3)")
    elif subprocess.run([linux().python, "-I", "-c", "import gi; gi.require_version('Atspi', '2.0'); from gi.repository import Atspi"],
                        capture_output=True, check=False, timeout=60).returncode:
        missing.append("the AT-SPI binding of the system Python (python3-gi, gir1.2-atspi-2.0)")
    return missing


class Desktop(Filming, Hearing, Sizing, NodeDriver):
    """Same verbs as `Browser`, aimed at a desktop app's window. `command` is the app's argv and `env` the variables it
    adds to the session's. In both, `{home}` is a folder that is new at each `clear()`, so the app starts with no saved
    state. `keyring` starts a Secret Service in the session for an app that keeps a secret there."""

    watcher = "a desktop app"

    def __init__(self, command: tuple[str, ...], env: Mapping[str, str] | None = None, lang: str = "", keyring: bool = False,
                 timeout: float = 30.0):
        self.command = command
        self.env = dict(env or {})
        self.lang = lang
        self.keyring = keyring
        self.timeout = timeout
        self.lists = ListJudge()
        self.announcements = Announcements()
        self.recording: Recording | None = None
        self.marked = 0
        self.typed: dict[str, str] = {}
        self.root: Path | None = None
        self.home: Path | None = None
        self.session: dict[str, str] = {}
        self.daemons: list[subprocess.Popen[bytes]] = []
        self.secrets: subprocess.Popen[bytes] | None = None
        self.app: subprocess.Popen[bytes] | None = None
        self.helper: subprocess.Popen[str] | None = None

    def start(self) -> None:
        missing = missing_tools(self.keyring)
        if missing:
            raise Unhealthy("a desktop book runs the app in a session of its own, and this machine lacks " + ", ".join(missing))
        self.root = Path(tempfile.mkdtemp(prefix="ostler-desktop-"))
        try:
            self.open_session()
        except BaseException:
            self.stop()
            raise

    def open_session(self) -> None:
        assert self.root is not None
        run = self.root / "run"
        run.mkdir(mode=0o700)
        self.session = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8", "XDG_RUNTIME_DIR": str(run),
                        "HOME": str(self.root)}
        read, write = os.pipe()
        self.daemons.append(subprocess.Popen(["Xvfb", "-displayfd", str(write), "-screen", "0", SCREEN, "-nolisten", "tcp"],
                                             env=self.session, pass_fds=(write,), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                             stderr=self.log("xvfb")))
        os.close(write)
        self.session["DISPLAY"] = ":" + first_line(read, "Xvfb printed no display number")
        os.close(read)
        bus = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1"], env=self.session, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=self.log("dbus"))
        self.daemons.append(bus)
        assert bus.stdout is not None
        self.session["DBUS_SESSION_BUS_ADDRESS"] = first_line(bus.stdout.fileno(), "the private D-Bus printed no address")
        self.daemons.append(subprocess.Popen([linux().bus_launcher, "--launch-immediately"], env=self.session, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                             stderr=self.log("atspi")))
        self.until(lambda: self.owned("org.a11y.Bus"), "the accessibility bus did not start")
        self.daemons.append(subprocess.Popen([linux().registry], env=self.session, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=self.log("atspi-registry")))
        self.until(lambda: self.gdbus("--dest", "org.a11y.Bus", "--object-path", "/org/a11y/bus", "--method",
                                      "org.freedesktop.DBus.Properties.Set", "org.a11y.Status", "IsEnabled", "<true>"),
                   "the accessibility bus did not switch on")
        self.helper = subprocess.Popen([linux().python, "-I", str(HELPER)], env=self.session, stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=self.log("helper"), text=True)

    def log(self, name: str) -> IO[bytes]:
        assert self.root is not None
        return (self.root / f"{name}.log").open("ab")

    def gdbus(self, *args: str) -> bool:
        return subprocess.run(["gdbus", "call", "--session", *args], env=self.session, capture_output=True, timeout=20,
                              check=False).returncode == 0

    def owned(self, name: str) -> bool:
        done = subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path", "/org/freedesktop/DBus",
                               "--method", "org.freedesktop.DBus.NameHasOwner", name], env=self.session, capture_output=True,
                              text=True, timeout=20, check=False)
        return done.stdout.strip() == "(true,)"

    def until(self, holds: Callable[[], Got], failed: str) -> Got:
        """Reads `holds` again until it returns something true, and returns it. A session that does not come up within
        the driver's limit fails naming what it waited for, with the tail of each log the session wrote."""
        deadline = time.monotonic() + self.timeout
        while True:
            got = holds()
            if got:
                return got
            if self.app is not None and self.app.poll() is not None:
                raise BookError(f"{failed}: the app exited with {self.app.returncode}" + self.logs())
            if time.monotonic() > deadline:
                raise BookError(failed + self.logs())

    def logs(self) -> str:
        if self.root is None:
            return ""
        tails = [f"{log.name}: {log.read_text(errors='replace').strip()[-600:]}" for log in sorted(self.root.glob("*.log"))
                 if log.stat().st_size]
        return ("\n" + "\n".join(tails)) if tails else ""

    def ask(self, op: str, **fields: Any) -> dict[str, Any]:
        """Sends one request to the helper and returns its answer. A refused request is a `BookError` naming the op."""
        helper = self.helper
        if helper is None or helper.stdin is None or helper.stdout is None:
            raise BookError("the desktop session is not started")
        helper.stdin.write(json.dumps({"op": op, **fields}) + "\n")
        helper.stdin.flush()
        line = helper.stdout.readline()
        if not line:
            raise BookError("the desktop helper exited" + self.logs())
        answer = json.loads(line)
        if not answer.get("ok"):
            raise BookError(f"the desktop helper could not {op}: {answer.get('error')}")
        return answer

    def stop(self) -> None:
        self.finish()
        self.quit_app()
        self.stop_keyring()
        for process in [self.helper, *reversed(self.daemons)]:
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        self.helper = None
        self.daemons = []
        self.session = {}
        if self.root is not None:
            shutil.rmtree(self.root, ignore_errors=True)
            self.root = None
            self.home = None

    def fresh_home(self) -> Path:
        assert self.root is not None
        home = Path(tempfile.mkdtemp(prefix="home-", dir=self.root))
        for folder in ("config", "data", "cache"):
            (home / folder).mkdir()
        return home

    def start_keyring(self) -> None:
        assert self.home is not None
        env = {**self.session, "HOME": str(self.home), "XDG_DATA_HOME": str(self.home / "data")}
        self.secrets = subprocess.Popen(["gnome-keyring-daemon", "--foreground", "--unlock", "--components=secrets"], env=env,
                                        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=self.log("keyring"))
        assert self.secrets.stdin is not None
        self.secrets.stdin.write(b"ostler")
        self.secrets.stdin.close()
        self.until(lambda: self.owned("org.freedesktop.secrets"), "the session's keyring did not start")

    def stop_keyring(self) -> None:
        secrets, self.secrets = self.secrets, None
        if secrets is None:
            return
        if secrets.poll() is None:
            secrets.terminate()
            secrets.wait(timeout=10)
        if self.session:
            self.until(lambda: not self.owned("org.freedesktop.secrets"), "the session's keyring did not stop")

    def filled(self, text: str) -> str:
        assert self.home is not None
        return text.replace("{home}", str(self.home))

    def launch(self) -> None:
        """Starts the app in the session, waits until its window shows a tree, and gives the window input focus."""
        self.lists.forget_picks()
        if self.home is None:
            self.home = self.fresh_home()
        if self.keyring and self.secrets is None:
            self.start_keyring()
        argv = [self.filled(part) for part in self.command]
        if not Path(argv[0]).exists() and shutil.which(argv[0]) is None:
            raise BookError(f"the app to launch, {argv[0]}, is not built")
        env = {**self.session, "HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / "config"),
               "XDG_DATA_HOME": str(self.home / "data"), "XDG_CACHE_HOME": str(self.home / "cache"),
               **{name: self.filled(value) for name, value in self.env.items()}}
        self.app = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=self.log("app"), stderr=subprocess.STDOUT, start_new_session=True)
        self.ask("attach", pid=self.app.pid)
        self.until(lambda: self.ask("window", focus=True).get("window"), "the app opened no window")
        self.until(self.nodes, "the app's window shows no accessibility tree")
        self.listen()

    def quit_app(self) -> None:
        self.typed = {}
        self.listening = False
        self.opened_at = None
        self.viewport = None
        app, self.app = self.app, None
        if app is None or app.poll() is not None:
            return
        os.killpg(app.pid, signal.SIGTERM)
        try:
            app.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(app.pid, signal.SIGKILL)
            app.wait()

    def restart(self) -> None:
        """Quits the app and launches it again, keeping what it saved."""
        self.quit_app()
        self.launch()

    def clear(self) -> None:
        """Quits the app and forgets everything it saved: its folders and its keyring. The next `launch` starts it new."""
        self.lists.forget_picks()
        self.quit_app()
        self.stop_keyring()
        self.home = None

    def nodes(self) -> list[Node]:
        return [accessible(raw) for raw in self.ask("tree").get("nodes", [])]

    def plays(self, node: Node, component: Component) -> bool:
        kinds = KINDS.get(ROLES.get(component.kind) or "")
        return kinds is None or node.kind in kinds

    def tap(self, node: Node) -> None:
        """Runs the node's own action when it offers one, and clicks its centre when it offers none."""
        self.ask("window", focus=True)
        if isinstance(node, Accessible) and node.actions and self.ask("act", path=list(node.path), id=node.id).get("acted"):
            return
        self.ask("click", x=node.centre[0], y=node.centre[1])

    def opened(self, component: Component, node: Node) -> list[Node]:
        """The entries a list box already shows, top to bottom, or else the list a tap on a select opens."""
        return self.held(node) or super().opened(component, node)

    def held(self, node: Node) -> list[Node]:
        if not isinstance(node, Accessible) or node.role not in STANDING_LISTS:
            return []
        below = [n for n in self.nodes() if isinstance(n, Accessible) and len(n.path) > len(node.path) and n.path[:len(node.path)] == node.path
                 and n.role in KINDS["option"] and n.shown]
        return sorted(below, key=lambda n: (n.box[1], n.box[0]))

    def close(self, node: Node) -> None:
        if not self.held(node):
            self.back()

    def type_into(self, component: Component, value: str, within: Component | None = None) -> None:
        node = self.locate(component, within)
        self.ask("window", focus=True)
        if not (isinstance(node, Accessible) and self.ask("focus", path=list(node.path), id=node.id).get("focused")):
            self.ask("click", x=node.centre[0], y=node.centre[1])
        self.until(lambda: "focused" in self.states(component, within), f"{component.found_by(self.lang)} did not take the focus")
        self.ask("keys", combo="ctrl+a")
        self.ask("keys", combo="BackSpace")
        self.ask("type", text=value)
        if not self.secret(component, within):
            self.settle(component, value, within)

    def settle(self, component: Component, value: str, within: Component | None) -> None:
        """Waits until the app has taken every typed key, which shows as the field holding `value`. A field that keeps
        less, such as one with a length limit, is left for the caller to judge once the driver's limit passes."""
        deadline = time.monotonic() + self.timeout
        while self.value(component, within) != value and time.monotonic() < deadline:
            continue

    def states(self, component: Component, within: Component | None = None) -> frozenset[str]:
        found = self.find(component, within)
        return found.states if isinstance(found, Accessible) else frozenset()

    def secret(self, component: Component, within: Component | None) -> bool:
        found = self.locate(component, within)
        return isinstance(found, Accessible) and found.role in SECRET_ROLES

    def value(self, component: Component, within: Component | None = None) -> str:
        if self.secret(component, within):
            return self.typed.get(component.found_by(self.lang), "")
        return super().value(component, within)

    def fill(self, component: Component, value: str, within: Component | None = None) -> None:
        """Types `value` into a field, or picks it in a select. A secret field cannot be read back, so its value is
        the text last typed into it."""
        if component.kind != "select" and self.secret(component, within):
            self.type_into(component, value, within)
            self.typed[component.found_by(self.lang)] = value
            return
        super().fill(component, value, within)

    def back(self) -> None:
        self.ask("window", focus=True)
        self.ask("keys", combo="Escape")


def first_line(fd: int, failed: str) -> str:
    """The first line a starting daemon writes to `fd`, read as it arrives."""
    got = b""
    while not got.endswith(b"\n"):
        chunk = os.read(fd, 256)
        if not chunk:
            raise BookError(failed)
        got += chunk
    return got.decode().strip()
