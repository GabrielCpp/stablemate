"""``device add`` and ``device remove``: set up each machine of the operator, from the one they sit at."""

from __future__ import annotations

from dataclasses import replace

from saddlebag.devices import onepassword, replacing
from saddlebag.devices.fleet import Fleet, Member, say
from saddlebag.devices.link import Logins, Unreachable
from saddlebag.devices.network import Device
from saddlebag.devices.places import DeviceError


def add(where: str | None, source: str | None) -> None:
    """Set up ``where``, and with it the present machine and every device it knows.

    A present machine that is new to this learns the devices from ``where``."""
    with Logins() as logins:
        key = onepassword.read(source) if source else onepassword.private(onepassword.the_one())
        fleet = Fleet(logins)
        known = list(fleet.known.others)
        if where is not None:
            device = logins.find(where, known)
            link = logins.to(device)
            target = Member(replace(device, identity=link.identity()), link)
            if set(target.device.identity) & set(fleet.here.device.identity):
                raise DeviceError(f"{where} is this machine. Use --here")
            say(f"{target.name}: logged in with 1Password")
            fleet.members.append(target)
            fleet.install(fleet.members)
            if not fleet.known.me and not target.trouble:
                known += map(Device.of, target.link.step("read")["others"])
        else:
            fleet.install(fleet.members)
        met = [member.device for member in fleet.members]
        for device in known:
            if not any(device.is_same_machine(other) for other in met):
                met.append(device)
        first = len(fleet.members)
        fleet.reach(met[first:])
        fleet.install(fleet.members[first:])
        fleet.keep(key)
        fleet.write()
        fleet.check()
        fleet.need_all()


def remove(where: str, *, lost: bool) -> None:
    """Take ``where`` out of the devices. A lost one still holds the key, so then the key itself is replaced."""
    name = where.rpartition("@")[2]
    with Logins() as logins:
        fleet = Fleet(logins)
        if lost:
            replacing.replace_key(fleet, name)
            return
        leaving = fleet.here
        others = [device for device in fleet.known.others if device.name != name]
        if name != fleet.known.me:
            found = [device for device in fleet.known.others if device.name == name]
            if not found:
                names = ", ".join(device.name for device in fleet.known.others) or "none"
                raise DeviceError(f"{name} is not one of your devices. They are: {names}")
            try:
                leaving = Member(found[0], logins.to(found[0]))
            except Unreachable as exc:
                raise DeviceError(f"{name} is not reached, so nothing is changed: {exc}. If it is gone, add --lost") from exc
        leaving.link.step("leave")
        say(f"{name}: forgot the key, the devices and serve")
        fleet.members = [member for member in fleet.members if member is not leaving]
        fleet.reach(others)
        fleet.write()
        fleet.need_all()
