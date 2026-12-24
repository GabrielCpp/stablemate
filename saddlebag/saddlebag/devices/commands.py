"""``device add`` and ``device remove``: set up each machine of the operator, from the one they sit at."""

from __future__ import annotations

from dataclasses import replace

from saddlebag.devices import onepassword, replacing
from saddlebag.devices.fleet import Fleet, Member, say
from saddlebag.devices.link import Logins, Unreachable
from saddlebag.devices.places import DeviceError


def add(where: str | None, source: str | None) -> None:
    """Set up ``where``, and with it the present machine and every device that one of them knows.

    A key made to shut out a device shuts it out no more once that device gets it, so losing it again needs another key."""
    with Logins() as logins:
        key = onepassword.read(source) if source else onepassword.private(onepassword.the_one())
        fleet = Fleet(logins)
        if where is not None:
            device = logins.find(where, fleet.others)
            link = logins.to(device)
            target = Member(replace(device, identity=link.identity()), link)
            if set(target.device.identity) & set(fleet.here.device.identity):
                raise DeviceError(f"{where} is this machine. Use --here")
            say(f"{target.name}: logged in with 1Password")
            fleet.reached.append(target)
            fleet.said.append(target.device)
        fleet.gather(installing=True)
        for item in onepassword.items():
            if item.lost in [member.name for member in fleet.members]:
                onepassword.found(item)
        fleet.keep(key)
        fleet.write(fleet.members)
        fleet.check()
        fleet.need_all()


def _reached(fleet: Fleet, name: str) -> Member:
    found = [device for device in fleet.others if device.name == name]
    if not found:
        names = ", ".join(device.name for device in fleet.others) or "none"
        raise DeviceError(f"{name} is not one of your devices. They are: {names}")
    if not found[0].address:
        raise DeviceError(f"{name} accepts no SSH login. Run saddlebag device remove {name} on it. If it is gone, add --lost")
    try:
        return Member(found[0], fleet.logins.to(found[0]))
    except Unreachable as exc:
        raise DeviceError(f"{name} is not reached, so nothing is changed: {exc}. If it is gone, add --lost") from exc


def _leave(member: Member) -> None:
    member.link.step("leave")
    say(f"{member.name}: forgot the key, the devices and serve")


def remove(where: str, *, lost: bool) -> None:
    """Take ``where`` out of the devices. A lost one still holds the key, so then the key itself is replaced.

    The present machine changes last. Until then it knows every device, so the command can run again."""
    name = where.rpartition("@")[2]
    with Logins() as logins:
        fleet = Fleet(logins)
        if lost:
            replacing.replace_key(fleet, name)
            return
        leaving = fleet.here if name == fleet.here.name else _reached(fleet, name)
        if leaving is not fleet.here:
            _leave(leaving)
        fleet.take_out(leaving.device)
        fleet.gather(installing=False)
        fleet.write([member for member in fleet.members if member is not fleet.here])
        fleet.need_all()
        if leaving is fleet.here:
            fleet.need_reached(f"They still list {name}, so it stays until they do not")
            _leave(fleet.here)
        else:
            fleet.write([fleet.here])
            fleet.need_all()
