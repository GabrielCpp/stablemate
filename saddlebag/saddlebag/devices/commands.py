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

    The devices that a machine new to this one knows already join the others."""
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
            if not any(target.device.is_same_machine(device) for device in known):
                known += _known_there(target)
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
        fleet.write(fleet.members)
        fleet.check()
        fleet.need_all()


def _known_there(target: Member) -> list[Device]:
    try:
        return [Device.of(record) for record in target.link.step("read")["others"]]
    except DeviceError as exc:
        raise DeviceError(f"{target.name}: its list of devices is not read, so it is left as it is: {exc}") from exc


def _reached(fleet: Fleet, name: str) -> Member:
    found = [device for device in fleet.known.others if device.name == name]
    if not found:
        names = ", ".join(device.name for device in fleet.known.others) or "none"
        raise DeviceError(f"{name} is not one of your devices. They are: {names}")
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
        others = [device for device in fleet.known.others if device.name != name]
        if name == fleet.known.me:
            fleet.members.remove(fleet.here)
        else:
            _leave(_reached(fleet, name))
        fleet.reach(others)
        fleet.write([member for member in fleet.members if member is not fleet.here])
        fleet.need_all()
        if name == fleet.known.me:
            _leave(fleet.here)
        else:
            fleet.write([fleet.here])
            fleet.need_all()
