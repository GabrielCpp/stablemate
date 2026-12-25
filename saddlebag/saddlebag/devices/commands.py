"""``device add`` and ``device remove``: set up each machine of the operator, from the one they sit at."""

from __future__ import annotations

import argparse
from dataclasses import replace

from saddlebag.console import error
from saddlebag.devices import sharing
from saddlebag.devices.fleet import Fleet, Member, each, say
from saddlebag.devices.link import Logins, Unreachable
from saddlebag.devices.places import DeviceError


def add(where: str | None) -> None:
    """Set up ``where``, and with it the present machine and every device that one of them knows."""
    with Logins() as logins:
        fleet = Fleet(logins)
        if where is not None:
            device = logins.find(where, fleet.others)
            link = logins.to(device)
            target = Member(replace(device, identity=link.identity()), link)
            if set(target.device.identity) & set(fleet.here.device.identity):
                raise DeviceError(f"{where} is this machine. Use --here")
            say(f"{target.name}: logged in")
            fleet.reached.append(target)
            fleet.said.append(target.device)
        fleet.gather(installing=True)
        sharing.share(fleet, sharing.mine_or_nobodys(fleet))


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


def _leave(fleet: Fleet, member: Member) -> None:
    fleet.leave(member)
    say(f"{member.name}: forgot the key, the devices and serve")


def _shut_out(fleet: Fleet, name: str) -> None:
    """Make a new key for every device but ``name``. A run that goes on after one cut short keeps the key that one made."""
    listed = {device.name: device for device in fleet.others}
    if name not in listed and not any(device.name == name for device in fleet.machines if device.gone):
        raise DeviceError(f"{name} is not one of your devices. They are: {', '.join(listed) or 'none'}")
    if name in listed:
        fleet.take_out(listed[name])
    fleet.gather(installing=False)
    each(fleet.members, None, lambda member: member.link.step("start", renewed=False))
    sharing.share(fleet, None if name in listed else sharing.mine(fleet))
    fleet.need_reached("They cannot push until they are")
    say("Any other server that accepted the old key still does. saddlebag does not know those")


def remove(where: str, *, lost: bool) -> None:
    """Take ``where`` out of the devices. A lost one still holds the key, so then the key itself is replaced.

    The present machine changes last. Until then it knows every device, so the command can run again."""
    name = where.rpartition("@")[2]
    with Logins() as logins:
        fleet = Fleet(logins)
        if lost:
            _shut_out(fleet, name)
            return
        leaving = fleet.here if name == fleet.here.name else _reached(fleet, name)
        if leaving is not fleet.here:
            _leave(fleet, leaving)
        fleet.take_out(leaving.device)
        fleet.gather(installing=False)
        fleet.write([member for member in fleet.members if member is not fleet.here])
        fleet.need_all()
        if leaving is fleet.here:
            fleet.need_reached(f"They still list {name}, so it stays until they do not")
            _leave(fleet, fleet.here)
        else:
            fleet.write([fleet.here])
            fleet.need_all()


def run(args: argparse.Namespace) -> int:
    try:
        if args.device_command == "add":
            add(args.host)
        else:
            remove(args.host, lost=args.lost)
    except DeviceError as exc:
        return error(str(exc), 1)
    return 0
