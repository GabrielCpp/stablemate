"""Machines that live in memory: who keeps which key, who lets whom in."""

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from saddlebag.devices import commands, fleet, replacing
from saddlebag.devices.link import Link, Logins, Unreachable
from saddlebag.devices.network import Device, Network
from saddlebag.devices.places import DeviceError
from saddlebag.devices.wheel import Wheel
from saddlebag.ssh.key import KeptKey

SIGN_IN = "nobody is signed in"


def bare(public: str) -> str:
    return " ".join(public.split()[:2])


def public_of(private: str) -> str:
    return bare(KeptKey.parse(private).public_line("agents@saddlebag"))


@dataclass
class World:
    """Every machine of one operator, with its own SSH server authorized keys and keyring."""

    machines: dict[str, Machine] = field(default_factory=dict)
    done: list[str] = field(default_factory=list)
    present: str = "here"
    state_dir: Path = field(default_factory=lambda: Path(tempfile.mkdtemp()))

    @property
    def here(self) -> Machine:
        """The machine the operator sits at."""
        return self.machines[self.present]

    def state_path(self, machine: str | None = None) -> Path:
        return self.state_dir / f"{machine or self.present}.json"

    def lets_in(self, key: str | None, where: str) -> bool:
        if key is None:
            return False
        target = self.machines[where]
        return target.on and public_of(key) in {bare(item) for item in target.accepts}


@dataclass
class Machine:
    name: str
    world: World
    accepts: set[str] = field(default_factory=set)
    on: bool = True
    signed_in: bool = True
    accepts_logins: bool = True
    installed: bool = False
    key: str | None = None
    record: dict[str, Any] | None = None

    @property
    def device(self) -> Device:
        return Device(self.name, "me", self.name, identity=(f"ssh-ed25519 host-{self.name}",))

    def others(self) -> list[str]:
        return sorted(device["name"] for device in self.record["others"] if device["address"] and not device["gone"]) if self.record else []


class MemoryLink(Link):
    """The steps of a device, done on a :class:`Machine`."""

    system = "unix"

    def __init__(self, machine: Machine) -> None:
        self.machine = machine

    def run(self, command: Sequence[str], stdin: bytes, timeout: float) -> subprocess.CompletedProcess[bytes]:
        raise AssertionError(command)

    def copy(self, data: bytes, to: str) -> None:
        raise AssertionError(to)

    def identity(self) -> tuple[str, ...]:
        return self.machine.device.identity

    def step(self, step: str, **args: object) -> Any:
        self.machine.world.done.append(f"{self.machine.name} {step}")
        return getattr(self, f"_{step}")(**args)

    def _about(self) -> dict[str, Any]:
        return {"name": self.machine.name, "user": "me", "identity": list(self.machine.device.identity)}

    def _start(self, renewed: bool) -> None:
        if not self.machine.signed_in:
            raise DeviceError(SIGN_IN)

    def _keep(self, value: str) -> str:
        self.machine.key = value
        return KeptKey.parse(value).public_line("agents@keyring")

    def _kept(self) -> str | None:
        return KeptKey.parse(self.machine.key).public_line("agents@keyring") if self.machine.key else None

    def _export_key(self) -> str | None:
        return self.machine.key

    def _read(self) -> dict[str, Any]:
        return self.machine.record or {"me": "", "others": []}

    def _way_back(self, identity: tuple[str, ...]) -> str:
        here = self.machine.world.here
        return here.name if here.accepts_logins and identity == here.device.identity else ""

    def _write(self, record: dict[str, Any]) -> None:
        self.machine.record = record

    def _logins(self, names: list[str]) -> dict[str, str | None]:
        return {name: None if self.machine.world.lets_in(self.machine.key, name) else "refused" for name in names}

    def _login_to_itself(self) -> str | None:
        if not self.machine.accepts_logins:
            return None
        return self._logins([self.machine.name])[self.machine.name]

    def _authorize(self, public: str) -> None:
        self.machine.accepts.add(bare(public))

    def _accept(self, old: str, new: str) -> bool:
        if bare(old) not in {bare(item) for item in self.machine.accepts}:
            return False
        self.machine.accepts.add(bare(new))
        return True

    def _refuse(self, old: str) -> None:
        target = bare(old)
        self.machine.accepts = {item for item in self.machine.accepts if bare(item) != target}

    def _leave(self) -> None:
        self.machine.key = self.machine.record = None


def three_machines(monkeypatch: pytest.MonkeyPatch) -> World:
    """A present machine, a laptop and a desktop in memory, in place of real SSH hosts."""
    world = World()
    for name in ("here", "laptop", "desktop"):
        world.machines[name] = Machine(name, world)

    def to(_: Logins, device: Device) -> Link:
        machine = world.machines[device.name]
        if not machine.on:
            raise Unreachable("it is off")
        return MemoryLink(machine)

    def put(link: MemoryLink, wheel: Wheel, *, command: bool) -> bool:
        return not link.machine.installed

    def runs(link: MemoryLink, wheel: Wheel) -> None:
        link.machine.installed = True

    def read() -> Network:
        record = world.here.record or {"me": "", "others": []}
        return Network(record["me"], tuple(map(Device.of, record["others"])))

    replaced: dict[Any, dict[str, Callable[..., Any]]] = {
        Logins: {"to": to, "find": lambda _, host, known: world.machines[host].device},
        fleet: {"LocalLink": lambda: MemoryLink(world.here)},
        fleet.install: {"put": put, "runs": runs},
        fleet.wheel: {"build": lambda: Wheel("w.whl", b"")},
        fleet.host: {"name": lambda: world.present, "account": lambda: "me", "identity": lambda: world.here.device.identity},
        fleet.network: {"read": read},
        commands: {"_local_keyring_key": lambda: None},
        replacing: {"_state_path": lambda: world.state_path()},
    }
    for owner, names in replaced.items():
        for name, stand_in in names.items():
            monkeypatch.setattr(owner, name, stand_in)
    return world
