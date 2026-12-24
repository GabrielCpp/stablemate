"""``saddlebag device`` over machines that live in memory: who keeps which key, who lets whom in."""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

import pytest

from saddlebag import cli
from saddlebag.devices import commands, fleet, replacing
from saddlebag.devices.link import Link, Logins, Unreachable
from saddlebag.devices.network import Device, Network
from saddlebag.devices.onepassword import REPLACED, Item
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
        return sorted(device["name"] for device in self.record["others"]) if self.record else []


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
        here = self.machine.world.machines["here"]
        return "here" if here.accepts_logins and identity == here.device.identity else ""

    def _write(self, record: dict[str, Any], github: list[str]) -> None:
        self.machine.record = {**record, "others": [other for other in record["others"] if other["address"]]}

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


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> World:
    world = World(items=[Item("i1", "My key", "v1")], github={"ssh-ed25519 i1"})
    for name in ("here", "laptop", "desktop"):
        world.machines[name] = Machine(name, world, {"ssh-ed25519 i1"})
    here = world.machines["here"]

    def to(_: Logins, device: Device) -> Link:
        machine = world.machines[device.name]
        if not machine.on:
            raise Unreachable("it is off")
        return MemoryLink(machine)

    def put(link: MemoryLink, wheel: Wheel, *, command: bool) -> bool:
        fresh, link.machine.installed = not link.machine.installed, True
        return fresh

    def read() -> Network:
        record = here.record or {"me": "", "others": []}
        return Network(record["me"], tuple(map(Device.of, record["others"])))

    def create_after(old: Item) -> Item:
        made = Item(f"i{len(world.items) + 1}", old.title.removesuffix(REPLACED), old.vault)
        world.items.append(made)
        return made

    def mark(item: Item) -> None:
        world.items[world.items.index(item)] = replace(item, title=item.title + REPLACED)

    def archive(item: Item) -> None:
        world.items = [other for other in world.items if other.id != item.id]

    def need_permission() -> None:
        if not world.may_change_github:
            raise DeviceError("open https://github.com/login/device, type AB12-CD34")

    replaced: dict[Any, dict[str, Callable[..., Any]]] = {
        Logins: {"to": to, "find": lambda _, host, known: world.machines[host].device},
        fleet: {"LocalLink": lambda: MemoryLink(here)},
        fleet.install: {"put": put},
        fleet.wheel: {"build": lambda: Wheel("w.whl", b"")},
        fleet.host: {"name": lambda: "here", "account": lambda: "me", "identity": lambda: here.device.identity},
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
            "archive": archive,
        },
    }
    for owner, names in replaced.items():
        for name, stand_in in names.items():
            monkeypatch.setattr(owner, name, stand_in)
    return world


def test_adding_a_device_sets_up_this_machine_too_and_each_logs_in_to_the_other(world: World) -> None:
    commands.add("laptop", None)

    here, laptop = world.machines["here"], world.machines["laptop"]
    assert (here.key, laptop.key) == ("private-i1", "private-i1")
    assert (here.others(), laptop.others()) == (["laptop"], ["here"])


def test_a_second_device_is_told_to_the_first(world: World) -> None:
    commands.add("laptop", None)
    commands.add("desktop", None)

    assert world.machines["laptop"].others() == ["desktop", "here"]
    assert world.machines["desktop"].others() == ["here", "laptop"]


def test_a_new_present_machine_learns_the_devices_from_the_one_it_adds(world: World) -> None:
    laptop, desktop = world.machines["laptop"], world.machines["desktop"]
    laptop.record = {"me": "laptop", "others": [desktop.device.record()]}

    commands.add("laptop", None)

    assert world.machines["here"].others() == ["desktop", "laptop"]
    assert desktop.key == "private-i1"


def test_a_removed_device_stays_out_when_one_that_was_off_comes_back(world: World) -> None:
    commands.add("laptop", None)
    commands.add("desktop", None)
    world.machines["laptop"].on = False
    commands.remove("desktop", lost=False)
    world.machines["laptop"].on = True

    commands.add("laptop", None)

    assert world.machines["desktop"].key is None
    assert world.machines["laptop"].others() == ["here"]


def test_a_device_that_is_off_is_named_and_left_as_it_is(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    commands.add("laptop", None)
    laptop = world.machines["laptop"]
    laptop.on = False

    commands.add("desktop", None)

    assert "laptop: not reached" in capsys.readouterr().out
    assert laptop.others() == ["here"]
    assert world.machines["desktop"].others() == ["here", "laptop"]


def test_a_present_machine_that_accepts_no_login_is_named_and_not_listed(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    world.machines["here"].accepts_logins = False

    commands.add("laptop", None)

    assert "here: accepts no SSH login" in capsys.readouterr().out
    assert world.machines["laptop"].others() == []


def test_a_device_where_nobody_is_signed_in_gets_the_rest_and_the_run_fails(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    laptop = world.machines["laptop"]
    laptop.signed_in = False

    with pytest.raises(DeviceError, match="not finished: laptop"):
        commands.add("laptop", None)

    assert SIGN_IN in capsys.readouterr().out
    assert (laptop.key, laptop.others()) == (None, ["here"])


def test_a_login_that_fails_fails_the_run(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    world.github.clear()

    with pytest.raises(DeviceError, match="not finished: here, laptop"):
        commands.add("laptop", None)

    assert "no login to github.com: refused" in capsys.readouterr().out


def test_several_keys_in_1password_are_named_before_anything_is_done(world: World) -> None:
    world.items.append(Item("i2", "Other", "v1"))

    with pytest.raises(DeviceError, match=r'"My key" \(--from op://v1/i1\), "Other"'):
        commands.add("laptop", None)

    assert world.done == []


def test_from_chooses_the_key(world: World) -> None:
    world.items.append(Item("i2", "Other", "v1"))
    commands.add("laptop", "op://v1/i1")

    assert world.machines["laptop"].key == "private-i1"


def test_this_machine_by_another_name_is_refused(world: World) -> None:
    with pytest.raises(DeviceError, match="Use --here"):
        commands.add("here", None)


def test_remove_takes_the_key_off_and_the_others_forget_it(world: World) -> None:
    commands.add("laptop", None)
    commands.add("desktop", None)

    commands.remove("laptop", lost=False)

    assert world.machines["laptop"].key is None
    assert (world.machines["here"].others(), world.machines["desktop"].others()) == (["desktop"], ["here"])


def test_this_machine_removes_itself(world: World) -> None:
    commands.add("laptop", None)

    commands.remove("here", lost=False)

    assert world.machines["here"].key is None
    assert world.machines["laptop"].others() == []


def test_removing_a_device_that_is_off_changes_nothing(world: World) -> None:
    commands.add("laptop", None)
    world.machines["laptop"].on = False
    world.done.clear()

    with pytest.raises(DeviceError, match="add --lost"):
        commands.remove("laptop", lost=False)

    assert world.done == []


@pytest.mark.parametrize("lost", [False, True])
def test_removing_a_name_nobody_knows_is_refused(world: World, lost: bool) -> None:
    commands.add("laptop", None)

    with pytest.raises(DeviceError, match="They are: laptop"):
        commands.remove("tower", lost=lost)


@pytest.fixture
def lost(world: World) -> World:
    commands.add("laptop", None)
    commands.add("desktop", None)
    world.machines["laptop"].on = False
    world.done.clear()
    return world


def test_a_lost_device_is_shut_out_and_the_others_change_key(lost: World) -> None:
    commands.remove("laptop", lost=True)

    assert lost.github == {"ssh-ed25519 i2"}
    for name in ("here", "desktop"):
        assert (lost.machines[name].key, lost.machines[name].accepts) == ("private-i2", {"ssh-ed25519 i2"})
    assert lost.machines["desktop"].others() == ["here"]
    assert lost.items == [Item("i2", "My key", "v1")]


def test_a_lost_device_changes_nothing_before_github_permits_it(lost: World) -> None:
    lost.may_change_github = False

    with pytest.raises(DeviceError, match="AB12-CD34"):
        commands.remove("laptop", lost=True)

    assert (lost.done, lost.items) == ([], [Item("i1", "My key", "v1")])


def test_a_device_that_was_off_when_the_key_changed_is_finished_by_the_next_run(lost: World) -> None:
    desktop = lost.machines["desktop"]
    desktop.on = False
    with pytest.raises(DeviceError, match="not finished: desktop"):
        commands.remove("laptop", lost=True)
    assert (lost.github, desktop.accepts) == ({"ssh-ed25519 i2"}, {"ssh-ed25519 i1"})
    assert Item("i1", "My key" + REPLACED, "v1") in lost.items

    desktop.on = True
    commands.remove("laptop", lost=True)

    assert (desktop.key, desktop.accepts) == ("private-i2", {"ssh-ed25519 i2"})
    assert lost.items == [Item("i2", "My key", "v1")]


def test_a_device_that_does_not_let_the_new_key_in_goes_on_accepting_the_old_one(lost: World, monkeypatch: pytest.MonkeyPatch) -> None:
    desktop = lost.machines["desktop"]
    monkeypatch.setattr(replacing, "_login", lambda _, name: "refused" if name == "desktop" else None)

    with pytest.raises(DeviceError, match="not finished: desktop"):
        commands.remove("laptop", lost=True)

    assert "ssh-ed25519 i1" in desktop.accepts


def test_the_command_prints_why_it_failed_and_exits_1(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    world.items.clear()

    with pytest.raises(SystemExit) as ended:
        cli.main(["device", "add", "laptop"])

    assert ended.value.code == 1
    assert "saddlebag: 1Password holds no SSH key" in capsys.readouterr().err


@pytest.mark.parametrize("words", [["add"], ["add", "laptop", "--here"], ["remove"]])
def test_the_command_takes_one_machine(words: list[str]) -> None:
    with pytest.raises(SystemExit) as ended:
        cli.main(["device", *words])

    assert ended.value.code == 2
