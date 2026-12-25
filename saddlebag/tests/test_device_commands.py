"""``saddlebag device`` over machines that live in memory: adding one and removing one."""

from __future__ import annotations

from typing import Any

import pytest

from saddlebag import cli
from saddlebag.devices import commands, fleet
from saddlebag.devices.link import Unreachable
from saddlebag.devices.places import DeviceError

from device_world import SIGN_IN, YOURS, Machine, MemoryLink, World


def test_adding_a_device_sets_up_this_machine_too_and_each_logs_in_to_the_other(world: World) -> None:
    commands.add("laptop")

    here, laptop = world.machines["here"], world.machines["laptop"]
    assert (here.key, laptop.key) == ("private-k1", "private-k1")
    assert (here.others(), laptop.others()) == (["laptop"], ["here"])


def test_a_second_device_is_told_to_the_first(world: World) -> None:
    commands.add("laptop")
    commands.add("desktop")

    assert world.machines["laptop"].others() == ["desktop", "here"]
    assert world.machines["desktop"].others() == ["here", "laptop"]


def test_a_new_present_machine_learns_the_devices_from_the_one_it_adds(world: World) -> None:
    laptop, desktop = world.machines["laptop"], world.machines["desktop"]
    laptop.record = {"me": "laptop", "others": [desktop.device.record()]}

    commands.add("laptop")

    assert world.machines["here"].others() == ["desktop", "laptop"]
    assert desktop.key == "private-k1"


def test_a_removed_device_stays_out_when_one_that_was_off_comes_back(world: World) -> None:
    commands.add("laptop")
    commands.add("desktop")
    world.machines["laptop"].on = False
    commands.remove("desktop", lost=False)
    world.machines["laptop"].on = True

    commands.add("laptop")

    assert world.machines["desktop"].key is None
    assert world.machines["laptop"].others() == ["here"]


def test_a_device_that_is_off_is_named_and_left_as_it_is(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    commands.add("laptop")
    laptop = world.machines["laptop"]
    laptop.on = False

    commands.add("desktop")

    assert "laptop: not reached" in capsys.readouterr().out
    assert laptop.others() == ["here"]
    assert world.machines["desktop"].others() == ["here", "laptop"]


def test_a_present_machine_that_accepts_no_login_is_named_and_not_listed(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    world.machines["here"].accepts_logins = False

    commands.add("laptop")

    assert "here: accepts no SSH login" in capsys.readouterr().out
    assert world.machines["laptop"].others() == []


def test_a_device_where_nobody_is_signed_in_gets_the_rest_and_the_run_fails(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    laptop = world.machines["laptop"]
    laptop.signed_in = False

    with pytest.raises(DeviceError, match="not finished: laptop"):
        commands.add("laptop")

    assert SIGN_IN in capsys.readouterr().out
    assert (laptop.key, laptop.others()) == (None, ["here"])


def test_a_login_that_fails_fails_the_run(world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    logins = MemoryLink._logins
    monkeypatch.setattr(MemoryLink, "_logins", lambda self, names: logins(self, names) if self.machine.name == "here" else dict.fromkeys(names, "refused"))

    with pytest.raises(DeviceError, match="not finished: laptop"):
        commands.add("laptop")

    assert "no login to github.com: refused" in capsys.readouterr().out


def test_this_machine_by_another_name_is_refused(world: World) -> None:
    with pytest.raises(DeviceError, match="Use --here"):
        commands.add("here")


def test_remove_takes_the_key_off_and_the_others_forget_it(world: World) -> None:
    commands.add("laptop")
    commands.add("desktop")

    commands.remove("laptop", lost=False)

    assert world.machines["laptop"].key is None
    assert (world.machines["here"].others(), world.machines["desktop"].others()) == (["desktop"], ["here"])


def test_a_removed_device_stops_accepting_a_key_the_present_machine_missed(world: World) -> None:
    commands.add("laptop")
    commands.add("desktop")
    here, laptop, desktop = (world.machines[name] for name in ("here", "laptop", "desktop"))
    here.on = desktop.on = False
    world.present = "laptop"
    with pytest.raises(DeviceError, match="not finished: here"):
        commands.remove("desktop", lost=True)
    here.on, world.present = True, "here"

    commands.remove("laptop", lost=False)

    assert (laptop.key, laptop.accepts) == (None, {YOURS})


def test_this_machine_removes_itself(world: World) -> None:
    commands.add("laptop")

    commands.remove("here", lost=False)

    assert world.machines["here"].key is None
    assert world.machines["laptop"].others() == []


def test_removing_a_device_that_is_off_changes_nothing(world: World) -> None:
    commands.add("laptop")
    world.machines["laptop"].on = False
    world.done.clear()

    with pytest.raises(DeviceError, match="add --lost"):
        commands.remove("laptop", lost=False)

    assert world.done == []


@pytest.mark.parametrize("lost", [False, True])
def test_removing_a_name_nobody_knows_is_refused(world: World, lost: bool) -> None:
    commands.add("laptop")

    with pytest.raises(DeviceError, match="They are: laptop"):
        commands.remove("tower", lost=lost)


def test_the_present_machine_that_leaves_waits_for_one_that_is_off(world: World) -> None:
    commands.add("laptop")
    laptop = world.machines["laptop"]
    laptop.on = False
    with pytest.raises(DeviceError, match="not finished: laptop. They still list here"):
        commands.remove("here", lost=False)
    laptop.on = True

    commands.remove("here", lost=False)

    assert (laptop.others(), world.machines["here"].key) == ([], None)


def test_a_device_that_accepts_no_login_is_removed_from_itself(world: World) -> None:
    world.machines["here"].accepts_logins = False
    commands.add("laptop")
    world.present = "laptop"

    with pytest.raises(DeviceError, match="here accepts no SSH login. Run saddlebag device remove here on it"):
        commands.remove("here", lost=False)


@pytest.mark.parametrize("first", ["nobody signed in", "the present machine alone"])
def test_the_devices_a_new_one_knows_are_kept_after_a_first_run(world: World, first: str) -> None:
    laptop, desktop = world.machines["laptop"], world.machines["desktop"]
    laptop.record = {"me": "laptop", "others": [desktop.device.record()]}
    if first == "nobody signed in":
        laptop.signed_in = False
        with pytest.raises(DeviceError, match="not finished: laptop"):
            commands.add("laptop")
        laptop.signed_in = True
    else:
        commands.add(None)

    commands.add("laptop")

    assert laptop.others() == ["desktop", "here"]


def test_a_removed_device_stays_out_when_one_that_accepts_no_login_is_brought_up_to_date(world: World) -> None:
    world.machines["here"].accepts_logins = False
    commands.add("laptop")
    commands.add("desktop")
    world.present = "laptop"
    commands.remove("desktop", lost=False)
    world.present = "here"

    commands.add(None)

    assert (world.machines["here"].others(), world.machines["laptop"].others()) == (["laptop"], [])


def test_a_removed_device_that_an_old_list_still_names_is_left_out(world: World) -> None:
    laptop, desktop = world.machines["laptop"], world.machines["desktop"]
    world.machines["tower"] = Machine("tower", world)
    for name in ("laptop", "tower", "desktop"):
        commands.add(name)
    laptop.on = False
    commands.remove("desktop", lost=False)
    laptop.on = True
    world.machines["new"] = Machine("new", world)
    world.present = "laptop"

    commands.add("new")

    assert desktop.key is None
    assert all("desktop" not in machine.others() for machine in world.machines.values())


def test_the_devices_of_a_machine_that_now_accepts_logins_join(world: World) -> None:
    here, laptop = world.machines["here"], world.machines["laptop"]
    here.accepts_logins = False
    commands.add("laptop")
    laptop.on = False
    commands.add("desktop")
    laptop.on = here.accepts_logins = True
    world.present = "laptop"

    commands.add("here")

    assert (here.others(), laptop.others()) == (["desktop", "laptop"], ["desktop", "here"])


def test_a_leaving_present_machine_passes_on_a_removal(world: World) -> None:
    commands.add("laptop")
    commands.add("desktop")
    world.machines["laptop"].on = False
    commands.remove("desktop", lost=False)
    world.machines["laptop"].on = True

    commands.remove("here", lost=False)

    assert world.machines["laptop"].others() == []


def test_a_leaving_present_machine_passes_on_an_addition(world: World) -> None:
    commands.add("laptop")
    world.machines["laptop"].on = False
    commands.add("desktop")
    world.machines["laptop"].on = True

    commands.remove("here", lost=False)

    assert world.machines["laptop"].others() == ["desktop"]


def test_a_new_device_whose_list_cannot_be_read_keeps_it(world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    commands.add(None)
    laptop = world.machines["laptop"]
    laptop.record = {"me": "laptop", "others": [world.machines["desktop"].device.record()]}

    def cut(_: MemoryLink) -> dict[str, Any]:
        raise Unreachable("Connection reset")

    monkeypatch.setattr(MemoryLink, "_read", cut)
    with pytest.raises(DeviceError, match="not finished: laptop"):
        commands.add("laptop")

    assert "laptop: its list of devices is not read" in capsys.readouterr().out

    assert laptop.others() == ["desktop"]


@pytest.mark.parametrize("error", [Unreachable("Connection reset"), DeviceError(SIGN_IN)], ids=["cut", "signed_out"])
def test_a_device_that_did_not_forget_the_key_stays_listed_so_a_lost_one_is_shut_out(
    world: World, monkeypatch: pytest.MonkeyPatch, error: DeviceError
) -> None:
    commands.add("laptop")
    commands.add("desktop")

    def cut(_: MemoryLink) -> None:
        raise error

    with monkeypatch.context() as broken:
        broken.setattr(MemoryLink, "_leave", cut)
        with pytest.raises(DeviceError, match="not finished: desktop"):
            commands.remove("desktop", lost=False)

    assert world.machines["laptop"].others() == ["desktop", "here"]

    world.machines["desktop"].on = False
    world.present = "laptop"
    commands.remove("desktop", lost=True)

    assert world.github == {YOURS, "ssh-ed25519 k2"}


def test_a_removal_that_one_device_missed_is_finished_by_the_next_run(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    commands.add("laptop")
    commands.add("desktop")
    write = MemoryLink._write

    def cut(self: MemoryLink, record: dict[str, Any], github: list[str]) -> None:
        if self.machine.name == "laptop":
            raise Unreachable("Connection reset")
        write(self, record, github)

    with monkeypatch.context() as broken:
        broken.setattr(MemoryLink, "_write", cut)
        with pytest.raises(DeviceError, match="not finished: laptop"):
            commands.remove("desktop", lost=False)

    commands.remove("desktop", lost=False)

    assert (world.machines["laptop"].others(), world.machines["here"].others()) == (["here"], ["laptop"])


def test_the_present_machine_stays_until_the_others_forgot_it(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    commands.add("laptop")

    def away() -> list[str]:
        raise DeviceError("GitHub did not give the keys of its SSH server")

    with monkeypatch.context() as broken:
        broken.setattr(fleet.github, "server_keys", away)
        with pytest.raises(DeviceError, match="GitHub did not give"):
            commands.remove("here", lost=False)
    assert world.machines["here"].key == "private-k1"

    commands.remove("here", lost=False)

    assert (world.machines["laptop"].others(), world.machines["here"].key) == ([], None)


def test_an_upgrade_that_was_cut_short_starts_serve_again(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[bool] = []
    monkeypatch.setattr(MemoryLink, "_start", lambda self, renewed: started.append(renewed) if self.machine.name == "laptop" else None)

    def cut(_: MemoryLink) -> dict[str, Any]:
        raise Unreachable("Connection reset")

    with monkeypatch.context() as broken:
        broken.setattr(MemoryLink, "_about", cut)
        with pytest.raises(DeviceError):
            commands.add("laptop")

    commands.add("laptop")

    assert started == [True]


def test_the_command_prints_why_it_failed_and_exits_1(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    world.may_change_github = False

    with pytest.raises(SystemExit) as ended:
        cli.main(["device", "add", "laptop"])

    assert ended.value.code == 1
    assert "saddlebag: open https://github.com/login/device" in capsys.readouterr().err


@pytest.mark.parametrize("words", [["add"], ["add", "laptop", "--here"], ["add", "laptop", "--from", "op://v/i"], ["remove"]])
def test_the_command_takes_one_machine(words: list[str]) -> None:
    with pytest.raises(SystemExit) as ended:
        cli.main(["device", *words])

    assert ended.value.code == 2
