"""``serve --store``: which flags go together, and what doctor says of the SSH socket."""

from __future__ import annotations

import json
from collections.abc import Callable

import pytest

from saddlebag.catalogue import Catalogue
from saddlebag.keyring_store import KeyringStore
from saddlebag.models import SSH_KEY
from saddlebag.ssh.address import address, config
from saddlebag.ssh.agent import Agent
from saddlebag.ssh.door import QuietDoor
from saddlebag.ssh.key import KeptKey
from saddlebag.ssh.listener import listening
from saddlebag.store import StoreUnavailable

from conftest import FakeBackend, FakeVault
from ssh_keys import an_ed25519

Run = Callable[..., int]


@pytest.mark.parametrize("flag", [("--vault-addr", "http://vault.example.com"), ("--keep-token",), ("--socket", "x.sock")])
def test_the_keyring_takes_no_vault_flag(run: Run, flag: tuple[str, ...], capsys: pytest.CaptureFixture[str]) -> None:
    assert run("serve", "--store", "keyring", *flag) == 2
    assert flag[0] in capsys.readouterr().err


def test_a_machine_with_no_keyring_does_not_start(run: Run, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def absent() -> QuietDoor:
        raise StoreUnavailable("no OS keyring on this session")

    monkeypatch.setattr("saddlebag.ssh.door.open_quiet_door", absent)
    assert run("serve", "--store", "keyring") == 1
    assert "no OS keyring" in capsys.readouterr().err


def test_a_second_serve_does_not_start(run: Run, keyring_route: FakeBackend, vault: FakeVault, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr("saddlebag.ssh.door.open_quiet_door", lambda: QuietDoor(FakeBackend()))
    with listening(Agent(vault, trouble=lambda: None, changes=False), address()):
        assert run("serve", "--store", "keyring") == 1
    assert "over the vault already answers" in capsys.readouterr().err


def test_a_vault_nobody_reaches_is_named(run: Run, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.delenv("VAULT_TOKEN", raising=False)
    monkeypatch.setattr("saddlebag.keyring_store.open_door", FakeBackend)
    assert run("serve", "--store", "vault", "--vault-addr", "http://127.0.0.1:1", stdin="s.token\n") == 1
    assert "http://127.0.0.1:1" in capsys.readouterr().err


def test_doctor_says_what_serve_answers(run: Run, keyring_route: FakeBackend, catalogue: Catalogue, capsys: pytest.CaptureFixture[str]) -> None:
    text = an_ed25519()
    assert run("secret", "create", "agents") == 0
    assert run("secret", "set", "agents", "--field", SSH_KEY, stdin=text) == 0
    capsys.readouterr()
    assert run("doctor") == 1
    assert "no serve answers SSH here" in capsys.readouterr().out
    store = KeyringStore(catalogue, keyring_route)
    with listening(Agent(store, trouble=lambda: None, changes=True), address()):
        assert run("doctor") == 0
        shown = capsys.readouterr().out
        assert f"ssh key: {KeptKey.parse(text).public_line('agents@keyring')}\n" in shown
        assert run("doctor", "--json") == 0
        assert json.loads(capsys.readouterr().out)["ssh"]["store"] == "keyring"
    with listening(Agent(store, trouble=lambda: "the keyring is locked", changes=True), address()):
        assert run("doctor") == 1
        assert "warning: the keyring is locked" in capsys.readouterr().out


def test_doctor_expects_a_serve_on_a_machine_of_the_network(run: Run, keyring_route: FakeBackend, capsys: pytest.CaptureFixture[str]) -> None:
    assert run("doctor") == 0
    config().parent.mkdir(parents=True)
    config().write_text("", encoding="utf-8")
    assert run("doctor") == 1
    assert "saddlebag device add" in capsys.readouterr().out
