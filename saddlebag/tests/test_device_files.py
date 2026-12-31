"""What ``saddlebag device`` writes on one machine, and what it asks of ssh and serve there."""

from __future__ import annotations

import io
import json
import stat
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from saddlebag.catalogue import Catalogue
from saddlebag.devices import autostart, host, network, steps
from saddlebag.devices.link import LocalLink, Logins
from saddlebag.devices.network import Device, Network
from saddlebag.devices.places import DeviceError
from saddlebag.keyring_store import KeyringStore
from saddlebag.protocol import Reply, Request
from saddlebag.ssh.address import address, config
from saddlebag.ssh.agent import Agent
from saddlebag.ssh.key import KeptKey
from saddlebag.ssh.listener import listening

from conftest import FakeBackend
from ssh_keys import an_ed25519

OLD = "ssh-ed25519 AAAAold"
NEW = "ssh-ed25519 AAAAnew"
LAPTOP = Device("laptop", "me", "192.0.2.10", 2222, "me@203.0.113.5:22", ("ssh-ed25519 AAAAhost",))
MINE = "Host work\n  IdentityAgent ~/.ssh/master-agent.sock\n"

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the stand-ins are shell programs")


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("STABLEMATE_HOME", str(tmp_path / "state"))
    return tmp_path


@pytest.fixture
def operators(home: Path) -> Path:
    path = home / ".ssh" / "config"
    path.parent.mkdir(mode=0o700)
    path.write_text(MINE, encoding="utf-8")
    return path


def test_the_devices_read_back_as_they_were_written(operators: Path) -> None:
    known = Network("here", (Device("desktop", "me", "192.0.2.11", identity=("ssh-ed25519 AAAAdesk",)), LAPTOP))
    network.write(known)

    assert network.read() == known
    assert "github.com" not in config().read_text(encoding="utf-8")


def test_a_device_that_accepts_no_login_is_known_and_has_no_block(operators: Path) -> None:
    tablet = Device("tablet", identity=("ssh-ed25519 AAAAtablet",), since=5)
    network.write(Network("here", (tablet, LAPTOP)))

    assert network.read().others == (tablet, LAPTOP)
    assert "Host tablet" not in config().read_text(encoding="utf-8")


def test_a_removed_device_is_remembered_and_has_no_block(operators: Path) -> None:
    gone = replace(LAPTOP, since=7, gone=True)

    network.write(Network("here", (gone,)))

    assert network.read().others == (gone,)
    assert "Host laptop" not in config().read_text(encoding="utf-8")


def test_a_config_file_that_was_cut_short_reads_as_no_network(home: Path) -> None:
    network.write(Network("here", (LAPTOP,)))
    config().write_bytes(b"")

    assert network.read() == Network()


def test_ssh_reads_an_address_that_names_its_interface(home: Path) -> None:
    here = Device("here", "me", "fe80::1%eth0")
    network.write(Network("laptop", (here,)))

    done = subprocess.run(
        ["ssh", "-F", str(home / ".saddlebag" / "ssh" / "config"), "-G", "here"],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False,
    )

    assert "hostname fe80::1%eth0" in done.stdout.splitlines(), done.stderr
    assert network.read().others == (here,)


def test_the_operators_config_reads_saddlebags_part_first_and_once(operators: Path) -> None:
    network.write(Network("here", (LAPTOP,)))
    network.write(Network("here", (LAPTOP,)))

    assert operators.read_text(encoding="utf-8") == "Include ~/.saddlebag/ssh/config\n" + MINE
    assert network.operators_config() == MINE.encode()


def test_saddlebags_part_leaves_the_other_keys_of_the_agent_in_use(home: Path) -> None:
    network.write(Network("here", (LAPTOP,)))

    assert "IdentitiesOnly" not in (home / ".saddlebag" / "ssh" / "config").read_text(encoding="utf-8")


def test_forgetting_leaves_the_operators_config_as_it_was(operators: Path) -> None:
    network.write(Network("here", (LAPTOP,)))
    network.forget()

    assert operators.read_text(encoding="utf-8") == MINE
    assert network.read() == Network()


def test_authorize_installs_the_public_key_with_owner_permissions_and_is_idempotent(home: Path) -> None:
    host.authorize(f"{NEW} agents@saddlebag")
    host.authorize(f"{NEW} agents@saddlebag")

    path = home / ".ssh" / "authorized_keys"
    assert path.read_text(encoding="utf-8").splitlines() == [f"{NEW} agents@saddlebag"]
    assert path.parent.stat().st_mode & 0o777 == 0o700
    assert path.stat().st_mode & 0o777 == 0o600


@pytest.fixture
def accepted(home: Path) -> Path:
    path = home / ".ssh" / "authorized_keys"
    path.parent.mkdir(mode=0o700)
    path.write_text(f'from="192.0.2.0/24" {OLD} me\n{NEW}er other\n', encoding="utf-8")
    return path


def test_authorize_preserves_existing_keys(accepted: Path) -> None:
    host.authorize(f"{NEW} agents@saddlebag")
    host.authorize(f"{OLD} agents@saddlebag")

    lines = accepted.read_text(encoding="utf-8").splitlines()
    assert lines == [f'from="192.0.2.0/24" {OLD} me', f"{NEW}er other", f"{NEW} agents@saddlebag"]


def test_the_new_key_gets_the_limits_of_the_old_one(accepted: Path) -> None:
    assert host.accept(OLD, NEW)
    assert host.accept(OLD, NEW)

    lines = accepted.read_text(encoding="utf-8").splitlines()
    assert lines == [f'from="192.0.2.0/24" {OLD} me', f'from="192.0.2.0/24" {NEW} me', f"{NEW}er other"]


def test_refusing_the_old_key_leaves_every_other_key(accepted: Path) -> None:
    host.accept(OLD, NEW)
    host.refuse(OLD)

    assert accepted.read_text(encoding="utf-8").splitlines() == [f'from="192.0.2.0/24" {NEW} me', f"{NEW}er other"]


def test_a_machine_that_accepts_no_key_is_left_alone(home: Path) -> None:
    assert not host.accept(OLD, NEW)
    host.refuse(OLD)

    assert not (home / ".ssh").exists()


def ask(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], step: str, **args: object) -> dict[str, Any]:
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"step": step, "args": args})))
    assert steps.main() == 0
    return json.loads(capsys.readouterr().out)


def test_a_device_keeps_the_key_through_its_serve(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    asked: list[Request] = []

    def serve(request: Request) -> Reply:
        asked.append(request)
        return Reply(True, {"public": NEW})

    monkeypatch.setattr(steps.client, "ask", serve)

    assert ask(monkeypatch, capsys, "keep", value="private") == {"result": NEW}
    assert asked == [Request("set", {"name": "agents", "field": "ssh-key", "value": "private", "replace": True})]
    assert Catalogue.default().get("agents") is not None


def test_a_device_exports_the_key_it_keeps(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    keyring = FakeBackend()
    monkeypatch.setattr(steps, "open_door", lambda: keyring)
    key = KeptKey.generate()
    with listening(Agent(KeyringStore(Catalogue.default(), keyring), trouble=lambda: None, changes=True), address()):
        ask(monkeypatch, capsys, "keep", value=key.text())

    assert ask(monkeypatch, capsys, "export_key") == {"result": key.text()}


def test_a_device_with_no_serve_says_that_somebody_must_sign_in(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(steps.client, "ask", lambda _: None)

    assert "Somebody must sign in" in ask(monkeypatch, capsys, "keep", value="private")["error"]


def test_a_device_that_leaves_keeps_no_key_in_its_keyring(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(autostart, "start", lambda renewed: None)
    monkeypatch.setattr(autostart, "stop", lambda: None)
    keyring = FakeBackend()
    with listening(Agent(KeyringStore(Catalogue.default(), keyring), trouble=lambda: None, changes=True), address()):
        ask(monkeypatch, capsys, "keep", value=an_ed25519())
        assert len(keyring.items) == 1

        assert ask(monkeypatch, capsys, "leave") == {"result": None}

    assert (keyring.items, Catalogue.default().names()) == ({}, [])


def test_a_present_machine_with_no_saddlebag_of_its_own_is_told(home: Path) -> None:
    with pytest.raises(DeviceError, match="saddlebag device add --here"):
        LocalLink().step("kept")


JUMP = """for last; do :; done
case "$last" in
  ssh://gate) printf 'hostname 203.0.113.5\\nuser me\\nport 22\\n' ;;
  ssh://bob@far:9) printf 'hostname 2001:db8::5\\nuser bob\\nport 9\\n' ;;
  *) printf 'hostname 192.0.2.10\\nuser me\\nport 22\\nproxyjump gate,bob@far:9\\n' ;;
esac"""


def test_a_jump_host_is_given_by_its_address_so_that_every_device_reaches_it(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program(home, monkeypatch, "ssh", JUMP)

    with Logins() as logins:
        found = logins.find("laptop", [])

    assert found.jump == "me@203.0.113.5:22,bob@[2001:db8::5]:9"
    network.write(Network("here", (found,)))
    rendered = (home / ".saddlebag" / "ssh" / "config").read_text(encoding="utf-8")
    for host_name in ("203.0.113.5", "2001:db8::5"):
        assert f"Host {host_name}\n  StrictHostKeyChecking accept-new\n  IdentityAgent ~/.saddlebag/ssh/agent.sock\n" in rendered
    assert network.read().others == (found,)


NESTED = """Host laptop
  HostName 192.0.2.10
  ProxyJump gate
Host gate
  HostName 203.0.113.5
  ProxyJump outer
Host outer
  HostName 198.51.100.7
Host *
  User me
"""


def test_a_jump_host_behind_another_one_keeps_it(operators: Path) -> None:
    operators.write_text(NESTED, encoding="utf-8")

    with Logins() as logins:
        found = logins.find("laptop", [])

    assert found.jump == "me@198.51.100.7:22,me@203.0.113.5:22"


def test_remote_logins_use_the_operators_own_ssh_config_without_overriding_identity_agent(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = program(home, monkeypatch, "ssh", "echo Linux")

    with Logins() as logins:
        logins.to(Device("laptop", "me", "192.0.2.10"))

    called = calls.read_text(encoding="utf-8")
    assert "IdentityAgent" not in called


def test_a_file_is_copied_to_a_device_named_by_its_ipv6_address(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program(home, monkeypatch, "ssh", "echo Linux")
    calls = program(home, monkeypatch, "scp", "exit 0")

    with Logins() as logins:
        logins.to(Device("2001:db8::10", "me", "2001:db8::10")).copy(b"digest", ".saddlebag/tool/digest")

    assert calls.read_text(encoding="utf-8").split()[-1] == "[2001:db8::10]:.saddlebag/tool/digest"


REFUSED = 'echo "ssh: connect to host localhost port 22: Connection refused" >&2; exit 255'


@pytest.mark.parametrize(("body", "why"), [(REFUSED, None), ('echo "Permission denied (publickey)." >&2; exit 255', "Permission denied (publickey).")])
def test_a_login_to_itself_fails_only_where_a_server_answers(home: Path, monkeypatch: pytest.MonkeyPatch, body: str, why: str | None) -> None:
    program(home, monkeypatch, "ssh", body)

    assert host.login_to_itself() == why


RECORD_HOST_KEY = """for arg; do
  case "$arg" in
    UserKnownHostsFile=*) echo "192.0.2.5 ssh-ed25519 AAAAcaller" > "${arg#UserKnownHostsFile=}" ;;
  esac
done
exit 255"""


def test_way_back_reads_the_callers_host_key_through_ssh(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program(home, monkeypatch, "ssh", RECORD_HOST_KEY)
    monkeypatch.setenv("SSH_CONNECTION", "192.0.2.5 50000 192.0.2.10 22")

    assert host.way_back(["ssh-ed25519 AAAAcaller"]) == "192.0.2.5"
    assert host.way_back(["ssh-ed25519 AAAAother"]) == ""


def test_way_back_returns_empty_when_ssh_times_out(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSH_CONNECTION", "192.0.2.5 50000 192.0.2.10 22")

    def hang(*_: object, **__: object) -> tuple[int, str, str]:
        raise subprocess.TimeoutExpired(["ssh"], 60)

    monkeypatch.setattr(host, "_run_ssh", hang)

    assert host.way_back(["ssh-ed25519 AAAAcaller"]) == ""


def test_windows_write_avoids_0o700_mkdir_and_resets_saddlebag_ssh_acl(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    commands: list[list[str]] = []
    mkdir_modes: list[int] = []
    real_mkdir = Path.mkdir

    def record_mkdir(self: Path, mode: int = 0o777, parents: bool = False, exist_ok: bool = False) -> None:
        mkdir_modes.append(mode)
        real_mkdir(self, mode=mode, parents=parents, exist_ok=exist_ok)

    def record_run(cmd: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
        commands.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(network.sys, "platform", "win32")
    monkeypatch.setattr(Path, "mkdir", record_mkdir)
    monkeypatch.setattr(network.subprocess, "run", record_run)
    monkeypatch.setattr(network, "_windows_git", lambda *, use: None)

    network.write(Network("here", (LAPTOP,)))

    assert 0o700 not in mkdir_modes
    assert ["icacls", str(home / ".saddlebag" / "ssh"), "/reset", "/T"] in commands


def program(home: Path, monkeypatch: pytest.MonkeyPatch, name: str, body: str) -> Path:
    """Put a stand-in for ``name`` first on the path. It writes each call to the returned file."""
    folder = home / "bin"
    folder.mkdir(exist_ok=True)
    calls = home / f"{name}.calls"
    path = folder / name
    path.write_text(f'#!/bin/sh\necho "$*" >> {calls}\n{body}\n', encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(folder), prepend=":")
    return calls


@pytest.mark.skipif(sys.platform != "linux", reason="systemd is Linux's")
def test_linux_with_no_session_says_that_somebody_must_sign_in(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program(home, monkeypatch, "systemctl", 'echo "Failed to connect to bus" >&2; exit 1')
    monkeypatch.setattr(autostart.client, "ask", lambda _: None)

    with pytest.raises(DeviceError, match="nobody is signed in"):
        autostart.start(renewed=True)
