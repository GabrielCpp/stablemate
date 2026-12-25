"""Sends one use of an entry to the running app, and holds all that came back against the book."""
from __future__ import annotations

import json
import re
import shlex
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import quote, urlencode

from ostler import words
from ostler.layered.play.asking import LEFT_OUT, Asked, Request, place_name
from ostler.layered.play.draws import Draws, Unsaid
from ostler.layered.play.expecting import Expected
from ostler.layered.play.matching import Difference, brief, differences
from ostler.layered.play.showing import filled, listed, told_as

BLANK = re.compile(r"{(\w+)}")
OF_THE_WIRE = {
    "connection", "content-length", "date", "keep-alive", "server", "transfer-encoding", "x-powered-by",
}
KNOWN = {"status", "body", "header"}
KNOWN_ON_COMMAND = {"out", "err", "exit"}


@dataclass
class Came:
    """All that came out of one step."""

    code: int | None
    out: str = ""
    err: str = ""
    headers: Mapping[str, str] = field(default_factory=dict)


class App(Protocol):
    """A running copy of the app: one that is called, one whose commands are run, or both."""

    def call(self, method: str, path: str, headers: Mapping[str, str], body: bytes | None) -> Came: ...

    def command(self, words: list[str]) -> Came: ...

    def cut(self) -> bool: ...

    def restore(self) -> None: ...


@dataclass
class Sent:
    text: str
    came: Came


def send(asked: Asked, app: App, sources: Mapping[str, words.From]) -> Sent:
    surface = asked.entry.on.name
    if surface == "command":
        return _command(asked, app, sources)
    if surface == "call":
        return _call(asked, app, sources)
    raise Unsaid(f"an entry on {surface}")


def _command(asked: Asked, app: App, sources: Mapping[str, words.From]) -> Sent:
    if asked.other:
        line = shlex.split(asked.other)
    else:
        given = {place_name(name, sources[name]): value for name, value in asked.sends.items() if name in sources}
        line = []
        for word in asked.entry.address.split():
            value = given.pop(word, word)
            if value is not LEFT_OUT:
                line.append(str(value))
        for name, value in given.items():
            if value is not LEFT_OUT and value is not False:
                line += [name] if value is True else [name, str(value)]
    line = asked.sent(line) if asked.sent else line
    return Sent(shlex.join(line), app.command(line))


def _call(asked: Asked, app: App, sources: Mapping[str, words.From]) -> Sent:
    parts: dict[str, dict[str, Any]] = {place: {} for place in ("path", "query", "header", "body", "cookie")}
    for name, value in asked.sends.items():
        place = sources[name].of[0]
        if place not in parts:
            raise Unsaid(f"an input from {place} on a call")
        if value is not LEFT_OUT:
            parts[place][place_name(name, sources[name])] = value
    method, _, path = (asked.other or asked.entry.address).partition(" ")
    path = BLANK.sub(lambda found: quote(str(parts["path"][found[1]]), safe=""), path)
    if parts["query"]:
        path += f"?{urlencode(parts['query'])}"
    headers = {name: str(value) for name, value in parts["header"].items()}
    if parts["cookie"]:
        headers["Cookie"] = "; ".join(f"{name}={value}" for name, value in parts["cookie"].items())
    body = None
    if any(source.of[0] == "body" for source in sources.values()):
        headers.setdefault("Content-Type", "application/json")
        body = json.dumps(nested(parts["body"])).encode()
    goes = Request(method, path, headers, body)
    goes = asked.sent(goes) if asked.sent else goes
    text = f"{goes.method} {goes.path}" + (f" {brief(goes.body.decode())}" if goes.body is not None else "")
    return Sent(text, app.call(goes.method, goes.path, goes.headers, goes.body))


def nested(flat: Mapping[str, Any]) -> dict[str, Any]:
    """The names with dots as objects inside objects."""
    out: dict[str, Any] = {}
    for name, value in flat.items():
        *above, last = name.split(".")
        inner = out
        for each in above:
            inner = inner.setdefault(each, {})
        inner[last] = value
    return out


def held(says: Expected, came: Came, draws: Draws, surface: str) -> list[Difference]:
    if came.code is None:
        return [Difference(f"nothing answered: {came.err}")]
    if says.end is not None and not says.shows:
        raise Unsaid("an end that nobody is told of")
    says = says.on(surface)
    return _on_command(says, came, draws) if surface == "command" else _on_call(says, came, draws)


def refuse_unknown(says: Expected, known: set[str]) -> None:
    for shows in (*says.shows, *says.adds):
        for fact in shows.k:
            if fact not in known:
                raise Unsaid(f"an answer with `{fact}`")


def _on_command(says: Expected, came: Came, draws: Draws) -> list[Difference]:
    refuse_unknown(says, KNOWN_ON_COMMAND)
    out = []
    for name, gave in (("out", came.out), ("err", came.err)):
        wanted = printed(says.fact(name), says)
        if not wanted and gave:
            out.append(Difference(f"{name}: the app prints {brief(gave)}, and the book does not say it", gap=True))
        else:
            out += differences(wanted, gave, draws, name)
    return out + differences(says.fact("exit") or 0, came.code, draws, "exit")


def printed(shape: Any, says: Expected) -> str:
    if shape is None:
        return ""
    if isinstance(shape, words.Exact):
        return filled(shape.of[0], says.told) + "\n"
    if isinstance(shape, words.Each) and isinstance(shape.of[0], words.Listed) and isinstance(shape.of[1], words.Exact):
        if shape.of[0].k.get("by") != "as given":
            raise Unsaid("lines printed in an order of their own")
        rows = listed(says.told.rows(shape.of[0].of[0]))
        lines = "".join(filled(shape.of[1].of[0], says.told.of(row)) + "\n" for row in rows)
        return lines or printed(shape.k.get("empty"), says)
    if isinstance(shape, (tuple, list)):
        return "".join(printed(each, says) for each in shape)
    raise Unsaid(f"a print of `{type(shape).__name__}`")


def _on_call(says: Expected, came: Came, draws: Draws) -> list[Difference]:
    refuse_unknown(says, KNOWN)
    out = differences(says.fact("status"), came.code, draws, "status")
    if out:
        return [Difference(f"{out[0].text}, with {brief(came.out)}")]
    body = says.fact("body")
    if body is None:
        if came.out:
            out.append(Difference(f"body: the app gives {brief(came.out)}, and the book does not say it", gap=True))
    elif isinstance(body, words.Exact):
        out += differences(told_as(body, says.told), came.out, draws, "body")
    else:
        try:
            out += differences(told_as(body, says.told), json.loads(came.out), draws, "")
        except ValueError:
            out.append(Difference(f"body: the book says an object, the app gave {brief(came.out)}"))
    headers = {name.lower(): value for name, value in says.merged("header").items()}
    if body is None and "content-type" not in {name.lower() for name in says.own("header")}:
        headers.pop("content-type", None)
    gave = {name.lower(): value for name, value in came.headers.items()}
    for name, shape in headers.items():
        if name not in gave:
            out.append(Difference(f"header {name}: is missing"))
        else:
            out += differences(told_as(shape, says.told), gave[name], draws, f"header {name}")
    out += [
        Difference(f"header {name}: the app gives {brief(value)}, and the book does not say it", gap=True)
        for name, value in gave.items()
        if name not in headers and name not in OF_THE_WIRE
    ]
    return out
