"""What a device does to itself when another machine asks: one JSON request on stdin, one JSON reply on stdout."""

from __future__ import annotations

import json
import sys
from typing import Any

from saddlebag.catalogue import Catalogue
from saddlebag.devices import autostart, host, network
from saddlebag.devices.network import Device, Network
from saddlebag.devices.places import SECRET, DeviceError
from saddlebag.keyring_store import KeyringStore, holds_key, open_door
from saddlebag.models import SSH_KEY, Secret
from saddlebag.protocol import Request
from saddlebag.ssh import client
from saddlebag.ssh.key import KeptKey, KeyRefused
from saddlebag.store import StoreUnavailable


def _change(verb: str, **args: object) -> dict[str, Any]:
    reply = client.ask(Request(verb, {"name": SECRET, "field": SSH_KEY, **args}))
    if reply is None:
        raise DeviceError(f"serve does not answer. {autostart.SIGN_IN}")
    if not reply.ok:
        raise DeviceError(reply.error or f"serve refused to {verb} the key")
    return reply.result


def _keep(value: str) -> str:
    catalogue = Catalogue.default()
    if catalogue.get(SECRET) is None:
        catalogue.put(Secret(SECRET, description="SSH for agents"))
    return _change("set", value=value, replace=True)["public"]


def _kept() -> str | None:
    """The public half of the key this device keeps, as its ``serve`` lists it."""
    reply = client.ask(Request("status"))
    keys = reply.result["keys"] if reply is not None else []
    return next((key["public"] for key in keys if key["name"] == SECRET), None)


def _export_key() -> str | None:
    """The private key this device keeps in its keyring, or None when it keeps none."""
    catalogue = Catalogue.default()
    record = catalogue.get(SECRET)
    if record is None or not holds_key(record):
        return None
    text = KeyringStore(catalogue, open_door()).value(SECRET, SSH_KEY)
    if text is None:
        return None
    try:
        return KeptKey.parse(text).text()
    except KeyRefused as exc:
        raise DeviceError(str(exc)) from exc


def _leave() -> None:
    record = Catalogue.default().get(SECRET)
    if record is not None and holds_key(record):
        autostart.start(renewed=False)
        _change("unset")
        if len(record.fields) == 1:
            Catalogue.default().drop(SECRET)
    autostart.stop()
    network.forget()


def _write(record: dict[str, Any]) -> None:
    network.write(Network(record["me"], tuple(map(Device.of, record["others"]))))


def _read() -> dict[str, Any]:
    known = network.read()
    return {"me": known.me, "others": [device.record() for device in known.others]}


STEPS = {
    "about": lambda: {"name": host.name(), "user": host.account(), "identity": host.identity()},
    "way_back": host.way_back,
    "kept": _kept,
    "export_key": _export_key,
    "start": autostart.start,
    "keep": _keep,
    "read": _read,
    "write": _write,
    "logins": host.logins,
    "login_to_itself": host.login_to_itself,
    "authorize": host.authorize,
    "accept": host.accept,
    "refuse": host.refuse,
    "leave": _leave,
}


def main() -> int:
    request = json.load(sys.stdin)
    try:
        reply = {"result": STEPS[request["step"]](**request["args"])}
    except (DeviceError, StoreUnavailable, OSError) as exc:
        reply = {"error": str(exc)}
    print(json.dumps(reply))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
