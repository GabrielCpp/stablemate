"""The things outside the app: told each answer before a step, and held against the book by what the app sent them."""
from __future__ import annotations

import json
import re
import time
from collections.abc import Collection
from typing import Any
from urllib.parse import parse_qsl

from ostler import words
from ostler.layered.play.asking import nested
from ostler.layered.play.draws import ANYTHING, Draws, Unsaid
from ostler.layered.play.matching import Difference, brief, differences
from ostler.layered.play.memory import Call, Memory
from ostler.layered.play.showing import Told, as_json, as_text, filled, freed, setting_of, told_as
from ostler.servicebook import wire

OF_THE_CLIENT = {
    "accept", "accept-encoding", "accept-language", "connection", "content-length", "content-type", "host",
    "sec-fetch-mode", "transfer-encoding", "user-agent",
}
FLAGS = "launchdarkly"
SWITCH = {"on": True, "off": False}
A_FLAG_ARRIVES = 0.3
AFTER_THE_ANSWER = 2.0


class Outside:
    """The stand-in at an address, for the places it is said to stand in for."""

    def __init__(self, address: str, places: Collection[str]) -> None:
        self.address, self.places = address, places
        self.flags: dict[tuple[str, str], bool] = {}
        self.patience = AFTER_THE_ANSWER

    def tell(self, calls: list[Call], *, held: bool = False) -> None:
        """Hands over the answers of one step, in the order the app asks for them. Held ones wait for the release."""
        answers, flags = [], []
        for call in calls:
            if is_flag(call.move):
                flags.append(flag_of(call))
            else:
                answers.append({"place": type(call.move).to.__name__, "answer": answer_of(call)})
        turned = [flag for flag in flags if self.flags.get((flag["key"], flag["person"])) is not flag["on"]]
        self._ask("PUT", {"answers": answers, "flags": turned, "held": held})
        self.flags.update({(flag["key"], flag["person"]): flag["on"] for flag in turned})
        if turned:
            time.sleep(A_FLAG_ARRIVES)

    def release(self) -> None:
        self._ask("DELETE")

    def held(self, calls: list[Call], memory: Memory) -> list[Difference]:
        """What the app sent, against the moves the book says, for each place in order."""
        wanted = [call for call in calls if not is_flag(call.move)]
        came = self._came(len(wanted))
        out: list[Difference] = []
        for place in dict.fromkeys([*(type(call.move).to.__name__ for call in wanted), *(one["place"] for one in came)]):
            said = [call for call in wanted if type(call.move).to.__name__ == place]
            sent = [one for one in came if one["place"] == place]
            out += [Difference(f"to {place}: the app does not send {type(call.move).__name__}") for call in said[len(sent):]]
            out += [Difference(f"to {place}: the app sends {one['method']} {one['path']}, and the book says no such move")
                    for one in sent[len(said):]]
            for call, one in zip(said, sent, strict=False):
                out += compared(call.move, one, memory)
        return out

    def _came(self, wanted: int) -> list[dict[str, Any]]:
        """What was sent so far. An app that once sent too little is not waited for again."""
        until = time.monotonic() + self.patience
        while len(came := self._ask("GET")) < wanted and time.monotonic() < until:
            time.sleep(0.05)
        if len(came) < wanted:
            self.patience = 0
        return came

    def _ask(self, method: str, body: Any = None) -> Any:
        said = wire.call(self.address, method, "/admin/outside", {}, None if body is None else json.dumps(body).encode())
        if said.code != 200:
            raise ConnectionError(f"the stand-in for {', '.join(self.places)} answers {said.code}: {said.text}")
        return json.loads(said.text)


def refuse_unknown(calls: list[Call], outside: Outside | None) -> None:
    for call in calls:
        place = type(call.move).to
        if outside is None or place.__name__ not in outside.places:
            raise Unsaid(f"{place.__name__}, which no service of the stack stands in for")
        if place.at.surface.name != "call" and not is_flag(call.move):
            raise Unsaid(f"{place.__name__}, a thing outside on {place.at.surface.name}")
        if call.picked is not None and not call.form:
            raise Unsaid(f"{type(call.move).__name__} answered {call.picked!r}, which holds no capture")


def is_flag(move: Any) -> bool:
    at = type(move).to.at
    return at.surface.name == "library" and str(at.of[1]).startswith(FLAGS)


def flag_of(call: Call) -> dict[str, Any]:
    given = {**type(call.move).takes, **vars(call.move)}
    if call.picked not in SWITCH:
        raise Unsaid(f"{type(call.move).__name__} when it answers {call.picked!r}, which the stand-in cannot give")
    return {"key": given["key"], "person": given["person"], "on": SWITCH[call.picked]}


def answer_of(call: Call) -> dict[str, Any] | None:
    if not call.form:
        return None
    if not isinstance(call.picked, int):
        raise Unsaid(f"{type(call.move).__name__} when it answers {call.picked!r}, which is no status")
    return {"status": call.picked, "type": call.form, "text": "" if call.picked == 204 else call.text}


def compared(move: words.Move, came: dict[str, Any], memory: Memory) -> list[Difference]:
    takes, draws = type(move).takes, memory.draws
    at = f"{type(move).__name__} "
    told = Told([], vars(move), memory, free=freed(type(move).to))
    out = differences(takes.get("method", "GET"), came["method"], draws, f"{at}method")
    out += differences(filled(str(takes.get("path", "")), told), came["path"], draws, f"{at}path")
    out += differences(_texts(sent_as(takes.get("query") or {}, told)), came["query"], draws, f"{at}query")
    header, body = sent_as(takes.get("header") or {}, told), takes.get("body")
    shown = None if body is None else sent_as(body, told)
    signed = type(move).to.signed_by
    if isinstance(signed, words.Signed):
        secret = as_text(memory.setting(signed.of[0]))
        if "header" in signed.k:
            name, _, value = signed.k["header"].partition(": ")
            header[name] = value.replace("{value}", secret)
        if "body" in signed.k:
            shown = {**(shown or {}), signed.k["body"]: secret}
    named = {name.lower() for name in header}
    beside = {name: value for name, value in came["header"].items() if name in named or name not in OF_THE_CLIENT}
    out += differences(_texts({name.lower(): value for name, value in header.items()}), beside, draws, f"{at}header")
    return out + _bodies(shown, came, draws, f"{at}body")


def _bodies(shown: Any, came: dict[str, Any], draws: Draws, at: str) -> list[Difference]:
    if shown is None:
        return [Difference(f"{at}: the app sends {brief(came['text'])}, and the book does not say it", gap=True)] if came["text"] else []
    if isinstance(shown, str):
        return differences(shown, came["text"], draws, at)
    if "form-urlencoded" in came["header"].get("content-type", ""):
        return [Difference(f"{at}: the book says JSON, the app sends a form"),
                *differences(_texts(shown), dict(parse_qsl(came["text"], keep_blank_values=True)), draws, at)]
    try:
        return differences(nested(shown) if isinstance(shown, dict) else shown, json.loads(came["text"]), draws, at)
    except ValueError:
        return [Difference(f"{at}: the book says JSON, the app sends {brief(came['text'])}")]


def sent_as(shape: Any, told: Told, name: str = "") -> Any:
    """What a move sends for one part of its `takes`: a value goes by the name it has there, or by its field's name."""
    if isinstance(shape, dict):
        return {key: ANYTHING if key in told.free else sent_as(value, told, key) for key, value in shape.items()}
    if isinstance(shape, words.Setting):
        return told.memory.setting(shape)
    if isinstance(shape, words.Leads):
        base = shape.k.get("base")
        return (setting_of(base, told) if base is not None else "") + told_as(shape, told)
    if isinstance(shape, (words.Field, words.Keeps, type)):
        name = shape.__dict__["name"] if "." in name and isinstance(shape, words.Field) else re.split(r"\.", name)[-1]
        return as_json(told.name(name))
    if isinstance(shape, str):
        return filled(shape, told)
    return told_as(shape, told)


def _texts(shown: dict[str, Any]) -> dict[str, str]:
    return {name: as_text(value) for name, value in shown.items()}
