"""The keys a book's `stack.yml` accepts, each with its level, JSON Schema and meaning."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ostler.environments import mobile_blocks


@dataclass(frozen=True)
class Key:
    """One key `stack.yml` accepts: the level it sits at, its JSON Schema and what it says."""

    level: str
    name: str
    json_type: dict[str, Any]
    meaning: str


_STRINGS: dict[str, Any] = {"type": "array", "items": {"type": "string"}}
_SECRETS: dict[str, Any] = {
    "type": "object",
    "properties": {"file": {"type": "string"}, "decrypt": {"type": "string"},
                   "saddlebag": {"type": "string"}},
    "additionalProperties": False,
    "oneOf": [{"required": ["file"]}, {"required": ["decrypt"]}, {"required": ["saddlebag"]}],
}


KEYS: tuple[Key, ...] = (
    Key("book", "services", {"type": "object"},
        "one entry per service this book defines, named in lowercase letters, digits and `-`"),
    Key("root", "secrets", _SECRETS,
        "the one source of `${VAR}` values: `file:` a dotenv file under the book root, or "
        "`repo://<name>/<path>` in the checkout of that repository, `decrypt:` a command "
        "whose stdout is dotenv, or `saddlebag:` the `key=value` tags that select secrets in "
        "saddlebag, under which every compose command runs. Valid only in the stack root, "
        "services/stack/stack.yml"),
    Key("book", "needs", _STRINGS,
        "the books whose every service this book's services need, so they come up first"),
    Key("book", "reaches", _STRINGS,
        "the books, or `book:name` services, a play of this book reaches that its own services "
        "do not need to start: a bring-up of the book brings them up too, and no start order "
        "follows from it"),
    Key("book", "default-fixtures", _STRINGS,
        "the fixture sets loaded when a bring-up names none"),
    Key("book", "device", mobile_blocks.DEVICE,
        "the steps, in order, that boot the device and install the app before a mobile book "
        "plays; `{name}` in a step reads a served address"),
    Key("book", "phone", mobile_blocks.SCHEMA,
        "the phone a mobile book plays on: `app-id`, the `ports` the app calls on its host, and "
        "per platform (`android:`, `ios:`) the `build` command, the `app` it leaves, the "
        "`working-directory` both read from, and the `emulator:` or `simulator:` to boot when no "
        "phone is attached. A physical phone wins over a virtual one. The build finds the phone "
        "in `$STABLEMATE_PHONE_PLATFORM`, `$STABLEMATE_PHONE_KIND` and `$STABLEMATE_PHONE_HOST`, "
        "the host the app must call; `device-app` is the iOS app built for an iPhone"),
    Key("service", "about", {"type": "string"},
        "one line on what the service is, the line `ostler env ls` shows for it"),
    Key("service", "define", {"type": "string"},
        "the template that renders to this service's compose block"),
    Key("service", "needs", _STRINGS,
        "the services that must be up first: `name` is this book's, `book:name` another book's"),
    Key("service", "once", {"type": "boolean"},
        "`true` for a job that runs to completion, such as a migration: `up` returns once it exited 0"),
    Key("service", "files", {"type": "object", "additionalProperties": {"type": "string"}},
        "files placed in the service's folder of the copy, target to source: a `.j2` source "
        "is rendered, any other is copied byte for byte, a folder is walked"),
    Key("service", "outputs", {"type": "array", "items": {"type": "string",
                                                         "pattern": "^[A-Z_][A-Z0-9_]*$"}},
        "for a `once` job, the environment names it writes to `$STABLEMATE_OUTPUTS`, which the "
        "services that need it read as `${NAME}`"),
    Key("service", "fixtures", {"type": "object", "additionalProperties": _STRINGS},
        "fixture sets by name, each a list of files the service loads: a path beside `stack/`, or "
        "`repo://<name>/<path>` in the checkout of that repository"),
    Key("service", "address", {"type": "string"},
        "the name a run reads this service's URL by"),
    Key("service", "port", {"type": "integer", "minimum": 1, "maximum": 65535},
        "the container port the address publishes"),
    Key("service", "host-port", {"type": "integer", "minimum": 1, "maximum": 65535},
        "the host port the shared copy keeps"),
    Key("service", "scheme", {"type": "string"},
        "the address's URL scheme, `http` unless stated"),
    Key("service", "browser", {"type": "boolean"},
        "true when the service's code runs in the reader's browser, so an address ostler writes into its settings is the one this machine publishes"),
    Key("service", "host", {"type": "string"},
        "the host name the address's URL carries, `localhost` unless stated. A name under `.localhost` reaches this machine, so an app that reads its tenant from the host name is played at its own"),
)


def keys_at(level: str) -> frozenset[str]:
    """The names of the keys the key table gives *level*."""
    return frozenset(key.name for key in KEYS if key.level == level)


def schema(title: str) -> dict[str, Any]:
    """A JSON Schema (draft 2020-12) for `stack.yml`, generated from the key table."""

    def properties(level: str) -> dict[str, Any]:
        return {key.name: {**key.json_type, "description": key.meaning}
                for key in KEYS if key.level == level}

    service = {
        "type": "object",
        "properties": properties("service"),
        "required": ["about", "define"],
        "additionalProperties": False,
    }
    book = properties("root") | properties("book")
    book["services"] = {**book["services"], "additionalProperties": service}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": title,
        "type": "object",
        "properties": book,
        "additionalProperties": False,
    }
