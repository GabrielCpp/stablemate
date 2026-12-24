"""``saddlebag device remove --lost`` over machines that live in memory: who still gets in with which key."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from saddlebag.devices import commands, replacing
from saddlebag.devices.link import Link, Logins, Unreachable
from saddlebag.devices.network import Device
from saddlebag.devices.onepassword import REPLACED, Item
from saddlebag.devices.places import GITHUB, DeviceError

from device_world import Machine, MemoryLink, World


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


@pytest.fixture
def grown(lost: World) -> World:
    """A replacement for the lost laptop that desktop missed, and a tower that already holds the new key."""
    lost.machines["laptop"].on = True
    lost.machines["tower"] = Machine("tower", lost, {"ssh-ed25519 i1"})
    commands.add("tower", None)
    lost.machines["laptop"].on = lost.machines["desktop"].on = False
    with pytest.raises(DeviceError, match="not finished: desktop"):
        commands.remove("laptop", lost=True)
    lost.machines["desktop"].on = True
    return lost


def test_a_second_lost_device_that_holds_the_new_key_is_shut_out_too(grown: World) -> None:
    tower, desktop = grown.machines["tower"], grown.machines["desktop"]
    tower.on = False

    commands.remove("tower", lost=True)

    assert not grown.lets_in(tower.key, GITHUB)
    assert (desktop.key, desktop.accepts, desktop.others()) == ("private-i3", {"ssh-ed25519 i3"}, ["here"])
    assert grown.items == [Item("i3", "My key", "v1")]


def test_a_mistyped_name_replaces_no_key_while_a_replacement_is_unfinished(grown: World) -> None:
    before = list(grown.items)

    with pytest.raises(DeviceError, match="lptop is not one of your devices"):
        commands.remove("lptop", lost=True)

    assert grown.items == before


def test_the_next_run_goes_on_with_the_key_it_made_and_not_with_a_namesake(lost: World) -> None:
    lost.items.insert(0, Item("other", "My key", "v1"))
    lost.machines["desktop"].on = False
    with pytest.raises(DeviceError, match="not finished: desktop"):
        commands.remove("laptop", lost=True)
    made = lost.machines["here"].key
    lost.machines["desktop"].on = True

    commands.remove("laptop", lost=True)

    assert (lost.machines["here"].key, lost.machines["desktop"].key) == (made, made)


def test_a_successor_of_the_same_name_that_is_lost_too_is_shut_out(lost: World) -> None:
    laptop, desktop = lost.machines["laptop"], lost.machines["desktop"]
    desktop.on = False
    with pytest.raises(DeviceError, match="not finished: desktop"):
        commands.remove("laptop", lost=True)
    laptop.on, laptop.record, laptop.accepts = True, None, {"ssh-ed25519 i2"}
    commands.add("laptop", None)
    assert laptop.key == "private-i2"
    laptop.on, desktop.on = False, True

    commands.remove("laptop", lost=True)

    assert not lost.lets_in(laptop.key, GITHUB)


def test_a_found_device_brings_no_removed_one_back(lost: World) -> None:
    laptop, desktop = lost.machines["laptop"], lost.machines["desktop"]
    commands.remove("laptop", lost=True)
    commands.remove("desktop", lost=False)
    assert desktop.key is None
    laptop.on, laptop.accepts = True, {"ssh-ed25519 i2"}

    commands.add("laptop", None)

    assert desktop.key is None


def test_a_found_device_where_nobody_is_signed_in_brings_no_removed_one_back(lost: World, monkeypatch: pytest.MonkeyPatch) -> None:
    kept = MemoryLink._kept
    monkeypatch.setattr(MemoryLink, "_kept", lambda self: kept(self) if self.machine.signed_in else None)
    laptop, desktop = lost.machines["laptop"], lost.machines["desktop"]
    commands.remove("laptop", lost=True)
    commands.remove("desktop", lost=False)
    laptop.on, laptop.signed_in, laptop.accepts = True, False, {"ssh-ed25519 i2"}

    with pytest.raises(DeviceError, match="not finished: laptop"):
        commands.add("laptop", None)

    assert desktop.key is None


def test_a_lost_device_is_shut_out_from_a_machine_that_missed_the_last_key(grown: World) -> None:
    laptop, desktop, tower = (grown.machines[name] for name in ("laptop", "desktop", "tower"))
    desktop.on = False
    laptop.on, laptop.accepts = True, {"ssh-ed25519 i2"}
    commands.add("laptop", None)
    assert (tower.key, laptop.key, desktop.key) == ("private-i2", "private-i2", "private-i1")
    tower.on, desktop.on = False, True
    grown.present = "desktop"

    commands.remove("tower", lost=True)

    assert not grown.lets_in(tower.key, GITHUB)


def test_a_lost_machine_that_accepted_no_login_is_shut_out(world: World) -> None:
    world.machines["here"].accepts_logins = False
    commands.add("laptop", None)
    commands.add("desktop", None)
    gone = world.machines["here"]
    gone.on = False
    world.present = "laptop"

    commands.remove("here", lost=True)

    assert not world.lets_in(gone.key, GITHUB)
    assert world.machines["desktop"].key == "private-i2"


def test_a_device_that_accepts_no_login_is_told_how_to_get_the_new_key(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    world.machines["here"].accepts_logins = False
    commands.add("laptop", None)
    commands.add("desktop", None)
    world.machines["desktop"].on = False
    world.present = "laptop"

    commands.remove("desktop", lost=True)

    assert "here: accepts no SSH login, so it is left as it is. To bring it up to date, run saddlebag device add --here on it" in capsys.readouterr().out


def on_windows(monkeypatch: pytest.MonkeyPatch, why: str) -> None:
    """Make the present machine a Windows one whose own SSH login fails for ``why``."""
    to = Logins.to

    def refused(self: Logins, device: Device) -> Link:
        if device.name == "localhost":
            raise Unreachable(why)
        return to(self, device)

    monkeypatch.setattr(Logins, "to", refused)
    monkeypatch.setattr(replacing, "sys", SimpleNamespace(platform="win32"))


def test_a_present_windows_machine_whose_login_is_not_approved_is_not_finished(lost: World, monkeypatch: pytest.MonkeyPatch) -> None:
    on_windows(monkeypatch, "the SSH login gave no answer. Approve it in 1Password, or see that the machine is on")

    with pytest.raises(DeviceError, match="not finished: here"):
        commands.remove("laptop", lost=True)


def test_a_present_windows_machine_with_no_ssh_server_is_finished(lost: World, monkeypatch: pytest.MonkeyPatch) -> None:
    lost.machines["here"].accepts_logins = False
    on_windows(monkeypatch, "ssh: connect to host localhost port 22: Connection refused")

    commands.remove("laptop", lost=True)

    assert lost.items == [Item("i2", "My key", "v1")]


def test_lost_reaches_a_device_that_another_one_says_accepts_logins_now(world: World) -> None:
    here = world.machines["here"]
    tower = world.machines["tower"] = Machine("tower", world, {"ssh-ed25519 i1"}, accepts_logins=False)
    commands.add("laptop", None)
    commands.add("desktop", None)
    world.present = "tower"
    commands.add("laptop", None)
    here.on, tower.accepts_logins = False, True
    world.present = "laptop"
    commands.add("tower", None)
    here.on, world.present = True, "here"
    world.machines["desktop"].on = False

    commands.remove("desktop", lost=True)

    assert tower.accepts == {"ssh-ed25519 i2"}
