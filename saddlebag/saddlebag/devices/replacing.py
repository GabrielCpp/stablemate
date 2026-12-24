"""Replace the key everywhere, because a lost device still holds the old one."""

from __future__ import annotations

import sys

from saddlebag.devices import github, onepassword
from saddlebag.devices.fleet import Fleet, Member, each, say
from saddlebag.devices.link import Link, Unreachable
from saddlebag.devices.network import Device
from saddlebag.devices.onepassword import Item
from saddlebag.devices.places import GITHUB, DeviceError


def _keys(fleet: Fleet, name: str) -> tuple[list[Item], Item]:
    """The keys to end, marked as replaced, and the new one. A run cut short left them there.

    That run goes on for the same lost device. Another one may hold its new key, which then ends too."""
    items = onepassword.items()
    ended = [item for item in items if item.replaced]
    current = [item for item in items if not item.replaced and item.lost]
    if made := [item for item in current if item.lost == name]:
        return ended, made[0]
    if not current:
        kept = fleet.here.link.step("kept")
        current = [item for item in items if not item.replaced and kept and onepassword.public(item).split()[1] == kept.split()[1]]
    if not current and not ended:
        raise DeviceError("1Password holds no key that this machine keeps. Run saddlebag device add --here first")
    for item in current:
        onepassword.mark_replaced(item)
        say(f'1Password: "{item.title}" is renamed, and a new key takes its name')
    return [*ended, *current], onepassword.create_after((current or ended)[0], name)


def _accepts(fleet: Fleet, member: Member) -> Link | None:
    """Where to change the keys ``member`` accepts. Windows closes that list to a program with no SSH login."""
    if member is not fleet.here or sys.platform != "win32":
        return member.link
    try:
        return fleet.logins.to(Device("localhost", fleet.here.device.user, "localhost"))
    except Unreachable:
        return None


def _login(fleet: Fleet, name: str) -> str | None:
    """Why the present machine cannot log in to ``name`` with the key it keeps, or None."""
    return fleet.here.link.step("logins", names=[name])[name]


def replace_key(fleet: Fleet, name: str) -> None:
    """Shut ``name`` out: GitHub first, then each device takes the new key before it drops the old one."""
    known = [device.name for device in fleet.known.others]
    if name not in known and not any(item.lost == name and not item.replaced for item in onepassword.items()):
        raise DeviceError(f"{name} is not one of your devices. They are: {', '.join(known) or 'none'}")
    github.need_permission()
    ended, new = _keys(fleet, name)
    old = [onepassword.public(item) for item in ended]
    public, private = onepassword.public(new), onepassword.private(new)

    def take(member: Member) -> None:
        there = _accepts(fleet, member)
        accepted = there is not None and any([there.step("accept", old=was, new=public) for was in old])
        member.link.step("start", renewed=False)
        member.link.step("keep", value=private)
        if not accepted or there is None:
            return
        if failed := member.link.step("login_to_itself") if member is fleet.here else _login(fleet, member.name):
            raise DeviceError(f"it does not accept the new key, so it still accepts the old one: {failed}")
        for was in old:
            there.step("refuse", old=was)

    fleet.reach(device for device in fleet.known.others if device.name != name)
    fleet.here.link.step("start", renewed=False)
    fleet.here.link.step("keep", value=private)
    github.add(public, new.title)
    if failed := _login(fleet, GITHUB):
        raise DeviceError(f"GitHub does not accept the new key, so it still accepts the old one: {failed}")
    for was in old:
        github.delete(was)
    say("GitHub: accepts the new key, and the old one no more")
    each(fleet.members, "keeps the new key, and accepts the old one no more", take)
    fleet.write(fleet.members)
    fleet.check()
    fleet.need_all()
    if fleet.away:
        names = ", ".join(device.name for device in fleet.away)
        raise DeviceError(f"not finished: {names}. They cannot push until they are. Run the command again when they answer")
    for item in ended:
        onepassword.archive(item)
    onepassword.finish(new)
    say("Any other server that accepted the old key still does. saddlebag does not know those")
