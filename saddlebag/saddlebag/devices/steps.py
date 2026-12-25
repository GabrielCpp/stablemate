"""What a device does to itself when another machine asks: one JSON request on stdin, one JSON reply on stdout."""

from __future__ import annotations

import json
import sys
from typing import Any

from saddlebag.catalogue import Catalogue
from saddlebag.devices import autostart, host, network
from saddlebag.devices.network import Network
from saddlebag.devices.places import SECRET, DeviceError
from saddlebag.keyring_store import holds_key
from saddlebag.models import SSH_KEY, Secret
from saddlebag.protocol import Request
from saddlebag.ssh import client
from saddlebag.store import StoreUnavailable


def _ask(request: Request) -> dict[str, Any]:
    reply = client.ask(request)
    if reply is None:
        raise DeviceError(f"serve does not answer. {autostart.SIGN_IN}")
    if not reply.ok:
        raise DeviceError(reply.error or f"serve refused to {request.verb} the key")
    return reply.result


def _change(verb: str, **args: object) -> dict[str, Any]:
    return _ask(Request(verb, {"name": SECRET, "field": SSH_KEY, **args}))


def _keep(value: str) -> str:
    catalogue = Catalogue.default()
    if catalogue.get(SECRET) is None:
        catalogue.put(Secret(SECRET, description="SSH for agents"))
    return _change("set", value=value, replace=True)["public"]


def _kept() -> str | None:
    """The public half of the key this device keeps, as its ``serve`` lists it."""
    status = _ask(Request("status"))
    key = next((key for key in status["keys"] if key["name"] == SECRET), None)
    if trouble := status["trouble"] or (key and key["reason"]):
        raise DeviceError(f"the key it keeps cannot be read: {trouble}")
    return key and key["public"]


def _leave() -> None:
    record = Catalogue.default().get(SECRET)
    if record is not None and holds_key(record):
        autostart.start(renewed=False)
        _change("unset")
        if len(record.fields) == 1:
            Catalogue.default().drop(SECRET)
    autostart.stop()
    network.forget()


def _write(record: dict[str, Any], github: list[str]) -> None:
    network.write(Network.of(record), github)


def _read() -> dict[str, Any]:
    return network.read().record()


STEPS = {
    "about": lambda: {"name": host.name(), "user": host.account(), "identity": host.identity()},
    "way_back": host.way_back,
    "kept": _kept,
    "start": autostart.start,
    "keep": _keep,
    "read": _read,
    "write": _write,
    "logins": host.logins,
    "login_to_itself": host.login_to_itself,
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
