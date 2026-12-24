"""Keep a private key as a secret's ``ssh-key`` value."""

from __future__ import annotations

from saddlebag.models import SSH_KEY, Secret
from saddlebag.ssh.key import KeptKey, KeyRefused
from saddlebag.store import SecretStore, StoreUnavailable


def _held(store: SecretStore, secret: Secret) -> KeptKey | None:
    """The key ``secret`` holds, or None when it holds none. A key this process cannot read raises."""
    text = store.value(secret.name, SSH_KEY) if SSH_KEY in secret.fields else None
    return None if text is None else KeptKey.parse(text)


def keep(store: SecretStore, secret: Secret, text: str, *, replace: bool) -> dict[str, object]:
    """Keep the key in ``text``, and say which store has it, its public line and whether it was there already."""
    key = KeptKey.parse(text)
    try:
        held = _held(store, secret)
    except (StoreUnavailable, KeyRefused) as exc:
        if not replace:
            raise KeyRefused(f"{secret.name} has an SSH key that cannot be read ({exc}). Pass --replace to put this one in its place") from exc
        held = None
    already = held is not None and held.blob() == key.blob()
    if held is not None and not already and not replace:
        raise KeyRefused(f"{secret.name} has another SSH key. Pass --replace to put this one in its place")
    if not already:
        store.set_value(secret.name, SSH_KEY, key.text())
    return {
        "name": secret.name,
        "field": SSH_KEY,
        "store": store.kind,
        "public": key.public_line(f"{secret.name}@{store.kind}"),
        "already": already,
    }
