"""The phone a mobile book plays on: picked among the attached ones, booted when none is, given the app and the ports
the app calls, and recorded beside the copy's address book so every later play drives the same one.

A physical phone wins over an emulator or a simulator. Android comes before iOS when both are attached. The choice
is written as `phone.json` next to the address book, and a play reads it back through `chosen`."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from ostler.qa import addresses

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


def attached(tools: Tools) -> list[Phone]:
    """Every phone ready to take a command: adb's devices, the paired iPhones and the booted iOS simulators."""
    return [*_android_phones(tools), *_iphones(tools), *_simulators(tools)]


def _android_phones(tools: Tools) -> list[Phone]:
    if tools.which("adb") is None:
        return []
    listed = tools.run(["adb", "devices"], STEP_TIMEOUT_S)
    if listed.returncode:
        return []
    phones: list[Phone] = []
    for line in listed.stdout.splitlines()[1:]:
        serial, _tab, state = line.partition("\t")
        if state.strip() != "device":
            continue
        qemu = tools.run(["adb", "-s", serial, "shell", "getprop", "ro.kernel.qemu"], STEP_TIMEOUT_S)
        virtual = serial.startswith("emulator-") or qemu.stdout.strip() == "1"
        phones.append(Phone("android", serial, physical=not virtual))
    return phones


def _iphones(tools: Tools) -> list[Phone]:
    if not tools.is_mac or tools.which("xcrun") is None:
        return []
    with tempfile.TemporaryDirectory() as scratch:
        out = Path(scratch) / "devices.json"
        listed = tools.run(["xcrun", "devicectl", "list", "devices", "--quiet", "--json-output", str(out)], STEP_TIMEOUT_S)
        if listed.returncode or not out.is_file():
            return []
        try:
            devices = json.loads(out.read_text(encoding="utf-8")).get("result", {}).get("devices", [])
        except ValueError:
            return []
    phones: list[Phone] = []
    for device in devices:
        hardware = device.get("hardwareProperties") or {}
        connection = device.get("connectionProperties") or {}
        if hardware.get("platform") != "iOS" or hardware.get("reality") != "physical":
            continue
        if connection.get("pairingState") != "paired" or connection.get("tunnelState") == "unavailable":
            continue
        name = str((device.get("deviceProperties") or {}).get("name", ""))
        phones.append(Phone("ios", str(hardware.get("udid", "")), physical=True, name=name, host=tools.lan_address()))
    return [phone for phone in phones if phone.id]


def _simulator_list(tools: Tools, *args: str) -> list[dict[str, str]]:
    listed = tools.run(["xcrun", "simctl", "list", "devices", *args, "-j"], STEP_TIMEOUT_S)
    if listed.returncode:
        return []
    try:
        runtimes = json.loads(listed.stdout).get("devices", {})
    except ValueError:
        return []
    return [device for runtime, devices in sorted(runtimes.items()) if "iOS" in runtime for device in devices]


def _simulators(tools: Tools) -> list[Phone]:
    if not tools.is_mac or tools.which("xcrun") is None:
        return []
    return [Phone("ios", device["udid"], physical=False, name=device.get("name", ""))
            for device in _simulator_list(tools, "booted") if device.get("state") == "Booted"]


def pick(phones: list[Phone], platforms: tuple[str, ...]) -> Phone | None:
    """The phone a play drives: physical before virtual, Android before iOS, then by id."""
    usable = [phone for phone in phones if phone.platform in platforms]
    order = {platform: index for index, platform in enumerate(PLATFORMS)}
    usable.sort(key=lambda phone: (not phone.physical, order[phone.platform], phone.id))
    return usable[0] if usable else None


def boot(spec: PhoneSpec, tools: Tools, timeout: float = BOOT_TIMEOUT_S) -> Phone:
    """Boot the emulator or the simulator the book names, Android first, and wait until it takes commands."""
    android = spec.platforms.get("android")
    if android is not None and android.virtual:
        return _boot_emulator(android.virtual, tools, timeout)
    ios = spec.platforms.get("ios")
    if ios is not None and ios.virtual:
        if not tools.is_mac:
            raise PhoneError("boot", f"no phone is attached, and the iOS simulator {ios.virtual!r} boots only on macOS")
        return _boot_simulator(ios.virtual, tools, timeout)
    raise PhoneError("boot", "no phone is attached, and the book names no `emulator:` or `simulator:` to boot")


def _emulator_binary(tools: Tools) -> str:
    found = tools.which("emulator")
    if found:
        return found
    home = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or ""
    candidate = Path(home) / "emulator" / "emulator"
    if home and candidate.is_file():
        return str(candidate)
    raise PhoneError("boot", "no phone is attached, and the Android emulator is neither on PATH nor under $ANDROID_HOME")


def _boot_emulator(avd: str, tools: Tools, timeout: float) -> Phone:
    if tools.which("adb") is None:
        raise PhoneError("boot", "no phone is attached, and adb is not on PATH to boot the emulator through")
    before = {phone.id for phone in _android_phones(tools)}
    tools.spawn([_emulator_binary(tools), "-avd", avd, "-no-window", "-no-audio", "-no-snapshot-save"])
    deadline = tools.clock() + timeout
    while tools.clock() < deadline:
        for phone in _android_phones(tools):
            if phone.id in before or phone.physical:
                continue
            booted = tools.run(["adb", "-s", phone.id, "shell", "getprop", "sys.boot_completed"], STEP_TIMEOUT_S)
            if booted.stdout.strip() == "1":
                return Phone("android", phone.id, physical=False, name=avd)
        tools.pause(POLL_S)
    raise PhoneError("boot", f"the emulator {avd!r} did not finish booting within {timeout:.0f}s")


def _boot_simulator(name: str, tools: Tools, timeout: float) -> Phone:
    found = next((device for device in _simulator_list(tools, "available") if device.get("name") == name), None)
    if found is None:
        raise PhoneError("boot", f"no iOS simulator is named {name!r}; `xcrun simctl list devices available` lists them")
    udid = found["udid"]
    if found.get("state") != "Booted":
        _check(tools, ["xcrun", "simctl", "boot", udid], "boot", timeout)
    _check(tools, ["xcrun", "simctl", "bootstatus", udid], "boot", timeout)
    return Phone("ios", udid, physical=False, name=name)


def _check(tools: Tools, argv: list[str], step: str, timeout: float = STEP_TIMEOUT_S) -> str:
    try:
        done = tools.run(argv, timeout)
    except subprocess.TimeoutExpired:
        raise PhoneError(step, f"`{' '.join(argv)}` was still running after {timeout:.0f}s") from None
    except OSError as exc:
        raise PhoneError(step, f"`{argv[0]}` could not start: {exc}") from None
    if done.returncode:
        said = (done.stderr or done.stdout).strip().splitlines()
        raise PhoneError(step, f"`{' '.join(argv)}` exited {done.returncode}: {said[-1] if said else 'no output'}")
    return done.stdout


def build(app: PlatformApp, phone: Phone, where: Path, tools: Tools) -> None:
    """Run the platform's build in *where* with the phone in its environment, so the app calls the host the phone
    reaches. `{name}` in the command reads a served address."""
    if not app.build:
        return
    command = addresses.resolve_now(app.build)
    script = f"cd {_quoted(where)} && {command}"
    with addresses.leased(phone.env()):
        _check(tools, ["/bin/sh", "-c", script], "build", float(app.timeout or BUILD_TIMEOUT_S))


def _quoted(path: Path) -> str:
    return "'" + str(path).replace("'", "'\\''") + "'"


def artifact(app: PlatformApp, phone: Phone, where: Path) -> Path:
    """The file the build leaves for this phone: `device-app` on an iPhone when the book gives one, `app` otherwise."""
    named = app.device_app if phone.platform == "ios" and phone.physical and app.device_app else app.app
    path = (where / named).resolve()
    if not path.exists():
        raise PhoneError("install", f"the app {named!r} is not there after the build, under {where}")
    return path


def install(path: Path, phone: Phone, tools: Tools) -> None:
    """Install the app on the phone, replacing an older install."""
    if phone.platform == "android":
        argv = ["adb", "-s", phone.id, "install", "-r", str(path)]
    elif phone.physical:
        argv = ["xcrun", "devicectl", "device", "install", "app", "--device", phone.id, str(path)]
    else:
        argv = ["xcrun", "simctl", "install", phone.id, str(path)]
    _check(tools, argv, "install", BUILD_TIMEOUT_S)


def connect(ports: tuple[int, ...], phone: Phone, tools: Tools) -> None:
    """Make each port the app calls on its host reach the same port on this machine.

    An Android phone, physical or emulated, gets `adb reverse`, so the app calls `localhost`. A simulator shares this
    machine's network. An iPhone calls this machine's network address, which `STABLEMATE_PHONE_HOST` carries."""
    if phone.platform != "android":
        return
    for port in ports:
        _check(tools, ["adb", "-s", phone.id, "reverse", f"tcp:{port}", f"tcp:{port}"], "connect")


def record(phone: Phone, environ: Mapping[str, str]) -> Path | None:
    """Write the choice beside the copy's address book, where `chosen` reads it back."""
    book = environ.get(addresses.BOOK_ENV, "")
    if not book:
        return None
    path = Path(book).parent / PHONE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"platform": phone.platform, "id": phone.id, "physical": phone.physical,
                                "name": phone.name, "host": phone.host}, indent=2) + "\n", encoding="utf-8")
    return path


def chosen(environ: Mapping[str, str] | None = None) -> Phone | None:
    """The phone the bring-up of this run's copy chose, or None when it chose none."""
    env = os.environ if environ is None else environ
    book = env.get(addresses.BOOK_ENV, "")
    if not book:
        return None
    try:
        raw = json.loads((Path(book).parent / PHONE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    platform = raw.get("platform")
    if platform not in PLATFORMS or not raw.get("id"):
        return None
    return Phone(platform, str(raw["id"]), physical=bool(raw.get("physical")), name=str(raw.get("name", "")),
                 host=str(raw.get("host") or "localhost"))


def android_serial(environ: Mapping[str, str] | None = None) -> str:
    """The serial of the Android phone the bring-up chose, or empty when it chose none or an iPhone."""
    phone = chosen(environ)
    return phone.id if phone is not None and phone.platform == "android" else ""


def aimed(platform: str, environ: Mapping[str, str] | None = None) -> Phone | None:
    """The phone the bring-up chose, when it runs `platform`. A phone of another platform is refused, because the
    app was put on that phone and not on one this play can drive."""
    phone = chosen(environ)
    if phone is not None and phone.platform != platform:
        raise PhoneError("play", f"the stack's bring-up chose the {phone.kind} {phone.platform} phone "
                                 f"{phone.name or phone.id}, and this play drives {platform}")
    return phone


def play_env(environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """What a play aimed at the chosen phone finds in its environment, nothing when no phone was chosen."""
    phone = chosen(environ)
    return phone.env() if phone is not None else {}


def bring_up(spec: PhoneSpec, directory: Callable[[str], Path], *, tools: Tools | None = None,
             environ: Mapping[str, str] | None = None) -> Phone:
    """Pick or boot the phone, build and install the app for it, open the app's ports and record the choice.

    *directory* resolves a platform's `working-directory`. The build runs with the phone's variables in its
    environment, so a book bakes `$STABLEMATE_PHONE_HOST` into the app it builds."""
    kit = tools or Tools()
    env = os.environ if environ is None else environ
    platforms = tuple(name for name in PLATFORMS if name in spec.platforms)
    phone = pick(attached(kit), platforms) or boot(spec, kit)
    app = spec.platforms[phone.platform]
    where = directory(app.working_directory)
    build(app, phone, where, kit)
    install(artifact(app, phone, where), phone, kit)
    connect(spec.ports, phone, kit)
    record(phone, env)
    return phone


__all__ = [
    "HOST_ENV",
    "KIND_ENV",
    "PHONE_ENV",
    "PHONE_FILE",
    "PLATFORM_ENV",
    "Phone",
    "PhoneError",
    "PhoneSpec",
    "PlatformApp",
    "Tools",
    "attached",
    "boot",
    "bring_up",
    "chosen",
    "pick",
    "play_env",
    "record",
]
