"""Machines that live in memory: who keeps which key, who lets whom in."""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

import pytest

from saddlebag.devices import commands, fleet
from saddlebag.devices.link import Link, Logins, Unreachable
from saddlebag.devices.network import Device, Network
from saddlebag.devices.onepassword import FOUND, LOST, REPLACED, Item
from saddlebag.devices.places import GITHUB, DeviceError
from saddlebag.devices.wheel import Wheel

SIGN_IN = "nobody is signed in"


def public_of(private: str) -> str:
    return f"ssh-ed25519 {private.removeprefix('private-')}"


@dataclass
class World:
    """Every machine, the 1Password vault and the GitHub account of one operator."""

    machines: dict[str, Machine] = field(default_factory=dict)
    items: list[Item] = field(default_factory=list)
    github: set[str] = field(default_factory=set)
    may_change_github: bool = True
    done: list[str] = field(default_factory=list)
    present: str = "here"

    @property
    def here(self) -> Machine:
        """The machine the operator sits at."""
        return self.machines[self.present]

    def lets_in(self, key: str | None, where: str) -> bool:
        if key is None:
            return False
        accepts = self.github if where == GITHUB else self.machines[where].accepts
        return public_of(key) in accepts and (where == GITHUB or self.machines[where].on)


@dataclass
class Machine:
    name: str
    world: World
    accepts: set[str]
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
        return public_of(value)

    def _kept(self) -> str | None:
        return public_of(self.machine.key) if self.machine.key else None

    def _read(self) -> dict[str, Any]:
        return self.machine.record or {"me": "", "others": []}

    def _way_back(self, identity: tuple[str, ...]) -> str:
        here = self.machine.world.here
        return here.name if here.accepts_logins and identity == here.device.identity else ""

    def _write(self, record: dict[str, Any], github: list[str]) -> None:
        self.machine.record = record

    def _logins(self, names: list[str]) -> dict[str, str | None]:
        return {name: None if self.machine.world.lets_in(self.machine.key, name) else "refused" for name in names}

    def _login_to_itself(self) -> str | None:
        return self._logins([self.machine.name])[self.machine.name]

    def _accept(self, old: str, new: str) -> bool:
        if old not in self.machine.accepts:
            return False
        self.machine.accepts.add(new)
        return True

    def _refuse(self, old: str) -> None:
        self.machine.accepts = self.machine.accepts - {old}

    def _leave(self) -> None:
        self.machine.key = self.machine.record = None


def three_machines(monkeypatch: pytest.MonkeyPatch) -> World:
    """A present machine, a laptop and a desktop that accept the one key of 1Password, in place of the real ones."""
    world = World(items=[Item("i1", "My key", "v1")], github={"ssh-ed25519 i1"})
    for name in ("here", "laptop", "desktop"):
        world.machines[name] = Machine(name, world, {"ssh-ed25519 i1"})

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

    def create_after(old: Item, lost: str) -> Item:
        made = Item(f"i{len(world.items) + 1}", old.title.removesuffix(REPLACED), old.vault, (LOST + lost,))
        world.items.append(made)
        return made

    def mark(item: Item) -> None:
        world.items[world.items.index(item)] = replace(item, title=item.title + REPLACED)

    def found(item: Item) -> None:
        world.items[world.items.index(item)] = replace(item, tags=(LOST + FOUND,))

    def finish(item: Item) -> None:
        world.items[world.items.index(item)] = replace(item, tags=())

    def archive(item: Item) -> None:
        world.items = [other for other in world.items if other.id != item.id]

    def need_permission() -> None:
        if not world.may_change_github:
            raise DeviceError("open https://github.com/login/device, type AB12-CD34")

    replaced: dict[Any, dict[str, Callable[..., Any]]] = {
        Logins: {"to": to, "find": lambda _, host, known: world.machines[host].device},
        fleet: {"LocalLink": lambda: MemoryLink(world.here)},
        fleet.install: {"put": put, "runs": runs},
        fleet.wheel: {"build": lambda: Wheel("w.whl", b"")},
        fleet.host: {"name": lambda: world.present, "account": lambda: "me", "identity": lambda: world.here.device.identity},
        fleet.network: {"read": read},
        fleet.github: {
            "server_keys": lambda: ["ssh-ed25519 github"],
            "need_permission": need_permission,
            "add": lambda public, title: world.github.add(public),
            "delete": lambda public: world.github.discard(public),
        },
        commands.onepassword: {
            "items": lambda: list(world.items),
            "private": lambda item: f"private-{item.id}",
            "public": lambda item: f"ssh-ed25519 {item.id}",
            "read": lambda reference: f"private-{reference.rpartition('/')[2]}",
            "create_after": create_after,
            "mark_replaced": mark,
            "found": found,
            "finish": finish,
            "archive": archive,
        },
    }
    for owner, names in replaced.items():
        for name, stand_in in names.items():
            monkeypatch.setattr(owner, name, stand_in)
    return world
