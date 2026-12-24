"""The SSH socket: what ``ssh`` and saddlebag ask it, and who holds the address."""

from __future__ import annotations

import socket
import tempfile
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from saddlebag.catalogue import Catalogue
from saddlebag.keyring_store import KeyringStore
from saddlebag.models import SSH_KEY, Secret
from saddlebag.protocol import Request
from saddlebag.ssh import client
from saddlebag.ssh.address import address
from saddlebag.ssh.agent import KEYS_ANSWER, LIST_KEYS, SIGN, SIGN_ANSWER, Agent
from saddlebag.ssh.client import Stranger
from saddlebag.ssh.key import KeptKey
from saddlebag.ssh.listener import SocketTaken, listening
from saddlebag.ssh.wire import FAILURE, Reader, string, u32
from saddlebag.store import StoreUnavailable

from conftest import FakeBackend, FakeVault
from ssh_keys import an_ed25519

Run = Callable[..., int]

DEADLINE = 60


class Door(FakeBackend):
    """A keyring that can lock, and that can hold one read until it is let go."""

    def __init__(self) -> None:
        super().__init__()
        self.locked = False
        self.unreadable = ""
        self.held = threading.Event()
        self.held.set()

    def get_password(self, service: str, username: str) -> str | None:
        assert self.held.wait(DEADLINE)
        if self.locked or (self.unreadable and username.startswith(self.unreadable)):
            raise StoreUnavailable("the keyring is locked")
        return super().get_password(service, username)


def talk(message: bytes) -> bytes:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(DEADLINE)
        conn.connect(address())
        conn.sendall(string(message))
        with conn.makefile("rb") as answer:
            return answer.read(int.from_bytes(answer.read(4), "big"))


def listed() -> list[str]:
    answer = Reader(talk(bytes([LIST_KEYS])))
    assert answer.take(1) == KEYS_ANSWER
    names = []
    for _ in range(answer.u32()):
        answer.string()
        names.append(answer.string().decode())
    return names


def signed(key: KeptKey) -> bytes:
    return talk(bytes([SIGN]) + string(key.blob()) + string(b"login") + u32(0))


@pytest.fixture
def door() -> Door:
    return Door()


@pytest.fixture
def store(door: Door, catalogue: Catalogue, monkeypatch: pytest.MonkeyPatch) -> KeyringStore:
    monkeypatch.setenv("SADDLEBAG_BACKEND", "keyring")
    monkeypatch.setattr(Catalogue, "default", classmethod(lambda cls: catalogue))
    return KeyringStore(catalogue, door)


@pytest.fixture
def serving(store: KeyringStore, door: Door) -> Iterator[None]:
    with listening(Agent(store, trouble=lambda: "locked" if door.locked else None, changes=True), address()):
        yield


def keep(store: KeyringStore, name: str) -> KeptKey:
    key = KeptKey.parse(an_ed25519())
    store.create(Secret(name, None, None, None, frozenset()))
    store.set_value(name, SSH_KEY, key.text())
    return key


def test_keys_are_listed_by_name_and_sign(store: KeyringStore, serving: None) -> None:
    keep(store, "b")
    key = keep(store, "a")
    assert listed() == ["a@keyring", "b@keyring"]
    answer = Reader(signed(key))
    assert answer.take(1) == SIGN_ANSWER
    assert answer.string() == key.sign(b"login", 0)


def test_a_removed_key_is_gone_at_once(store: KeyringStore, serving: None) -> None:
    key = keep(store, "a")
    store.unset_value("a", SSH_KEY)
    assert listed() == []
    assert signed(key) == FAILURE


def test_an_unreadable_key_leaves_the_others(store: KeyringStore, door: Door, serving: None) -> None:
    bad = keep(store, "a")
    keep(store, "b")
    door.unreadable = "a/"
    assert listed() == ["b@keyring"]
    assert signed(bad) == FAILURE
    reply = client.ask(Request("status"))
    assert reply is not None
    assert [(key["name"], key["reason"]) for key in reply.result["keys"]] == [("a", "the keyring is locked"), ("b", None)]


def test_a_locked_keyring_refuses_and_an_unlocked_one_answers_again(store: KeyringStore, door: Door, serving: None) -> None:
    key = keep(store, "a")
    door.locked = True
    assert listed() == []
    assert signed(key) == FAILURE
    door.locked = False
    assert listed() == ["a@keyring"]


@pytest.mark.parametrize("message", [b"\x11rest", b"\x13", b"\x16pass", b"\x1b" + string(b"other@example.com"), b"\x0d\xff", b"\x1b"])
def test_anything_else_is_refused_and_changes_nothing(store: KeyringStore, serving: None, message: bytes) -> None:
    keep(store, "a")
    assert talk(message) == FAILURE
    assert listed() == ["a@keyring"]


def test_a_held_read_holds_nobody_else_up(store: KeyringStore, door: Door, serving: None) -> None:
    keep(store, "a")
    door.held.clear()
    answers: list[list[str]] = []
    slow = threading.Thread(target=lambda: answers.append(listed()))
    slow.start()
    try:
        assert talk(b"\x13") == FAILURE
        assert answers == []
    finally:
        door.held.set()
        slow.join(DEADLINE)
    assert answers == [["a@keyring"]]


def test_a_command_that_cannot_reach_the_keyring_keeps_a_key_through_serve(run: Run, store: KeyringStore, serving: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def closed() -> FakeBackend:
        raise StoreUnavailable("closed to a remote login")

    monkeypatch.setattr("saddlebag.route.open_door", closed)
    store.create(Secret("agents", None, None, None, frozenset()))
    text = an_ed25519()
    assert run("secret", "set", "agents", "--field", SSH_KEY, stdin=text) == 0
    assert capsys.readouterr().out == f"kept in the keyring: {KeptKey.parse(text).public_line('agents@keyring')}\n"
    assert listed() == ["agents@keyring"]
    assert run("secret", "unset", "agents", "--field", SSH_KEY) == 0
    assert listed() == []


@pytest.mark.parametrize("request_", [Request("export"), Request("remove", {"name": "a"}), Request("set", {"name": "a", "field": "password", "value": "x"}), Request("exec-env", {"env": []})])
def test_the_socket_gives_no_value_and_changes_nothing_else(store: KeyringStore, serving: None, request_: Request) -> None:
    key = keep(store, "a")
    reply = client.ask(request_)
    assert reply is not None and not reply.ok
    assert key.text() not in reply.to_json()
    assert listed() == ["a@keyring"]


def test_a_vault_serve_changes_no_key(vault: FakeVault) -> None:
    vault.create(Secret("a", None, None, None, frozenset()))
    vault.set_value("a", SSH_KEY, KeptKey.parse(an_ed25519()).text())
    with listening(Agent(vault, trouble=lambda: None, changes=False), address()):
        reply = client.ask(Request("unset", {"name": "a", "field": SSH_KEY}))
        assert reply is not None and not reply.ok
        assert listed() == ["a@vault"]


def test_a_second_serve_names_the_first_and_leaves_it_answering(store: KeyringStore, serving: None, vault: FakeVault) -> None:
    keep(store, "a")
    with pytest.raises(SocketTaken, match="over the keyring already answers .* kill "), listening(Agent(vault, trouble=lambda: None, changes=False), address()):
        pass
    assert listed() == ["a@keyring"]


def test_a_leftover_socket_does_not_stop_a_start(store: KeyringStore) -> None:
    path = Path(address())
    path.parent.mkdir(parents=True)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as dead:
        dead.bind(str(path))
    with listening(Agent(store, trouble=lambda: None, changes=True), address()):
        assert listed() == []
        assert path.parent.parent.stat().st_mode & 0o777 == 0o700
    assert not path.exists()


def test_another_agent_at_the_address_is_said_to_be_one(store: KeyringStore) -> None:
    path = Path(address())
    path.parent.mkdir(parents=True)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as other:
        other.bind(str(path))
        other.listen()

        def refuse() -> None:
            while True:
                conn, _ = other.accept()
                with conn:
                    size = conn.recv(4)
                    if not size:
                        continue
                    conn.recv(int.from_bytes(size, "big"))
                    conn.sendall(string(FAILURE))
                    return

        thread = threading.Thread(target=refuse)
        thread.start()
        with pytest.raises(SocketTaken, match="another program's SSH agent"), listening(Agent(store, trouble=lambda: None, changes=True), address()):
            pass
        thread.join(DEADLINE)


def test_nothing_there_is_no_answer() -> None:
    assert client.ask(Request("status")) is None


def test_a_stranger_does_not_take_a_key(store: KeyringStore) -> None:
    path = Path(tempfile.mkdtemp()) / "a.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as other:
        other.bind(str(path))
        other.listen()

        def hang_up() -> None:
            conn, _ = other.accept()
            conn.close()

        thread = threading.Thread(target=hang_up)
        thread.start()
        with pytest.raises(Stranger):
            client.ask(Request("status"), str(path))
        thread.join(DEADLINE)
