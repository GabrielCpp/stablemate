"""The operator's devices as one run sees them, and the steps it does on all of them at once."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace

from saddlebag.devices import github, host, install, network, wheel
from saddlebag.devices.link import Link, LocalLink, Logins, Unreachable
from saddlebag.devices.network import Device
from saddlebag.devices.places import GITHUB, DeviceError


def say(text: str) -> None:
    print(text, flush=True)


@dataclass
class Member:
    """A device this run can reach. ``trouble`` is why it is not finished."""

    device: Device
    link: Link
    way_back: str = ""
    trouble: str = ""

    @property
    def name(self) -> str:
        return self.device.name


def each(members: Iterable[Member], done: str, act: Callable[[Member], object], *, troubled: bool = False) -> None:
    """Do ``act`` on every member at once. One that fails is named, and left out of the steps after it."""

    def one(member: Member) -> None:
        try:
            act(member)
        except DeviceError as exc:
            member.trouble = member.trouble or str(exc)
            say(f"{member.name}: {exc}")
        else:
            say(f"{member.name}: {done}")

    chosen = [member for member in members if troubled or not member.trouble]
    if chosen:
        with ThreadPoolExecutor(max_workers=len(chosen)) as pool:
            list(pool.map(one, chosen))


class Fleet:
    """The operator's devices: the present machine, the ones it reached, and the ones it did not."""

    def __init__(self, logins: Logins) -> None:
        self.logins = logins
        self._wheel = wheel.build()
        here = LocalLink()
        self.known = network.read()
        self.here = Member(Device(self.known.me or host.name(), host.account(), identity=host.identity()), here)
        self.members = [self.here]
        self.away: list[Device] = []

    def reach(self, devices: Iterable[Device]) -> None:
        """Log in to each device. One that does not answer is named and left as it is."""

        def one(device: Device) -> Member | Device:
            try:
                return Member(device, self.logins.to(device))
            except Unreachable as exc:
                say(f"{device.name}: not reached, so it is left as it is: {exc}")
                return device

        wanted = list(devices)
        if not wanted:
            return
        with ThreadPoolExecutor(max_workers=len(wanted)) as pool:
            found = list(pool.map(one, wanted))
        self.members += [member for member in found if isinstance(member, Member)]
        self.away += [device for device in found if isinstance(device, Device)]

    def _put(self, member: Member) -> None:
        renewed = install.put(member.link, self._wheel, command=member is not self.here)
        about = member.link.step("about")
        member.device = replace(member.device, user=about["user"], identity=tuple(about["identity"]))
        if trouble := member.link.step("start", renewed=renewed):
            raise DeviceError(trouble)
        if renewed:
            install.runs(member.link, self._wheel)

    def install(self, members: Iterable[Member]) -> None:
        """Put this saddlebag on each member and start its ``serve``."""
        each(members, "saddlebag is installed, and serve runs now and at each sign-in", self._put)

    def keep(self, key: str) -> None:
        each(self.members, "keeps the key", lambda member: member.link.step("keep", value=key))

    def write(self, members: Iterable[Member]) -> None:
        """Tell each of ``members`` of all the other devices. The present machine is listed where it accepts a login."""
        keys = github.server_keys()
        here = self.here.device

        def one(member: Member) -> None:
            others = [other.device for other in self.members if other is not member and other is not self.here] + self.away
            if member is not self.here and self.here in self.members:
                member.way_back = member.link.step("way_back", identity=here.identity)
                others.append(replace(here, address=member.way_back))
            member.link.step("write", record={"me": member.name, "others": [device.record() for device in others]}, github=keys)

        each(members, "knows the other devices", one, troubled=True)

    def check(self) -> None:
        """Log in from each member to GitHub and to every other member, with the kept key."""
        others = [member for member in self.members if member is not self.here]
        if others and not any(member.way_back for member in others):
            say(f"{self.here.name}: accepts no SSH login, so it can only log in to the others")

        def one(member: Member) -> None:
            names = [other.name for other in others if other is not member]
            if member.way_back:
                names.append(self.here.name)
            failed = {name: why for name, why in member.link.step("logins", names=[GITHUB, *names]).items() if why}
            if failed:
                raise DeviceError("; ".join(f"no login to {name}: {why}" for name, why in failed.items()))

        each(self.members, "logs in to GitHub and to the other devices", one)

    def need_all(self) -> None:
        unfinished = [member.name for member in self.members if member.trouble]
        if unfinished:
            raise DeviceError(f"not finished: {', '.join(unfinished)}. Run the command again once that is repaired")
