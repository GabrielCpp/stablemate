"""What ``saddlebag device`` writes on one machine, and what it asks of op, gh and serve there."""

from __future__ import annotations

import io
import json
import stat
import sys
from pathlib import Path
from typing import Any

import pytest

from saddlebag.catalogue import Catalogue
from saddlebag.devices import autostart, github, host, network, onepassword, steps
from saddlebag.devices.network import Device, Network
from saddlebag.devices.link import LocalLink, Logins
from saddlebag.devices.places import DeviceError
from saddlebag.keyring_store import KeyringStore
from saddlebag.protocol import Reply, Request
from saddlebag.ssh.address import address
from saddlebag.ssh.agent import Agent
from saddlebag.ssh.listener import listening

from conftest import FakeBackend
from ssh_keys import an_ed25519

OLD = "ssh-ed25519 AAAAold"
NEW = "ssh-ed25519 AAAAnew"
LAPTOP = Device("laptop", "me", "192.0.2.10", 2222, "me@203.0.113.5:22", ("ssh-ed25519 AAAAhost",))
MINE = "Host work\n  IdentityAgent ~/.1password/agent.sock\n"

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
    network.write(known, ["ssh-ed25519 AAAAgithub"])

    assert network.read() == known


def test_the_operators_config_reads_saddlebags_part_first_and_once(operators: Path) -> None:
    network.write(Network("here", (LAPTOP,)), [])
    network.write(Network("here", (LAPTOP,)), [])

    assert operators.read_text(encoding="utf-8") == "Include ~/.saddlebag/ssh/config\n" + MINE
    assert network.operators_config() == MINE.encode()


def test_saddlebags_part_leaves_the_other_keys_of_the_agent_in_use(home: Path) -> None:
    network.write(Network("here", (LAPTOP,)), [])

    assert "IdentitiesOnly" not in (home / ".saddlebag" / "ssh" / "config").read_text(encoding="utf-8")


def test_forgetting_leaves_the_operators_config_as_it_was(operators: Path) -> None:
    network.write(Network("here", (LAPTOP,)), [])
    network.forget()

    assert operators.read_text(encoding="utf-8") == MINE
    assert network.read() == Network()


@pytest.fixture
def accepted(home: Path) -> Path:
    path = home / ".ssh" / "authorized_keys"
    path.parent.mkdir(mode=0o700)
    path.write_text(f'from="192.0.2.0/24" {OLD} me\n{NEW}er other\n', encoding="utf-8")
    return path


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
    network.write(Network("here", (found,)), [])
    config = (home / ".saddlebag" / "ssh" / "config").read_text(encoding="utf-8")
    for host_name in ("203.0.113.5", "2001:db8::5"):
        assert f"Host {host_name}\n  StrictHostKeyChecking accept-new\n  IdentityAgent ~/.saddlebag/ssh/agent.sock\n" in config
    assert network.read().others == (found,)


REFUSED = 'echo "ssh: connect to host localhost port 22: Connection refused" >&2; exit 255'


@pytest.mark.parametrize(("body", "why"), [(REFUSED, None), ('echo "Permission denied (publickey)." >&2; exit 255', "Permission denied (publickey).")])
def test_a_login_to_itself_fails_only_where_a_server_answers(home: Path, monkeypatch: pytest.MonkeyPatch, body: str, why: str | None) -> None:
    program(home, monkeypatch, "ssh", body)

    assert host.login_to_itself() == why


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


@pytest.mark.parametrize(
    ("given", "asked"),
    [
        ("op://v/i", "op://v/i/private key?ssh-format=openssh"),
        ("op://v/i/private key", "op://v/i/private key?ssh-format=openssh"),
        ("op://v/i/private key?ssh-format=openssh", "op://v/i/private key?ssh-format=openssh"),
    ],
)
def test_1password_is_asked_for_the_form_ssh_takes(home: Path, monkeypatch: pytest.MonkeyPatch, given: str, asked: str) -> None:
    calls = program(home, monkeypatch, "op", "echo KEY")

    assert onepassword.read(given) == "KEY\n"
    assert calls.read_text(encoding="utf-8") == f"read {asked}\n"


def test_a_refusal_by_1password_is_told(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program(home, monkeypatch, "op", 'echo "authorization denied" >&2; exit 1')

    with pytest.raises(DeviceError, match="1Password refused: authorization denied"):
        onepassword.items()


def test_a_machine_without_op_is_told_what_to_install(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(home))

    with pytest.raises(DeviceError, match="has no op"):
        onepassword.items()


ACCOUNT = f"""case "$*" in
  "api --include user") printf 'HTTP/2.0 200 OK\\nX-Oauth-Scopes: repo%s\\n' "$SCOPE" ;;
  "auth refresh"*) echo "! One-time code (WXYZ-CD34) copied to clipboard" >&2 ;;
  "api user/keys"*) echo '[{{"id": 7, "key": "{OLD}"}}, {{"id": 8, "key": "{OLD}er"}}]' ;;
esac"""


@pytest.mark.filterwarnings("ignore::pytest.PytestUnraisableExceptionWarning")
def test_a_missing_permission_gives_the_address_and_the_code(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program(home, monkeypatch, "gh", ACCOUNT)

    with pytest.raises(DeviceError, match=r"nothing is changed yet.*https://github.com/login/device, type WXYZ-CD34"):
        github.need_permission()


def test_a_permission_that_is_there_is_not_asked_again(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = program(home, monkeypatch, "gh", ACCOUNT)
    monkeypatch.setenv("SCOPE", ", admin:public_key")

    github.need_permission()

    assert calls.read_text(encoding="utf-8") == "api --include user\n"


def test_github_loses_only_the_old_key_and_gets_a_key_once(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = program(home, monkeypatch, "gh", ACCOUNT)

    github.add(OLD, "My key")
    github.add(NEW, "My key")
    github.delete(OLD)

    changes = [call for call in calls.read_text(encoding="utf-8").splitlines() if not call.startswith("api user/keys")]
    assert changes == ["ssh-key add - --title My key", "api --method DELETE user/keys/7"]
