"""A stand-in for the companies an app calls. A play tells it each answer before a step, and reads each request after.

A company named Auth0 answers under `/outside/Auth0`. The flags of LaunchDarkly answer at the root, as its own SDKs ask."""

from __future__ import annotations

import json
import sys
import threading
from http.server import ThreadingHTTPServer
from typing import Any, cast
from urllib.parse import parse_qsl, unquote, urlsplit

from ostler.standin.server import Flags, Handler, StandIn

ADMIN = "/admin/outside"
OUTSIDE = "outside"
LONGEST_HOLD = 20.0
UNKNOWN = {"status": 501, "type": "text/plain", "text": "the book says nothing of this request"}


class Outside:
    """The answers left to give, per company, and the requests that came."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.answers: dict[str, list[dict[str, Any] | None]] = {}
        self.requests: list[dict[str, Any]] = []
        self.free = threading.Event()
        self.free.set()

    def tell(self, answers: list[tuple[str, dict[str, Any] | None]], held: bool) -> None:
        with self.lock:
            (self.free.clear if held else self.free.set)()
            self.answers, self.requests = {}, []
            for place, answer in answers:
                self.answers.setdefault(place, []).append(answer)

    def answer(self, request: dict[str, Any]) -> dict[str, Any] | None:
        """None is a line that breaks before an answer came."""
        with self.lock:
            self.requests.append(request)
            left = self.answers.get(request["place"])
            answer = left.pop(0) if left else UNKNOWN
        self.free.wait(LONGEST_HOLD)
        return answer

    def came(self) -> list[dict[str, Any]]:
        with self.lock:
            return list(self.requests)


class ToldHandler(Handler):
    @property
    def outside(self) -> Outside:
        return cast(ToldStandIn, self.server).outside

    def dispatch(self, method: str) -> None:
        if self.path == ADMIN:
            self.told(method, self.read_body())
        elif self.path.startswith(f"/{OUTSIDE}/"):
            self.answered(method, self.read_body())
        else:
            super().dispatch(method)

    def told(self, method: str, raw: bytes) -> None:
        if method == "GET":
            self.send(200, self.outside.came())
            return
        if method == "DELETE":
            self.outside.free.set()
            self.send(200, {})
            return
        wanted = json.loads(raw)
        for flag in wanted["flags"]:
            self.flags.offer(flag["key"], [True, False])
            self.flags.put(flag["key"], flag["person"], flag["on"])
        self.outside.tell([(each["place"], each["answer"]) for each in wanted["answers"]], wanted["held"])
        self.send(200, {})

    def answered(self, method: str, raw: bytes) -> None:
        split = urlsplit(self.path)
        place, _, rest = split.path.removeprefix(f"/{OUTSIDE}/").partition("/")
        answer = self.outside.answer({
            "place": place, "method": method, "path": "/" + unquote(rest), "query": dict(parse_qsl(split.query, keep_blank_values=True)),
            "header": {name.lower(): value for name, value in self.headers.items()}, "text": raw.decode("utf-8", "replace"),
        })
        if answer is None:
            self.close_connection = True
            return
        data = answer["text"].encode()
        self.send_response(answer["status"])
        self.send_header("Content-Type", answer["type"])
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class ToldStandIn(StandIn):
    def __init__(self, address: tuple[str, int]) -> None:
        ThreadingHTTPServer.__init__(self, address, ToldHandler)
        self.flags = Flags([])
        self.outside = Outside()


if __name__ == "__main__":
    ToldStandIn(("0.0.0.0", int(sys.argv[1]))).serve_forever()
