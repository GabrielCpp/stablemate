"""A JSON call to a stand-in on a local port, shared by the stand-in's tests."""

from __future__ import annotations

import http.client
import json
from typing import Any


def call(port: int, method: str, path: str, body: object = None) -> tuple[int, dict[str, str], Any]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    data = None if body is None else json.dumps(body)
    connection.request(method, path, body=data, headers={"Content-Type": "application/json"})
    response = connection.getresponse()
    raw = response.read()
    headers = {name.lower(): value for name, value in response.getheaders()}
    connection.close()
    return response.status, headers, (json.loads(raw) if raw else None)
