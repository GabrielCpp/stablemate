"""How a request leaves the play: over HTTP, on a queue, or as a command in a container."""

from __future__ import annotations

import http.client
import json
import ssl
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

from ostler.servicebook.values import PLACE, fill


@dataclass
class Said:
    """What came back: a status or an exit code, and the text. `code` is None when nothing answered."""

    code: int | None
    text: str
    body: Any = None
    open: bool = False


def http_ask(address: str, route: str, sends: Mapping[str, Any], proof: str | None) -> Said:
    method, path = route.split(" ", 1)
    in_path = set(PLACE.findall(path))
    shown = {name: quote(str(value), safe="") for name, value in sends.items() if value is not None}
    rest = {name: value for name, value in sends.items() if name not in in_path and value is not None}
    path = fill(path, shown)
    headers = {"Authorization": f"Bearer {proof}"} if proof else {}
    body = None
    if method in ("GET", "HEAD", "DELETE"):
        path += (("&" if "?" in path else "?") + urlencode(rest)) if rest else ""
    else:
        body = json.dumps(rest).encode()
        headers["Content-Type"] = "application/json"
    return call(address, method, path, headers, body)


def call(address: str, method: str, path: str, headers: Mapping[str, str], body: bytes | None) -> Said:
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
        text = answer.read().decode(errors="replace")
    except (OSError, http.client.HTTPException) as error:
        return Said(None, f"no answer: {error}")
    finally:
        link.close()
    try:
        return Said(answer.status, text, json.loads(text))
    except ValueError:
        return Said(answer.status, text)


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

    def form(self, service: str, sends: Mapping[str, str]) -> str:
        signed = f"AWS4-HMAC-SHA256 Credential=test/20260101/us-east-1/{service}/aws4_request, SignedHeaders=host, Signature=0"
        said = call(self.address, "POST", "/", {
            "Content-Type": "application/x-www-form-urlencoded", "Authorization": signed,
        }, urlencode(sends).encode())
        if said.code != 200:
            raise OSError(f"{service} answered {said.code}: {said.text[:200]}")
        return said.text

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
