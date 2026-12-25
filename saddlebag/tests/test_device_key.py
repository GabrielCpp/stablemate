"""The one key of the agents: who makes it, where it is kept, who accepts it, and whose login brings it to a device."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence

import pytest

from saddlebag.catalogue import Catalogue
from saddlebag.devices import commands, fleet, link, sharing
from saddlebag.devices.link import Logins, Unreachable
from saddlebag.devices.network import Device
from saddlebag.devices.places import DeviceError
from saddlebag.keyring_store import KeyringStore
from saddlebag.models import SSH_KEY, Secret
from saddlebag.ssh.address import address
from saddlebag.ssh.key import KeptKey

from conftest import FakeBackend
from device_world import YOURS, Machine, MemoryLink, World, public_of


def test_a_key_that_github_does_not_take_fails_the_run_and_the_next_one_tells_it_again(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    with monkeypatch.context() as broken:
        broken.setattr(fleet.github, "add", lambda public, title: None)
        with pytest.raises(DeviceError, match="GitHub does not accept the key of your agents: refused"):
            commands.add("laptop")

    commands.add("laptop")

    assert world.github == {YOURS, "ssh-ed25519 k1"}


def test_the_operators_own_key_goes_on_being_accepted_everywhere_and_is_kept_nowhere(world: World) -> None:
    commands.add("laptop")
    commands.remove("laptop", lost=False)

    assert world.github == {YOURS, "ssh-ed25519 k1"}
    assert world.machines["here"].accepts == {YOURS, "ssh-ed25519 k1"}
    assert world.machines["laptop"].accepts == {YOURS}


def test_a_leaving_present_machine_accepts_the_key_of_the_agents_no_more(world: World) -> None:
    commands.add("laptop")

    commands.remove("here", lost=False)

    assert world.machines["here"].accepts == {YOURS}


def test_github_is_asked_once_for_permission(world: World) -> None:
    commands.add("laptop")
    world.may_change_github = False

    commands.add("desktop")

    assert world.machines["desktop"].key == "private-k1"


def test_nothing_keeps_a_key_before_github_permits_it(world: World) -> None:
    world.may_change_github = False

    with pytest.raises(DeviceError, match="AB12-CD34"):
        commands.add("laptop")

    assert [(machine.key, machine.accepts) for machine in world.machines.values()] == [(None, {YOURS})] * 3


@pytest.mark.parametrize("laptop_is_on", [True, False])
def test_a_present_machine_without_the_key_names_the_device_that_can_give_it(world: World, laptop_is_on: bool) -> None:
    commands.add("laptop")
    commands.add("desktop")
    world.machines["desktop"].key = None
    world.machines["laptop"].on = laptop_is_on
    world.machines["new"] = Machine("new", world)
    world.present = "new"

    with pytest.raises(DeviceError, match="new does not keep the key your agents use, and .*laptop.* may. Run saddlebag device add new there"):
        commands.add("desktop")

    assert world.made == 1
    assert world.machines["new"].key is None


def test_a_key_that_no_device_keeps_any_more_is_replaced(world: World) -> None:
    commands.add("laptop")
    world.machines["here"].key = world.machines["laptop"].key = None

    commands.add("laptop")

    assert world.github == {YOURS, "ssh-ed25519 k2"}
    for name in ("here", "laptop"):
        assert (world.machines[name].key, world.machines[name].accepts) == ("private-k2", {YOURS, "ssh-ed25519 k2"})


def test_a_first_run_cut_short_before_the_key_is_kept_is_finished_by_the_next(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    def cut(_: MemoryLink, value: str) -> str:
        raise Unreachable("Connection reset")

    with monkeypatch.context() as broken:
        broken.setattr(MemoryLink, "_keep", cut)
        with pytest.raises(DeviceError):
            commands.add("laptop")

    commands.add("laptop")

    kept = world.machines["laptop"].key
    assert kept is not None
    assert world.github == {YOURS, public_of(kept)}
    assert world.machines["laptop"].accepts == {YOURS, public_of(kept)}


def test_a_machine_that_accepted_no_login_when_the_key_changed_gets_it_once_it_does(world: World) -> None:
    here = world.machines["here"]
    here.accepts_logins = False
    commands.add("laptop")
    commands.add("desktop")
    world.machines["desktop"].on = False
    world.present = "laptop"
    commands.remove("desktop", lost=True)
    world.present = "here"
    with pytest.raises(DeviceError, match="here does not keep the key your agents use, and laptop may"):
        commands.add(None)
    here.accepts_logins, world.present = True, "laptop"

    commands.add("here")

    assert (here.key, here.accepts, here.others()) == ("private-k2", {YOURS, "ssh-ed25519 k2"}, ["laptop"])


def test_the_present_machine_reads_the_key_in_its_own_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    keyring = FakeBackend()
    monkeypatch.setattr(sharing, "open_door", lambda: keyring)
    made = KeptKey.make()
    Catalogue.default().put(Secret("agents"))
    assert sharing._held() is None

    KeyringStore(Catalogue.default(), keyring).set_value("agents", SSH_KEY, made.text())

    held = sharing._held()
    assert held is not None
    assert held.text() == made.text()


@pytest.mark.parametrize(
    ("refusal", "agents_asked"),
    [("me@laptop: Permission denied (publickey).", 2), ("ssh: connect to host laptop port 22: No route to host", 1)],
)
def test_the_operators_key_is_asked_only_where_the_key_of_the_agents_is_refused(monkeypatch: pytest.MonkeyPatch, refusal: str, agents_asked: int) -> None:
    asked: list[bool] = []

    def refuse(command: Sequence[str], **_: object) -> subprocess.CompletedProcess[bytes]:
        asked.append(f'IdentityAgent="{address()}"' in command)
        return subprocess.CompletedProcess(command, 255, b"", refusal.encode())

    with Logins() as logins:
        monkeypatch.setattr(logins, "_said", lambda _: {})
        monkeypatch.setattr(link.subprocess, "run", refuse)
        with pytest.raises(Unreachable):
            logins.to(Device("laptop", "me", "laptop"))

    assert asked == [True, False][:agents_asked]
