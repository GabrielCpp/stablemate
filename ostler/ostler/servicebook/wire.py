"""How a request leaves the play: over HTTP, on a queue, or as a command in a container."""

from __future__ import annotations

import http.client
import json
import os
import re
import secrets
import ssl
import subprocess
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlencode, urlsplit

from ostler.servicebook.folders import file_ask
from ostler.servicebook.loading import BookError
from ostler.servicebook.values import PLACE, fill

METADATA = "BOOK_GRPC_METADATA_"
STATUS = (
    "OK", "CANCELLED", "UNKNOWN", "INVALID_ARGUMENT", "DEADLINE_EXCEEDED", "NOT_FOUND", "ALREADY_EXISTS",
    "PERMISSION_DENIED", "RESOURCE_EXHAUSTED", "FAILED_PRECONDITION", "ABORTED", "OUT_OF_RANGE", "UNIMPLEMENTED",
    "INTERNAL", "UNAVAILABLE", "DATA_LOSS", "UNAUTHENTICATED",
)


@dataclass
class Said:
    """What came back: a status or an exit code, and the text. `code` is None when nothing answered."""

    code: int | str | None
    text: str
    body: Any = None
    open: bool = False
    beside: dict[str, str] = field(default_factory=dict)
    raw: bytes = b""


def _asked_for(path: str, shown: Mapping[str, Any]) -> str:
    """The path without the query fields the caller left out."""
    place, _, query = path.partition("?")
    given = [pair for pair in query.split("&") if {*PLACE.findall(pair)} <= {*shown}]
    return "?".join(filter(None, (place, "&".join(given))))


def http_ask(
    address: str,
    route: str,
    sends: Mapping[str, Any],
    headers: Mapping[str, str],
    *,
    body_spec: Any = None,
) -> Said:
    method, path = route.split(" ", 1)
    in_path = set(PLACE.findall(path))
    shown = {name: quote(str(value), safe="") for name, value in sends.items() if value is not None}
    rest = {name: value for name, value in sends.items() if name not in in_path and value is not None}
    path = fill(_asked_for(path, shown), shown)
    headers = dict(headers)
    body = None
    if body_spec is not None:
        payload = rest.pop("body", None)
        if rest:
            path += ("&" if "?" in path else "?") + urlencode(rest)
        if getattr(body_spec, "type", None) is bytes:
            body = payload if isinstance(payload, bytes) else str(payload or "").encode()
            headers.setdefault("Content-Type", "application/octet-stream")
        else:
            body = json.dumps(payload if payload is not None else []).encode()
            headers.setdefault("Content-Type", "application/json")
    elif method in ("GET", "HEAD", "DELETE"):
        path += (("&" if "?" in path else "?") + urlencode(rest)) if rest else ""
    else:
        body = json.dumps(rest).encode()
        headers["Content-Type"] = "application/json"
    return call(address, method, path, headers, body)


def grpc_ask(address: str, method: str, message: Mapping[str, Any], metadata: Mapping[str, str], seconds: float) -> Said:
    """Sends one call through grpcurl, which reads the service's own description by reflection.

    A metadata value reaches grpcurl through its environment, so a proof never shows on a command line."""
    place = urlsplit(address if "//" in address else f"//{address}")
    target = f"127.0.0.1:{place.port or 443}"
    command = ["grpcurl", "-v", "-format", "json", "-emit-defaults", "-format-error", "-max-time", str(seconds)]
    if place.scheme != "https":
        command.append("-plaintext")
    environment = dict(os.environ)
    if metadata:
        command.append("-expand-headers")
    for at, (name, value) in enumerate(metadata.items()):
        environment[f"{METADATA}{at}"] = value
        command += ["-H", f"{name}: ${{{METADATA}{at}}}"]
    sent = json.dumps({name: value for name, value in message.items() if value is not None})
    try:
        done = subprocess.run([*command, "-d", "@", target, method], input=sent.encode(), capture_output=True,
                              env=environment, timeout=seconds + 10, check=False)
    except FileNotFoundError:
        raise BookError("grpcurl is not on PATH, and a play sends each gRPC call through it") from None
    return heard(done.stdout.decode(errors="replace"), done.stderr.decode(errors="replace"))


def heard(out: str, err: str) -> Said:
    """What grpcurl printed of one call: the status word, the messages, and the metadata that came back."""
    sections = re.split(r"^(Response headers received|Response contents|Response trailers received):$", out, flags=re.M)
    replies, beside = [], dict[str, str]()
    for title, text in zip(sections[1::2], sections[2::2], strict=True):
        if title == "Response contents":
            replies.append(json.loads(text.strip()))
            continue
        for line in text.strip().splitlines():
            name, colon, value = line.partition(": ")
            if colon:
                beside[name.lower()] = value
    start = err.find("{")
    status = json.loads(err[start:]) if start >= 0 else {}
    if not isinstance(status.get("code"), int):
        if "DeadlineExceeded" in err:
            return Said("OK", "", replies, open=True, beside=beside)
        if not replies and err.strip():
            return Said(None, f"no answer: {err.strip().splitlines()[-1]}")
        reply = replies[-1] if len(replies) == 1 else replies
        return Said("OK", json.dumps(reply), reply, beside=beside)
    word = STATUS[status["code"]] if status["code"] < len(STATUS) else str(status["code"])
    if word == "DEADLINE_EXCEEDED":
        return Said("OK", "", replies, open=True, beside=beside)
    return Said(word, str(status.get("message", "")), None, beside=beside)


def call(address: str, method: str, path: str, headers: Mapping[str, str], body: bytes | None) -> Said:
    if Path(address).is_absolute():
        code, held = file_ask(Path(address), method, path, body)
        return Said(code, held if isinstance(held, str) else json.dumps(held), None if isinstance(held, str) else held)
    place = urlsplit(address)
    link: http.client.HTTPConnection = http.client.HTTPConnection("127.0.0.1", place.port or 80, timeout=30)
    if place.scheme == "https":
        trusting = ssl.create_default_context()
        trusting.check_hostname = False
        trusting.verify_mode = ssl.CERT_NONE
        link = http.client.HTTPSConnection("127.0.0.1", place.port or 443, timeout=30, context=trusting)
    try:
        link.request(method, path, body=body, headers={"Host": place.netloc, **headers})
        answer = link.getresponse()
        raw_bytes = answer.read()
        text = raw_bytes.decode(errors="replace")
        beside = {name.lower(): value for name, value in answer.getheaders()}
    except (OSError, http.client.HTTPException) as error:
        return Said(None, f"no answer: {error}")
    finally:
        link.close()
    try:
        return Said(answer.status, text, json.loads(text), beside=beside, raw=raw_bytes)
    except ValueError:
        return Said(answer.status, text, beside=beside, raw=raw_bytes)


def arguments(template: str, sends: Mapping[str, Any]) -> list[str]:
    """The words typed after the program's name. An option whose value is left out goes with it."""
    typed: list[str] = []
    for word in template.split():
        place = PLACE.fullmatch(word)
        if place and sends.get(place[1]) is None:
            if typed and typed[-1].startswith("--"):
                typed.pop()
            continue
        typed.append(fill(word, sends))
    return typed


def positional(template: str) -> set[str]:
    """The places that stand alone, where a word is typed and not the value of an option."""
    typed = template.split()
    return {place[1] for at, word in enumerate(typed)
            if (place := PLACE.fullmatch(word)) and not (at and typed[at - 1].startswith("--"))}


def message(form: Any, sends: Mapping[str, Any]) -> Any:
    if isinstance(form, dict):
        told = {key: message(value, sends) for key, value in form.items()}
        return {key: value for key, value in told.items() if value is not None}
    place = PLACE.fullmatch(form) if isinstance(form, str) else None
    if place:
        return sends.get(place[1])
    return fill(form, sends) if isinstance(form, str) else form


class Cloud:
    """The platform stand-in, spoken to the way its own clients do. No signature is checked, so none is made."""

    def __init__(self, address: str) -> None:
        self.address = address

    def ask(self, target: str, version: str, sends: Mapping[str, Any], *, service: str) -> Any:
        signed = f"AWS4-HMAC-SHA256 Credential=test/20260101/us-east-1/{service}/aws4_request, SignedHeaders=host, Signature=0"
        said = call(self.address, "POST", "/", {
            "X-Amz-Target": target, "Content-Type": f"application/x-amz-json-{version}", "Authorization": signed,
        }, json.dumps(sends).encode())
        if said.code != 200:
            raise OSError(f"{target} answered {said.code}: {said.text[:200]}")
        return said.body

    def send(self, queue: str, body: Any) -> None:
        self.ask("AmazonSQS.SendMessage", "1.0", {"QueueUrl": queue, "MessageBody": json.dumps(body)}, service="sqs")

    def attributes(self, queue: str) -> dict[str, str]:
        told = self.ask("AmazonSQS.GetQueueAttributes", "1.0", {"QueueUrl": queue, "AttributeNames": ["All"]}, service="sqs")
        return dict(told.get("Attributes") or {})

    def take(self, queue: str) -> list[Any]:
        told = self.ask("AmazonSQS.ReceiveMessage", "1.0",
                        {"QueueUrl": queue, "MaxNumberOfMessages": 10, "VisibilityTimeout": 1}, service="sqs")
        return [json.loads(each["Body"]) for each in told.get("Messages") or ()]

    def queue(self, name: str) -> str:
        return str(self.ask("AmazonSQS.GetQueueUrl", "1.0", {"QueueName": name}, service="sqs")["QueueUrl"])

    def make_queue(self, name: str) -> str:
        return str(self.ask("AmazonSQS.CreateQueue", "1.0", {"QueueName": name}, service="sqs")["QueueUrl"])

    def drop_queue(self, url: str) -> None:
        self.ask("AmazonSQS.DeleteQueue", "1.0", {"QueueUrl": url}, service="sqs")


@contextmanager
def own_queues(queues: Iterable[tuple[str, Cloud]], settings: Mapping[str, str]) -> Iterator[dict[str, str]]:
    """The same settings with an empty queue in place of each of the stack's. A second copy of a
    program would take messages meant for the first."""
    own, made = dict(settings), []
    for url, cloud in queues:
        for name in [name for name, value in settings.items() if value == url]:
            own[name] = cloud.make_queue(f"play-{secrets.token_hex(4)}")
            made.append((cloud, own[name]))
    try:
        yield own
    finally:
        for cloud, url in made:
            cloud.drop_queue(url)


def route_places(route: str, method: str, path: str) -> dict[str, str] | None:
    """What a path puts in each place of a route, or None when the route does not match it."""
    wanted, pattern = route.split(" ", 1)
    pieces = PLACE.split(pattern.split("?")[0])
    made = "".join(re.escape(piece) if at % 2 == 0 else "([^/]+)" for at, piece in enumerate(pieces))
    found = re.fullmatch(made, path.split("?")[0])
    if wanted != method or found is None:
        return None
    return {name: unquote(value) for name, value in zip(pieces[1::2], found.groups(), strict=True)}


def route_matches(route: str, method: str, path: str) -> bool:
    return route_places(route, method, path) is not None
