"""``saddlebag doctor`` when ``serve`` answers and yet no agent can log in with the key."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest

from saddlebag.catalogue import Catalogue
from saddlebag.keyring_store import KeyringStore
from saddlebag.models import SSH_KEY
from saddlebag.ssh.address import address, config
from saddlebag.ssh.agent import Agent
from saddlebag.ssh.listener import listening

from conftest import FakeBackend
from ssh_keys import an_ed25519

Run = Callable[..., int]


@pytest.fixture(autouse=True)
def serve(keyring_route: FakeBackend, catalogue: Catalogue) -> Iterator[None]:
    with listening(Agent(KeyringStore(catalogue, keyring_route), trouble=lambda: None, changes=True), address()):
        yield


def test_doctor_names_a_key_the_keyring_lost(run: Run, keyring_route: FakeBackend, capsys: pytest.CaptureFixture[str]) -> None:
    run("secret", "create", "agents")
    assert run("secret", "set", "agents", "--field", SSH_KEY, stdin=an_ed25519()) == 0
    assert run("doctor") == 0
    keyring_route.items.clear()

    assert run("doctor") == 1

    assert "the keyring no longer holds the SSH key of agents. Run saddlebag device add again" in capsys.readouterr().out


def test_doctor_names_a_device_that_keeps_no_key(run: Run, capsys: pytest.CaptureFixture[str]) -> None:
    assert run("doctor") == 0
    config().parent.mkdir(parents=True, exist_ok=True)
    config().write_text("", encoding="utf-8")

    assert run("doctor") == 1

    assert "this device keeps no SSH key. Run saddlebag device add again" in capsys.readouterr().out
