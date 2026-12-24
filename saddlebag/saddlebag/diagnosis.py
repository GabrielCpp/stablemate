"""The ``doctor`` command: what this session reads, and what ``serve`` answers to SSH."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from saddlebag import preference
from saddlebag.catalogue import Catalogue
from saddlebag.console import ask, emit
from saddlebag.keyring_store import holds_key
from saddlebag.protocol import Request
from saddlebag.ssh import client
from saddlebag.ssh.address import address, config
from saddlebag.store import StoreUnavailable

TYPE_CHECKING = False
if TYPE_CHECKING:
    import argparse
    from typing import Any

AGAIN = "Run saddlebag device add again for this machine, or have somebody sign in at it"


@dataclass
class SshHealth:
    """What answers at the SSH socket, and what is wrong with it."""

    address: str
    store: str | None = None
    version: str | None = None
    keys: list[dict[str, str | None]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _with_a_key() -> list[str]:
    """The secrets whose SSH key belongs in the keyring."""
    try:
        catalogue = Catalogue.default()
        return [name for name in catalogue.names() if (secret := catalogue.get(name)) and holds_key(secret)]
    except StoreUnavailable:
        return []


def _lost(health: SshHealth) -> list[str]:
    shown = {key["name"] for key in health.keys}
    lost = [f"the keyring no longer holds the SSH key of {name}" for name in _with_a_key() if name not in shown]
    if not shown and not lost and config().exists():
        lost.append("this device keeps no SSH key")
    return lost


def ssh_health() -> SshHealth:
    """Ask ``serve``, so the answer is the same from any login."""
    health = SshHealth(address())
    try:
        reply = client.ask(Request("status"))
    except client.Stranger as exc:
        health.problems.append(str(exc))
        return health
    if reply is None:
        if config().exists() or _with_a_key():
            health.problems.append(f"no serve answers SSH here. {AGAIN}")
        return health
    health.store, health.version, health.keys = reply.result["store"], reply.result["version"], reply.result["keys"]
    if reply.result["trouble"]:
        health.problems.append(reply.result["trouble"])
    elif health.store == "keyring":
        health.problems.extend(f"{lost}. {AGAIN}" for lost in _lost(health))
    health.problems.extend(f"the SSH key of {key['name']} cannot be read: {key['reason']}. {AGAIN}" for key in health.keys if key["reason"])
    return health


def _print_ssh(health: SshHealth) -> None:
    print(f"ssh socket: {health.address}")
    print(f"ssh serve: {f'answers from the {health.store}' if health.store else 'does not answer'}")
    for key in health.keys:
        if key["public"]:
            print(f"ssh key: {key['public']}")
    for problem in health.problems:
        print(f"warning: {problem}")


def run(args: argparse.Namespace) -> int:
    """Print the health of both and exit 0 when nothing is wrong."""
    ssh = ssh_health()
    reply = ask("doctor")
    if isinstance(reply, int):
        if args.json:
            emit({"ssh": asdict(ssh)})
        else:
            _print_ssh(ssh)
        return reply
    result: dict[str, Any] = reply.result
    chosen = preference.read()
    result["preference"] = None if chosen is None else {"backend": chosen.backend, "source": chosen.source}
    result["ssh"] = asdict(ssh)
    if args.json:
        emit(result)
    else:
        route = result["route"]
        if route.startswith("socket "):
            route = f"{route} (daemon {result['version']})"
        print(f"backend: {result['backend']}")
        print(f"route: {route}")
        print(f"preference: {'none (auto)' if chosen is None else f'{chosen.backend} ({chosen.source})'}")
        print(f"store reachable: {'yes' if result['store_reachable'] else 'no'}")
        print(f"secrets without a stored value: {', '.join(result['secrets_without_value']) or 'none'}")
        if result["backend"] != "vault":
            orphans = result["orphan_items"]
            print(f"orphan keyring items: {'not checked on this keyring' if orphans is None else ', '.join(orphans) or 'none'}")
            if result.get("interpreter"):
                print(f"interpreter: {result['interpreter']}")
        for item in result["missing_items"]:
            print(f"warning: the catalogue lists a value for {item} that the keyring no longer holds")
        token_source = result.get("token_source")
        if result["backend"] == "vault" and token_source is not None:
            print(f"token source: {token_source}")
            if token_source.startswith("file "):
                print("warning: the Vault token is read from a file; any process of this user can read it. Prefer saddlebag serve --keep-token.")
        if result["vault_token_file"]:
            if result["backend"] == "vault":
                print("warning: ~/.vault-token exists on the daemon's host; any process of this user can read it")
            else:
                print("warning: ~/.vault-token exists; any process of this user can read it")
        _print_ssh(ssh)
    healthy = not ssh.problems and result["store_reachable"] and not result["secrets_without_value"] and not result["missing_items"]
    return 0 if healthy else 1
