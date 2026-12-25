"""The operator's devices as one run sees them, and the steps it does on all of them at once."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace

from saddlebag.devices import github, host, install, network, wheel
from saddlebag.devices.link import Link, LocalLink, Logins, Unreachable
from saddlebag.devices.host import NO_SERVER
from saddlebag.devices.network import Device, SharedKey
from saddlebag.devices.places import GITHUB, DeviceError


LEFT = "was taken out, and forgot the key, the devices and serve"


def say(text: str) -> None:
    print(text, flush=True)


@dataclass
class Member:
    """A device this run can reach. ``trouble`` is why it is not finished, and ``listed`` and ``key`` what it knows, once read."""

    device: Device
    link: Link
    way_back: str = ""
    trouble: str = ""
    listed: list[Device] | None = None
    key: SharedKey | None = None

    @property
    def name(self) -> str:
        return self.device.name


def each(members: Iterable[Member], done: str | None, act: Callable[[Member], object], *, troubled: bool = False) -> None:
    """Do ``act`` on every member at once. One that fails is named, and left out of the steps after it."""

    def one(member: Member) -> None:
        try:
            act(member)
        except DeviceError as exc:
            member.trouble = member.trouble or str(exc)
            say(f"{member.name}: {exc}")
        else:
            if done:
                say(f"{member.name}: {done}")

    chosen = [member for member in members if troubled or not member.trouble]
    if chosen:
        with ThreadPoolExecutor(max_workers=len(chosen)) as pool:
            list(pool.map(one, chosen))


class Fleet:
    """The operator's devices, as the lists of every machine this run reached name them."""

    def __init__(self, logins: Logins) -> None:
        self.logins = logins
        self._wheel = wheel.build()
        here = LocalLink()
        known = network.read()
        self.here = Member(Device(known.me or host.name(), host.account(), identity=host.identity()), here, listed=list(known.others), key=known.key)
        self.said = [self.here.device]
        self.reached = [self.here]
        self._silent: list[Device] = []

    @property
    def machines(self) -> list[Device]:
        """The latest word on each machine, gone ones too. What this run adds or takes out is newer than all it read."""
        read = [device for member in self.reached for device in member.listed or []]
        now = max([time.time(), *(device.since + 1 for device in read)])
        return network.newest([*(replace(device, since=now) for device in self.said), *read])

    @property
    def others(self) -> list[Device]:
        """The devices besides the present machine."""
        return [device for device in self.machines if not device.gone and not device.is_same_machine(self.here.device)]

    @property
    def members(self) -> list[Member]:
        """The devices this run reached and that were not taken out."""
        gone = [device for device in self.machines if device.gone]
        return [member for member in self.reached if not any(member.device.is_same_machine(device) for device in gone)]

    @property
    def away(self) -> list[Device]:
        """The devices that accept a login and did not answer."""
        return [device for device in self.missing if device.address]

    @property
    def missing(self) -> list[Device]:
        """The devices this run did not reach."""
        return [device for device in self.others if not any(device.is_same_machine(member.device) for member in self.reached)]

    @property
    def key(self) -> SharedKey | None:
        """The key agents use, as the devices this run reached know it."""
        return network.newest_key(member.key for member in self.reached if member.key)

    @property
    def retired(self) -> list[str]:
        """The public lines of the keys that nothing may accept any more."""
        return list(self.key.retired) if self.key else []

    def renew(self, public: str) -> None:
        """Note a new key. The one before it is retired."""
        before = self.key
        self.here.key = SharedKey(public, max(time.time(), before.made + 1 if before else 0), (before.public, *before.retired) if before else ())

    def accepted_at_github(self) -> None:
        if key := self.key:
            self.here.key = replace(key, github=True)

    def accepting(self, member: Member) -> Link | None:
        """Where to change the keys ``member`` accepts. Windows closes that list to a program with no SSH login."""
        if member is not self.here or sys.platform != "win32":
            return member.link
        try:
            return self.logins.to(Device("localhost", self.here.device.user, "localhost"))
        except Unreachable as exc:
            if str(exc).endswith(NO_SERVER):
                return None
            raise

    def leave(self, member: Member) -> None:
        """Take saddlebag out of use on ``member``, which then accepts the agents' key no more.

        Refusing it comes last on another device, because it can end the login. The present one forgets the key last."""

        def refuse() -> None:
            if self.key and (there := self.accepting(member)):
                there.step("refuse", publics=[self.key.public, *self.key.retired])

        if member is self.here:
            refuse()
            member.link.step("leave")
        else:
            member.link.step("leave")
            refuse()

    def take_out(self, device: Device) -> None:
        self.said.insert(0, replace(device, gone=True))

    def gather(self, *, installing: bool) -> None:
        """Reach every device that the present machine lists, or that one it reached lists.

        One that was taken out since is left out, with nothing of saddlebag in use on it."""
        fresh = list(self.reached)
        while fresh:
            if installing:
                self.install(fresh)
            each([member for member in fresh if member.listed is None], None, self._read, troubled=True)
            before = len(self.reached)
            tried = {(device.name, device.address) for device in self._silent}
            self._reach([device for device in self.away if (device.name, device.address) not in tried])
            fresh = self.reached[before:]
        for device in self.missing:
            if not device.address:
                say(f"{device.name}: accepts no SSH login, so it is left as it is. To bring it up to date, let it accept your SSH login, then run saddlebag device add {device.name}")
        members = self.members
        out = [member for member in self.reached if member not in members and member is not self.here]
        each(out, LEFT, self.leave, troubled=True)

    def _read(self, member: Member) -> None:
        try:
            known = network.Network.of(member.link.step("read"))
        except DeviceError as exc:
            raise DeviceError(f"its list of devices is not read, so it is left as it is: {exc}") from exc
        member.listed, member.key = list(known.others), known.key

    def _reach(self, devices: Iterable[Device]) -> None:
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
        self.reached += [member for member in found if isinstance(member, Member)]
        self._silent += [device for device in found if isinstance(device, Device)]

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

    def write(self, members: Iterable[Member]) -> None:
        """Tell each of ``members`` of the key and of all the other machines. The present one has an address where it accepts a login.

        A member whose own list was not read keeps it."""
        keys = github.server_keys()
        here = self.here.device
        machines = self.machines

        def now(device: Device) -> Device:
            live = next((member.device for member in self.members if member.device.is_same_machine(device)), device)
            return replace(live, since=device.since, gone=device.gone)

        def one(member: Member) -> None:
            others = [now(device) for device in machines if not device.is_same_machine(member.device)]
            if member is not self.here and self.here in self.members:
                member.way_back = member.link.step("way_back", identity=here.identity)
                others = [replace(device, address=member.way_back) if device.is_same_machine(here) else device for device in others]
            member.link.step("write", record=network.Network(member.name, tuple(others), self.key).record(), github=keys)

        each([member for member in members if member.listed is not None], "knows the other devices", one, troubled=True)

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

    def need_reached(self, meanwhile: str) -> None:
        if away := self.away:
            names = ", ".join(device.name for device in away)
            raise DeviceError(f"not finished: {names}. {meanwhile}. Run the command again when they answer")

    def need_here(self) -> None:
        self._need([self.here])

    def need_all(self) -> None:
        self._need(self.reached)

    def _need(self, members: Iterable[Member]) -> None:
        unfinished = [member.name for member in members if member.trouble]
        if unfinished:
            raise DeviceError(f"not finished: {', '.join(unfinished)}. Run the command again once that is repaired")
