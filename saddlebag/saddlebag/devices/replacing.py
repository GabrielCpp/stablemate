"""Replace the key everywhere, because a lost device still holds the old one."""

from __future__ import annotations

import json
import sys
from collections.abc import Iterable
from pathlib import Path

from saddlebag.devices.fleet import Fleet, Member, each, say
from saddlebag.devices.network import Device
from saddlebag.devices.places import SECRET, DeviceError
from saddlebag.ssh import address
from saddlebag.ssh.key import KeptKey


def _state_path() -> Path:
    return address.config().with_name("rotating.json")


def _read_state() -> tuple[str, list[str]]:
    path = _state_path()
    if not path.exists():
        return "", []
    data = json.loads(path.read_text(encoding="utf-8"))
    return str(data.get("lost", "")), [str(item) for item in data.get("old", [])]


def _write_state(lost: str, old: list[str]) -> None:
    path = _state_path()
    if sys.platform == "win32":
        path.parent.mkdir(parents=True, exist_ok=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fresh = not path.exists()
    path.write_text(json.dumps({"lost": lost, "old": old}), encoding="utf-8")
    if fresh and sys.platform != "win32":
        path.chmod(0o600)


def _clear_state() -> None:
    _state_path().unlink(missing_ok=True)


def found(names: Iterable[str]) -> None:
    """Clear a pending lost-device marker once that device joins again, so losing it again rotates anew."""
    lost, old = _read_state()
    if lost and lost in set(names):
        _write_state("", old)


def _distinct(publics: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    kept: list[str] = []
    for public in publics:
        parts = public.split()
        if len(parts) < 2 or parts[1] in seen:
            continue
        seen.add(parts[1])
        kept.append(public)
    return kept


def _member_kept(members: Iterable[Member]) -> list[str]:
    found_keys: list[str] = []
    for member in members:
        try:
            public = member.link.step("kept")
        except DeviceError:
            continue
        if public:
            found_keys.append(public)
    return found_keys


def _login(fleet: Fleet, name: str) -> str | None:
    """Why the present machine cannot log in to ``name`` with the key it keeps, or None."""
    return fleet.here.link.step("logins", names=[name])[name]


def _keys(fleet: Fleet, name: str, pending_lost: str, pending_old: list[str]) -> tuple[list[str], KeptKey]:
    """The old public keys to retire and the new private key. Resumes an unfinished run for the same lost device."""
    member_kept = _member_kept(fleet.members)
    if pending_lost == name and pending_old:
        raw = fleet.here.link.step("export_key")
        new = KeptKey.parse(raw) if raw else KeptKey.generate()
        new_body = new.public_line(f"{SECRET}@saddlebag").split()[1]
        old = _distinct([*pending_old, *(public for public in member_kept if public.split()[1] != new_body)])
        if old != pending_old:
            _write_state(name, old)
        return old, new
    old = _distinct([*pending_old, *member_kept])
    if not old:
        raise DeviceError("this machine keeps no SSH key. Run saddlebag device add --here first")
    new = KeptKey.generate()
    _write_state(name, old)
    say("generated a new SSH key to replace the old one")
    return old, new


def replace_key(fleet: Fleet, name: str) -> None:
    """Shut ``name`` out: generate a new key, install it on every surviving device, then drop the old one."""
    known = {device.name: device for device in fleet.others}
    pending_lost, pending_old = _read_state()
    if name not in known and name != pending_lost:
        raise DeviceError(f"{name} is not one of your devices. They are: {', '.join(known) or 'none'}")
    if not pending_old and not fleet.here.link.step("kept"):
        raise DeviceError("this machine keeps no SSH key. Run saddlebag device add --here first")

    fleet.take_out(known.get(name) or Device(name))
    fleet.gather(installing=False)
    old, new = _keys(fleet, name, pending_lost, pending_old)
    public, private = new.public_line(f"{SECRET}@saddlebag"), new.text()

    def take(member: Member) -> None:
        there = fleet.accepts_link(member)
        accepted = there is not None and any([there.step("accept", old=was, new=public) for was in old])
        member.link.step("start", renewed=False)
        member.link.step("keep", value=private)
        if not accepted or there is None:
            return
        if failed := member.link.step("login_to_itself") if member is fleet.here else _login(fleet, member.name):
            raise DeviceError(f"it does not accept the new key, so it still accepts the old one: {failed}")
        for was in old:
            there.step("refuse", old=was)

    fleet.here.link.step("start", renewed=False)
    fleet.here.link.step("keep", value=private)
    each(fleet.members, "keeps the new key, and accepts the old one no more", take)
    fleet.write(fleet.members)
    fleet.check()
    fleet.need_all()
    fleet.need_reached("They still hold the old key until they are")
    _clear_state()
    say(f"public key: {public}")
    say("Any external server (such as GitHub) that accepted the old key still does. Update those manually")
