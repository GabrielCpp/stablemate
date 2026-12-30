"""``saddlebag device remove --lost`` over machines that live in memory: who still gets in with which key."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from saddlebag.devices import commands, fleet, replacing
from saddlebag.devices.link import Link, Logins, Unreachable
from saddlebag.devices.network import Device
from saddlebag.devices.places import DeviceError

from device_world import Machine, MemoryLink, World, public_of


@pytest.fixture
def lost(world: World) -> World:
    commands.add("laptop")
    commands.add("desktop")
    world.machines["laptop"].on = False
    world.done.clear()
    return world


def test_a_lost_device_is_shut_out_and_the_others_change_key(lost: World, capsys: pytest.CaptureFixture[str]) -> None:
    old = lost.machines["laptop"].key
    assert old is not None

    commands.remove("laptop", lost=True)

    new = lost.machines["here"].key
    assert new is not None and new != old
    for name in ("here", "desktop"):
        assert (lost.machines[name].key, lost.machines[name].accepts) == (new, {public_of(new)})
        assert not lost.lets_in(old, name)
    assert lost.machines["desktop"].others() == ["here"]
    assert not lost.state_path().exists()
    out = capsys.readouterr().out
    assert f"public key: {public_of(new)} agents@saddlebag" in out
    assert "Update those manually" in out


def test_a_device_that_was_off_when_the_key_changed_is_finished_by_the_next_run(lost: World) -> None:
    old = lost.machines["laptop"].key
    assert old is not None
    desktop = lost.machines["desktop"]
    desktop.on = False
    with pytest.raises(DeviceError, match="not finished: desktop"):
        commands.remove("laptop", lost=True)
    new = lost.machines["here"].key
    assert new is not None and new != old
    assert desktop.accepts == {public_of(old)}
    assert lost.state_path().exists()

    desktop.on = True
    commands.remove("laptop", lost=True)

    assert (desktop.key, desktop.accepts) == (new, {public_of(new)})
    assert lost.machines["here"].key == new
    assert not lost.state_path().exists()


def test_a_device_that_does_not_let_the_new_key_in_goes_on_accepting_the_old_one(lost: World, monkeypatch: pytest.MonkeyPatch) -> None:
    old = lost.machines["laptop"].key
    assert old is not None
    desktop = lost.machines["desktop"]
    monkeypatch.setattr(replacing, "_login", lambda _, name: "refused" if name == "desktop" else None)

    with pytest.raises(DeviceError, match="not finished: desktop"):
        commands.remove("laptop", lost=True)

    assert public_of(old) in desktop.accepts


@pytest.fixture
def grown(lost: World) -> World:
    """A replacement for the lost laptop that desktop missed, and a tower that already holds the new key."""
    lost.machines["laptop"].on = True
    lost.machines["tower"] = Machine("tower", lost)
    commands.add("tower")
    lost.machines["laptop"].on = lost.machines["desktop"].on = False
    with pytest.raises(DeviceError, match="not finished: desktop"):
        commands.remove("laptop", lost=True)
    lost.machines["desktop"].on = True
    return lost


def test_a_second_lost_device_that_holds_the_new_key_is_shut_out_too(grown: World) -> None:
    laptop, tower, desktop = grown.machines["laptop"], grown.machines["tower"], grown.machines["desktop"]
    assert laptop.key is not None and tower.key is not None and laptop.key != tower.key
    tower.on = False

    commands.remove("tower", lost=True)

    newest = grown.machines["here"].key
    assert newest is not None and newest not in (laptop.key, tower.key)
    assert not grown.lets_in(laptop.key, "here") and not grown.lets_in(laptop.key, "desktop")
    assert not grown.lets_in(tower.key, "here") and not grown.lets_in(tower.key, "desktop")
    assert (desktop.key, desktop.accepts, desktop.others()) == (newest, {public_of(newest)}, ["here"])
    assert not grown.state_path().exists()


def test_a_mistyped_name_replaces_no_key_while_a_replacement_is_unfinished(grown: World) -> None:
    before_key = grown.machines["here"].key
    before_state = grown.state_path().read_text(encoding="utf-8")

    with pytest.raises(DeviceError, match="lptop is not one of your devices"):
        commands.remove("lptop", lost=True)

    assert grown.machines["here"].key == before_key
    assert grown.state_path().read_text(encoding="utf-8") == before_state


def test_a_successor_of_the_same_name_that_is_lost_too_is_shut_out(lost: World) -> None:
    laptop, desktop = lost.machines["laptop"], lost.machines["desktop"]
    first = laptop.key
    desktop.on = False
    with pytest.raises(DeviceError, match="not finished: desktop"):
        commands.remove("laptop", lost=True)
    second = lost.machines["here"].key
    laptop.on, laptop.record, laptop.accepts = True, None, set()
    commands.add("laptop")
    assert laptop.key == second
    laptop.on, desktop.on = False, True

    commands.remove("laptop", lost=True)

    third = lost.machines["here"].key
    assert third not in (first, second)
    assert not lost.lets_in(first, "desktop") and not lost.lets_in(second, "desktop")
    assert not lost.lets_in(first, "here") and not lost.lets_in(second, "here")


def test_a_found_device_brings_no_removed_one_back(lost: World) -> None:
    laptop, desktop = lost.machines["laptop"], lost.machines["desktop"]
    commands.remove("laptop", lost=True)
    commands.remove("desktop", lost=False)
    assert desktop.key is None
    laptop.on = True

    commands.add("laptop")

    assert desktop.key is None


def test_a_found_device_where_nobody_is_signed_in_brings_no_removed_one_back(lost: World, monkeypatch: pytest.MonkeyPatch) -> None:
    kept = MemoryLink._kept
    monkeypatch.setattr(MemoryLink, "_kept", lambda self: kept(self) if self.machine.signed_in else None)
    laptop, desktop = lost.machines["laptop"], lost.machines["desktop"]
    commands.remove("laptop", lost=True)
    commands.remove("desktop", lost=False)
    laptop.on, laptop.signed_in = True, False

    with pytest.raises(DeviceError, match="not finished: laptop"):
        commands.add("laptop")

    assert desktop.key is None


def test_a_lost_device_is_shut_out_from_a_machine_that_missed_the_last_key(grown: World) -> None:
    laptop, desktop, tower = (grown.machines[name] for name in ("laptop", "desktop", "tower"))
    desktop.on = False
    laptop.on = True
    commands.add("laptop")
    assert tower.key == laptop.key and desktop.key != tower.key
    tower.on, desktop.on = False, True
    grown.present = "desktop"

    commands.remove("tower", lost=True)

    for name in ("desktop", "here", "laptop"):
        assert not grown.lets_in(tower.key, name)


def test_a_lost_machine_that_accepted_no_login_is_shut_out(world: World) -> None:
    world.machines["here"].accepts_logins = False
    commands.add("laptop")
    commands.add("desktop")
    gone = world.machines["here"]
    old = gone.key
    gone.on = False
    world.present = "laptop"

    commands.remove("here", lost=True)

    assert not world.lets_in(old, "laptop")
    assert not world.lets_in(old, "desktop")
    assert world.machines["desktop"].key == world.machines["laptop"].key != old


def test_a_device_that_accepts_no_login_is_told_how_to_get_the_new_key(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    world.machines["here"].accepts_logins = False
    commands.add("laptop")
    commands.add("desktop")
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
    monkeypatch.setattr(fleet, "sys", SimpleNamespace(platform="win32"))


def test_a_present_windows_machine_whose_login_is_not_approved_is_not_finished(lost: World, monkeypatch: pytest.MonkeyPatch) -> None:
    on_windows(monkeypatch, "the SSH login gave no answer. Approve it in your SSH agent, or see that the machine is on")

    with pytest.raises(DeviceError, match="not finished: here"):
        commands.remove("laptop", lost=True)


def test_a_present_windows_machine_with_no_ssh_server_is_finished(lost: World, monkeypatch: pytest.MonkeyPatch) -> None:
    lost.machines["here"].accepts_logins = False
    on_windows(monkeypatch, "ssh: connect to host localhost port 22: Connection refused")

    commands.remove("laptop", lost=True)

    assert not lost.state_path().exists()


def test_lost_reaches_a_device_that_another_one_says_accepts_logins_now(world: World) -> None:
    here = world.machines["here"]
    tower = world.machines["tower"] = Machine("tower", world, accepts_logins=False)
    commands.add("laptop")
    commands.add("desktop")
    world.present = "tower"
    commands.add("laptop")
    here.on, tower.accepts_logins = False, True
    world.present = "laptop"
    commands.add("tower")
    here.on, world.present = True, "here"
    world.machines["desktop"].on = False

    commands.remove("desktop", lost=True)

    new = here.key
    assert new is not None
    assert tower.accepts == {public_of(new)}
