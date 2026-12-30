"""The ``serve`` command: Vault for saddlebag's own commands, and one store behind the SSH socket."""

from __future__ import annotations

import contextlib
import os
import signal
import sys
import threading
from collections.abc import Callable, Generator

from saddlebag import custody, daemon, protocol, sockets, vault
from saddlebag.console import error
from saddlebag.custody import CustodyError
from saddlebag.store import StoreUnavailable
from saddlebag.vault import VaultError

TYPE_CHECKING = False
if TYPE_CHECKING:
    import argparse


def _until_told() -> threading.Event:
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    return stop


def _ready(store: str) -> None:
    from saddlebag.ssh.address import address

    print(f"ready: SSH keys from the {store} on {address()}", file=sys.stderr, flush=True)


def _over_keyring(args: argparse.Namespace) -> int:
    from saddlebag.catalogue import Catalogue
    from saddlebag.keyring_store import KeyringStore
    from saddlebag.ssh.address import address
    from saddlebag.ssh.agent import Agent
    from saddlebag.ssh.door import open_quiet_door
    from saddlebag.ssh.listener import listening

    given = [flag for flag, value in (("--vault-addr", args.vault_addr), ("--keep-token", args.keep_token), ("--socket", args.socket)) if value]
    if given:
        return error(f"{given[0]} is for Vault, and --store keyring reads the OS keyring", 2)
    try:
        door = open_quiet_door()
        agent = Agent(KeyringStore(Catalogue.default(), door.backend), trouble=door.trouble, changes=True)
        stop = _until_told()
        with listening(agent, address()):
            _ready("keyring")
            while not stop.wait(1.0):
                pass
    except (StoreUnavailable, OSError) as exc:
        return error(str(exc), 1)
    return 0


def run(args: argparse.Namespace) -> int:
    """Serve until a signal ends it. The exit code says why it did not start."""
    from saddlebag.keyring_store import open_door

    if args.store == "keyring":
        return _over_keyring(args)
    try:
        custody.refuse_environment()
        if args.keep_token:
            custody.keep(sys.stdin, open_door)
            print("kept the Vault token in the OS keyring", file=sys.stderr)
            return 0
        addr = args.vault_addr or os.environ.get("VAULT_ADDR")
        if not addr:
            return error("no Vault address: set VAULT_ADDR or pass --vault-addr", 2)
        token = custody.find(sys.stdin, open_door, custody.filed_path())
    except (CustodyError, StoreUnavailable) as exc:
        return error(str(exc), 2)
    try:
        store = vault.VaultStore(addr, token.value)
    except VaultError as exc:
        return error(str(exc), 1)
    path = sockets.fit_socket_path(args.socket) if args.socket else protocol.socket_path()
    stop = _until_told()
    try:
        if args.store == "vault":
            with _ssh_over(store) as on_change:
                daemon.serve(store, socket_path=path, browser_endpoint=args.cdp, stop=stop, token_source=token.source, on_change=on_change)
        else:
            daemon.serve(store, socket_path=path, browser_endpoint=args.cdp, stop=stop, token_source=token.source)
    except (OSError, VaultError) as exc:
        return error(str(exc), 1)
    return 0


@contextlib.contextmanager
def _ssh_over(store: vault.VaultStore) -> Generator[Callable[[], None]]:
    from saddlebag import lease
    from saddlebag.ssh.address import address
    from saddlebag.ssh.agent import Agent
    from saddlebag.ssh.listener import listening

    agent = Agent(store, trouble=store.trouble, changes=False)
    with lease.held(store) as lasts, listening(agent, address()):
        print(lasts, file=sys.stderr)
        _ready("vault")
        yield agent.reload
