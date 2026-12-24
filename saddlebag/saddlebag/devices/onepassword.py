"""The operator's SSH key in 1Password. Each run asks 1Password again, and the operator approves it there."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass

from saddlebag.devices.places import DeviceError

APPROVE_S = 180
REPLACED = " (replaced by saddlebag)"
LOST = "saddlebag lost "
FOUND = "-"
AS_OPENSSH = "ssh-format=openssh"


@dataclass(frozen=True)
class Item:
    """One SSH key in 1Password."""

    id: str
    title: str
    vault: str
    tags: tuple[str, ...] = ()

    @property
    def replaced(self) -> bool:
        return self.title.endswith(REPLACED)

    @property
    def lost(self) -> str:
        """The lost device this key was made for, until every other device has it. ``FOUND`` when that device has it too."""
        return next((tag.removeprefix(LOST) for tag in self.tags if tag.startswith(LOST)), "")


def _op(*args: str) -> str:
    try:
        done = subprocess.run(["op", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=APPROVE_S, check=False)
    except FileNotFoundError as exc:
        raise DeviceError("this machine has no op, the command line of 1Password. Install it, then turn it on in 1Password's settings") from exc
    except subprocess.TimeoutExpired as exc:
        raise DeviceError("1Password gave no answer. Approve what it asks, then run the command again") from exc
    if done.returncode != 0:
        raise DeviceError(f"1Password refused: {done.stderr.strip()}")
    return done.stdout


def _item(record: dict) -> Item:
    return Item(record["id"], record["title"], record["vault"]["id"], tuple(record.get("tags") or ()))


def items() -> list[Item]:
    """Every SSH key 1Password holds."""
    return [_item(record) for record in json.loads(_op("item", "list", "--categories", "SSH Key", "--format", "json") or "[]")]


def the_one() -> Item:
    """The only SSH key 1Password holds, or DeviceError with the names to choose from."""
    found = [item for item in items() if not item.replaced]
    if not found:
        raise DeviceError("1Password holds no SSH key")
    if len(found) > 1:
        names = ", ".join(f'"{item.title}" (--from op://{item.vault}/{item.id})' for item in found)
        raise DeviceError(f"1Password holds {len(found)} SSH keys. Run the command again with --from and the one to use: {names}")
    return found[0]


def private(item: Item) -> str:
    return read(f"op://{item.vault}/{item.id}")


def public(item: Item) -> str:
    return _op("read", f"op://{item.vault}/{item.id}/public key").strip()


def read(reference: str) -> str:
    """The private key at an op:// reference to an SSH key, in the form ssh takes."""
    base, _, query = reference.partition("?")
    field = base if base.removeprefix("op://").count("/") > 1 else f"{base}/private key"
    return _op("read", f"{field}?{query or AS_OPENSSH}")


def mark_replaced(item: Item) -> None:
    _op("item", "edit", item.id, "--vault", item.vault, "--title", item.title + REPLACED)


def create_after(old: Item, lost: str) -> Item:
    """A new key under the title the old one had, made because the device ``lost`` is gone."""
    title = old.title.removesuffix(REPLACED)
    kind = ("--category", "ssh", "--ssh-generate-key", "Ed25519")
    made = _op("item", "create", *kind, "--title", title, "--vault", old.vault, "--tags", LOST + lost, "--format", "json")
    return _item(json.loads(made))


def found(item: Item) -> None:
    """Say that the device this new key was made to shut out has it now, while others may still miss it."""
    _op("item", "edit", item.id, "--vault", item.vault, "--tags", LOST + FOUND)


def finish(item: Item) -> None:
    """Take the tag off a new key that every device has."""
    _op("item", "edit", item.id, "--vault", item.vault, "--tags", "")


def archive(item: Item) -> None:
    _op("item", "delete", item.id, "--vault", item.vault, "--archive")
