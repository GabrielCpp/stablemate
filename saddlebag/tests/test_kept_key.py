"""The third value of a secret: keep, replace, drop, export and import an SSH key."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import keyring.errors
import pytest

from saddlebag.catalogue import Catalogue
from saddlebag.keyring_store import SERVICE, KeyringStore
from saddlebag.models import SSH_KEY, Secret
from saddlebag.ssh.key import KeptKey
from saddlebag.store import StoreUnavailable

from conftest import FakeBackend, Running
from ssh_keys import an_ed25519

Run = Callable[..., int]


def entries(backend: FakeBackend) -> list[str]:
    return [account for service, account in backend.items if service == SERVICE]


def line_of(text: str, comment: str) -> str:
    return KeptKey.parse(text).public_line(comment)


@pytest.fixture
def agents(run: Run, keyring_route: FakeBackend) -> str:
    """A secret with a key in the keyring. Returns the key's text."""
    text = an_ed25519()
    assert run("secret", "create", "agents") == 0
    assert run("secret", "set", "agents", "--field", SSH_KEY, stdin=text) == 0
    return text


def test_a_kept_key_is_listed_by_name_and_prints_its_public_line(run: Run, keyring_route: FakeBackend, capsys: pytest.CaptureFixture[str]) -> None:
    text = an_ed25519()
    run("secret", "create", "agents")
    assert run("secret", "set", "agents", "--field", SSH_KEY, stdin=text) == 0
    assert capsys.readouterr().out == f"kept in the keyring: {line_of(text, 'agents@keyring')}\n"
    assert run("list", "--json") == 0
    shown = capsys.readouterr().out
    assert json.loads(shown)["secrets"][0]["fields"] == [SSH_KEY]
    assert KeptKey.parse(text).text() not in shown


def test_a_key_that_saddlebag_makes_is_kept_and_only_its_public_line_is_shown(run: Run, running: Running, capsys: pytest.CaptureFixture[str]) -> None:
    run("secret", "create", "agents")

    assert run("secret", "set", "agents", "--new-key") == 0

    kept = running.vault.data["agents"][SSH_KEY]
    assert capsys.readouterr().out == f"kept in the vault: {line_of(kept, 'agents@vault')}\n"


def test_a_made_key_takes_the_place_of_another_only_when_told(run: Run, agents: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert run("secret", "set", "agents", "--new-key") == 1
    assert "--replace" in capsys.readouterr().err

    assert run("secret", "set", "agents", "--new-key", "--replace") == 0

    assert line_of(agents, "agents@keyring") not in capsys.readouterr().out


def test_the_daemon_keeps_a_key_in_vault(run: Run, running: Running, capsys: pytest.CaptureFixture[str]) -> None:
    text = an_ed25519()
    run("secret", "create", "agents")
    assert run("secret", "set", "agents", "--field", SSH_KEY, stdin=text) == 0
    assert capsys.readouterr().out == f"kept in the vault: {line_of(text, 'agents@vault')}\n"
    assert run("secret", "unset", "agents", "--field", SSH_KEY) == 0
    assert capsys.readouterr().out == "cleared ssh-key of agents from the vault\n"
    assert running.vault.data["agents"] == {}


def test_the_same_key_again_changes_nothing(run: Run, agents: str, keyring_route: FakeBackend, capsys: pytest.CaptureFixture[str]) -> None:
    before = dict(keyring_route.items)
    assert run("secret", "set", "agents", "--field", SSH_KEY, stdin=agents) == 0
    assert capsys.readouterr().out.startswith("already kept in the keyring: ")
    assert keyring_route.items == before


def test_another_key_needs_replace_and_takes_a_new_entry(run: Run, agents: str, keyring_route: FakeBackend) -> None:
    before = entries(keyring_route)
    other = an_ed25519()
    assert run("secret", "set", "agents", "--field", SSH_KEY, stdin=other) == 1
    assert entries(keyring_route) == before
    assert run("secret", "set", "agents", "--field", SSH_KEY, "--replace", stdin=other) == 0
    [entry] = entries(keyring_route)
    assert entry not in before
    assert keyring_route.items[(SERVICE, entry)] == KeptKey.parse(other).text()


def test_a_text_that_is_no_key_keeps_nothing(run: Run, keyring_route: FakeBackend) -> None:
    run("secret", "create", "agents")
    assert run("secret", "set", "agents", "--field", SSH_KEY, stdin="hunter2") == 1
    assert keyring_route.items == {}


@pytest.mark.parametrize("command", [("secret", "unset", "agents", "--field", SSH_KEY), ("secret", "remove", "agents")])
def test_a_dropped_key_leaves_the_keyring(run: Run, agents: str, keyring_route: FakeBackend, command: tuple[str, ...]) -> None:
    assert run(*command) == 0
    assert keyring_route.items == {}


class Clinging(FakeBackend):
    """A keyring that refuses to delete, as the Keychain does for another program's entry."""

    def delete_password(self, service: str, username: str) -> None:
        raise keyring.errors.PasswordDeleteError("denied") from OSError(-25244, "denied")


def test_a_refused_delete_is_told_and_the_record_stays(catalogue: Catalogue) -> None:
    backend = Clinging()
    store = KeyringStore(catalogue, backend)
    store.create(Secret("agents", None, None, None, frozenset()))
    store.set_value("agents", SSH_KEY, "first")
    with pytest.raises(StoreUnavailable):
        store.unset_value("agents", SSH_KEY)
    assert store.value("agents", SSH_KEY) == "first"
    store.set_value("agents", SSH_KEY, "second")
    assert store.value("agents", SSH_KEY) == "second"


@pytest.mark.parametrize("command", [("fill", "agents", "--field", SSH_KEY, "--selector", "#p"), ("type", "agents", "--field", SSH_KEY), ("exec", "--env", "K=agents.ssh-key", "--", "true")])
def test_no_command_gives_a_key_away(run: Run, agents: str, command: tuple[str, ...], capsys: pytest.CaptureFixture[str]) -> None:
    assert run(*command) != 0
    shown = capsys.readouterr()
    assert KeptKey.parse(agents).text() not in shown.out + shown.err


@pytest.fixture
def exported(run: Run, agents: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, list[str]]:
    questions: list[str] = []
    monkeypatch.setattr("saddlebag.cli._operator_present", lambda: True)
    monkeypatch.setattr("saddlebag.cli._confirmed", lambda question: not questions.append(question))
    path = tmp_path / "all.saddlebag.json"
    assert run("export", str(path)) == 0
    return path, questions


def test_an_export_counts_the_keys_and_an_import_brings_them_back(run: Run, agents: str, exported: tuple[Path, list[str]], keyring_route: FakeBackend, capsys: pytest.CaptureFixture[str]) -> None:
    path, questions = exported
    assert questions == [f"Write 1 secrets and 1 SSH key with their values in plaintext to {path}?"]
    assert f"delete {path}" in capsys.readouterr().out
    assert run("secret", "remove", "agents") == 0
    assert run("import", str(path)) == 0
    assert f"delete {path}" in capsys.readouterr().out
    assert run("secret", "set", "agents", "--field", SSH_KEY, stdin=agents) == 0
    assert capsys.readouterr().out.startswith("already kept")


def test_import_replace_keeps_a_key_the_file_does_not_have(run: Run, agents: str, exported: tuple[Path, list[str]], keyring_route: FakeBackend) -> None:
    path, _ = exported
    document = json.loads(path.read_text())
    del document["secrets"][0]["values"][SSH_KEY]
    path.write_text(json.dumps(document))
    before = dict(keyring_route.items)
    assert run("import", str(path), "--replace") == 0
    assert keyring_route.items == before


def test_import_refuses_the_whole_file_for_one_bad_key(run: Run, agents: str, exported: tuple[Path, list[str]], keyring_route: FakeBackend, catalogue: Catalogue) -> None:
    path, _ = exported
    document = json.loads(path.read_text())
    first = document["secrets"][0]
    document["secrets"] = [{**first, "name": "a-good-one"}, {**first, "name": "bad", "values": {**first["values"], SSH_KEY: "hunter2"}}]
    path.write_text(json.dumps(document))
    assert run("import", str(path)) == 1
    assert catalogue.get("a-good-one") is None


def test_an_export_over_vault_stops_at_a_key(run: Run, running: Running, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr("saddlebag.cli._operator_present", lambda: True)
    monkeypatch.setattr("saddlebag.cli._confirmed", lambda question: True)
    run("secret", "create", "agents")
    run("secret", "set", "agents", "--field", SSH_KEY, stdin=an_ed25519())
    path = tmp_path / "all.saddlebag.json"
    assert run("export", str(path)) == 1
    assert "agents" in capsys.readouterr().err
    assert not path.exists()
