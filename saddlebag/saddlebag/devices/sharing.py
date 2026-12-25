"""The one key the agents of every device use. saddlebag makes it, and only the devices' own stores hold it."""

from __future__ import annotations

from saddlebag.catalogue import Catalogue
from saddlebag.devices import github
from saddlebag.devices.fleet import Fleet, Member, each, say
from saddlebag.devices.places import GITHUB, SECRET, DeviceError
from saddlebag.keyring_store import KeyringStore, open_door
from saddlebag.models import SSH_KEY
from saddlebag.ssh.key import KeptKey, KeyRefused
from saddlebag.store import StoreUnavailable

TITLE = "saddlebag agents"


def _held() -> KeptKey | None:
    """The key in the keyring of the present machine, where this process may read it. No step gives it to another machine."""
    try:
        text = KeyringStore(Catalogue.default(), open_door()).value(SECRET, SSH_KEY)
        return None if text is None else KeptKey.parse(text)
    except (StoreUnavailable, KeyRefused) as exc:
        say(f"this machine: the key it keeps cannot be read, so it is not passed on: {exc}")
        return None


def _body(public: str) -> str:
    return public.split()[1]


def mine(fleet: Fleet) -> KeptKey | None:
    """The shared key, when the present machine keeps it."""
    record, held = fleet.key, _held()
    if record is None or held is None or _body(held.public_line(TITLE)) != _body(record.public):
        return None
    return held


def mine_or_nobodys(fleet: Fleet) -> KeptKey | None:
    """The shared key, or None when no device can hold one. DeviceError when another device can.

    Only a machine that keeps the key gives it to another one, and it never comes back out of a device."""
    fleet.need_here()
    key, record = mine(fleet), fleet.key
    if key is not None:
        return key

    others = [member for member in fleet.members if member is not fleet.here]
    if record is None:
        holders = [member.name for member in others if member.listed is None]
    else:
        shared, holders = _body(record.public), [device.name for device in fleet.missing]

        def look(member: Member) -> None:
            public = member.link.step("kept")
            if public is not None and _body(public) == shared:
                holders.append(member.name)

        each(others, None, look)
        holders += [member.name for member in others if member.trouble]
    if holders:
        here = fleet.here.name
        raise DeviceError(
            f"{here} does not keep the key your agents use, and {', '.join(holders)} may. Run saddlebag device add {here} there. "
            "If a device is gone, run saddlebag device remove NAME --lost here"
        )
    return None


def _login(fleet: Fleet, name: str) -> str | None:
    """Why the present machine cannot log in to ``name`` with the key it keeps, or None."""
    return fleet.here.link.step("logins", names=[name])[name]


def _tell_github(fleet: Fleet, public: str) -> None:
    github.add(public, TITLE)
    if failed := _login(fleet, GITHUB):
        raise DeviceError(f"GitHub does not accept the key of your agents: {failed}")
    for old in fleet.retired:
        github.delete(old)
    fleet.accepted_at_github()
    say("GitHub: accepts the key of your agents")


def share(fleet: Fleet, key: KeptKey | None) -> None:
    """Give every device ``key``, or a new one in place of the one they had.

    Every device accepts the key before the present machine keeps it, because that one logs in with the key it keeps.
    The present machine writes down a new key before it keeps it. A run cut short in between leaves a key nobody holds,
    and the next run makes another."""
    fleet.need_here()
    known = key is not None and fleet.key is not None and fleet.key.github and _login(fleet, GITHUB) is None
    if not known:
        github.need_permission()
    if key is None:
        key = KeptKey.make()
        fleet.renew(key.public_line(TITLE))
        fleet.write([fleet.here])
        fleet.need_here()
    public, private = key.public_line(TITLE), key.text()

    def accept(member: Member) -> None:
        if there := fleet.accepting(member):
            there.step("accept", public=public)

    def keep(member: Member) -> None:
        member.link.step("keep", value=private)

    def drop(member: Member) -> None:
        there = fleet.accepting(member)
        if there is None:
            return
        if failed := member.link.step("login_to_itself") if member is fleet.here else _login(fleet, member.name):
            raise DeviceError(f"it does not accept the new key, so it still accepts the old one: {failed}")
        there.step("refuse", publics=fleet.retired)

    each(fleet.members, "accepts the key of your agents", accept, troubled=True)
    fleet.need_here()
    keep(fleet.here)
    if not known:
        _tell_github(fleet, public)
    each(fleet.members, "keeps the key of your agents", keep)
    fleet.write(fleet.members)
    fleet.check()
    if fleet.retired:
        each(fleet.members, "accepts no older key of your agents", drop)
    fleet.need_all()
