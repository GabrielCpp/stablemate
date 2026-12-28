"""Sends one use of an entry to the running app, and holds all that came back against the book."""
from __future__ import annotations

from http import HTTPStatus
import json
import re
import shlex
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import quote, urlencode

from ostler import words
from ostler.layered.play.asking import LEFT_OUT, WHOLE, Asked, Request, named_in_body, nested, place_name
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

    def command(self, words: list[str], text: str = "", settings: Mapping[str, str] | None = None) -> Came: ...

    def printed(self) -> tuple[str, str] | None: ...

    def cut(self) -> bool: ...

    def restore(self) -> None: ...


@dataclass
class Sent:
    text: str
    came: Came
    wire: dict[str, Any] = field(default_factory=dict)
    """The call as a line of the log may name it."""
    detail: dict[str, Any] = field(default_factory=dict)


def send(asked: Asked, app: App, sources: Mapping[str, words.From]) -> Sent:
    surface = asked.entry.on.name
    if surface == "command":
        return _command(asked, app, sources)
    if surface == "call":
        return _call(asked, app, sources)
    raise Unsaid(f"an entry on {surface}")


def _command(asked: Asked, app: App, sources: Mapping[str, words.From]) -> Sent:
    settings: dict[str, str] = {}
    text = ""
    if asked.other:
        line = shlex.split(asked.other)
    else:
        def at(place: str) -> dict[str, Any]:
            return {place_name(name, source): asked.sends[name] for name, source in sources.items()
                    if source.of[0] == place and asked.sends.get(name, LEFT_OUT) is not LEFT_OUT}

        given = {place_name(name, sources[name]): value for name, value in asked.sends.items()
                 if name in sources and sources[name].of[0] == "argument"}
        settings = {name: str(value) for name, value in at("environment").items()}
        text = typed_in(sources, asked, at("input"))
        words_in = asked.entry.address.split()
        positions: dict[str, int] = {}
        for index, word in enumerate(words_in):
            positions.setdefault(word, index)
        placed: dict[int, list[str]] = {}
        for name, value in asked.sends.items():
            if name not in sources or sources[name].of[0] != "argument":
                continue
            place = place_name(name, sources[name])
            if place in positions:
                continue
            before = sources[name].k.get("before")
            if isinstance(before, int):
                slot = max(0, min(before, len(words_in)))
            elif isinstance(before, str) and before in positions:
                slot = positions[before]
            else:
                slot = len(words_in)
            placed.setdefault(slot, []).extend(
                _option_words(place, value, repeat=bool(sources[name].k.get("repeat")))
            )
        line = []
        for index, word in enumerate(words_in):
            line.extend(placed.get(index, ()))
            value = given.pop(word, word)
            if value is not LEFT_OUT:
                if isinstance(value, (list, tuple)):
                    line.extend(str(item) for item in value)
                else:
                    line.append(str(value))
        line.extend(placed.get(len(words_in), ()))
    line = asked.sent(line) if asked.sent else line
    said = " ".join([*(f"{name}={shlex.quote(value)}" for name, value in settings.items()), shlex.join(line)])
    came = app.command(line, text, settings)
    detail = {
        "surface": "command",
        "argv": list(line),
        "env_keys": sorted(settings),
        "stdin": text,
        "stdout": came.out,
        "stderr": came.err,
        "exit": came.code,
    }
    return Sent(said + (f" < {brief(text)}" if text else ""), came, detail=detail)


def _option_words(name: str, value: Any, *, repeat: bool = False) -> list[str]:
    if value is LEFT_OUT or value is False:
        return []
    if value is True:
        return [name]
    if isinstance(value, (list, tuple)):
        if not value:
            return []
        if repeat:
            return [word for item in value for word in (name, str(item))]
        return [name, *(str(item) for item in value)]
    return [name, str(value)]


def typed_in(sources: Mapping[str, words.From], asked: Asked, given: dict[str, Any]) -> str:
    """Standard input: the text itself when the input has no name there, else one JSON object of the names."""
    whole = next((name for name, source in sources.items() if source.of[0] == "input" and "name" not in source.k), None)
    if whole is not None:
        value = given.get(whole, "")
        return value.decode(errors="surrogateescape") if isinstance(value, bytes) else str(value)
    return json.dumps(nested(given)) if any(source.of[0] == "input" for source in sources.values()) else ""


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
        path += f"?{urlencode(parts['query'], doseq=True)}"
    headers = {name: str(value) for name, value in parts["header"].items()}
    if parts["cookie"]:
        headers["Cookie"] = "; ".join(f"{name}={value}" for name, value in parts["cookie"].items())
    body = None
    if any(source.of[0] == "body" for source in sources.values()):
        body, form = _body(parts["body"], sources)
        headers.setdefault("Content-Type", form)
    goes = Request(method, path, headers, body)
    goes = asked.sent(goes) if asked.sent else goes
    text = f"{goes.method} {goes.path}" + (f" {brief(goes.body.decode(errors='replace'))}" if goes.body is not None else "")
    came = app.call(goes.method, goes.path, goes.headers, goes.body)
    reason = ""
    if came.code is not None:
        try:
            reason = HTTPStatus(came.code).phrase
        except ValueError:
            reason = ""
    detail = {
        "surface": "call",
        "method": goes.method,
        "path": goes.path,
        "headers": dict(goes.headers),
        "request_body": goes.body.decode(errors="replace") if goes.body is not None else None,
        "status": came.code,
        "response_headers": dict(came.headers),
        "response_body": came.out,
    }
    return Sent(text, came, {"method": goes.method, "path": goes.path.partition("?")[0], "address": goes.path, "status": came.code,
                             "reason": reason, "pattern": goes.path if asked.other else asked.entry.address.partition(" ")[2]}, detail=detail)


def _body(given: Mapping[str, Any], sources: Mapping[str, words.From]) -> tuple[bytes, str]:
    """The body as it is sent, with its kind. An input that is the whole body is sent as it stands."""
    if any(place_name(name, source) == WHOLE and source.of[0] == "body" for name, source in sources.items()):
        raw = given.get(WHOLE, "")
        if named_in_body(sources) or not isinstance(raw, (str, bytes)):
            return as_bytes(raw), "application/json"
        return as_bytes(raw), "text/plain; charset=utf-8" if isinstance(raw, str) else "application/octet-stream"
    return as_bytes(nested(given)), "application/json"


def as_bytes(raw: Any) -> bytes:
    return raw if isinstance(raw, bytes) else (raw if isinstance(raw, str) else json.dumps(raw)).encode()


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
