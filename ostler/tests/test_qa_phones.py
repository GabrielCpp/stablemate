"""The phone a mobile book plays on: which one is picked, how one is booted, and how the app is put on it."""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from ostler.environments import spec as spec_mod
from ostler.qa import addresses, devices, phones

PIXEL = "R5CT1234"
EMULATOR = "emulator-5554"
IPHONE = "00008110-000A1B2C3D4E5F60"
SIMULATOR = "6F2A3B4C-1111-2222-3333-444455556666"


@dataclass
class FakeMachine:
    """Answers the commands a phone is reached through, from the phones it holds, and keeps every call. `android`
    maps a serial to whether the phone is physical; `boots` maps an AVD to the serial it boots as."""

    android: dict[str, bool] = field(default_factory=dict)
    iphones: tuple[str, ...] = ()
    simulators: dict[str, str] = field(default_factory=dict)
    is_mac: bool = False
    boots: dict[str, str] = field(default_factory=dict)
    calls: list[list[str]] = field(default_factory=list)
    envs: list[dict[str, str]] = field(default_factory=list)
    spawned: list[list[str]] = field(default_factory=list)
    now: float = 0.0

    def tools(self) -> phones.Tools:
        return phones.Tools(run=self.run, spawn=self.spawn, which=lambda name: f"/usr/bin/{name}",
                            lan_address=lambda: "192.168.1.20", clock=lambda: self.now,
                            pause=self.pause, is_mac=self.is_mac)

    def pause(self, seconds: float) -> None:
        self.now += seconds

    def spawn(self, argv: list[str]) -> None:
        self.spawned.append(argv)
        avd = argv[argv.index("-avd") + 1]
        if avd in self.boots:
            self.android[self.boots[avd]] = False

    def run(self, argv: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        self.calls.append(argv)
        self.envs.append({key: value for key, value in os.environ.items() if key.startswith(("STABLEMATE_PHONE", "ANDROID_SERIAL"))})
        if argv[0] == "/bin/sh":
            return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
        return subprocess.CompletedProcess(argv, 0, self.answer(argv), "")

    def answer(self, argv: list[str]) -> str:
        if argv[:2] == ["adb", "devices"]:
            return "List of devices attached\n" + "".join(f"{serial}\tdevice\n" for serial in self.android)
        if argv[:1] == ["adb"] and argv[-2:] == ["getprop", "ro.kernel.qemu"]:
            return "\n" if self.android.get(argv[2], False) else "1\n"
        if argv[:1] == ["adb"] and argv[-1] == "sys.boot_completed":
            return "1\n"
        if argv[:3] == ["xcrun", "devicectl", "list"]:
            Path(argv[-1]).write_text(json.dumps({"result": {"devices": [
                {"hardwareProperties": {"udid": udid, "platform": "iOS", "reality": "physical"},
                 "connectionProperties": {"pairingState": "paired", "tunnelState": "connected"},
                 "deviceProperties": {"name": "Test iPhone"}} for udid in self.iphones]}}))
            return ""
        if argv[:3] == ["xcrun", "simctl", "list"]:
            state = "Booted" if "booted" in argv else None
            devices_ = [{"udid": udid, "name": name, "state": state or "Shutdown"}
                        for udid, name in self.simulators.items()]
            return json.dumps({"devices": {"com.apple.CoreSimulator.SimRuntime.iOS-18-0": devices_}})
        return ""

    def ran(self, *prefix: str) -> list[list[str]]:
        return [call for call in self.calls if call[:len(prefix)] == list(prefix)]


def spec(**platforms: phones.PlatformApp) -> phones.PhoneSpec:
    return phones.PhoneSpec(app_id="com.acme.app", ports=(19080, 19099), platforms=platforms)


ANDROID = phones.PlatformApp(app="app.apk", build="touch app.apk")
IOS = phones.PlatformApp(app="Sim.app", device_app="Device.app", build="mkdir -p Sim.app Device.app")


def test_a_physical_android_phone_is_picked_over_a_running_emulator() -> None:
    machine = FakeMachine(android={EMULATOR: False, PIXEL: True})

    picked = phones.pick(phones.attached(machine.tools()), ("android",))

    assert picked is not None
    assert (picked.id, picked.physical) == (PIXEL, True)


def test_a_physical_iphone_is_picked_over_an_android_emulator_when_the_book_builds_both() -> None:
    machine = FakeMachine(android={EMULATOR: False}, iphones=(IPHONE,), is_mac=True)

    picked = phones.pick(phones.attached(machine.tools()), ("android", "ios"))

    assert picked is not None
    assert (picked.platform, picked.id, picked.host) == ("ios", IPHONE, "192.168.1.20")


def test_a_physical_android_phone_comes_before_a_physical_iphone() -> None:
    machine = FakeMachine(android={PIXEL: True}, iphones=(IPHONE,), is_mac=True)

    picked = phones.pick(phones.attached(machine.tools()), ("android", "ios"))

    assert picked is not None and picked.id == PIXEL


def test_a_book_that_builds_for_ios_alone_never_picks_an_android_phone() -> None:
    machine = FakeMachine(android={PIXEL: True}, simulators={SIMULATOR: "iPhone 16"}, is_mac=True)

    picked = phones.pick(phones.attached(machine.tools()), ("ios",))

    assert picked is not None and picked.id == SIMULATOR


def test_with_no_phone_attached_the_named_emulator_is_booted_and_waited_for() -> None:
    machine = FakeMachine(boots={"pixel-avd": EMULATOR})

    phone = phones.boot(spec(android=phones.PlatformApp(app="a.apk", virtual="pixel-avd")), machine.tools())

    assert (phone.id, phone.physical, phone.name) == (EMULATOR, False, "pixel-avd")
    assert machine.spawned[0][1:3] == ["-avd", "pixel-avd"]


def test_an_emulator_that_never_appears_fails_the_boot_once_its_time_is_up() -> None:
    machine = FakeMachine()

    with pytest.raises(phones.PhoneError) as raised:
        phones.boot(spec(android=phones.PlatformApp(app="a.apk", virtual="pixel-avd")), machine.tools(), timeout=10)

    assert raised.value.step == "boot"
    assert "did not finish booting" in str(raised.value)


def test_with_no_phone_attached_and_none_to_boot_the_bring_up_says_so() -> None:
    with pytest.raises(phones.PhoneError) as raised:
        phones.boot(spec(android=ANDROID), FakeMachine().tools())

    assert "names no `emulator:` or `simulator:`" in str(raised.value)


def test_the_named_simulator_is_booted_when_no_phone_is_attached_on_a_mac() -> None:
    machine = FakeMachine(simulators={SIMULATOR: "iPhone 16"}, is_mac=True)

    phone = phones.boot(spec(ios=phones.PlatformApp(app="a.app", virtual="iPhone 16")), machine.tools())

    assert (phone.platform, phone.id) == ("ios", SIMULATOR)
    assert machine.ran("xcrun", "simctl", "boot", SIMULATOR)


def test_an_android_bring_up_builds_installs_opens_each_port_and_records_the_phone(tmp_path: Path) -> None:
    machine = FakeMachine(android={PIXEL: True})
    book = tmp_path / "copy" / "addresses.json"
    environ = {addresses.BOOK_ENV: str(book)}

    phone = phones.bring_up(spec(android=ANDROID), lambda where: tmp_path, tools=machine.tools(), environ=environ)

    assert phone.id == PIXEL
    built = machine.ran("/bin/sh", "-c")
    assert built and built[0][2].endswith("touch app.apk")
    assert machine.envs[machine.calls.index(built[0])]["STABLEMATE_PHONE_HOST"] == "localhost"
    assert machine.ran("adb", "-s", PIXEL, "install", "-r", "-d", str(tmp_path / "app.apk"))
    assert machine.ran("adb", "-s", PIXEL, "reverse") == [
        ["adb", "-s", PIXEL, "reverse", "tcp:19080", "tcp:19080"],
        ["adb", "-s", PIXEL, "reverse", "tcp:19099", "tcp:19099"],
    ]
    assert phones.chosen(environ) == phone
    assert phones.play_env(environ)["ANDROID_SERIAL"] == PIXEL


def test_an_iphone_gets_the_device_build_through_devicectl_and_calls_this_machines_address(tmp_path: Path) -> None:
    machine = FakeMachine(iphones=(IPHONE,), is_mac=True)

    phones.bring_up(spec(ios=IOS), lambda where: tmp_path, tools=machine.tools(), environ={})

    built = machine.ran("/bin/sh", "-c")[0]
    assert machine.envs[machine.calls.index(built)]["STABLEMATE_PHONE_HOST"] == "192.168.1.20"
    assert machine.envs[machine.calls.index(built)]["STABLEMATE_PHONE_KIND"] == "physical"
    assert machine.ran("xcrun", "devicectl", "device", "install", "app", "--device", IPHONE,
                       str(tmp_path / "Device.app"))
    assert not machine.ran("adb", "-s")


def test_a_build_that_leaves_no_app_fails_the_install(tmp_path: Path) -> None:
    machine = FakeMachine(android={PIXEL: True})

    with pytest.raises(phones.PhoneError) as raised:
        phones.bring_up(spec(android=phones.PlatformApp(app="missing.apk")), lambda where: tmp_path,
                        tools=machine.tools(), environ={})

    assert raised.value.step == "install"
    assert "missing.apk" in str(raised.value)


def test_no_phone_is_chosen_where_the_bring_up_recorded_none(tmp_path: Path) -> None:
    assert phones.chosen({addresses.BOOK_ENV: str(tmp_path / "addresses.json")}) is None
    assert phones.play_env({}) == {}


def write_stack(root: Path, body: str) -> Path:
    stack = root / "services" / "app" / "ops" / "stack.yml"
    stack.parent.mkdir(parents=True, exist_ok=True)
    stack.write_text(body, encoding="utf-8")
    return stack


PHONE_STACK = (
    "services: {}\n"
    "phone:\n"
    "  app-id: com.acme.app\n"
    "  ports: [19080]\n"
    "  android:\n"
    "    build: touch app.apk\n"
    "    app: app.apk\n"
    "    emulator: pixel-avd\n"
    "  ios:\n"
    "    app: build/Sim.app\n"
    "    device-app: build/Device.app\n"
    "    simulator: iPhone 16\n"
)


def test_a_phone_block_reads_into_the_book(tmp_path: Path) -> None:
    write_stack(tmp_path, PHONE_STACK)

    catalog = spec_mod.load(tmp_path)

    assert catalog.errors == []
    phone = catalog.books["app"].phone
    assert phone is not None
    assert (phone.app_id, phone.ports) == ("com.acme.app", (19080,))
    assert phone.platforms["android"].virtual == "pixel-avd"
    assert (phone.platforms["ios"].virtual, phone.platforms["ios"].device_app) == ("iPhone 16", "build/Device.app")


@pytest.mark.parametrize(("body", "said"), [
    ("phone:\n  android: {app: a.apk}\n", "names no `app-id`"),
    ("phone:\n  app-id: x\n", "names neither `android:` nor `ios:`"),
    ("phone:\n  app-id: x\n  android: {build: make}\n", "`android:` names no `app`"),
    ("phone:\n  app-id: x\n  android: {app: a.apk, simulator: s}\n", "`android:` `simulator` is not a key here"),
    ("phone:\n  app-id: x\n  ports: [http]\n  android: {app: a.apk}\n", "`ports` is not a list of port numbers"),
])
def test_a_phone_block_that_cannot_bring_a_phone_up_is_refused(tmp_path: Path, body: str, said: str) -> None:
    write_stack(tmp_path, "services: {}\n" + body)

    catalog = spec_mod.load(tmp_path)

    assert any(said in error for error in catalog.errors), catalog.errors
    assert catalog.books["app"].phone is None


def test_the_device_steps_run_aimed_at_the_phone_the_book_brought_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".git").mkdir()
    write_stack(tmp_path, PHONE_STACK.replace("  ios:\n    app: build/Sim.app\n    device-app: build/Device.app\n"
                                              "    simulator: iPhone 16\n", "")
                + "device:\n  - name: aim\n    run: echo \"$ANDROID_SERIAL\" > aimed.marker\n")
    machine = FakeMachine(android={PIXEL: True})
    monkeypatch.setattr(devices, "PHONE_TOOLS", machine.tools)
    (tmp_path / "app.apk").write_text("apk")

    results = devices.bring_up_book_devices(tmp_path, env={addresses.BOOK_ENV: str(tmp_path / "copy" / "addresses.json")})

    assert [(r["source"], r["ready"]) for r in results] == [("app", "yes"), ("app", "yes")]
    assert results[0]["said"] == f"physical android phone {PIXEL}"
    assert (tmp_path / "aimed.marker").read_text().strip() == PIXEL
    assert phones.chosen({addresses.BOOK_ENV: str(tmp_path / "copy" / "addresses.json")}) is not None


def test_a_phone_that_cannot_be_brought_up_stops_before_the_device_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".git").mkdir()
    write_stack(tmp_path, "services: {}\nphone:\n  app-id: x\n  android: {app: a.apk}\n"
                          "device:\n  - name: aim\n    run: touch aimed.marker\n")
    monkeypatch.setattr(devices, "PHONE_TOOLS", FakeMachine().tools)

    results = devices.bring_up_book_devices(tmp_path)

    assert [(r["ready"], r["failed_step"]) for r in results] == [("no", "phone boot")]
    assert not (tmp_path / "aimed.marker").exists()


def test_a_play_of_the_other_platform_is_refused_and_a_book_play_takes_only_an_android_serial(tmp_path: Path) -> None:
    book = tmp_path / "addresses.json"
    environ = {addresses.BOOK_ENV: str(book)}
    phones.record(phones.Phone("ios", "00008110-AB", physical=True, name="Ada's iPhone"), environ)

    with pytest.raises(phones.PhoneError, match="physical ios phone Ada's iPhone, and this play drives android"):
        phones.aimed("android", environ)

    assert phones.aimed("ios", environ) == phones.chosen(environ)
    assert phones.android_serial(environ) == ""
    phones.record(phones.Phone("android", "R5CT1234", physical=True), environ)
    assert phones.android_serial(environ) == "R5CT1234"
